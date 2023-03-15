import pytest
import math

import settings
from modules.govMod import governMod
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.assetsMod import astsMod
from modules.walletMod import walletsMod as Wallet
from modules.marketTrad import marketsTrading
from modules.utils import utils, tendermint

from google.protobuf.json_format import MessageToDict

from settings import *
import logging
import hashlib

pytestmark = pytest.mark.wallet_v1  # checktx not implemented


@pytest.fixture(scope="module")
def setup_transaction_gas_market(context, proposer):
    """
    Setup a new market with a few traders with positions ready for the tests

    When running in the full-run there may be other markets (and the more the merrier) but we do need at least one
    """

    # we use the non-standard LP because we want at least two shapes on each side
    liquidity_provider = dict()
    liquidity_provider["commitment"] = astsMod.scale_to_asset_decimal_places(context["AssetID"], 3905000)
    liquidity_provider["fee"] = "0.3"
    liquidity_provider["buy_shape"] = [
        [2, "bestBidPrice", 1],
        [3, "bestBidPrice", 1],
    ]
    liquidity_provider["sell_shape"] = [
        [13, "bestOfferPrice", 1],
        [14, "bestOfferPrice", 1],
    ]

    # make the market
    market = governMod.Market(
        context, proposer=proposer, liqProv=liquidity_provider, closeTimeOffset=20, enactTimeOffset=25
    )
    market.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, market.id, keep_orders=True)

    # shoot in some trades
    traders = marketsTrading.traders(
        context, count=3, new_trader_set=True, deposit=True, asset_to_deposit=context["AssetID"]
    )
    order_profile_dict = [
        {
            "market": market.id,
            "side": "Buy",
            "price": "950",
            "trader": traders[0],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market.id,
            "side": "Buy",
            "price": "950",
            "trader": traders[1],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
    ]
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    return market.id


@pytest.mark.gas
@pytest.mark.full
def test_transaction_gas(setup_transaction_gas_market):
    """
    Basic happy path test (0079-TGAP-001)
    - Set network.transactions.maxgasperblock = 100 and network.transaction.defaultgas = 20.
    - Send 100 transactions with default gas cost to a node and observe that most block have 5 of these transactions each.
    """

    market_id = setup_transaction_gas_market
    governMod.param_change(settings.context, "network.transaction.defaultgas", "20")
    governMod.param_change(settings.context, "network.transactions.maxgasperblock", "100")

    gm = GasManager(market_id=market_id)
    gm.assert_transaction_gas_calculations()

    # now send in a load of proposals all at once and check we fill the blocks with 5 proposals each
    gm.send_transactions_in_bulk(n_proposals=100)
    gm.assert_block_layout(max_txn_per_block=5)


@pytest.mark.gas
@pytest.mark.full
def test_transaction_gas_large_limit_accepted(context, setup_transaction_gas_market):
    """
    Test max with a market (0079-TGAP-002)
        Set network.transactions.maxgasperblock = 100 and network.transaction.defaultgas = 1.
        Create a market with 1 LP using 2 shape offsets on each side, just best static bid / ask on the book and 2 parties with a position.
        Another party submits a transaction to place a limit order.
        A block will be created containing the transaction (even though the gas cost of a limit order is 1 + 100 x 4 + 2 + 0.1 x 6 which is well over 100.)
    """

    market_id = setup_transaction_gas_market
    gm = GasManager(market_id)

    # check that as it stands a limit order will have gas such that it will fit inside a block
    gm.assert_transaction_gas_calculations()

    # change the network parameters to skrink the max gas to below the order's gas and check it gets capped
    governMod.param_change(context, "network.transactions.maxgasperblock", "100")
    gm.assert_transaction_gas_calculations()

    # now send in an order and make sure it gets into a block somewhere even though its "true" gas cost is higher than the max
    traders = marketsTrading.traders(
        context, count=1, new_trader_set=True, deposit=True, asset_to_deposit=context["AssetID"]
    )
    ordersMod.limit_order_submit(
        context=context,
        market=market_id,
        side="Sell",
        price="950",
        trader=traders[0],
        tforce="GTC",
        confirm_datanode=True,
    )


@pytest.mark.gas
@pytest.mark.full
def test_transaction_gas_no_overfill(setup_transaction_gas_market):
    """
    Test we don't overfill a block with a market (0079-TGAP-003)

    Set network.transactions.maxgasperblock = 500 and network.transaction.defaultgas = 1.
    Create a market with 1 LP using 2 shape offsets on each side, just best static bid / ask on the book and 2 parties with a position.
    Another party submits 10 transaction to place 10 limit order. A separate party submits 100 transactions with default gas cost.
    Block will be created but each only containing one limit order placement transaction and including some number of vote transactions.
    """

    market_id = setup_transaction_gas_market
    gm = GasManager(market_id)

    # set the block max gas parameters such that we can only fix at most 1 limit order in it
    gm.set_max_gas(n_orders=1)
    gm.assert_transaction_gas_calculations()

    # send in proposals and orders at the same time, and check that at most one limit order is in each block
    # and that some blocks contains both limit orders and proposals
    gm.send_transactions_in_bulk(n_proposals=100, n_orders=10)
    gm.assert_block_layout(max_orders_per_block=1)


class GasManager:
    def __init__(self, market_id=None):
        context = settings.context
        networkMod.stakeholders(context)
        self.sender = context["valid_proposer"][0][0]

        # the market we will send orders into
        self.market_id = market_id
        self.proposal_tx_hashes = None
        self.order_tx_hashes = None

        # because we use freeform proposals as the transaction with "default gas" we increase the spam
        # limit so that we can send loads in at once
        governMod.param_change(context, "spam.protection.max.proposals", "1000")

    def set_max_gas(self, n_orders=1):
        """
        Set the network parameters for block capacity such that we will only be able to fit n_orders limit order in
        per block. We calculate this based on the current gas estimate for a limit order.

        We then add 10% wiggle room to allow some non-order transactions in.
        """

        gas = calculate_expected_order_gas()
        max_block_gas = 1.1 * n_orders * gas

        logging.info(f"setting max gas to {max_block_gas}")
        governMod.param_change(settings.context, "network.transactions.minBlockCapacity", "1")
        governMod.param_change(settings.context, "network.transactions.maxgasperblock", str(math.floor(max_block_gas)))

    def assert_proposal_gas(self):
        """
        Assert that the gas given for a normal transaction matches the network parameter set to default gas
        """
        logging.info("checking if a proposal has the expected gas...")
        expected_default_gas = int(networkMod.return_network_param("network.transaction.defaultgas"))

        proposal = governMod.FreeFormProposal(
            settings.context, self.sender, self.sender, closeTimeOffset=20, description="desc"
        )
        proposal.apply_proposal_offsets()
        txn = {
            "proposalSubmission": MessageToDict(proposal.submission, including_default_value_fields=True),
        }

        actual_gas = Wallet.wallet_sign_submit_txn_v2(settings.context, self.sender, txn, check_only=True)["gas_wanted"]
        assert (
            actual_gas == expected_default_gas
        ), f"proposal gas not as expected, want {expected_default_gas}, got {actual_gas}"

    def assert_limit_order_gas(self):
        """
        Assert that the gas required for a limit order in the current network state matches
        what we expect it to be
        """
        logging.info("checking if a limit order has the expected gas...")
        # generate an order we can send to the network so it can tell us its gas
        order = ordersMod.limit_order_submit(
            context=settings.context,
            market=self.market_id,
            side="Sell",
            price="950",
            trader=self.sender,
            tforce="GTC",
            return_request_command=True,
        )
        actual_gas = Wallet.wallet_sign_submit_txn_v2(settings.context, self.sender, order, check_only=True)[
            "gas_wanted"
        ]

        # work out ourselves what the gas should be
        expected_gas = calculate_expected_order_gas()

        # work out what the capped gas would be if the limit order's gas was too large
        max_gas = int(networkMod.return_network_param("network.transactions.maxgasperblock"))
        min_gas = int(networkMod.return_network_param("network.transactions.minBlockCapacity"))
        capped_gas = math.floor(max_gas / min_gas) - 1
        logging.info(f"expected gas: {expected_gas}, capped gas: {capped_gas}, actual gas: {actual_gas}, ")
        if capped_gas < expected_gas:
            expected_gas = capped_gas
        assert expected_gas == actual_gas, f"expected gas for order to be {expected_gas}, got {actual_gas}"

    def assert_transaction_gas_calculations(self):
        """
        Check that given the *current state of the network* gas calculations for transaction work out to be what they are expected to be
        """
        self.assert_proposal_gas()
        self.assert_limit_order_gas()

    def send_transactions_in_bulk(self, n_proposals=0, n_orders=0, n_workers=5):
        """
        Send in asynchronously n_proposals transaction which use default gas, and n_orders which have a more dynamic gas calculation.

        The idea is that they will be sent as much at the same time as possible to fill the mempool and to have tendermint work out
        what goes into each block.
        """

        if n_orders > 0:
            assert self.market_id is not None, f"market if is required when sending in limit orders"

        defaults_per_worker = n_proposals // n_workers
        orders_per_worker = n_orders // n_workers

        workers = []
        pool = utils.return_pool(workers=n_workers)
        for _ in range(0, n_workers):
            workers.append(
                pool.apply_async(
                    send_transactions,
                    (settings.context, self.sender, defaults_per_worker, orders_per_worker, self.market_id),
                )
            )

        order_txs = set()
        proposal_txs = set()
        for w in workers:
            tx_hashes = w.get()
            proposal_txs = proposal_txs.union(set(tx_hashes[0]))
            order_txs = order_txs.union(set(tx_hashes[1]))

        assert (
            len(proposal_txs) + len(order_txs) == n_proposals + n_orders
        ), f"expected to send in {n_proposals + n_orders} txns, but only have hashes for {len(len(proposal_txs) + len(order_txs))}"

        # save the tx hashes for later where we will look at the block contents
        self.proposal_tx_hashes = proposal_txs
        self.order_tx_hashes = order_txs

    def assert_block_layout(self, max_orders_per_block=None, max_txn_per_block=None):
        """
        Check that for the transactions sent that the way they fell into the blocks honours the max/min gas requirements

        The things we check are:
        - if proposals and orders were sent in, that we can find blocks which contain both
        - if max_txn_per_block is set, that no block contains more than that many transaction
        - if max_orders_per_block, that no block contains more than this many limit-order transaction
        """

        have_orders = len(self.order_tx_hashes) != 0
        have_proposals = len(self.proposal_tx_hashes) != 0
        if not (have_orders or have_proposals):
            assert False, f"checking block layout without sending any transactions, the test must have gone wrong"

        # find the blocks all the default-gas transaction landed in
        proposal_heights = []
        if have_proposals:
            proposal_heights = [int(tendermint.return_tm_details(t)["height"]) for t in self.proposal_tx_hashes]
            logging.info(f"all proposals transactions fell between {min(proposal_heights)} and {max(proposal_heights)}")

        # find the blocks all our orders landed in
        order_heights = []
        if have_orders:
            order_heights = [int(tendermint.return_tm_details(t)["height"]) for t in self.order_tx_hashes]
            logging.info(f"all order transactions fell between {min(order_heights)} and {max(order_heights)}")

        if max_orders_per_block is not None:
            fullest_block = 0  # the max number of orders we save in the fullest block had
            for block in set(order_heights):
                n_orders = order_heights.count(block)
                logging.info(f"block {block} contains {n_orders} limit orders")
                assert (
                    order_heights.count(block) <= max_orders_per_block
                ), f"expected max of {max_orders_per_block} order per block, but block {block} has {n_orders}"

                if n_orders > fullest_block:
                    fullest_block = n_orders

            # the test really should have been trying hard to fill the blocks and hit the limit so check we have at least one block that did reach max
            assert (
                fullest_block == max_orders_per_block
            ), f"max order per block is {max_orders_per_block}, but test only managed to fill a block with at most {fullest_block}"

        if have_proposals and have_orders:
            # we sent them all in at the same time, make sure that they didn't hit block sequentially
            # and that some orders and some proposals made it into the same blocks
            logging.info("checking that proposals and orders shared blocks...")
            shared_blocks = set(proposal_heights).intersection(set(order_heights))
            logging.info(f"block-heights containing both order and proposals: {shared_blocks}")
            assert len(shared_blocks) > 0, f"expected order and proposals to share block, but they did not"

        if max_txn_per_block is not None:
            fullest_block = 0  # the number of transactions the fullest block had
            first_block, last_block = min(proposal_heights + order_heights), max(proposal_heights + order_heights)
            logging.info(
                f"checking that no blocks between {first_block} and {last_block} contained more than {max_txn_per_block} transactions"
            )
            for block in range(first_block, last_block):
                res = tendermint.block_details(block)
                n_txns = len(res["block"]["data"]["txs"])
                logging.info(f"block {block} has {n_txns} transactions")
                assert (
                    n_txns <= max_txn_per_block
                ), f"block {block} contained {n_txns} transaction when it should be capped at {max_txn_per_block}"
                if n_txns > fullest_block:
                    fullest_block = n_txns

            # the test really should have been trying hard to fill the blocks and hit the limit so check we have at least one block that did reach max
            assert (
                fullest_block == max_txn_per_block
            ), f"max txns per block is {max_txn_per_block}, but test only managed to fill a block with at most {fullest_block}"


def deterministic_id(wallet_response):
    """
    Return the ID that core deterministically creates from the transaction signature
    """
    m = hashlib.sha3_256()

    sig = wallet_response["tx"]["signature"]["value"]
    m.update(bytes.fromhex(sig))
    return m.digest().hex()


def send_transactions(context, sender, n_proposals, n_orders, market_id):
    """
    Send n_proposals and n_orders into the network from sender.

    Called from a worker pool the idea is to send these in at the same time, so we check
    that the hit the network after we've finished sending them all
    """

    proposal_ids = []
    order_ids = []
    proposal_tx_hashes = []
    order_tx_hashes = []

    # send the two transaction types in one after each other to ensure a good mix
    for i in range(0, max(n_proposals, n_orders)):
        if i < n_proposals:
            # we need to increase closeTimeOffset because we are intentionally making transactions that will be placed in later
            # blocks due to maxGas
            proposal = governMod.FreeFormProposal(context, sender, sender, closeTimeOffset=20, description="desc")
            proposal.propose(proposer=sender, submit_only=True)
            resp = proposal.wallet_response
            assert "txHash" in resp, f"proposal did not pass spam checks: {resp}"
            proposal_ids.append(deterministic_id(resp))
            proposal_tx_hashes.append(resp["txHash"])

        if i < n_orders:
            order = ordersMod.limit_order_submit(
                context=context,
                market=market_id,
                side="Sell",
                price="950",
                trader=sender,
                tforce="GTC",
                return_request_command=True,
            )
            resp = Wallet.wallet_sign_submit_txn_v2(settings.context, sender, order)
            assert "txHash" in resp
            order_ids.append(deterministic_id(resp))
            order_tx_hashes.append(resp["txHash"])

    # now find everything we sent in the datanode so that we know it made it into a block
    for pid in proposal_ids:
        assert governMod.GetProposalByID(pid)

    for oid in order_ids:
        assert marketsTrading.order_by_id(oid)

    # return all the transaction hashes so we can track which block they landed in later
    return (proposal_tx_hashes, order_tx_hashes)


def calculate_expected_order_gas():
    """
    Calculates the gas a limit order will take given the current markets/orders/positions in the network
    """
    logging.info("calculating expected gas for a limit order...")
    n_positions = 0
    parties = networkMod.get_api_parties()["parties"]
    for p in parties:
        pos = marketsTrading.get_positions(party=p["id"])
        if len(pos["positions"]["edges"]) > 0:
            if (
                pos["positions"]["edges"][0]["node"]["openVolume"] != "0"
                and pos["positions"]["edges"][0]["node"]["averageEntryPrice"] != "0"
            ):
                n_positions += len(pos["positions"]["edges"])

    n_lp_shapes = 0
    markets = marketsTrading.list_markets()["markets"]["edges"]
    for m in [e["node"] for e in markets]:
        lps = marketsTrading.GetLiqProvOrders(settings.get_context(), marketId=m["id"])
        for n in lps["liquidityProvisions"]["edges"]:
            lp = n["node"]
            n_lp_shapes += len(lp["sells"])
            n_lp_shapes += len(lp["buys"])

    buy_levels = set()
    sell_levels = set()
    n_pegged_orders = 0
    orders = ordersMod.GetOrdersByParty(None)["orders"]
    for o in orders:
        if o["status"] != "STATUS_ACTIVE":
            continue

        if o["side"] == "SIDE_BUY":
            buy_levels.add(o["price"])

        if o["side"] == "SIDE_SELL":
            sell_levels.add(o["price"])

        if o.get("peggedOrder"):
            n_pegged_orders += 1

    expected_gas = (
        1
        + (100 * n_lp_shapes)
        + (1 * n_positions)
        + (50 * n_pegged_orders)
        + (0.1 * (len(buy_levels) + len(sell_levels)))
    )
    logging.info("gas = (100 * n_lp_shapes) + (1 * n_positions) + (50 * n_pegged_orders) + (0.1 + orderbook_levels)")
    logging.info(
        f"{expected_gas} = (100 * {n_lp_shapes}) + (1 * {n_positions}) + (50 * {n_pegged_orders}) + (0.1 + {(len(buy_levels) + len(sell_levels))})"
    )
    return math.floor(expected_gas)

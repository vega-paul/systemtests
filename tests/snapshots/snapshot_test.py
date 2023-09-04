"""
Test set for a core node's snapshotting functionality
"""
import json
import logging
import time
import base64

import requests

import pytest
import subprocess
from modules.acctsMod import accountsMod
from modules.lpMod.liqProvMod import LiquidityProvider

from modules.vegacapsule.vega_commands import vega_tools_snapshot, vega_datanode_last_block
from modules.networkMod import networkMod
from modules.utils import tendermint, utils
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.vegacapsule import network
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.vegacapsule.network import Network
from modules.oraclesMod import oracleMod
import settings
from tests.chain_events import erc20_chain_events_test
import vega.commands.v1.transaction_pb2 as transaction_proto


from google.protobuf.json_format import MessageToDict
from settings import *

api = apiMod.get_api()


@pytest.fixture
def with_new_node():
    """
    Add and then remove a new node for the duration of the dependent test
    """
    new_node = Network.add_node()
    logging.info(f"new node {new_node.get_name()} initialised, but not started")
    yield new_node
    Network.remove_node(new_node)


@pytest.fixture
def with_new_data_node():
    """
    Add and then remove a new node non-validating data-node, and then remove it afterwards
    """
    new_node = Network.add_node(mode="full")
    logging.info(f"new node {new_node.get_name()} initialised, but not started")
    yield new_node
    Network.remove_node(new_node)


@pytest.mark.full
@pytest.mark.snapshot
def test_snapshot_restore(context, with_new_node):
    """
    0077-SNAP-001
    A node can be started up so that it generates snapshots at given block intervals

    0077-SNAP-002
    0077-SNAP-003
    A node will have a maximum amount of snapshots file on the filesystem

    0077-SNAP-004
    The state of a node that is started from a snapshot should be identical to a node that had reached the same block height via replay.
    Note: this one is hard to verify in test and we rely on the node maintaining consensus to give us this confidence.
    """

    new_node = with_new_node

    snapshot_interval = 20
    governMod.param_change(context, "snapshot.interval.length", snapshot_interval)

    # set the number of snapshots the new node will keep so we can check it later
    snapshots_to_keep = 3
    vega_config = new_node.read_vega_config()
    vega_config["Snapshot"]["KeepRecent"] = snapshots_to_keep
    new_node.write_vega_config(vega_config)

    # start the node and wait until its ready
    logging.info(f"starting {new_node.get_name()}")
    new_node.start(snapshot="statesync")
    new_node.wait_until_ready()

    # check that the restore worked
    assert_snapshot_restore(new_node)

    # keep the new node running until it has generated enough snapshots for us to check
    utils.pause_for_n_blocks(n_blocks=int(snapshot_interval) * snapshots_to_keep + 1)

    # check that we haven't fallen out of consensus, we can tell this has happened
    # because the new node will stop making blocks.
    new_node.wait_until_ready()

    # stop the node and check the snapshots it has produced
    new_node.stop()
    assert_snapshots_kept(new_node, snapshot_interval, snapshots_to_keep)

    logging.info(f"starting {new_node.get_name()} from local snapshot")
    new_node.start(snapshot="local")
    new_node.wait_until_ready()

    # check that the restore worked
    assert_snapshot_restore(new_node)

    # keep the new node running until it has generated enough snapshots for us to check
    utils.pause_for_n_blocks(n_blocks=int(snapshot_interval) * snapshots_to_keep + 1)

    # check that the node is still in consensus
    new_node.wait_until_ready()

    # stop the node and check the snapshots it has produced
    new_node.stop()
    assert_snapshots_kept(new_node, snapshot_interval, snapshots_to_keep)


def assert_snapshot_restore(restored_node):
    """
    Assert that the new node was definitely restored via a snapshot by checking that its Tendermint has no
    knowledge of block-height 1
    """

    # read tenderming port from config
    config = restored_node.read_tm_config()
    port = config["rpc"]["laddr"].split(":")[2]
    url = "http://" + get_base_url()["network_addr"] + ":" + port + "/block?height=1"

    # asking it about block height 1
    logging.info(f"Making request to: {url}")
    resp = requests.get(url).json()
    assert "error" in resp, f"node restored from snapshot knows about block 1, it must have replayed"
    assert (
        "height 1 is not available" in resp["error"]["data"]
    ), f"unexpected error when querying tendermint block: {resp['error']['data']}"


def assert_snapshots_kept(restored_node, expected_snapshot_interval, expected_snapshots_kept):
    """
    Assert that the snapshots kept on disk are following the networkMod parameter snapshot.interval.length and the node's config
    parameter KeepRecent. In other words, that the snapshots are taken every expected_snapshot_interval blocks, and we only
    keep expected_snapshots_kept old snapshots
    Note: the node *must* be stopped before we can do this check
    """
    snapshot_data = vega_tools_snapshot(restored_node.get_vega_home())
    snapshot_data = snapshot_data.get("snapshots", None)

    for data in snapshot_data:
        logging.info(data)
    assert snapshot_data, f"{restored_node.get_name()}: snapshot_data does not exist"
    assert (
        len(snapshot_data) == expected_snapshots_kept
    ), f"{restored_node.get_name()}: expected {expected_snapshots_kept} snapshots, got {len(snapshot_data)}"

    # check the block-height difference of snapshots is exactly expected_snapshot_interval
    for current, next in zip(snapshot_data, snapshot_data[1:]):
        diff = current["height"] - next["height"]
        assert abs(diff) == expected_snapshot_interval, f"height between snapshots not as expected {current} {next}"


@pytest.mark.full
@pytest.mark.snapshot
def test_snapshot_rejected_market(context, with_new_node, proposer):
    """
    Market is proposed, voting hasn't closed, market has no votes, not restored (0073-LIMN-010, 0073-LIMN-012)
    """

    # Create a market proposal which is rejected due to no votes
    market = governMod.Market(context, proposer=proposer, closeTimeOffset=20, enactTimeOffset=25)
    market.propose(proposer, state="Open")
    governMod.wait_for_proposal_state(market.id, state="STATE_DECLINED", wait=25)

    utils.wait_for_new_snapshot()

    # spin up a new node
    new_node = with_new_node

    # start the node and wait until its ready
    logging.info(f"starting {new_node.get_name()}")
    new_node.start(snapshot="statesync")
    new_node.wait_until_ready()
    logging.info("starting a new node from snapshot successful!")


@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.snapshot
def test_snapshot_settled_market(context, with_new_node, proposer):
    """
    Test that restoring a node from a snapshot works after a market has been successfully settled and removed
    from core's state entirely. Supports https://github.com/vegaprotocol/vega/issues/8511
    """

    # create market that is in continuous trading
    market = governMod.Market(context, proposer=proposer, closeTimeOffset=20, enactTimeOffset=25)
    market.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, market.id)

    logging.info("terminating and settling market...")
    market.data_sources.send_message({market.data_sources.term_key_name: "True"})
    market.data_sources.send_settlement_data(price="1300")
    marketsTrading.wait_for_market_settled(market.id)

    utils.wait_for_new_snapshot()

    # start the node and wait until its ready
    new_node = with_new_node
    logging.info(f"starting {new_node.get_name()}")
    new_node.start(snapshot="statesync")
    new_node.wait_until_ready()

    # make sure the market does not exist in the core state API i.e
    # it was correctly not saved into the snapshot since it is now
    # a historic market and not "current state"
    markets = new_node.markets()
    for m in markets:
        assert m.id != market.id, f"settled and removed market {market.id} has incorrectly remained in the snapshot"


def switch_on_tendermint_state_sync(node):
    trust_height, trust_hash = tendermint.trusted_block_hash()
    config = node.read_tm_config()
    config["statesync"]["enable"] = "true"
    config["statesync"]["trust_height"] = trust_height
    config["statesync"]["trust_hash"] = trust_hash
    node.write_tm_config(config)
    logging.info(f"added trust-height {trust_height} and trust-hash {trust_hash} to Tendermint config")
    return config


@pytest.mark.snapshot
@pytest.mark.network_infra
def test_snapshots_are_created_post_checkpoint_restore(context, with_new_node):
    """
    0077-SNAP-005
    Post a checkpoint restore we see snapshots continue to be produced as before and can be used to add a node to the network
    """
    new_node = with_new_node

    snapshot_interval = 20
    governMod.param_change(context, "snapshot.interval.length", snapshot_interval)
    snapshots_to_keep = 3

    # set number of snaps to keep
    vega_config = new_node.read_vega_config()
    vega_config["Snapshot"]["KeepRecent"] = snapshots_to_keep
    new_node.write_vega_config(vega_config)

    # start the node
    logging.info(f"starting {new_node.get_name()}")
    new_node.start(snapshot="statesync")
    new_node.wait_until_ready()

    # keep the new node running until it has generated enough snapshots
    utils.pause_for_n_blocks(n_blocks=int(snapshot_interval) * snapshots_to_keep + 1)
    new_node.wait_until_ready()

    # restart the network from checkpoint
    network.Network.restart_network_from_checkpoint()

    # keep the new node running until it has generated enough snapshots
    utils.pause_for_n_blocks(n_blocks=int(snapshot_interval) * snapshots_to_keep + 1)
    new_node.wait_until_ready()

    # stop the node and check the snapshot it has produced
    new_node.stop()
    assert_snapshots_kept(new_node, snapshot_interval, snapshots_to_keep)

    logging.info(f"Restarting {new_node.get_name()} from local snapshot")
    new_node.start(snapshot="local")
    new_node.wait_until_ready()

    # check node continues to produce snapshots after restore
    new_snapshots_to_keep = 3
    utils.pause_for_n_blocks(n_blocks=int(snapshot_interval) * new_snapshots_to_keep + 1)
    new_node.wait_until_ready()

    # stop the node and check the snapshots it has produced
    new_node.stop()
    assert_snapshots_kept(new_node, snapshot_interval, new_snapshots_to_keep)


@pytest.mark.full
@pytest.mark.snapshot
def test_snapshot_amend_when_in_auction(context, with_new_node, proposer):
    """
    This test a niche snapshot case. The setup requires a limit-order to be placed by a liquidity-provider for
    the market while the market is in continuous trading, and then the market needs to slip into an auction.

    If the limit-order is then amended it ruins the snapshots, and a node can no longer restore.
    """

    new_node = with_new_node
    logging.info(f"starting {new_node.get_name()}")
    new_node.start(snapshot="statesync")
    new_node.wait_until_ready()

    # Create a market
    market = governMod.Market(context, proposer=proposer, closeTimeOffset=20, enactTimeOffset=25)
    market.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, market.id, keep_orders=True)
    mkt = marketsTrading.get_market(marketId=market.id)
    assert (
        mkt["tradingMode"] == "TRADING_MODE_CONTINUOUS"
    ), f"expected market to be in mode TRADING_MODE_CONTINUOUS got {mkt['tradingMode']}"

    # submit an order, this will be the one that we'll amend once we're back in an auction
    _, order_id = ordersMod.limit_order_submit(
        context,
        market.id,
        size=10,
        price=1000,
        side="Buy",
        trader=proposer,
        tforce="GTC",
    )

    # cancel all other orders and plunge the market back into an auction
    ordersMod.reset_market(context, market.id, keep_orders=True, state_reqd="TRADING_MODE_MONITORING_AUCTION")

    # amend the limit order
    ordersMod.amend_order(context, market.id, proposer, order_id, sizeDelta=10000)
    mkt = marketsTrading.get_market(marketId=market.id)

    # ensure we have a snapshot with this state and restart a node from it
    utils.wait_for_new_snapshot()

    # restart the node from the snapshot
    new_node.stop()
    new_node.start(snapshot="local")
    new_node.wait_until_ready()


@pytest.mark.snapshot
@pytest.mark.network_infra
def test_snapshots_all_nodes_produce(context):
    """
    With snapshot.interval.length set to k all the nodes in a network will create a snapshot at block height k, 2k, 3k, ... (0077-SNAP-006)
    """

    # snapshot interval may have been changed in a pervious test so we need to set it to something known
    # and wait for all the old snapshots at possible different intervals to be removed
    snapshot_interval = 10
    governMod.param_change(context, "snapshot.interval.length", 10)

    snapshots_kept = 0
    for network_node in Network.list_nodes():
        vega_config = network_node.read_vega_config()
        snapshots_kept = max(vega_config["Snapshot"]["KeepRecent"], snapshots_kept)

    # wait until we have a fresh set of snapshots at this interval
    utils.pause_for_n_blocks(snapshot_interval * snapshots_kept)

    # stop the network so that we can probe the snapshot db
    checkpoint_file = network.Network.stop_network_ready_for_checkpoint_restore()
    try:
        # for each node in the network check the interval between snapshots that they kept
        for network_node in Network.list_nodes():
            vega_config = network_node.read_vega_config()
            snapshots_to_keep = vega_config["Snapshot"]["KeepRecent"]
            assert_snapshots_kept(network_node, snapshot_interval, snapshots_to_keep)
    finally:
        network.Network.start_network_from_checkpoint(checkpoint_file)


@pytest.mark.snapshot
@pytest.mark.network_infra
def test_snapshot_performance_scores_restored(context, with_new_data_node):
    """
    0064-VALP-006 Scores are restored after a snapshot restart
    """

    epoch_length = 45

    new_node = with_new_data_node
    new_node.start(snapshot=None)

    # shorter snapshot interval so we get one that lands in the epoch
    governMod.param_change(context, "snapshot.interval.length", 10)
    utils.reset_epoch(context, epoch_len=str(epoch_length) + "s")
    epoch_seq = networkMod.get_api_epoch_data()["seq"]

    new_node.wait_until_ready()
    start_block = networkMod.get_api_statistics().statistics.block_height

    # we need to stop the node in a quarter into the epoch with the aim it will be fully stopped (takes time in capsule) by the middle of the epoch
    logging.info(f"waiting {epoch_length//4} seconds for a quarter into the epoch")
    time.sleep(epoch_length // 4)
    new_node.stop(keep_pre_generated=True)

    # wait out the rest of the epoch
    utils.pause_until_new_epoch()
    end_block = networkMod.get_api_statistics().statistics.block_height

    # check the last block the data-node saw was within the epoch and then find a snapshot in the middle of the epoch
    last_block = int(vega_datanode_last_block(new_node.get_datanode_home())["last_block"])
    assert int(last_block) > start_block and int(last_block) < int(
        end_block
    ), f"expected last datanode block to be int ({start_block}, {end_block}) but was {last_block}"
    mid_epoch_height = find_mid_snapshot(new_node, start_block, end_block)

    # set options to start the vega node from the mid epoch snapshot
    vega_config = new_node.read_vega_config()
    vega_config["Snapshot"]["StartHeight"] = mid_epoch_height
    new_node.write_vega_config(vega_config)

    # tell data-node to keep postgresdata
    vega_config = new_node.read_datanode_config()
    vega_config["SQLStore"]["WipeOnStartup"] = False
    new_node.write_datanode_config(vega_config)

    new_node.start(snapshot="manual")
    new_node.wait_until_ready()

    # get expected scores from the original datanode
    epoch_data = networkMod.get_api_epoch_data(id=int(epoch_seq))
    expected_scores = {v["id"]: v for v in epoch_data["validators"]}

    # get scores from the snapshot restored datanode and check they are the same
    conn = new_node.datanode_connection()
    req = api.trd_v2.GetEpochRequest(id=int(epoch_seq))
    response = conn.GetEpoch(req)
    epoch_data = MessageToDict(response.epoch, including_default_value_fields=True)

    for v in epoch_data["validators"]:
        expected = expected_scores[v["id"]]["rewardScore"]
        have = v["rewardScore"]
        assert (
            expected == v["rewardScore"]
        ), f"performance score mismatch with restored datanode, expected {expected} got {have}"


def find_mid_snapshot(new_node, start_block, end_block):
    """
    Return a snapshot height that is strictly between start_block and end_block
    """
    mid_epoch = (int(start_block) + int(end_block)) // 2
    logging.info(f"looking for a snapshot between {start_block} and {end_block}, mid_epoch {mid_epoch}")

    # ask the node for its snapshot data
    snapshot_data = vega_tools_snapshot(new_node.get_vega_home())
    snapshot_data = snapshot_data.get("snapshots", None)
    assert snapshot_data is not None, " found not snapshot data!"

    mid_snapshot = None

    for height in sorted([int(s["height"]) for s in snapshot_data]):
        mid_snapshot = height
        if mid_snapshot > mid_epoch:
            break

    assert mid_snapshot is not None, f"could not find a snapshot between {start_block} and {end_block}"
    assert mid_snapshot < int(end_block) and mid_snapshot > int(
        start_block
    ), f"{mid_snapshot} is not in ({start_block}, {end_block})"
    return mid_snapshot


@pytest.mark.network_infra
@pytest.mark.snapshot
def test_snapshot_market_with_ethereum_oracle_data_sources(context, new_node_generator, proposer):
    """
    Oracle data sources linked to markets should be stored on snapshots and should be able to be restored from snapshots.
    The states of the oracle data sources should be maintained across any markets where they are linked to
    ethereum data sources. (0082-ETHD-042)
    """

    data_sources = oracleMod.DataSource()
    data_sources.ethereum_term_spec()
    data_sources.ethereum_settle_spec(filter_value="100")

    _market = governMod.Market(context, proposer, data_sources=data_sources)
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id)
    termination_ds, settlement_ds = networkMod.get_data_sources(_market.id)

    utils.wait_for_new_snapshot()

    # start the node and wait until its ready
    new_node = new_node_generator()
    new_node["id"] = utils.announce_node_to_pending(new_node["network_node"], new_node["pubKey"], new_node["index"])
    networkMod.self_delegate(context, new_node["id"], 10000, already_scaled=False)

    network_node = new_node["network_node"]

    # Get the block height of the new node
    initial_block_height = int(network_node.statistics().block_height)

    settle_price = 120
    data_sources.eth_send_settlement_data(price=settle_price)

    # check that a chain event exist for each genesis node
    for node in networkMod.get_node_details():
        oracleMod.assert_chain_event_exists(
            validator_pub_key=node["pubKey"],
            initial_block_height=initial_block_height,
        )

    # Now do the same for the new node started from the snapshot
    validator_pub_key = network_node.get_vega_pub_key()
    logging.info(f"New node vega pub key is {validator_pub_key}")
    curr_block_height = int(network_node.statistics().block_height)
    oracleMod.assert_chain_event_exists(network_node.get_vega_pub_key(), initial_block_height=initial_block_height)

    # Now terminate and settle the market and ensure the data sources are deactivated
    data_sources.eth_send_termination_value(True)
    marketsTrading.wait_for_market_settled(_market.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market.id, including_settlement=True)

    # check new node is still in consensus
    network_node.wait_until_ready()


@pytest.mark.parametrize(
    "test_market, all_traders",
    [
        ("market_future", "traders"),
    ],
)
@pytest.mark.full
@pytest.mark.snapshot
def test_snapshot_has_lp_fee_account(with_new_node, test_market, all_traders, request):
    """
    A snapshot must include the aggregate LP fee accounts and their balances so that after a node is started using the snapshot
    it can retain the aggregate LP fee accounts and their balances for each market. (0044-LIME-032)
    """
    new_node = with_new_node
    logging.info(f"starting {new_node.get_name()}")
    new_node.start(snapshot="statesync")
    new_node.wait_until_ready()

    _market = request.getfixturevalue(test_market)
    _traders = request.getfixturevalue(all_traders)

    lp1_trader = settings.context[settings.sla_party][0]
    trader1 = _traders[0]
    trader2 = _traders[1]
    logging.info(f"{lp1_trader=} {trader1=} {trader2=}")

    asset = _market.proposal.assetId

    # Need a longer epoch length to ensure the
    # ACCOUNT_TYPE_LP_LIQUIDITY_FEES is not distributed after the snapshot
    # we need to check this account's balance is maintained after snapshot
    context = settings.get_context()
    utils.reset_epoch(context, "45s")
    start_epoch = networkMod.getEpochData().epoch.seq

    # cross orders to generate lp fees
    cross_orders_profile_dict = [
        {"market": _market.id, "size": 1, "price": 951, "side": "Sell", "trader": trader1, "tforce": "GTC"},
        {"market": _market.id, "size": 1, "price": 951, "side": "Buy", "trader": trader2, "tforce": "GTC"},
    ]

    cross_orders_submitted = ordersMod.submit_limit_orders_to_pool(cross_orders_profile_dict)
    for order in cross_orders_submitted:
        ordersMod.wait_for_order_status(order_ref=order[0], status="STATUS_FILLED")

    # fees are transferred next block
    utils.wait_next_block()

    # get account balances before checkpoint
    pre_snapshot_lp_fees_paid_acct_balances = accountsMod.get_balances(
        [lp1_trader], "Aggregate_LPFees", asset=asset, market=_market.id
    )
    assert pre_snapshot_lp_fees_paid_acct_balances[0] > 0

    # ensure we have a snapshot with this state and restart a node from it
    utils.wait_for_new_snapshot()

    # restart the node from the snapshot
    new_node.stop()
    new_node.start(snapshot="local")
    new_node.wait_until_ready()

    post_snapshot_lp_fees_paid_acct_balances = accountsMod.get_balances(
        [lp1_trader], "Aggregate_LPFees", asset=asset, market=_market.id
    )

    current_epoch = networkMod.getEpochData().epoch.seq
    assert (
        start_epoch == current_epoch
    ), f"expected restore to happen in same epoch: st {start_epoch}, current {current_epoch}"
    assert pre_snapshot_lp_fees_paid_acct_balances[0] == post_snapshot_lp_fees_paid_acct_balances[0]


@pytest.mark.parametrize(
    "test_market, all_traders",
    [
        ("market_future", "traders"),
    ],
)
@pytest.mark.full
def test_lp_rewards_actioned_after_checkpoint(test_market, all_traders, request):
    """
    Each market's aggregate LP fee accounts must be included in the checkpoint and
    where the network is restored, the aggregate LP fee account balance will be
    transferred to the LP's general account. (0044-LIME-034)
    """
    _market = request.getfixturevalue(test_market)
    _traders = request.getfixturevalue(all_traders)

    lp1_trader = _traders[0]
    trader1 = _traders[1]
    trader2 = _traders[2]
    logging.info(f"{lp1_trader=} {trader1=} {trader2=}")
    asset = _market.proposal.assetId

    lp1 = LiquidityProvider(market_id=_market.id, sla_provider=lp1_trader)
    lp1.submit_sla()
    lp1.wait_for_lp_state()

    # Need a longer epoch length to ensure the
    # ACCOUNT_TYPE_LP_LIQUIDITY_FEES is not distributed before checkpoint restore
    context = settings.get_context()
    utils.reset_epoch(context, "2m")
    start_epoch = networkMod.getEpochData().epoch.seq
    logging.info(f"start_epoch {start_epoch=}")

    # cross orders to generate lp fees
    cross_orders_profile_dict = [
        {"market": _market.id, "size": 1, "price": 951, "side": "Sell", "trader": trader1, "tforce": "GTC"},
        {"market": _market.id, "size": 1, "price": 951, "side": "Buy", "trader": trader2, "tforce": "GTC"},
    ]

    cross_orders_submitted = ordersMod.submit_limit_orders_to_pool(cross_orders_profile_dict)
    for order in cross_orders_submitted:
        ordersMod.wait_for_order_status(order_ref=order[0], status="STATUS_FILLED")

    # get account balances before checkpoint
    pre_restore_agg_lp_fees_acct_balance = accountsMod.get_balances(
        [lp1_trader], "Aggregate_LPFees", asset=asset, market=_market.id
    )
    pre_restore_lp_general_acct_balance = accountsMod.get_balances([lp1_trader], asset=asset)
    pre_restore_lp_bond_acct_balance = accountsMod.get_balances([lp1_trader], "Bond", asset=asset, market=_market.id)
    pre_restore_lp_margin_acct_balance = accountsMod.get_balances(
        [lp1_trader], "Margin", asset=asset, market=_market.id
    )
    expected_general_account_balance = (
        pre_restore_agg_lp_fees_acct_balance[0]
        + pre_restore_lp_general_acct_balance[0]
        + pre_restore_lp_bond_acct_balance[0]
        + pre_restore_lp_margin_acct_balance[0]
    )
    # Need to have funds in this account
    # After checkpoint it will be transferred to general account
    assert pre_restore_agg_lp_fees_acct_balance[0] > 0

    network.Network.restart_network_from_checkpoint()

    post_restore_agg_lp_fees_acct_balance = accountsMod.get_balances(
        [lp1_trader], "Aggregate_LPFees", asset=asset, market=_market.id
    )
    post_restore_lp_general_acct_balance = accountsMod.get_balances([lp1_trader], asset=asset)

    current_epoch = networkMod.getEpochData().epoch.seq
    assert start_epoch == current_epoch, f"expected restore to happen in same epoch: {start_epoch=}, {current_epoch=}"

    assert post_restore_agg_lp_fees_acct_balance[0] == 0
    assert post_restore_lp_general_acct_balance[0] == expected_general_account_balance

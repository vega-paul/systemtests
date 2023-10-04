import logging
import pathlib
import time

import pytest
from web3.exceptions import ContractLogicError


from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.lnlMod import lnlMod
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.oraclesMod import oracleMod
from modules.orderMod import ordersMod
from modules.rewardMod import rewardMod
from modules.transferMod import transferMod
from modules.utils import utils, tendermint
from modules.vegacapsule import network
from modules.walletMod import walletsMod
from settings import VEGA_POOL_ADDR, GLOBAL_REWARDS_ACCOUNT_NUMBER

# Mark all tests in this module as being networkMod tests.
from settings import CHECKPOINT_SAVE_DIR
from settings import get_w3, get_context

pytestmark = pytest.mark.network_infra


@pytest.fixture(scope="module", autouse=True)
def lnl_module_setup(context):
    logging.info("Setting bridge limits")
    bridge = network.ERC20Bridge()
    token = network.Token()

    lifetime_limit = 1000000
    scaled_threshold = str(bridge.get_withdraw_threshold(token.address))
    old_lifetime_limit = str(bridge.get_asset_deposit_lifetime_limit(token.address))
    scaled_lifetime_limit = str(token.erc20_token_formatter(fixed=lifetime_limit))
    bundle, nonce = network.Network.build_set_asset_limits_bundle(
        token.address, scaled_threshold, scaled_lifetime_limit
    )
    receipt, txn_hash = bridge.set_asset_limits(token.address, scaled_threshold, scaled_lifetime_limit, bundle, nonce)
    yield
    bundle, nonce = network.Network.build_set_asset_limits_bundle(token.address, scaled_threshold, old_lifetime_limit)
    receipt, txn_hash = bridge.set_asset_limits(token.address, scaled_threshold, old_lifetime_limit, bundle, nonce)


@pytest.mark.network_infra_smoke
def test_restart_from_checkpoint_basic():
    """
    Happy path restart from checkpoint case. (0073-LIMN-003)
    """
    network.Network.restart_network_from_checkpoint()
    # Just check that the networkMod still appears "active". Other tests validate data/functionality etc...
    utils.pause_until_new_epoch()


def assert_checkpoint_duration(interval):
    """
    Use the data node api for checkpoints to scrape the block heights of the last two checkpoints and checks
    the difference in time by asking tendermint.
    """
    checkpoints = networkMod.get_api_core_checkpoints()
    assert (
        len(checkpoints) > 1
    ), f"expected data node to tell use about the two new checkpoints, it didn't: {checkpoints}"

    # now ask tendermint for those block times (note checkpoints are returned newest first)
    checkpoint_block1 = checkpoints[1]["atBlock"]
    checkpoint_block2 = checkpoints[0]["atBlock"]
    checkpoint_time1 = utils.vega_time_to_timestamp(tendermint.block_time(checkpoint_block1))
    checkpoint_time2 = utils.vega_time_to_timestamp(tendermint.block_time(checkpoint_block2))

    # also get the block time of the block *before* the second checkpoint, this should be before
    # the expected next checkpoint time
    block_before = int(checkpoints[0]["atBlock"]) - 1
    block_before_time = utils.vega_time_to_timestamp(tendermint.block_time(block_before))

    # time we expect the next checkpoint to be given the time of the previous
    expected_at = checkpoint_time1 + interval

    logging.info(
        f"checkpoint1 block: {checkpoint_block1}, checkpoint2 block {checkpoint_block2}, expected_at: {expected_at}"
    )
    logging.info(
        f"checkpoint1 time: {checkpoint_time1}, before_block time: {block_before_time}, checkpoint2 time: {checkpoint_time2}"
    )
    assert checkpoint_time2 >= expected_at, f"checkpoint too soon: {checkpoint_time2} not >= {expected_at}"
    assert block_before_time < expected_at, f"checkpoint too late: {block_before_time} not < {expected_at}"


def test_checkpoint_frequency_set_in_net_params(context):
    """
    Checkpoints are created every networkMod.checkpoint.timeElapsedBetweenCheckpoints period of time passes.
    (0073-LIMN-001)
    """
    if not governMod.network_param_equals("network.checkpoint.timeElapsedBetweenCheckpoints", "10s"):
        governMod.param_change(context, "network.checkpoint.timeElapsedBetweenCheckpoints", "10s")

    # wait for two new checkpoints files to appear
    lnlMod.wait_for_new_checkpoint()
    lnlMod.wait_for_new_checkpoint()
    assert_checkpoint_duration(10)

    governMod.param_change(context, "network.checkpoint.timeElapsedBetweenCheckpoints", "5s")
    lnlMod.wait_for_new_checkpoint()
    lnlMod.wait_for_new_checkpoint()
    assert_checkpoint_duration(5)


def test_accepted_non_enacted_market_restored(
    context,
    proposer,
    trader,
    traders,
):
    """
    Market is proposed, accepted, restored (0073-LIMN-009)
    """
    # Note the stakeholder being used, and what their balance is.
    # Propose a market, which will be enacted in 1 year.
    market = governMod.Market(context, proposer=proposer, enactTimeOffset=3 * 24 * 60 * 60)
    market.propose(proposer, state="Passed")
    # Submit orders for some traders, so that we can confirm their order is closed, and that the market does not uncross
    order_profile_dict = [
        {
            "market": market.id,
            "side": "Buy",
            "price": "950",
            "trader": trader,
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
        {
            "market": market.id,
            "side": "Sell",
            "price": "950",
            "trader": traders[2],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market.id,
            "side": "Sell",
            "price": "950",
            "trader": traders[3],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
    ]
    orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    accounts_before = accountsMod.get_api_accounts(context["pubkeys"][proposer])["accounts"]
    market_before = marketsTrading.get_market(marketId=market.id)
    assert market_before["state"] == "STATE_PENDING"
    trader_accounts_before = accountsMod.get_api_accounts(context["pubkeys"][trader])["accounts"]
    assert market_before["state"] == "STATE_PENDING"
    assert market_before["tradingMode"] == "TRADING_MODE_OPENING_AUCTION"

    # Now restart the networkMod from checkpoint.
    network.Network.restart_network_from_checkpoint()

    # Proposer accounts should be untouched. Trader account should
    accounts_after = accountsMod.get_api_accounts(context["pubkeys"][proposer])["accounts"]
    market_after = marketsTrading.get_market(marketId=market.id)
    assert market_after
    assert market_after["state"] == "STATE_PENDING"
    assert market_after["tradingMode"] == "TRADING_MODE_OPENING_AUCTION"
    adjust_accounts_for_post_checkpoint(accounts_before)
    assert not lnlMod.json_compare(accounts_before, accounts_after)
    orders_after_checkpoint = marketsTrading.GetOrdersByMarket(market.id)
    trader_accounts_after = accountsMod.get_api_accounts(context["pubkeys"][trader])["accounts"]
    check_party_post_checkpoint_accounts(trader_accounts_before, trader_accounts_after)
    assert len(orders_after_checkpoint) == 0
    # Submit the orders again, check the market is still in pending.
    # Also submit liquidity, so that the enactment date is the only thing preventing continuous trading.
    LiquidityProvider(market_id=market.id).submit_sla()
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    assert market_after["state"] == "STATE_PENDING"


def test_restored_pending_market_can_leave_pending(
    context,
    proposer,
    trader,
    traders,
):
    """
    A market with future enactment date can become enacted after being restored from checkpoint (0073-LIMN-028)
    """
    # Set market up with 80 second enactment time.
    now = time.time()  # Record time so we can be sure we restart fast enough
    market = governMod.Market(context, proposer=proposer, enactTimeOffset=100)
    market.propose(proposer, state="Passed")
    marketsTrading.wait_for_market_state(market.id, expected_state="STATE_PENDING")
    market_before = marketsTrading.get_market(marketId=market.id)
    assert market_before["state"] == "STATE_PENDING"
    # Now restart
    network.Network.restart_network_from_checkpoint()

    # Submit orders for some traders, so that we can confirm their order is closed, and that the market does not uncross
    order_profile_dict = [
        {
            "market": market.id,
            "side": "Buy",
            "price": "950",
            "trader": trader,
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market.id,
            "side": "Buy",
            "price": "949",
            "trader": traders[1],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market.id,
            "side": "Sell",
            "price": "950",
            "trader": traders[2],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market.id,
            "side": "Sell",
            "price": "951",
            "trader": traders[3],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
    ]
    orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    market_before = marketsTrading.get_market(marketId=market.id)
    assert time.time() < now + 100, "Network didn't restart fast enough to do this test. Will need to allow more time."
    assert market_before["state"] == "STATE_PENDING"
    # submit default liquidity to move market to continuous
    market.liquidity_provider.submit_sla()
    ordersMod.find_and_verify_order_event(context, market.id, ordRef=orders[0][0], status="Active", trader=trader)
    marketsTrading.wait_for_market_state(
        market.id, expected_state="STATE_ACTIVE", timeout=((now + 80) - time.time()) + 5
    )
    ordersMod.wait_for_order_status(orders[0][0], "STATUS_FILLED")


def check_party_post_checkpoint_accounts(pre_checkpoint_accounts, post_checkpoint_accounts):
    """Checks that the accounts post checkpoint are correct, by adding any asset margin accounts to the general account,
    then confirming they are equal."""
    modified_post_list = [a for a in post_checkpoint_accounts if a["type"] == "General"]
    for post_account in post_checkpoint_accounts:
        # Check the new general account for each asset matches the sum of margin and general before.
        # Margin accounts are swallowed by the general account.
        assert int(post_account["balance"]) == sum(
            [int(a["balance"]) for a in pre_checkpoint_accounts if a["asset"] == post_account["asset"]]
        )


def test_proposed_market_no_votes_not_restored(
    context,
    asset,
    proposer,
):
    """
    Market is proposed, voting hasn't closed, market has no votes, not restored (0073-LIMN-010, 0073-LIMN-012)
    """
    # Note the stakeholder being used, and what their balance is.
    # Propose a market, voting closes in one year, enacted in 2 years.
    starting_balance = accountsMod.get_cumulative_balance(
        proposer, asset, types=["ACCOUNT_TYPE_GENERAL", "ACCOUNT_TYPE_MARGIN", "ACCOUNT_TYPE_BOND"]
    )
    market = governMod.Market(
        context, proposer=proposer, closeTimeOffset=24 * 60 * 60, enactTimeOffset=3 * 24 * 60 * 60
    )
    market.propose(proposer, state="Open")
    governMod.wait_for_proposal_votes(market.id, no=0)
    # Confirm we can see the prop before the restart. Get the balance of the proposer (should have paid for proposal)
    governMod.GetProposalByID(market.id)
    # new balance includes original deposit + LP commitment - this is what is returned to proposer
    network.Network.restart_network_from_checkpoint()
    # Funds returned. Proposal gone.
    accountsMod.check_account_balances([proposer], [starting_balance], asset=asset, wait=30)
    # Expect to not find the proposal.
    governMod.GetProposalByID(market.id, expect_err_message="NotFound error", expect_err_status=5)


def test_proposed_market_with_votes_not_restored(
    context,
    asset,
    proposer,
):
    """
    Recovery from proposed Markets with votes, voting is open, proposal not restored (0073-LIMN-013)
    """
    # Note the stakeholder being used, and what their balance is.
    # Propose a market, voting closes in one year, enacted in 2 years.
    starting_balance = accountsMod.get_balances([proposer], asset=asset)[0]
    market = governMod.Market(
        context, proposer=proposer, closeTimeOffset=24 * 60 * 60, enactTimeOffset=3 * 24 * 60 * 60
    )
    market.propose(proposer, state="Open")
    market.vote(voter_profile=[proposer], vote_profile=["N"], confirm_vote=True)
    governMod.wait_for_proposal_votes(market.id, no=1)
    # Confirm we can see the prop before the restart. Get the balance of the proposer (should have paid for proposal)
    governMod.GetProposalByID(market.id)
    # new balance includes original deposit + LP commitment - this is what is returned to proposer
    network.Network.restart_network_from_checkpoint()
    # Funds returned. Proposal gone.
    accountsMod.check_account_balances([proposer], [starting_balance], asset=asset, wait=30)
    # Expect to not find the proposal.
    governMod.GetProposalByID(market.id, expect_err_message="NotFound error", expect_err_status=5)


def test_rejected_market_proposal_not_restored(
    context,
    asset,
    proposer,
):
    """
    Market is proposed, voting has closed, market rejected, proposal not restored (0073-LIMN-011)
    """
    # Note the stakeholder being used, and what their balance is.
    # Propose a market, voting closes in one year, enacted in 2 years.
    starting_balance = accountsMod.get_balances([proposer], asset=asset)[0]
    market = governMod.Market(context, proposer=proposer, closeTimeOffset=20, enactTimeOffset=3 * 24 * 60 * 60)
    market.propose(proposer, state="Open")
    # new balance bond includes original deposit + LP commitment - this is what is returned to proposer
    # Wait for the proposal to be rejected.
    governMod.wait_for_proposal_state(market.id, state="STATE_DECLINED", wait=25)  # closeTimeOffset + safety.
    accountsMod.check_account_balances([proposer], [starting_balance], asset=asset, wait=5)
    network.Network.restart_network_from_checkpoint()
    # Funds returned. Proposal gone.
    accountsMod.check_account_balances([proposer], [starting_balance], asset=asset, wait=30)
    # Expect to not find the proposal.
    governMod.GetProposalByID(market.id, expect_err_message="NotFound error", expect_err_status=5)


@pytest.mark.network_infra_smoke
def test_orders_and_positions_not_maintained_across_checkpoints(context, market, traders, asset):
    """
    Orders and positions are not maintained across resets, balances are (0073-LIMN-008)
    Party's Margin Account balance is put in to a General Account balance for that asset after a reset
    (0073-LIMN-016)
    risk model and params (0073-LIMN-070)
    price monitoring bounds (0073-LIMN-071)
    oracle settings (0073-LIMN-072)
    margin scaling factors (0073-LIMN-073)
    """
    # Work out what the beginning balances are
    start_balances = accountsMod.get_balances(traders[:4], asset=asset)
    order_profile_dict = [
        {
            # Trader 1 will have a fully filled order.
            "market": market,
            "size": 2,
            "price": 920,
            "side": "Buy",
            "trader": traders[0],
            "tforce": "GTC",
        },
        {
            # Trader 2 will have a partially filled order
            "market": market,
            "size": 3,
            "price": 920,
            "side": "Sell",
            "trader": traders[1],
            "tforce": "GTC",
        },
        # Traders 3 & 4 will have orders on the book.
        {
            "market": market,
            "size": 4,
            "price": 1300,
            "side": "Sell",
            "trader": traders[2],
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 2,
            "price": 1100,
            "side": "Sell",
            "trader": traders[3],
            "tforce": "GTC",
        },
    ]
    orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.wait_for_order_status(orders[0][0], "STATUS_FILLED")
    ordersMod.wait_for_order_volume_remaining(
        orders[1][0], marketsTrading.apply_position_precision(market=market, size=1)
    )
    accountsMod.wait_for_balance_not(start_balances[0], traders[0], asset=asset)
    accountsMod.wait_for_balance_not(start_balances[1], traders[1], asset=asset)
    accountsMod.wait_for_balance_not(start_balances[2], traders[2], asset=asset)
    accountsMod.wait_for_balance_not(start_balances[3], traders[3], asset=asset)
    new_general_balances = accountsMod.get_balances(traders[:4], asset=asset)
    new_margin_balances = accountsMod.get_balances(traders[:4], type="Margin", market=market)
    pre_cp_market_info = marketsTrading.get_market(market)

    network.Network.restart_network_from_checkpoint()

    expected_general_balances = [a + b for a, b in zip(new_general_balances, new_margin_balances)]
    accountsMod.check_account_balances(traders[:4], expected_general_balances, wait=10, asset=asset)
    market_after = marketsTrading.get_market(marketId=market)
    assert market_after, f"Did not find market {market} after checkpoint restore."
    assert market_after["state"] == "STATE_PENDING"
    assert market_after["tradingMode"] == "TRADING_MODE_OPENING_AUCTION"

    # submit default liquidity and pricing orders to move market to continuous
    LiquidityProvider(market_id=market).submit_sla()
    marketsTrading.wait_for_market_details_update(market, ["fees", "factors", "liquidityFee"], exp_value=0.3)
    # Now we can check that all the market state has been preserved correctly.
    market_after = marketsTrading.get_market(marketId=market)
    ignored_keys = ["openingAuction", "tradingMode", "state", "marketTimestamps"]
    for key, value in pre_cp_market_info.items():
        if key in ignored_keys:
            continue
        logging.info(f"Comparing market state before and after")
        assert (
            value == market_after[key]
        ), f"Market state for {key} does not match. {value} not equal to {market_after[key]}"
    ordersMod.reset_market(context, market)

    # Confirm I can make the same orders, as a way of checking the market is working correctly after checkpoint load.
    # Need to add one extra order to make sure the market is able to leave opening auction.
    order_profile_dict.append(
        {
            # Order with lower buy price, to remain on the book and keep the market open when the other trades go through.
            "market": market,
            "size": 1,
            "price": 700,
            "side": "Buy",
            "trader": traders[0],
            "tforce": "GTC",
        }
    )
    orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.wait_for_order_status(orders[0][0], "STATUS_FILLED")
    ordersMod.wait_for_order_volume_remaining(
        orders[1][0], marketsTrading.apply_position_precision(market=market, size=1)
    )


@pytest.mark.network_infra_smoke
def test_recurring_rewards_transfer(context):
    """
    Checks that recurring rewards transfers are persisted after checkpoint save/load. (0073-LIMN-022)
    """
    utils.reset_epoch(context, "10s")  # Longer epoch easier to work with for rewards.
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    transfer_amount = 1 * 10**18
    transfer_cost = 1001 * 10**15  # 0.001 fee on top of trade.

    # Set up a user which can fund the transfer.
    traders = marketsTrading.traders(context, count=2, trader_type="lnl_rewards", asset_to_deposit=None)
    trader0_pubkey = context["pubkeys"][traders[0]]
    # And some users which have stake delegated, so that they can earn rewards.
    delegators = networkMod.delegate_stake_for_default_proposers()

    # Set up an account which does a recurring transfer to the global reward account
    balance = networkMod.deposit_vega_in_pubkey(trader0_pubkey, tokens=1000, wait_for_balance=True)
    start_epoch = networkMod.getEpochData().epoch.seq + 1
    accountsMod.check_account_balances([traders[0]], start_balances=[balance], asset=vega_asset_id)
    t = transferMod.Transfers(
        transfer_submitter=traders[0],
        transfer_to_account=GLOBAL_REWARDS_ACCOUNT_NUMBER,
        transfer_to_account_type="Reward",
        transfer_asset=vega_asset_id,
        transfer_amount=str(transfer_amount),
    )
    t.transfer_recurring(transfer_start_epoch=start_epoch)
    # Wait for at least one transfer to be paid.
    # The end of "next epoch" could be up to 2 * epoch length away, plus some time for data node to notice.
    accountsMod.check_account_balances(
        [traders[0]], start_balances=[balance], diff=[-transfer_cost], asset=vega_asset_id, wait=25
    )
    # Now restart from checkpoint
    cp_json = network.Network.restart_network_from_checkpoint()
    restart_epoch = int(cp_json["epoch"]["seq"])
    # Confirm that transfer is still happening.
    transferMod.get_transfer_requests_for_party(trader0_pubkey, is_from=True, expected_status="STATUS_PENDING")
    # Check that a few more chunks are transferred after the current epoch, which includes multiple epochs since
    # checkpoint. Choose a time point some epochs in the future, since checkpoint takes time, and data node can be slow
    # catching up. First check we didn't reach that balance already
    epoch_after_cp = networkMod.getEpochData().epoch.seq
    epochs_since_start = (epoch_after_cp - start_epoch) + 2
    accountsMod.wait_for_balances_greater([traders[0]], [0], asset=vega_asset_id, wait=20)
    assert accountsMod.get_balances([traders[0]], asset=vega_asset_id)[0] > balance - transfer_cost * epochs_since_start
    accountsMod.check_account_balances(
        [traders[0]], start_balances=[balance], diff=[-transfer_cost * epochs_since_start], asset=vega_asset_id, wait=60
    )
    # Check the state one last time to be really sure.
    transferMod.get_transfer_requests_for_party(
        trader0_pubkey, is_from=True, expected_no_of_transfers=1, expected_status="STATUS_PENDING"
    )
    # Check rewards were being paid out.
    lnlMod.check_rewards_new_lnl(cp_json, delegators)
    t.transfer_cancel()


def test_pending_delegations(context):
    """
    Checks that pending delegations remain after checkpoint save/load. (0073-LIMN-022)
    """
    # Get a stakeholder trader. Undelegate from all nodes first. Then change epoch length, then set new delegation.
    stakeholder_profile = ("valid_proposer", 2, int(governMod.token_threshold()))
    proposers = [r[0] for r in networkMod.stakeholders(context, stakeholder_type=stakeholder_profile)]
    prop_pub_key = context["pubkeys"][proposers[0]]
    # Work out which node, and how much we plan to stake.
    nodes = networkMod.get_node_details()
    node = nodes[0]["id"]
    amount = networkMod.ensure_available_stake_and_undelegated(proposers[:1])[0]
    assert int(amount) > 0, f"Party reports no stake available for delegation."
    # Set epoch length to 1 min to give us time to delegate, then restart from checkpoint before dele is active.
    utils.reset_epoch(context, "1m")  # Longer epoch easier to work with for rewards.
    # Delegate for next epoch
    networkMod.submit_delegation_trx(context, node, proposers[0], amount)
    # Restart, check we're in current epoch still.
    cp_json = network.Network.restart_network_from_checkpoint()
    restart_epoch = int(cp_json["epoch"]["seq"])
    # Now check for the pending delegation in checkpoint.
    check_pending_delegation_in_checkpoint(cp_json, prop_pub_key, node, amount)
    # Check no delegation in checkpoint epoch, but that there is one in the next epoch.
    deles = networkMod.get_api_delegations(prop_pub_key, node_id=node, epoch_seq=restart_epoch)["delegations"]
    assert len(deles) == 0, f"Did not expect delegation for party in current epoch: {deles}"
    # Check
    deles = networkMod.get_api_delegations(prop_pub_key, node_id=node, epoch_seq=restart_epoch + 1)["delegations"]
    assert len(deles) == 1, f"Expected delegation pending: {deles}"
    assert deles[0]["amount"] == str(amount)
    assert deles[0]["nodeId"] == node
    # Now wait until the next epoch, check that it still exists, and is ready for the next one too.
    utils.pause_until_new_epoch(max_wait=65)
    deles = networkMod.get_api_delegations(prop_pub_key, node_id=node, epoch_seq=restart_epoch + 1)["delegations"]
    assert len(deles) == 1
    deles = networkMod.get_api_delegations(prop_pub_key, node_id=node, epoch_seq=restart_epoch + 2)["delegations"]
    assert len(deles) == 1

    # now undelegate again to not upset downstream tests
    networkMod.undelegate_all_for_trader(proposers[0])


def check_pending_delegation_in_checkpoint(cp_json, prop_pub_key, node, amount):
    restart_epoch = int(cp_json["epoch"]["seq"])
    assert (
        "pending" in cp_json["delegation"]
    ), f"No pending delegations found. Perhaps delegation is already active? Looking for {prop_pub_key} in {cp_json['delegation']['active']}"
    pending_delegations = cp_json["delegation"]["pending"]
    assert len(pending_delegations) > 0, "No pending delegations found in checkpoint."
    assert pending_delegations[0]["party"] == prop_pub_key
    assert pending_delegations[0]["amount"] == str(amount)
    assert pending_delegations[0]["node"] == node
    assert pending_delegations[0]["epochSeq"] == str(restart_epoch + 1)


@pytest.mark.network_infra_smoke
def test_withdrawal_and_deposit(context, trader, proposer):
    """
    Market proposals ignored when restoring twice from same checkpoint (0073-LIMN-014)
    Case dictates that we propose a market after first restore, then restore again and check that there is no market,
    but that the withdrawal has been remembered.
    Withdrawal causes checkpoint to be created (0073-LIMN-002)
    Withdrawal status is correctly tracked across resets (0073-LIMN-007)
    """
    # Set really long checkpoint time so that we know new checkpoints are due to deposit/withdrawal.
    governMod.param_change(context, "network.checkpoint.timeElapsedBetweenCheckpoints", "10m")

    token = network.Token()
    erc20_bridge = network.ERC20Bridge()
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    start_balance = accountsMod.get_balances([trader], asset=vega_asset_id)[0]
    trader_eth = networkMod.get_eth_accounts()[8]
    amount_to_mint = 10
    old_cp = lnlMod.get_latest_checkpoint()
    erc20_bridge.erc20_deposits(context, token, trader, trader_eth, amount_to_mint)
    post_deposit = accountsMod.get_balances([trader], asset=vega_asset_id)[0]
    assert post_deposit == start_balance + astsMod.scale_to_asset_decimal_places(vega_asset_id, amount=amount_to_mint)
    withdrawal_amount = 1
    old_cp = lnlMod.get_latest_checkpoint()
    erc20_bridge.erc20_withdrawals(context, token, trader, trader_eth, withdrawal_amount)
    # Wait a few seconds, ensure new cp is created.
    lnlMod.wait_for_new_checkpoint(timeout=2, last_seen=old_cp)
    assert lnlMod.get_latest_checkpoint() != old_cp
    # Now check the balances are expected.
    post_withdrawal = accountsMod.get_balances([trader], asset=vega_asset_id)[0]
    assert post_withdrawal == post_deposit - astsMod.scale_to_asset_decimal_places(
        vega_asset_id, amount=withdrawal_amount
    )
    # Remember the current cp name for later use when we attempt to restart from it again.
    cp_filename = pathlib.Path(lnlMod.get_latest_checkpoint()).name
    cp_filepath = pathlib.Path(CHECKPOINT_SAVE_DIR, cp_filename)  # This is where we move checkpoints to
    network.Network.restart_network_from_checkpoint(immediate=True)
    post_cp = accountsMod.get_balances([trader], asset=vega_asset_id)[0]
    assert post_cp == post_withdrawal
    market = governMod.Market(
        context, proposer=proposer, closeTimeOffset=24 * 60 * 60, enactTimeOffset=3 * 24 * 60 * 60
    )
    market.propose(proposer, state="Open")
    governMod.wait_for_proposal_votes(market.id, no=0)
    governMod.GetProposalByID(market.id)
    # Now restart from the original checkpoint again. Confirm balance is still accurate, and no market proposal found.
    network.Network.restart_network_from_checkpoint(cp_filepath)
    post_cp = accountsMod.get_balances([trader], asset=vega_asset_id)[0]
    assert post_cp == post_withdrawal
    governMod.GetProposalByID(market.id, expect_err_message="NotFound error", expect_err_status=5)


@pytest.mark.network_infra_smoke
def test_stake_added_or_removed_during_checkpoint_outage(context, fix_bridge_instance):
    """
    Takes two traders with stake delegated to nodes. Stops the network for a checkpoint. Adds stake to one trader and
    removes some from the other. Checks auto delegation takes effect correctly after checkpoint is loaded.
    (0073-LIMN-017)
    """
    # Get a stakeholder trader. Undelegate from all nodes first. Then change epoch length, then set new delegation.
    stakeholder_profile = (
        "checkpoint_stakeholders",
        2,
        astsMod.scale_to_asset_decimal_places(networkMod.return_VEGA_asset_details()[1], amount=100),
    )
    proposers = [r[0] for r in networkMod.stakeholders(context, stakeholder_type=stakeholder_profile)]
    amounts = networkMod.ensure_available_stake_and_undelegated(proposers)
    node_ids = [n.get("id") for n in networkMod.get_node_details()]
    # Stake unevenly for proposers, to make sure auto-delegation notices.
    pr_0_nd_0_dele = round(amounts[0] / 4)
    pr_0_nd_1_dele = amounts[0] - pr_0_nd_0_dele
    pr_1_nd_0_dele = 3 * round(amounts[1] / 4)
    pr_1_nd_1_dele = amounts[1] - pr_1_nd_0_dele
    delegation_profile = [
        (node_ids[0], 0, pr_0_nd_0_dele),  # proposer 0, node 0, 1/4 stake
        (node_ids[1], 0, pr_0_nd_1_dele),  # proposer 0, node 1, 3/4 stake
        (node_ids[0], 1, pr_1_nd_0_dele),  # proposer 1, node 0, 3/4 stake
        (node_ids[1], 1, pr_1_nd_1_dele),
    ]  # proposer 1, node 1, 1/4 stake
    networkMod.pool_delegations(context, delegation_profile, proposers)
    eth_accnt_0 = utils.staked_vega_eth_account_lookup(proposers[0])
    eth_accnt_1 = utils.staked_vega_eth_account_lookup(proposers[1])
    pub_key_0 = context["pubkeys"][proposers[0]]
    pub_key_1 = context["pubkeys"][proposers[1]]
    acc_0_stake_available = amounts[0]
    acc_1_stake_available = amounts[1]
    # Now take the networkMod down.
    checkpoint = network.Network.stop_network_ready_for_checkpoint_restore()
    # Remove some stake for first proposer. Make it easy to calculate difference across the two nodes.
    # i.e: If 1000 was staked, remove 400. This way, round numbers i.e: 100 removed from one node, 300 from the other.
    stake_to_remove = 4 * 10 ** (len(str(amounts[0])) - 2)
    network.StakingBridge().removeStakeFromStakingBridge(stake_to_remove, pub_key_0, eth_accnt_0)
    # Now add extra stake for second proposer
    # Call helper function rather than contract function, since this func will top up the eth account if needed.
    networkMod.set_stake_holder(
        context, stake_to_remove, eth_accnt_1, pub_key_1, idx=None, skip_vega_confirm=True, already_scaled=True
    )
    network.Network.start_network_from_checkpoint(checkpoint)
    networkMod.wait_for_delegation(
        context, node_ids[0], pub_key_0, int(pr_0_nd_0_dele - stake_to_remove / 4), timeout=60
    )
    networkMod.wait_for_delegation(context, node_ids[1], pub_key_0, int(pr_0_nd_1_dele - 3 * stake_to_remove / 4))
    networkMod.wait_for_delegation(context, node_ids[0], pub_key_1, int(pr_1_nd_0_dele + 3 * stake_to_remove / 4))
    networkMod.wait_for_delegation(context, node_ids[1], pub_key_1, int(pr_1_nd_1_dele + stake_to_remove / 4))

    # tidy up the delegations
    networkMod.undelegate_all_existing_parties(context)


def test_treasury_account_balances_restored_after_network_restart(context):
    """
    0055-TREA-010 - The network treasury account balances are restored after a network restart
    """
    new_asset = astsMod.create_asset(context, asset_name="test_network_restart_" + utils.stringRand(3))

    rewardMod.wait_for_asset_reward_account(new_asset)

    initial_rewards_account_balance = rewardMod.get_api_asset_reward_pool(new_asset)
    assert initial_rewards_account_balance == 0
    top_up = 5
    astsMod.deposit_to_treasury_account(pubKey=VEGA_POOL_ADDR, assetId=new_asset, amount=top_up)

    # network restart
    network.Network.restart_network_from_checkpoint()

    # get account balance after restart
    after_restart_account_balance = rewardMod.get_api_asset_reward_pool(new_asset)

    # assert that The network treasury account balances are restored after a network restart
    assert after_restart_account_balance == astsMod.scale_to_asset_decimal_places(new_asset, top_up)


def test_erc20_asset_remembered_in_checkpoint(context, proposer, traders):
    """
    Enacted, listed ERC20 asset is remembered in checkpoint (0073-LIMN-023)
    An ERC20 asset loaded from checkpoint can be used in a market loaded from a checkpoint (0073-LIMN-024)
    An ERC20 asset loaded from checkpoint can be updated (0073-LIMN-025)
    An ERC20 asset loaded from checkpoint can be used in newly proposed markets (0073-LIMN-026)
    Can deposit and withdraw funds to/from ERC20 asset loaded from checkpoint (0073-LIMN-027)
    """
    trader_deposit = 100000
    trader1_pubkey = context["pubkeys"][traders[0]]
    trader2_pubkey = context["pubkeys"][traders[1]]
    proposer_deposit = 10000000
    proposer_pubkey = context["pubkeys"][proposer]

    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)

    erc20_asset = governMod.ERC20Asset(
        name="Test Asset",
        sym="TEST",
        contract_address=None,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
        decimals=18,
    )
    # Create the token in ganache
    erc20_asset.deploy_contract()

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)
    erc20_asset.list_asset()

    # Restart from checkpoint and check the asset still exists in vega.
    network.Network.restart_network_from_checkpoint()
    assert erc20_asset.vega_asset_id in [a["id"] for a in astsMod.get_api_assets()["assets"]]

    # Now deposit some tokens for this asset
    deposit_profile = [
        {"pubKey": trader1_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": trader_deposit},
        {"pubKey": trader2_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": trader_deposit},
        {"pubKey": proposer_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": proposer_deposit},
    ]
    astsMod.deposit_assets_by_profile(deposit_profile)
    # Propose a market - use proposer for SLA to avoid more deposits
    market = governMod.Market(context, proposer=proposer, assetId=erc20_asset.vega_asset_id, sla_provider=proposer)
    market.propose(proposer, state="Enacted")
    # Put in enough orders to cause the market to leave opening auction and produce one trader.
    balances = accountsMod.get_balances(traders[0:2], asset=erc20_asset.vega_asset_id, market=market.id)
    order_profile_dict = [
        {"market": market.id, "size": 1, "price": 1000, "side": "Buy", "trader": traders[0], "tforce": "GTC"},
        {"market": market.id, "size": 1, "price": 1, "side": "Buy", "trader": traders[0], "tforce": "GTC"},
        {"market": market.id, "size": 1, "price": 1000, "side": "Sell", "trader": traders[1], "tforce": "GTC"},
        {"market": market.id, "size": 1, "price": 10000, "side": "Sell", "trader": traders[1], "tforce": "GTC"},
    ]
    # Trade
    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    # Wait for one of the orders to fill so that the balances have stabilised for the withdraw call.
    ordersMod.wait_for_order_status(order_ref=results[0][0], status="STATUS_FILLED")
    # Withdraw minimum tokens
    erc20_asset.withdraw_asset(from_vega_wallet=trader1_pubkey)

    new_with_thresh = astsMod.scale_to_asset_decimal_places(amount=100, override_asset_precision=18)
    new_life_limit = astsMod.scale_to_asset_decimal_places(amount=10000, override_asset_precision=18)
    erc20_asset.withdraw_threshold = new_with_thresh
    erc20_asset.lifetime_limit = new_life_limit
    erc20_asset.update_propose(proposer)
    erc20_asset.set_asset_limits()
    # Now deposit funds which will be > than the new lifetime limit, to prove this is not possible.
    with pytest.raises(AssertionError, match="revert deposit over lifetime limit"):
        erc20_asset.deposit_asset(trader1_pubkey, new_life_limit, add_precision=False)
    # Same for withdrawal
    with pytest.raises(ContractLogicError, match="revert large withdraw is not old enough"):
        erc20_asset.withdraw_asset(trader1_pubkey, new_with_thresh, add_precision=False)


def test_unlisted_erc20_asset_remembered_in_checkpoint(context, proposer):
    """Checks erc20 assets are stored in checkpoints"""
    erc20_asset = governMod.ERC20Asset(
        name="Test Asset",
        sym="TEST",
        contract_address=None,
        withdraw_threshold="1000",
        lifetime_limit="1000",
        decimals=18,
    )
    # Create the token in ganache
    erc20_asset.deploy_contract()

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)
    network.Network.restart_network_from_checkpoint()
    erc20_asset.list_asset()
    assert erc20_asset.vega_asset_id in [a["id"] for a in astsMod.get_api_assets()["assets"]]


@pytest.mark.skip(f"Test needs a way to assert panics and clean up afterwards.")
def test_erc20_asset_genesis_and_checkpoint_limits_different(context, proposer):
    """Checks that if we restart from checkpoint with a genesis specifying different details..."""
    erc20_asset = governMod.ERC20Asset(
        name="Test Asset",
        sym="TEST",
        contract_address=None,
        withdraw_threshold="1000",
        lifetime_limit="1000",
        decimals=18,
    )
    # Create the token in ganache
    erc20_asset.deploy_contract()

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)
    erc20_asset.list_asset()

    genesis = network.Network.current_network_genesis_as_json()
    checkpoint_file = network.Network.stop_network_ready_for_checkpoint_restore()

    # Add some extra asset to prove we updated the genesis
    genesis["app_state"]["assets"][erc20_asset.vega_asset_id] = {
        "quantum": str(erc20_asset.quantum),
        "decimals": erc20_asset.decimals,
        "name": erc20_asset.name,
        "symbol": erc20_asset.sym,
        "total_supply": str(erc20_asset.totalSupply),
        "source": {
            "erc20": {
                "contract_address": erc20_asset.contract_address,
                "lifetime_limt": "10",  # Wrong number
                "withdraw_threadhold": "1",  # Wrong number
            }
        },
    }

    genesis_file = lnlMod.store_genesis(genesis)
    network.Network.start_network_from_checkpoint(checkpoint_file, genesis_file=genesis_file)
    assets = astsMod.get_api_assets()["assets"]


@pytest.mark.skip(f"Test needs a way to assert panics and clean up afterwards.")
def test_update_vega_limits_in_genesis_during_restart(context, proposer):
    """Checks that if we restart from checkpoint with a genesis specifying different details for the vega asset
    from those store in checkpoint, that vega panics and will not restart."""
    genesis = network.Network.current_network_genesis_as_json()
    checkpoint_file = network.Network.stop_network_ready_for_checkpoint_restore()

    # Our new asset isn't in genesis by default. Add it, but add it with the wrong limits.
    vega_asset = genesis["app_state"]["assets"][networkMod.return_VEGA_asset_id()]
    assert "lifetime_limit" not in vega_asset["source"]["erc20"]
    assert "withdraw_threshold" not in vega_asset["source"]["erc20"]
    genesis["app_state"]["assets"][networkMod.return_VEGA_asset_id()]["source"]["erc20"]["lifetime_limit"] = "1"
    genesis["app_state"]["assets"][networkMod.return_VEGA_asset_id()]["source"]["erc20"]["withdraw_threshold"] = "1"
    genesis["app_state"]["assets"][networkMod.return_VEGA_asset_id()]["source"]["erc20"][
        "contract_address"
    ] = networkMod.get_ethereum_addresses(
        "VEGA"
    )  # Capsule create network has specific address.

    genesis_file = lnlMod.store_genesis(genesis)
    network.Network.start_network_from_checkpoint(checkpoint_file, genesis_file=genesis_file)
    assets = astsMod.get_api_assets()["assets"]
    # TODO: We should rewrite this test to assert that we panic in this case.
    raise AssertionError(
        f"This test isn't supposed to run, shouldn't reach here if it does, and we need to add a way to check for"
        f" panics!"
    )


def test_checkpoint_after_key_rotations(context):
    """
    0067-KEYS-008
    After both a Vega and Ethereum key rotation the node still can generate snapshots and checkpoints and these
    can successfully be used for node restarts and network restoring respectively
    """

    # node to rotate
    network_node = network.Network.list_nodes(mode="validator", wallet_type="nodewallet")[1]
    node_id = network_node.get_node_id()

    # rotate vega key
    vega_rotator = walletsMod.VegaKeyRotator(network_node)
    vega_rotator.rotate_to_new_key()
    vega_rotator.confirm_rotation_events()
    vega_rotator.resolve_delegations()

    # rotate ethereum key
    ethereum_rotator = walletsMod.EthereumKeyRotator(network_node)
    ethereum_rotator.rotate_to_new_key()
    ethereum_rotator.confirm_rotation_events()
    ethereum_rotator.resolve_signatures()

    lnlMod.sync_genesis_with_network()
    checkpoint_file = network.Network.stop_network_ready_for_checkpoint_restore()
    network.Network.start_network_from_checkpoint(checkpoint_file)
    utils.pause_until_new_epoch()

    # check datanode still has new key data
    node_detail = networkMod.get_node_details(node_id)
    assert (
        node_detail["pubKey"] == vega_rotator.rotate_to
    ), f"expected pubkey {vega_rotator.rotate_to} after restore, got {node_detail['pubKey']}"
    assert get_w3().to_checksum_address(node_detail["ethereumAddress"]) == get_w3().to_checksum_address(
        ethereum_rotator.rotate_to
    ), f"expected pubkey {ethereum_rotator.rotate_to} after restore, got {node_detail['ethereumAddress']}"

    # now try a snapshot restore
    network_node.stop()
    network_node.start("local")

    # wait a snapshot interval to pass so we know replay worked until the *next* snapshot
    pause_blocks = networkMod.return_network_param("snapshot.interval.length")
    utils.pause_for_n_blocks(n_blocks=int(pause_blocks))

    network_node.wait_until_ready()


def test_nodes_agree_on_hash():
    """
    (0073-LIMN-005) Hash of the checkpoint file is agreed via consensus.
    """
    lnlMod.wait_for_new_checkpoint()
    nodes = network.Network.list_nodes()
    now = time.time()
    all_done = False
    # Check nodes contain all the checkpoints, with the same names (which contains the hash) as node 0
    while now + 5 > time.time() and not all_done:
        all_done = True
        expected_files = sorted(pathlib.Path(nodes[0].get_checkpoint_dir()).glob("*"))
        expected_files = [f.name for f in expected_files]
        for node in nodes:
            node_files = sorted(pathlib.Path(node.get_checkpoint_dir()).glob("*"))
            node_files = [f.name for f in node_files]
            all_done = all_done and (expected_files == node_files)
            if all_done:
                logging.info(f"Node {node.get_name()} matches checkpoint file names.")
            # assert expected_files == node_files
        if not all_done:
            logging.info(f"All nodes did not match on saved checkpoints. Sleeping and trying again.")
            time.sleep(0.2)
    assert all_done, f"Did not find expected checkpoints in all nodes. Check logs for details."


@pytest.mark.insurance_fund
def test_terminated_market_before_checkpoint_is_not_resurrected(context, proposer, asset, traders):
    """
    Market with trading terminated is not restored, collateral moved correctly
    (0073-LIMN-029) The market is not restored (it doesn't exist in core i.e. it's not possible to submit orders or LP
    provisions to this market)
    (0073-LIMN-030) If the market exists in the data node it is marked as settled with no settlement price info
    (0073-LIMN-031) For parties that had margin balance position on the market this is now in their general account for
    the asset.
    The LP fees that were not distributed have been transferred to the Vega treasury for the asset. (0073-LIMN-032)
    The insurance pool balance has been transferred to the Vega treasury for the asset. (0073-LIMN-033)
    The LP bond account balance has been transferred to the party's general account for the asset. (0073-LIMN-034)
    (0073-LIMN-040) The market is not restored (it doesn't exist in core i.e. it's not possible to submit orders or LP
    provisions to this market)
    (0073-LIMN-041) If the market exists in the data node it is marked as settled with correct settlement data.
    (0073-LIMN-042) For parties that had margin balance position on the market this is now in their general account for
    the asset.
    The insurance pool balance has been transferred to the Vega treasury for the asset. (0073-LIMN-043)
    (0073-LIMN-044) The LP bond account balance has been transferred to the party's general account for the asset.
    """
    # Work out what the beginning balances are

    start_balances = accountsMod.get_balances(traders[:4], asset=asset)

    market = governMod.Market(
        context,
        proposer=proposer,
        assetId=asset,
    )
    market.propose(proposer, state="Enacted")
    utils.reset_epoch(context, "5m")
    governMod.param_change(context, keyChange="market.liquidity.providersFeeCalculationTimeStep", valChange="5m")

    ordersMod.reset_market(context, market.id, keep_orders=True)  # We have no orders to keep, but saves a few seconds.
    order_profile_dict = [
        {
            # Trader 1 will have a fully filled order.
            "market": market.id,
            "size": 2,
            "price": 920,
            "side": "Buy",
            "trader": traders[0],
            "tforce": "GTC",
        },
        {
            # Trader 2 will have a partially filled order
            "market": market.id,
            "size": 3,
            "price": 920,
            "side": "Sell",
            "trader": traders[1],
            "tforce": "GTC",
        },
        # Traders 3 & 4 will have orders on the book.
        {
            "market": market.id,
            "size": 4,
            "price": 1300,
            "side": "Sell",
            "trader": traders[2],
            "tforce": "GTC",
        },
        {
            "market": market.id,
            "size": 2,
            "price": 1100,
            "side": "Sell",
            "trader": traders[3],
            "tforce": "GTC",
        },
    ]
    orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.wait_for_order_status(orders[0][0], "STATUS_FILLED")
    ordersMod.wait_for_order_volume_remaining(
        orders[1][0], marketsTrading.apply_position_precision(market=market.id, size=1)
    )
    accountsMod.wait_for_balance_not(start_balances[0], traders[0], asset=asset)
    accountsMod.wait_for_balance_not(start_balances[1], traders[1], asset=asset)
    accountsMod.wait_for_balance_not(start_balances[2], traders[2], asset=asset)
    accountsMod.wait_for_balance_not(start_balances[3], traders[3], asset=asset)

    pre_restart_insurance_pool_bal = accountsMod.fund_insurance_account_by_transfer(market.id, asset, proposer)
    logging.info(f"{pre_restart_insurance_pool_bal=}")

    #  capture pre restart pool bals
    pre_restart_liquidity_fee_pool_bal = accountsMod.wait_for_market_acc_balance(
        marketId=market.id, acctype="Liquidity", asset=asset, operator=">", balance=0
    )
    logging.info(f"{pre_restart_liquidity_fee_pool_bal=}")

    assert (
        pre_restart_liquidity_fee_pool_bal > 0
    ), f"There are no undistributed liquidity tokens to be transferred to the Vega treasury for the asset for {market.id=}"

    pre_restart_global_insurance_balance = accountsMod.get_global_insurance_account_balance(asset)
    pre_restart_treasury_balance = accountsMod.get_network_treasury(asset)
    logging.info(f"{pre_restart_global_insurance_balance=} {pre_restart_treasury_balance=}")

    # Terminate and settle market
    market.data_sources.send_message({market.data_sources.term_key_name: "True"})
    marketsTrading.wait_for_market_terminated(market.id)

    # The entire insurance pool balance will be restored to the global insurance pool (for the same reason the
    # insurance pool for non-terminated markets will end up in the global insurance pool)

    term_lp_fee_pool = accountsMod.GetMarketAcctBal(marketId=market.id, acctype="Liquidity", asset=asset)

    term_insurance_pool_bal = accountsMod.GetMarketAcctBal(marketId=market.id, acctype="Insurance", asset=asset)

    pre_cp_general_balances = accountsMod.get_balances(traders[:4], asset=asset)
    pre_cp_market_balances = accountsMod.get_balances(traders[:4], type="Margin", market=market.id)
    prop_accounts_before = accountsMod.get_api_accounts(context["pubkeys"][proposer])["accounts"]

    network.Network.restart_network_from_checkpoint()

    expected_general_balances = [a + b for a, b in zip(pre_cp_general_balances, pre_cp_market_balances)]
    accountsMod.check_account_balances(traders[:4], expected_general_balances, wait=10, asset=asset)
    with pytest.raises(AssertionError, match="Failed to retrieve markets"):
        marketsTrading.get_market(marketId=market.id)

    prop_accounts_after = accountsMod.get_api_accounts(context["pubkeys"][proposer])["accounts"]
    expected_prop_accounts = prop_accounts_before
    # All accs should be moved to general account. Adjust expectations from original
    adjust_accounts_for_post_checkpoint(expected_prop_accounts)
    assert not lnlMod.json_compare(prop_accounts_before, prop_accounts_after)

    # Insurance pools transfer to global insurance pool for asset.
    # Asset liquidity fees transfer to network treasury

    post_restart_global_insurance_balance = accountsMod.get_global_insurance_account_balance(asset)
    post_restart_treasury_balance = accountsMod.get_network_treasury(asset)

    assert post_restart_global_insurance_balance == pre_restart_global_insurance_balance + term_insurance_pool_bal
    assert post_restart_treasury_balance == +term_lp_fee_pool


@pytest.mark.insurance_fund
def test_settled_market_before_checkpoint_is_not_resurrected(context, proposer, asset, traders):
    """
    Market with trading terminated is not restored, collateral moved correctly
    (0073-LIMN-029) The market is not restored (it doesn't exist in core i.e. it's not possible to submit orders or LP
    provisions to this market)
    (0073-LIMN-030) If the market exists in the data node it is marked as settled with no settlement price info
    (0073-LIMN-031) For parties that had margin balance position on the market this is now in their general account for
    the asset.
    The LP fees that were not distributed have been transferred to the Vega treasury for the asset. (0073-LIMN-032)
    The insurance pool balance has been transferred to the Vega treasury for the asset. (0073-LIMN-033)
    The LP bond account balance has been transferred to the party's general account for the asset. (0073-LIMN-034)
    (0073-LIMN-040) The market is not restored (it doesn't exist in core i.e. it's not possible to submit orders or LP
    provisions to this market)
    (0073-LIMN-041) If the market exists in the data node it is marked as settled with correct settlement data.
    (0073-LIMN-042) For parties that had margin balance position on the market this is now in their general account for
    the asset.
    The insurance pool balance has been transferred to the Vega treasury for the asset. (0073-LIMN-043)
    (0073-LIMN-044) The LP bond account balance has been transferred to the party's general account for the asset.
    """
    # Work out what the beginning balances are

    start_balances = accountsMod.get_balances(traders[:4], asset=asset)

    market = governMod.Market(
        context,
        proposer=proposer,
        assetId=asset,
    )
    market.propose(proposer, state="Enacted")
    utils.reset_epoch(context, "5m")
    governMod.param_change(context, keyChange="market.liquidity.providersFeeCalculationTimeStep", valChange="5m")

    ordersMod.reset_market(context, market.id, keep_orders=True)  # We have no orders to keep, but saves a few seconds.
    order_profile_dict = [
        {
            # Trader 1 will have a fully filled order.
            "market": market.id,
            "size": 2,
            "price": 920,
            "side": "Buy",
            "trader": traders[0],
            "tforce": "GTC",
        },
        {
            # Trader 2 will have a partially filled order
            "market": market.id,
            "size": 3,
            "price": 920,
            "side": "Sell",
            "trader": traders[1],
            "tforce": "GTC",
        },
        # Traders 3 & 4 will have orders on the book.
        {
            "market": market.id,
            "size": 4,
            "price": 1300,
            "side": "Sell",
            "trader": traders[2],
            "tforce": "GTC",
        },
        {
            "market": market.id,
            "size": 2,
            "price": 1100,
            "side": "Sell",
            "trader": traders[3],
            "tforce": "GTC",
        },
    ]
    orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.wait_for_order_status(orders[0][0], "STATUS_FILLED")
    ordersMod.wait_for_order_volume_remaining(
        orders[1][0], marketsTrading.apply_position_precision(market=market.id, size=1)
    )
    accountsMod.wait_for_balance_not(start_balances[0], traders[0], asset=asset)
    accountsMod.wait_for_balance_not(start_balances[1], traders[1], asset=asset)
    accountsMod.wait_for_balance_not(start_balances[2], traders[2], asset=asset)
    accountsMod.wait_for_balance_not(start_balances[3], traders[3], asset=asset)
    new_general_balances = accountsMod.get_balances(traders[:4], asset=asset)

    asset_name = "AssetID"
    pre_restart_insurance_pool_bal = accountsMod.fund_insurance_account_by_transfer(market.id, asset, proposer)
    logging.info(f"{pre_restart_insurance_pool_bal=}")

    # running two markets here so capture pre restart pool bals for both
    pre_restart_liquidity_fee_pool_bal = accountsMod.GetMarketAcctBal(
        marketId=market.id, acctype="Liquidity", asset=asset
    )
    logging.info(f"{pre_restart_liquidity_fee_pool_bal=}")

    assert (
        pre_restart_liquidity_fee_pool_bal > 0
    ), f"There are no undistributed liquidity tokens to be transferred to the Vega treasury for the asset for {market.id=}"

    pre_restart_global_insurance_balance = accountsMod.get_global_insurance_account_balance(asset)
    pre_restart_treasury_balance = accountsMod.get_network_treasury(asset)
    logging.info(f"{pre_restart_global_insurance_balance=} {pre_restart_treasury_balance=}")

    # Terminate and settle market
    market.data_sources.send_message({market.data_sources.term_key_name: "True"})
    marketsTrading.wait_for_market_terminated(market.id)

    market.data_sources.send_settlement_data(500)
    marketsTrading.wait_for_market_settled(market.id)
    accountsMod.wait_for_balance_not(new_general_balances[0], traders[0], asset=asset)
    accountsMod.wait_for_balance_not(new_general_balances[1], traders[1], asset=asset)
    accountsMod.wait_for_balance_not(new_general_balances[2], traders[2], asset=asset)
    accountsMod.wait_for_balance_not(new_general_balances[3], traders[3], asset=asset)

    marketsTrading.wait_for_market_settled(market.id)

    # If the market was settled before the checkpoint is created, then the insurance pool will have been
    # distributed equally if the market was succeeded or successor time window has expired

    settled_global_insurance_balance = accountsMod.wait_for_market_acc_balance(
        marketId=None, asset=asset, operator=">", balance=0, acctype="Global_Insurance"
    )

    assert settled_global_insurance_balance == pre_restart_liquidity_fee_pool_bal + pre_restart_insurance_pool_bal

    pre_cp_general_balances = accountsMod.get_balances(traders[:4], asset=asset)
    pre_cp_margin_balances = accountsMod.get_balances(traders[:4], type="Margin", market=market.id)
    prop_accounts_before = accountsMod.get_api_accounts(context["pubkeys"][proposer])["accounts"]

    network.Network.restart_network_from_checkpoint()

    expected_general_balances = [a + b for a, b in zip(pre_cp_general_balances, pre_cp_margin_balances)]
    accountsMod.check_account_balances(traders[:4], expected_general_balances, wait=10, asset=asset)
    with pytest.raises(AssertionError, match="Failed to retrieve markets"):
        marketsTrading.get_market(marketId=market.id)

    prop_accounts_after = accountsMod.get_api_accounts(context["pubkeys"][proposer])["accounts"]
    expected_prop_accounts = prop_accounts_before
    # All accs should be moved to general account. Adjust expectations from original
    adjust_accounts_for_post_checkpoint(expected_prop_accounts)
    assert not lnlMod.json_compare(prop_accounts_before, prop_accounts_after)

    # Insurance pools transfer to global insurance pool for asset.
    # Asset liquidity fees transfer to network treasury

    post_restart_global_insurance_balance = accountsMod.get_global_insurance_account_balance(asset)
    assert post_restart_global_insurance_balance == settled_global_insurance_balance


def adjust_accounts_for_post_checkpoint(expected_prop_accounts):
    """Condenses account balances into the general account for each party."""
    to_remove = []
    for acc in expected_prop_accounts:
        if acc["type"] != "ACCOUNT_TYPE_GENERAL":
            found = False
            for a in expected_prop_accounts:
                if a["asset"] == acc["asset"] and a["type"] == "ACCOUNT_TYPE_GENERAL" and a["owner"] == acc["owner"]:
                    a["balance"] = str(int(a["balance"]) + int(acc["balance"]))
                    found = True
                    break
            assert found
            to_remove.append(acc)
    for acc in to_remove:
        expected_prop_accounts.remove(acc)


def test_can_terminate_and_settle_after_checkpoint(context, proposer):
    """
    (0073-LIMN-050) Submit the trading terminated transaction and settlement date transaction as set out in the proposal and observe the final settlement cashflows for the parties with positions.
    (0073-LIMN-051) It's not possible to submit orders or LP provisions to this market).
    """
    # Expected balances are tied to asset with this number of decimals.
    asset = astsMod.create_asset(context, asset_name="settlement_asset", decimals=6)
    traders = marketsTrading.traders(
        context, count=2, trader_type="settlement_traders", asset_to_deposit="settlement_asset"
    )
    starting_balances = accountsMod.get_balances(traders, asset=asset)
    market = governMod.Market(context, proposer=proposer, assetId=asset)
    market.propose(proposer)
    # Take market into continuous trading as some simulation of a normal market that is closed for checkpoint.
    ordersMod.reset_market(context, market.id, keep_orders=True, asset_to_use="settlement_asset")
    # Restart from checkpoint

    network.Network.restart_network_from_checkpoint()
    # Make continuous again, then place orders and attempt to settle. Must also resubmit LPs.
    LiquidityProvider(market_id=market.id).submit_sla()

    ordersMod.reset_market(context, market.id, keep_orders=True, asset_to_use="settlement_asset")
    order1 = ordersMod.limit_order_submit(
        context,
        market=market.id,
        size=5,
        price=1000,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=market.id,
        size=5,
        price=1000,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
        confirm_order=True,
    )
    ordersMod.WaitOrderFilled(order2ref)
    # Check *some* margin has been taken
    accountsMod.wait_for_balances_greater(traders, [0, 0], type="Margin", asset=asset, market=market.id)
    # Check that the general account has been debited. Magic numbers are unfortunate, but this is how much the risk
    # algo wants in margin in a default market for this trade

    accountsMod.check_account_balances(traders, starting_balances, [-355770704, -1916797216], wait=15, asset=asset)
    # Send oracle message to cause the market to enter Trading Terminated
    market.data_sources.send_message({market.data_sources.term_key_name: "True"})
    marketsTrading.wait_for_market_terminated(market.id)

    # Now send a message to cause the market to settle. (Market requires information about a fair settlement price)
    market.data_sources.send_settlement_data(500)
    marketsTrading.wait_for_market_settled(market.id)
    # Original trade at 5 * 1000. Market settles outstanding positions.

    # Trader 1: Loses 500 * 5. = -2500. However, receives "makerFee" as passive party, so overall: -2480.
    # Trader 2: Gains 500 * 5, = 2500, but paid fees ({"makerFee":"20","infrastructureFee":"5","liquidityFee":"1500"}) as
    # aggressor in opening trader. 2500 - 1525 = 975 profit.
    # check_account_balances(traders, starting_balances, [-2480, +975], wait=5, asset=asset)
    accountsMod.check_account_balances(traders, starting_balances, [-2480000000, +975000000], wait=5, asset=asset)
    # Check no margin balance remaining
    assert not any(accountsMod.get_balances(traders, type="Margin", market=market.id, asset=asset))
    # Check we get an error if we attempt to trade again.
    assert not (
        ordersMod.limit_order_submit(
            context,
            market=market.id,
            size=5,
            price=1000,
            side="Sell",
            trader=traders[1],
            tforce="GTC",
            tx_err="OrderError: Invalid Market ID",
        )
    )
    accountsMod.check_account_balances(traders, starting_balances, [-2480000000, +975000000], wait=5, asset=asset)


def test_oracle_terminate_during_checkpoint(context, proposer, traders, asset):
    """
    Markets with internal time trigger for trading terminated that rings between shutdown and restore
    (0073-LIMN-060) The market is not restored (it is marked as cancelled i.e. it's not possible to submit orders or LP
    provisions to this market)
    (0073-LIMN-061) If the market exists in the data node it is marked as settled with no settlement price info
    (0073-LIMN-062) For parties that had margin balance position on the market this is now in their general account for
    the asset.
    (0073-LIMN-065) The LP bond account balance has been transferred to the party's general account for the asset.
    The LP fees that were not distributed have been transferred to the Vega treasury for the asset. (0073-LIMN-063)
    """
    # Create internal oracle with timestamp for termination
    # This needs to be far enough away to allow time to place orders, get a new checkpoint, and stop the network

    time_delta = 230
    trading_stamp = str(int(time.time()) + time_delta)

    data_sources = oracleMod.DataSource()
    data_sources.external_settle_spec(
        public_key=utils.trader_lookup(proposer),
        key_name="prices.BTC.value",
        filter_value="130",
        filter_condition="GtThanEqual",
    )
    data_sources.external_term_spec(
        public_key=utils.trader_lookup(proposer),
        key_name="vegaprotocol.builtin.timestamp",
        filter_value=trading_stamp,
        filter_condition="GtThanEqual",
    )

    market = governMod.Market(context, proposer=proposer, data_sources=data_sources)
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)

    checkpoint_file = network.Network.stop_network_ready_for_checkpoint_restore()

    assert time.time() < int(trading_stamp), "Took too long arranging test. Consider using longer oracle timeout"
    while time.time() < int(trading_stamp) + 5:
        logging.info(f"Waiting for trading termination time to pass during checkpoint {trading_stamp=} {time.time()=}")
        time.sleep(1)

    network.Network.start_network_from_checkpoint(checkpoint_file)

    # Now check that the market is "cancelled".
    marketsTrading.wait_for_market_state(market.id, expected_state="STATE_CANCELLED")

    # Prove we can't submit liquidity
    market.liquidity_provider.submit_sla(error_msg="Invalid Market ID", confirm=False)

    data_sources.send_message({data_sources.settle_key_name: "130"}, exception_expected=True)


@pytest.mark.parametrize("offset", [pytest.param(-10, id="next_epoch"), pytest.param(59, id="same_epoch")])
def test_recurring_reward_with_checkpoint_restart_in(context, offset):
    """
    Recurring rewards transfers are not happening again, if restart from checkpoint is in the same epoch,
    but will happen next epoch
    """
    # Set a long epoch length to be updated at checkpoint restart
    utils.reset_epoch(context, "60s")
    epoch_length = networkMod.get_network_param("validators.epoch.length")
    logging.info(f"EPOCH LENGTH BEFORE CHECKPOINT RESTART: {epoch_length}")
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    transfer_amount = 1 * 10**18
    transfer_cost = 1001 * 10**15  # 0.001 fee on top of trade.

    # Set up a user which can fund the transfer.
    traders = marketsTrading.traders(
        context, count=1, trader_type="after_cp_curr_next_epoch", asset_to_deposit=None, new_trader_set=True
    )
    trader0_pubkey = context["pubkeys"][traders[0]]

    # And some users which have stake delegated, so that they can earn rewards.
    delegators = networkMod.delegate_stake_for_default_proposers()

    # Set up an account which does a recurring transfer to the global reward account
    balance = networkMod.deposit_vega_in_pubkey(trader0_pubkey, tokens=1000, wait_for_balance=True)
    accountsMod.check_account_balances([traders[0]], start_balances=[balance], asset=vega_asset_id)
    t = transferMod.Transfers(
        transfer_submitter=traders[0],
        transfer_to_account=GLOBAL_REWARDS_ACCOUNT_NUMBER,
        transfer_to_account_type="Reward",
        transfer_asset=vega_asset_id,
        transfer_amount=str(transfer_amount),
    )

    current_epoch = networkMod.getEpochData().epoch.seq
    t.transfer_recurring(transfer_start_epoch=current_epoch + 1)
    utils.pause_until_new_epoch()
    # Wait for at least one transfer to be paid.
    accountsMod.check_account_balances(
        [traders[0]], start_balances=[balance], diff=[-transfer_cost], asset=vega_asset_id, wait=100
    )

    # Now restart from checkpoint and update epoch length to fall into current or next epoch as per epoch_len value
    checkpoint_binary = network.Network.stop_network_ready_for_checkpoint_restore()
    json_converted_checkpoint = lnlMod.convert_to_json(checkpoint_binary)
    now = int(time.time())
    updated_expire_time = str((now + offset) * 10**9)
    json_converted_checkpoint["epoch"]["expireTime"] = updated_expire_time

    new_cp_file = lnlMod.convert_json_to_checkpoint_new(
        checkpoint_binary_file=checkpoint_binary, json_dict=json_converted_checkpoint
    )
    network.Network.start_network_from_checkpoint(new_cp_file)

    # make sure the epoch length is preserved
    epoch_length2 = networkMod.get_network_param("validators.epoch.length")
    assert epoch_length == epoch_length2

    # make sure we're in the correct epoch
    cp_restart_epoch = int(json_converted_checkpoint["epoch"]["seq"])
    current_epoch = networkMod.getEpochData().epoch.seq
    if offset < 0:
        assert current_epoch == cp_restart_epoch + 1
    else:
        assert current_epoch == cp_restart_epoch
        # Confirm no more transfers are happening, except the one we already have on the stream
        transferMod.get_transfer_requests_for_party(trader0_pubkey, is_from=True, expected_no_of_transfers=1)

    accountsMod.wait_for_balances_greater([traders[0]], [0], asset=vega_asset_id, wait=100)
    # make sure rewards are paid again in the new epoch and trader balance is deducted accordingly
    accountsMod.check_account_balances(
        [traders[0]], start_balances=[balance], diff=[-transfer_cost * 2], asset=vega_asset_id, wait=100
    )
    # Check the state one last time to be really sure.
    transferMod.get_transfer_requests_for_party(
        trader0_pubkey, is_from=True, expected_no_of_transfers=2, expected_status="STATUS_PENDING"
    )
    # Check rewards were being paid out.
    lnlMod.check_rewards_new_lnl(json_converted_checkpoint, delegators)
    t.transfer_cancel()


@pytest.mark.gov_transfers
def test_governance_transfer_recurring_network_resume(context, proposer):
    """
    Enacted and active recurring governance transfers must be included in LNL banking checkpoint and resume after
    the checkpoint restore.(0028-GOVE-105)

    Recurring transfer
    Active or dormant governance transfer (one-off or recurring) must be included in checkpoint and where the network
    is down during the proposed delivery time, the transfer will occur as soon as the network is available. For
    recurring transfers the transfers spanning the restore will continue until the end epoch. (0028-GOVE-103)
    """

    # setup three reward assets - deposited

    destination_accounts, assets = rewardMod.setup_treasury_data(count=3)

    # active recurring
    _transfer_recurr = governMod.GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.1,
        source_type="Reward",
        destination_type="General",
        destination=destination_accounts[1],
        asset_id=assets[1],
        start_offset=2,
        end_offset=12,
    )
    _transfer_recurr.propose(proposer)
    number_of_epochs1 = (_transfer_recurr.end_offset - _transfer_recurr.start_offset) + 1

    # dormant recurring
    _transfer_recurr_dormant = governMod.GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.2,
        source_type="Reward",
        destination_type="General",
        destination=destination_accounts[2],
        asset_id=assets[2],
        start_offset=20,
        end_offset=20,
    )
    _transfer_recurr_dormant.propose(proposer)
    number_of_epochs2 = (_transfer_recurr_dormant.end_offset - _transfer_recurr_dormant.start_offset) + 1

    _transfer_recurr.confirm_transfer_persisted(status_to_find="STATUS_PENDING")
    _transfer_recurr_dormant.confirm_transfer_persisted(status_to_find="STATUS_PENDING")

    checkpoint_file = network.Network.stop_network_ready_for_checkpoint_restore()
    network.Network.start_network_from_checkpoint(checkpoint_file)

    # reconcile any post checkpoint epoch transfers
    _transfer_recurr.confirm_recurring_epochs()
    _transfer_recurr.confirm_transfer_persisted(status_to_find="STATUS_DONE", vote_count=0)

    _transfer_recurr_dormant.confirm_recurring_epochs()
    _transfer_recurr_dormant.confirm_transfer_persisted(status_to_find="STATUS_DONE", vote_count=0)

    # confirm balances received
    post_source_balance = _transfer_recurr.get_source_account_balance()
    post_destination_balance = _transfer_recurr.get_destination_account_balance()
    assert post_source_balance == _transfer_recurr.pre_source_balance - (
        number_of_epochs1 * _transfer_recurr.calc_transfer_amount
    )
    assert post_destination_balance == _transfer_recurr.pre_destination_balance + (
        number_of_epochs1 * _transfer_recurr.calc_transfer_amount
    )

    post_source_balance = _transfer_recurr_dormant.get_source_account_balance()
    post_destination_balance = _transfer_recurr_dormant.get_destination_account_balance()
    assert post_source_balance == _transfer_recurr_dormant.pre_source_balance - (
        number_of_epochs2 * _transfer_recurr_dormant.calc_transfer_amount
    )
    assert post_destination_balance == _transfer_recurr_dormant.pre_destination_balance + (
        number_of_epochs2 * _transfer_recurr_dormant.calc_transfer_amount
    )


@pytest.mark.gov_transfers
def test_governance_oneoff_transfer_network_resume(context, proposer):
    """
    One-off transfer
    Active or dormant governance transfer (one-off or recurring) must be included in checkpoint and where the network
    is down during the proposed delivery time, the transfer will occur as soon as the network is available. For
    recurring transfers the transfers spanning the restore will continue until the end epoch. (0028-GOVE-103)
    """

    # setup  reward assets - deposited

    destination_accounts, assets = rewardMod.setup_treasury_data(asset_name="gov_transf_one_off", count=1)

    # active one-off - will attempt delivery during restart
    deliver_at = int(time.time() + 25)
    _transfer_one_off = governMod.GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.1,
        transfer_deliver_on=deliver_at,
        source_type="Reward",
        destination_type="General",
        destination=destination_accounts[0],
        asset_id=assets[0],
    )
    _transfer_one_off.propose(proposer)

    _transfer_one_off.confirm_transfer_persisted(status_to_find="STATUS_PENDING")

    checkpoint_file = network.Network.stop_network_ready_for_checkpoint_restore()
    # wait just enouch time so that deliver_on is during checkpoint restart
    while (deliver_at - 4) > int(time.time()):
        time.sleep(0.2)

    assert deliver_at > int(time.time()), "Test prerequisite not met"
    network.Network.start_network_from_checkpoint(checkpoint_file)
    assert time.time() > deliver_at, "Test prerequisite not met"

    # confirm balances received

    post_source_balance = _transfer_one_off.get_source_account_balance()
    post_destination_balance = _transfer_one_off.get_destination_account_balance()
    assert post_source_balance == _transfer_one_off.pre_source_balance - _transfer_one_off.calc_transfer_amount
    assert (
        post_destination_balance == _transfer_one_off.pre_destination_balance + _transfer_one_off.calc_transfer_amount
    )


@pytest.mark.parametrize(
    "test_market, all_traders",
    [
        ("market_future", "traders"),
    ],
)
@pytest.mark.network_infra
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

    lp1 = LiquidityProvider(market_id=_market.id, sla_provider=lp1_trader, commit_amount=30000)
    lp1.submit_sla()
    lp1.wait_for_lp_state()

    # Need a longer epoch length to ensure the
    # ACCOUNT_TYPE_LP_LIQUIDITY_FEES is not distributed before checkpoint restore
    context = get_context()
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
    pre_restore_agg_lp_fees_acct_balance = accountsMod.wait_for_balances_greater(
        [lp1_trader], [0], "Aggregate_LPFees", asset, _market.id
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

    logging.info(
        f"{pre_restore_agg_lp_fees_acct_balance[0]=} {pre_restore_lp_general_acct_balance[0]=} {pre_restore_lp_bond_acct_balance[0]=} {pre_restore_lp_margin_acct_balance[0]=}"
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


@pytest.mark.network_infra
@pytest.mark.perpetuals
def test_perpetual_after_voting_not_passed_not_in_checkpoint(context, proposer, traders, asset):
    """
    0073-LIMN-107 - A perpetual during voting (not accepted) is not restored from checkpoint if proposal is restored after vote closes
    """
    # Set up a perpetual market with relatively long enactment period (opening
    # auction)
    perp_config = governMod.PerpConfig(
        margin_funding_factor="0.1",
        interest_rate="0",
        clamp_lower_bound="-0.8",
        clamp_upper_bound="0.7",
    )
    day = 24 * 3600
    market = governMod.Market(
        context=context,
        product="Perpetual",
        proposer=proposer,
        market_config=perp_config,
        closeTimeOffset=5,
        enactTimeOffset=day * 2,
    )
    market.propose(proposer, state="Open")
    # submit liquidity
    LiquidityProvider(market_id=market.id).submit_sla()
    pre_cp_market_info = marketsTrading.get_market(market.id)
    assert pre_cp_market_info["state"] == "STATE_PENDING"
    # ensure the vote period closes
    time.sleep(4)

    network.Network.restart_network_from_checkpoint()

    restored_markets = marketsTrading.list_markets()
    assert "markets" in restored_markets
    assert "edges" in restored_markets["markets"]
    found = False
    for entry in restored_markets["markets"]["edges"]:
        if market.id == entry["node"]["id"]:
            found = True
            break
    assert found



@pytest.mark.network_infra
@pytest.mark.perpetuals
def test_perpetual_after_voting_in_checkpoint(context, proposer, traders, asset):
    """
    0073-LIMN-109 - A perpetual after voting is restored from checkpoint if that checkpoint is restored after the vote closed.
    """
    # Set up a perpetual market with relatively long enactment period (opening
    # auction)
    perp_config = governMod.PerpConfig(
        margin_funding_factor="0.1",
        interest_rate="0",
        clamp_lower_bound="-0.8",
        clamp_upper_bound="0.7",
    )
    day = 24 * 3600
    market = governMod.Market(
        context=context,
        product="Perpetual",
        proposer=proposer,
        market_config=perp_config,
        enactTimeOffset=day * 2,
    )
    market.propose(proposer, state="Passed")
    # submit liquidity
    LiquidityProvider(market_id=market.id).submit_sla()
    pre_cp_market_info = marketsTrading.get_market(market.id)
    assert pre_cp_market_info["state"] == "STATE_PENDING"

    network.Network.restart_network_from_checkpoint()

    restored_markets = marketsTrading.list_markets()
    assert "markets" in restored_markets
    assert "edges" in restored_markets["markets"]
    for entry in restored_markets["markets"]["edges"]:
        assert market.id != entry["node"]["id"]


@pytest.mark.network_infra
@pytest.mark.perpetuals
def test_perpetual_during_voting_not_in_checkpoint(context, proposer, traders, asset):
    """
    0073-LIMN-106 - A perpetual during voting is not restored from checkpoint if that checkpoint is restored after the vote closed.
    """
    # Set up a perpetual market with relatively long voting period
    perp_config = governMod.PerpConfig(
        margin_funding_factor="0.1",
        interest_rate="0",
        clamp_lower_bound="-0.8",
        clamp_upper_bound="0.7",
    )
    day = 24 * 3600
    market = governMod.Market(
        context=context,
        product="Perpetual",
        proposer=proposer,
        market_config=perp_config,
        closeTimeOffset=day,
        enactTimeOffset=day * 2,
    )
    market.propose(proposer, state="Open")
    # submit liquidity
    LiquidityProvider(market_id=market.id).submit_sla()
    pre_cp_market_info = marketsTrading.get_market(market.id)
    assert pre_cp_market_info["state"] == "STATE_PROPOSED"

    network.Network.restart_network_from_checkpoint()

    restored_markets = marketsTrading.list_markets()
    assert "markets" in restored_markets
    assert "edges" in restored_markets["markets"]
    for entry in restored_markets["markets"]["edges"]:
        assert market.id != entry["node"]["id"]


@pytest.mark.network_infra
@pytest.mark.perpetuals
def test_perpetual_market_in_checkpoint(context, proposer, traders, asset):
    """
    0053-PERP-022 - A perpetual market which is active and has open orders, after checkpoint restart, is in opening auction. All margin accounts are transferred to general accounts.
    """
    # Set up a perpetual market
    # Set interest rate to 0 so that we can arrange stable account balances over upgrade to compare. Other values are
    # arbitrary non-zero
    perp_config = governMod.PerpConfig(
        margin_funding_factor="0.1", interest_rate="0", clamp_lower_bound="-0.8", clamp_upper_bound="0.7"
    )
    market = governMod.Market(context=context, product="Perpetual", proposer=proposer, market_config=perp_config)
    market.propose(proposer, state="Enacted")
    market.data_sources.eth_send_settlement_data(price=950)

    # Work out what the beginning balances are
    start_balances = accountsMod.get_balances(traders[:4], asset=asset)
    order_profile_dict = [
        {
            # Trader 1 will have a fully filled order.
            "market": market.id,
            "size": 2,
            "price": 950,
            "side": "Buy",
            "trader": traders[0],
            "tforce": "GTC",
        },
        {
            # Trader 2 will have a partially filled order
            "market": market.id,
            "size": 3,
            "price": 950,
            "side": "Sell",
            "trader": traders[1],
            "tforce": "GTC",
        },
        # Traders 3 & 4 will have orders on the book.
        {
            "market": market.id,
            "size": 4,
            "price": 1300,
            "side": "Sell",
            "trader": traders[2],
            "tforce": "GTC",
        },
        {
            "market": market.id,
            "size": 2,
            "price": 1100,
            "side": "Sell",
            "trader": traders[3],
            "tforce": "GTC",
        },
    ]
    orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.wait_for_order_status(orders[0][0], "STATUS_FILLED")
    ordersMod.wait_for_order_volume_remaining(
        orders[1][0], marketsTrading.apply_position_precision(market=market.id, size=1)
    )
    accountsMod.wait_for_balance_not(start_balances[0], traders[0], asset=asset)
    accountsMod.wait_for_balance_not(start_balances[1], traders[1], asset=asset)
    accountsMod.wait_for_balance_not(start_balances[2], traders[2], asset=asset)
    accountsMod.wait_for_balance_not(start_balances[3], traders[3], asset=asset)
    new_general_balances = accountsMod.get_balances(traders[:4], asset=asset)
    new_margin_balances = accountsMod.get_balances(traders[:4], type="Margin", market=market.id)
    pre_cp_market_info = marketsTrading.get_market(market.id)

    network.Network.restart_network_from_checkpoint()

    expected_general_balances = [a + b for a, b in zip(new_general_balances, new_margin_balances)]
    accountsMod.check_account_balances(traders[:4], expected_general_balances, wait=10, asset=asset)
    market_after = marketsTrading.get_market(marketId=market.id)
    assert market_after, f"Did not find market {market} after checkpoint restore."
    assert market_after["state"] == "STATE_PENDING"
    assert market_after["tradingMode"] == "TRADING_MODE_OPENING_AUCTION"

    # submit default liquidity and pricing orders to move market to continuous
    LiquidityProvider(market_id=market.id).submit_sla()
    marketsTrading.wait_for_market_details_update(market.id, ["fees", "factors", "liquidityFee"], exp_value=0.3)
    # Now we can check that all the market state has been preserved correctly.
    market_after = marketsTrading.get_market(marketId=market.id)
    ignored_keys = ["openingAuction", "tradingMode", "state", "marketTimestamps"]
    for key, value in pre_cp_market_info.items():
        if key in ignored_keys:
            continue
        logging.info(f"Comparing market state before and after")
        assert (
            value == market_after[key]
        ), f"Market state for {key} does not match. {value} not equal to {market_after[key]}"
    ordersMod.reset_market(context, market.id)

    # Confirm I can make the same orders, as a way of checking the market is working correctly after checkpoint load.
    # Need to add one extra order to make sure the market is able to leave opening auction.
    order_profile_dict.append(
        {
            # Order with lower buy price, to remain on the book and keep the market open when the other trades go through.
            "market": market.id,
            "size": 1,
            "price": 700,
            "side": "Buy",
            "trader": traders[0],
            "tforce": "GTC",
        }
    )
    orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.wait_for_order_status(orders[0][0], "STATUS_FILLED")
    ordersMod.wait_for_order_volume_remaining(
        orders[1][0], marketsTrading.apply_position_precision(market=market.id, size=1)
    )


@pytest.mark.network_infra
@pytest.mark.perpetuals
def test_pending_perpetual_market_in_checkpoint(context, proposer, traders, asset):
    """
    0073-PERP-105 - A perpetual market in opening auction is restored from checkpoint.
    """
    # Set up a perpetual market
    # Set interest rate to 0 so that we can arrange stable account balances over upgrade to compare. Other values are
    # arbitrary non-zero
    perp_config = governMod.PerpConfig(
        margin_funding_factor="0.1", interest_rate="0", clamp_lower_bound="-0.8", clamp_upper_bound="0.7"
    )
    market = governMod.Market(context=context, product="Perpetual", proposer=proposer, market_config=perp_config)
    market.propose(proposer, state="Enacted")
    market.data_sources.eth_send_settlement_data(price=950)

    # Work out what the beginning balances are
    start_balances = accountsMod.get_balances(traders[:4], asset=asset)
    order_profile_dict = [
        {
            "market": market.id,
            "size": 2,
            "price": 1100,
            "side": "Sell",
            "trader": traders[3],
            "tforce": "GTC",
        },
    ]
    orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.wait_for_order_status(orders[0][0], "STATUS_ACTIVE")
    accountsMod.wait_for_balance_not(start_balances[3], traders[3], asset=asset)
    new_general_balances = accountsMod.get_balances(traders[:4], asset=asset)
    new_margin_balances = accountsMod.get_balances(traders[:4], type="Margin", market=market.id)
    pre_cp_market_info = marketsTrading.get_market(market.id)
    assert pre_cp_market_info["state"] == "STATE_PENDING"
    assert pre_cp_market_info["tradingMode"] == "TRADING_MODE_OPENING_AUCTION"

    network.Network.restart_network_from_checkpoint()

    expected_general_balances = [a + b for a, b in zip(new_general_balances, new_margin_balances)]
    accountsMod.check_account_balances(traders[:4], expected_general_balances, wait=10, asset=asset)
    market_after = marketsTrading.get_market(marketId=market.id)
    assert market_after, f"Did not find market {market} after checkpoint restore."
    assert market_after["state"] == "STATE_PENDING"
    assert market_after["tradingMode"] == "TRADING_MODE_OPENING_AUCTION"

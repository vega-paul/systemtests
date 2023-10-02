import time
import uuid

import pytest

import settings
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.apiMod import apiMod
from modules.marketTrad import marketsTrading
from modules.rewardMod import rewardMod
from modules.transferMod import transferMod
from modules.govMod import governMod
from modules.teamsMod import teamsMod
from modules.utils import utils
from settings import *
from modules.orderMod.ordersMod import limit_order_submit
from modules.vegacapsule.network import Network, ERC20Bridge, Token

from tests.API.graphql_test import test_graphql_front_end_queries


def add_aprec(asset, amount):
    return astsMod.scale_to_asset_decimal_places(asset=asset, amount=amount)


@pytest.fixture(scope="module", autouse=True)
def rewards_asset_setup(context):
    # USDT -> AssetID in this test

    transfer_submitter = marketsTrading.traders(
        context,
        count=1,
        deposit=True,
        update_balance=True,
        trader_type="transfer_submitters",
    )
    context["transfer_submitter"] = transfer_submitter[0]
    # Fees are paid from 'transfer from asset' so top up with default amount and also some VEGA
    deposit_asset_id_tokens = 2000
    ERC20Bridge().erc20_deposits(
        context,
        Token(),
        context["transfer_submitter"],
        networkMod.get_eth_accounts()[8],
        deposit_asset_id_tokens,
    )
    context["restored_datanodes"] = []
    yield
    for node in Network.list_nodes("full"):
        logging.info(f"Node details while tearing down {node}")
        if node.get_name() in context["restored_datanodes"]:
            Network.remove_node(node=node)
            logging.info(f"Full node removed {node}")


@pytest.mark.full
@pytest.mark.trading_rewards
def test_trading_rewards_with_trading_activity_but_unfunded_reward_accounts(context, check_epoch_30s):
    """
    0056-REWA-011, 0056-REWA-021, 0056-REWA-031
    Trading rewards are not paid out if no funds are available in the corresponding reward accounts
    """
    # First set the networkMod params
    # Reset networkMod param to something reasonable

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    # Create some Traders with balances
    new_traders = marketsTrading.traders(context, count=2, new_trader_set=True, deposit=True)
    # Create the Market
    governMod.market(context=context, create_new=True)

    # Create a Trade
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=960,
        side="Buy",
        trader=new_traders[0],
        tforce="GTC",
    )
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=960,
        side="Sell",
        trader=new_traders[1],
        tforce="GTC",
        confirm_datanode=True,
    )

    # The above will create some trades , get the list of trades for the market and extract the fees elements
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    test_trade = next((t for t in market_trades if t["buyOrder"] == ord_id_buy), None)
    assert test_trade, f"Could not find trade for order {ord_id_buy}. Trade did no execute (?)"

    # As this is a new market created by the test, there will be NO funds in the reward accounts for the market

    # Now wait for the epoch to end
    utils.pause_until_new_epoch()

    # Now check and asset that NO reward payments have been made to the above parties
    # Check Trader 1 to ensure NO rewards are paid out
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["pubkeys"][new_traders[0]],
        expected_events=0,
    )

    # Check Trader 2 to ensure NO rewards are paid out
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["pubkeys"][new_traders[1]],
        expected_events=0,
    )

    # Check Liquidity provider (in this instance is the proposer of the market) to ensure NO rewards are paid out
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        expected_events=0,
    )


@pytest.mark.full
@pytest.mark.trading_rewards
def test_trading_rewards_with_funded_reward_accounts_but_no_trading_activity(context, check_epoch_30s):
    """
    0056-REWA-012, 0056-REWA-022, 0056-REWA-032
    Trading rewards are not paid out if there is NO trading activity
    even thought there are funds available in the corresponding reward accounts
    """
    # First set the networkMod params
    # Reset networkMod param to something reasonable

    transfer = transferMod.Transfers()
    transfer.recurring = False
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    utils.reset_epoch(context, "30s")
    utils.pause_until_new_epoch()

    # Create some Traders with balances
    new_traders = marketsTrading.traders(context, count=2, new_trader_set=True, deposit=True)
    # Create the Market
    governMod.market(context=context, create_new=True)

    # Create a Trade
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=960,
        side="Buy",
        trader=new_traders[0],
        tforce="GTC",
    )
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=960,
        side="Sell",
        trader=new_traders[1],
        tforce="GTC",
        confirm_datanode=True,
    )

    # The above will create some trades , get the list of trades for the market and extract the fees elements
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    test_trade = next((t for t in market_trades if t["buyOrder"] == ord_id_buy), None)
    assert test_trade, f"Could not find trade for order {ord_id_buy}. Trade did not execute (?)"

    # Trade has happened in the current epoch, now wait for the current epoch to finish
    utils.pause_until_new_epoch()

    # Now that we are in the new epoch , fund all the reward accounts
    transfer.transfer_submitter = context["transfer_submitter"]
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_asset = context["AssetID"]
    # Transfers to the All Fess Paid Rewards Accounts
    transfer.transfer_amount = 123
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerPaidFees")["Name"]
    transfer.transfer_market = context["MarketID"]
    transfer.transfer_to_reward_account()

    # Transfers to the Maker Fees Received Rewards Accounts
    transfer.transfer_amount = 134
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerReceivedFees")["Name"]
    transfer.transfer_to_reward_account()

    # Transfers to the Liquidity Provision Fees Received Rewards Accounts
    transfer.transfer_amount = 145
    transfer.transfer_to_account_type = accTypeDict.get("Reward_LPFees")["Name"]
    transfer.transfer_to_reward_account()

    # Now all the reward accounts are funded
    # Now wait for the current epoch to end
    utils.pause_until_new_epoch()

    # Check and asset that NO reward payments have been made to the above parties as NO trading activity has happened
    # Check Trader 1 to ensure NO rewards are paid out
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["pubkeys"][new_traders[0]],
        expected_events=0,
    )

    # Check Trader 2 to ensure NO rewards are paid out
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["pubkeys"][new_traders[1]],
        expected_events=0,
    )

    # Check Liquidity provider (in this instance is the proposer of the market) to ensure NO rewards are paid out
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        expected_events=0,
    )


@pytest.mark.full
@pytest.mark.trading_rewards
def test_transfers_to_metric_based_reward_accounts_must_be_recurring_transfers(context, market, asset, check_epoch_30s):
    """
    0056-REWA-001
    Funding of reward accounts
    As a user I can transfer funds from a general account I control to reward account.
    """
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    # Identify the accounts for the from and to accounts
    transfer = transferMod.Transfers()

    transfer.transfer_market = context["MarketID"]

    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerPaidFees")["Name"]
    transfer.transfer_amount = str(143)
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_to_reward_account(failure_expected=True)
    assert (
        "transfers to metric-based reward accounts must be recurring transfers that specify a distribution metric"
        in transfer.wallet_response
    )

    transfer.transfer_amount = str(156)
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account(failure_expected=True)
    assert (
        "transfers to metric-based reward accounts must be recurring transfers that specify a distribution metric"
        in transfer.wallet_response
    )

    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerReceivedFees")["Name"]
    transfer.transfer_amount = str(132)
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_to_reward_account(failure_expected=True)
    assert (
        "transfers to metric-based reward accounts must be recurring transfers that specify a distribution metric"
        in transfer.wallet_response
    )

    transfer.transfer_amount = str(165)
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account(failure_expected=True)
    assert (
        "transfers to metric-based reward accounts must be recurring transfers that specify a distribution metric"
        in transfer.wallet_response
    )

    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_LPFees")["Name"]
    transfer.transfer_amount = str(112)
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_to_reward_account(failure_expected=True)
    assert (
        "transfers to metric-based reward accounts must be recurring transfers that specify a distribution metric"
        in transfer.wallet_response
    )

    transfer.transfer_amount = str(148)
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account(failure_expected=True)
    assert (
        "transfers to metric-based reward accounts must be recurring transfers that specify a distribution metric"
        in transfer.wallet_response
    )

    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    transfer.transfer_amount = str(165)
    transfer.transfer_to_reward_account(failure_expected=True)
    assert (
        "transfers to metric-based reward accounts must be recurring transfers that specify a distribution metric"
        in transfer.wallet_response
    )


@pytest.mark.full
@pytest.mark.trading_rewards
def test_funding_reward_accounts_recurring(context, market, asset, traders, check_epoch_30s):
    """
    0056-REWA-001
    Funding of reward accounts
    As a user I can transfer funds from a general account I control to reward account.
    """
    utils.pause_until_new_epoch()
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    # Identify the accounts for the from and to accounts
    transfer = transferMod.Transfers()

    # Make sure there is a trade for the market in this epoch to make sure the reward transfers materialise
    # and money movement into the reward acc actually happens
    # Create a Trade
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        price=960,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        price=960,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
        confirm_datanode=True,
    )

    # All set - perform the transfer
    # All set - perform the transfer one for each type of reward account
    transfer.recurring = True

    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerPaidFees")["Name"]
    transfer.transfer_amount = 18.34
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_to_reward_account(asset_for_metric=context["AssetID"])
    transfer.transfer_cancel()
    transfer.transfer_to_account = vega_asset_id
    transfer.transfer_amount = 86.56
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account(asset_for_metric=context["AssetID"])
    transfer.transfer_cancel()
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerReceivedFees")["Name"]
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_amount = 110.25
    transfer.transfer_cancel()
    transfer.transfer_to_reward_account(asset_for_metric=context["AssetID"])
    transfer.transfer_cancel()
    transfer.transfer_amount = 60.36
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_account = vega_asset_id
    transfer.transfer_to_reward_account(asset_for_metric=context["AssetID"])
    transfer.transfer_cancel()
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_LPFees")["Name"]
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_amount = 24.76
    transfer.transfer_to_reward_account(asset_for_metric=context["AssetID"])
    transfer.transfer_cancel()
    transfer.transfer_amount = 74.564
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_account = vega_asset_id
    transfer.transfer_to_reward_account(asset_for_metric=context["AssetID"])
    transfer.transfer_cancel()
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_amount = 32.567
    transfer.transfer_to_reward_account(asset_for_metric=context["AssetID"])
    transfer.transfer_cancel()
    transfer.transfer_amount = 42.32
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_account = vega_asset_id
    transfer.transfer_to_reward_account(asset_for_metric=context["AssetID"])
    transfer.transfer_cancel()
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=32.567)
    transfer.txHash = ""
    transfer.check_account_balance_from_events(
        event_type="Account",
        market_id=context["MarketID"],
        account_type=accTypeDict.get("Reward_MarketProposer")["Name"],
        balance=str(transfer_amount),
        asset_id=context["AssetID"],
    )


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2532")
@pytest.mark.full
@pytest.mark.trading_rewards
@pytest.mark.trading_market_creation
def test_distribute_market_proposer_rewards_one_market_no_eligibility(context, check_epoch_30s):
    """
    0056-REWA-040
    Distributing market creation rewards - no eligibility

    0056-REWA-041
    Distributing market creation rewards - eligible are paid no more than once

    Rationale
    Market has been trading but not yet eligible for proposer bonus.

    Setup
    Set up a market ETHUSDT settling in USDT.
    The value of marketCreationQuantumMultiple is 10^6 and quantum for USDT is 1.
    Setup and fund multiple reward account for the market ETHUSDT:
        Transfer 10000 $VEGA to ETHUSDT | market creation | $VEGA
        Transfer 20000 USDC to ETHUSDT | market creation | USDC
    Start trading in the market such that trading volume in USDT is less than 10^6
    During the epoch 2 let the traded value be greater than 10^6

    Expectation
    At the end of the epoch 2 the proposer of the market ETHUSDT is paid 10000 $VEGA and 20000 USDC

    Then during epoch 3 make the following transfers:

        Transfer 10000 $VEGA to ETHUSDT | market creation | $VEGA
        Transfer 20000 USDC to ETHUSDT | market creation | USDC

    Expectation
    At the end of epoch 3 make sure that no payout is made from the reward account as the proposer of the market has already been paid the proposer bonus once.
    """
    governMod.param_change(context, keyChange="rewards.marketCreationQuantumMultiple", valChange="10000")
    _, vega_asset_id = networkMod.return_VEGA_asset_details()
    astsMod.create_asset(context=context, asset_name="USDT", quantum=10**18)
    stakeholder_profile = (
        "market_proposer",
        1,
        int(networkMod.token_threshold(type="Market")),
    )
    proposers = [
        r[0]
        for r in networkMod.stakeholders(
            context,
            force_new=True,
            stakeholder_type=stakeholder_profile,
            deposit=True,
            asset_to_deposit="USDT",
        )
    ]

    marketsTrading.traders(
        context=context,
        count=2,
        deposit=True,
        trader_type="usdt_trader",
        asset_to_deposit="USDT",
        new_trader_set=True,
    )

    market1_creator = proposers[0]
    _market1 = governMod.Market(
        context,
        market1_creator,
        assetId=context["USDT"],
    )
    _market1.propose(market1_creator)
    ordersMod.reset_market(context, _market1.id, asset_to_use="USDT")

    market_threshold1 = calculate_market_threshold_value(market_id=_market1.id)

    submitter_pk = context["pubkeys"][context["transfer_submitter"]]
    astsMod.deposit_asset(
        context=context,
        trader_id=context["transfer_submitter"],
        pubKey=submitter_pk,
        asset_id=context["USDT"],
        amount=200,
    )

    # Setup and fund multiple recurring reward account transfers using the market_proposer metric and USDT metric asset:
    # Transfer 10000 $VEGA to ETHUSDT | market creation | $VEGA
    # Transfer 20000 USDC to ETHUSDT | market creation | USDC
    transfer_scaled_USDT = astsMod.scale_to_asset_decimal_places(override_asset_precision=18, amount=20)
    transfer_scaled_VEGA = astsMod.scale_to_asset_decimal_places(override_asset_precision=18, amount=10)
    utils.pause_until_new_epoch()
    logging.info("EPOCH 1")
    # fees paid in vega_asset_id (transfer_asset)
    transfer = transferMod.Transfers(
        recurring=True,
        transfer_to_account=vega_asset_id,
        transfer_market=_market1.id,
        transfer_amount=10,
        transfer_asset=vega_asset_id,
        transfer_to_account_type="Reward_MarketProposer",
        transfer_submitter=context["transfer_submitter"],
    )
    transfer.transfer_to_reward_account(reward_market_list=[_market1.id], asset_for_metric=context["USDT"])

    transfer = transferMod.Transfers(
        recurring=True,
        transfer_to_account=context["USDT"],
        transfer_market=_market1.id,
        transfer_amount=20,
        transfer_asset=context["USDT"],
        transfer_to_account_type="Reward_MarketProposer",
        transfer_submitter=context["transfer_submitter"],
    )
    transfer.transfer_to_reward_account(reward_market_list=[_market1.id], asset_for_metric=context["USDT"])

    epoch1_market1_creator_bals_vega = accountsMod.get_balances([market1_creator], asset=vega_asset_id)[0]
    epoch1_market1_creator_bals_usdt = accountsMod.get_balances([market1_creator], asset=context["USDT"])[0]

    # start trading in the market such that trading volume in USDT is less than 10^6
    order_profile_dict = [
        {
            "market": _market1.id,
            "size": 1,
            "price": 1000,
            "side": "Buy",
            "trader": context["usdt_trader"][0],
            "tforce": "GTC",
        },
        {
            "market": _market1.id,
            "size": 1,
            "price": 1000,
            "side": "Sell",
            "trader": context["usdt_trader"][1],
            "tforce": "GTC",
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    passive_id = order_list[0][1]
    aggressive_id = order_list[1][1]
    marketsTrading.wait_for_trade(_market1.id, passive_id, aggressive_id, wait_time=10)

    epoch_for_transfer_rewards = networkMod.getEpochData().epoch.seq

    trade = marketsTrading.get_trade_for_orders(order_list)[0]
    only_increase_from_liquid_fees_for_trades = (
        int(trade["buyerFee"]["liquidityFee"])
        if trade["aggressor"] == "SIDE_BUY"
        else int(trade["sellerFee"]["liquidityFee"])
    )

    utils.pause_until_new_epoch()
    logging.info("EPOCH 2")

    # At the end of the epoch no payout has been made for the market ETHUSDT and the reward account balances should remain unchanged.
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["pubkeys"][market1_creator],
        expected_events=0,
    )

    epoch2_market1_creator_bals_vega = accountsMod.get_balances([market1_creator], asset=vega_asset_id)[0]
    epoch2_market1_creator_bals_usdt = accountsMod.get_balances([market1_creator], asset=context["USDT"])[0]

    assert epoch2_market1_creator_bals_vega == epoch1_market1_creator_bals_vega
    assert (
        epoch2_market1_creator_bals_usdt == epoch1_market1_creator_bals_usdt + only_increase_from_liquid_fees_for_trades
    )

    # During the epoch 2 let the traded value be greater than 10^6
    order_profile_dict = [
        {
            "market": _market1.id,
            "size": 1000,
            "price": 1000,
            "side": "Buy",
            "trader": context["usdt_trader"][0],
            "tforce": "GTC",
        },
        {
            "market": _market1.id,
            "size": 1000,
            "price": 1000,
            "side": "Sell",
            "trader": context["usdt_trader"][1],
            "tforce": "GTC",
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    passive_id = order_list[0][1]
    aggressive_id = order_list[1][1]
    marketsTrading.wait_for_trade(_market1.id, passive_id, aggressive_id, wait_time=10)
    market_cumulative_trade_volume1 = get_market_cumulative_trade_volume(market_id=_market1.id)
    assert (
        market_cumulative_trade_volume1 > market_threshold1
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume1} > market threshold {market_threshold1}"

    trade = marketsTrading.get_trade_for_orders(order_list)
    only_increase_from_liquid_fees_for_trades_epoch2 = int(trade[0]["sellerFee"]["liquidityFee"])

    trading_epoch_for_rewards = networkMod.getEpochData().epoch.seq
    market_trades1 = marketsTrading.get_trade_for_orders(orders=order_list)

    utils.pause_until_new_epoch()
    logging.info("EPOCH 3")

    # At the end of the epoch 2 the proposer of the market ETHUSDT is paid 10000 $VEGA and 20000 USDC
    epoch3_market1_creator_bals_vega = accountsMod.get_balances([market1_creator], asset=vega_asset_id)[0]
    epoch3_market1_creator_bals_usdt = accountsMod.get_balances([market1_creator], asset=context["USDT"])[0]

    assert epoch3_market1_creator_bals_vega == epoch2_market1_creator_bals_vega + transfer_scaled_VEGA
    assert (
        epoch3_market1_creator_bals_usdt
        == epoch2_market1_creator_bals_usdt + transfer_scaled_USDT + only_increase_from_liquid_fees_for_trades_epoch2
    )

    rewardMod.verify_validator_staking_pos_rewards(
        trading_epoch_for_rewards,
        transfer_amnt=[10, 20],
        transfer_asset=[vega_asset_id, context["USDT"]],
        trades=market_trades1,
        markets=[_market1.id],
        already_scaled=False,
    )
    transfer.transfer_cancel()


@pytest.mark.full
@pytest.mark.trading_rewards
@pytest.mark.demo
def test_distribute_fees_rewards_demo(context, check_epoch_30s):
    """
    0056-REWA-010
    Disribute Trading Rewards
    """
    # First set the networkMod params
    # Reset networkMod param to something reasonable

    transfer = transferMod.Transfers()
    transfer.recurring = True
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    utils.pause_until_new_epoch()

    # Create some Traders with balances
    new_traders = marketsTrading.traders(context, count=2, new_trader_set=True, deposit=True)
    # Create the Market
    governMod.market(context=context, create_new=True)

    # Create a Trade
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=960,
        side="Buy",
        trader=new_traders[0],
        tforce="GTC",
    )
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=960,
        side="Sell",
        trader=new_traders[1],
        tforce="GTC",
        confirm_datanode=True,
    )

    # Create another Trade
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=20,
        price=965,
        side="Buy",
        trader=new_traders[1],
        tforce="GTC",
    )
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=20,
        price=965,
        side="Sell",
        trader=new_traders[0],
        tforce="GTC",
        confirm_datanode=True,
    )
    # time.sleep(10)
    # The above will create some trades , get the list of trades for the market and extract the fees elements
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    test_trade = next((t for t in market_trades), None)

    # Make a Transfer
    # Create the Transfer
    # Identify the accounts for the from and to accounts
    logging.info(f"Transfer FROM pubkey is {context['pubkeys'][context['traders'][0]]}")
    transfer.transfer_to_account = context["AssetID"]
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    # transfer.transfer_market = context["MarketID"]

    # All set - perform the transfer to all 4 Reward Accounts
    # Transfers to the Market Proposer Rewards Accounts
    # all markets receive transfer

    transfer.transfer_amount = 112
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    transfer.transfer_to_reward_account()
    transfer.transfer_cancel()

    transfer.transfer_amount = 176
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account()
    transfer.transfer_cancel()

    # Transfers to the All Fess Paid Rewards Accounts
    transfer.transfer_amount = 123
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerPaidFees")["Name"]
    transfer.transfer_to_reward_account(asset_for_metric=context["AssetID"])
    transfer.transfer_cancel()

    transfer.transfer_amount = 187
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account(asset_for_metric=context["AssetID"])
    transfer.transfer_cancel()

    # Transfers to the Maker Fees Received Rewards Accounts
    transfer.transfer_amount = 134
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerReceivedFees")["Name"]
    transfer.transfer_to_reward_account(asset_for_metric=context["AssetID"])
    transfer.transfer_cancel()

    transfer.transfer_amount = 165
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account(asset_for_metric=context["AssetID"])
    transfer.transfer_cancel()

    # Transfers to the Liquidity Provision Fees Received Rewards Accounts
    transfer.transfer_amount = 145
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_LPFees")["Name"]
    transfer.transfer_to_reward_account(asset_for_metric=context["AssetID"])
    transfer.transfer_cancel()

    transfer.transfer_amount = 129
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account(asset_for_metric=context["AssetID"])
    transfer.transfer_cancel()


@pytest.mark.full
@pytest.mark.trading_rewards
def test_trading_rewards_multiple_markets_multiple_traders_multiple_rewards(context, market, asset, check_epoch_30s):
    """
    0056-REWA-001, 0056-REWA-002, 0056-REWA-010,0056-REWA-013,0056-REWA-020,0056-REWA-023,0056-REWA-030,0056-REWA-033
    """
    # First set the networkMod params
    # Reset networkMod param to something reasonable

    transfer = transferMod.Transfers()

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    utils.pause_until_new_epoch()

    # First create 4 traders for the trading rewards to be paid out to
    new_traders = marketsTrading.traders(context, count=4, new_trader_set=True, deposit=True)

    # Then we need 3 markets
    governMod.market(context=context, create_new=True, prefix="trading_rewards_market1")
    governMod.market(context=context, create_new=True, prefix="trading_rewards_market2")
    governMod.market(context=context, create_new=True, prefix="trading_rewards_market3")

    # Now we have everything , so then create trades in each market, so that we can pay out trading rewards
    # Create a trade for trading rewards market 1
    create_trade_for_market(
        context=context,
        market_id=context["trading_rewards_market1"],
        buy_trader=new_traders[0],
        sell_trader=new_traders[1],
        size=10,
        price=960,
    )
    create_trade_for_market(
        context=context,
        market_id=context["trading_rewards_market1"],
        buy_trader=new_traders[2],
        sell_trader=new_traders[3],
        size=30,
        price=960,
    )

    # Create trades for trading rewards market 2
    create_trade_for_market(
        context=context,
        market_id=context["trading_rewards_market2"],
        buy_trader=new_traders[0],
        sell_trader=new_traders[1],
        size=5,
        price=960,
    )
    create_trade_for_market(
        context=context,
        market_id=context["trading_rewards_market2"],
        buy_trader=new_traders[2],
        sell_trader=new_traders[3],
        size=20,
        price=960,
    )

    # Identify the accounts for the from and to accounts
    transfer.transfer_submitter = context["transfer_submitter"]
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_market = context["MarketID"]
    # Identify and create the list of markets that we want to pay rewards for
    rewards_market_list = [
        context["MarketID"],
        context["trading_rewards_market1"],
        context["trading_rewards_market2"],
    ]
    # Now that we have the trades in place , now place the recurring transfers
    # All set - perform the transfer one for each type of reward account
    transfer.recurring = True

    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerPaidFees")["Name"]
    transfer.transfer_amount = 118
    transfer.transfer_to_reward_account(rewards_market_list)
    transfer.transfer_to_account = vega_asset_id
    transfer.transfer_amount = 186
    transfer.transfer_to_reward_account(rewards_market_list)
    transfer.transfer_cancel()

    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerReceivedFees")["Name"]
    transfer.transfer_amount = 110
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_reward_account(rewards_market_list)
    transfer.transfer_cancel()

    transfer.transfer_to_account = vega_asset_id
    transfer.transfer_amount = 160
    transfer.transfer_to_reward_account(rewards_market_list)
    transfer.transfer_cancel()

    transfer.transfer_to_account_type = accTypeDict.get("Reward_LPFees")["Name"]
    transfer.transfer_amount = 124
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_reward_account(rewards_market_list)
    transfer.transfer_cancel()

    transfer.transfer_to_account = vega_asset_id
    transfer.transfer_amount = 174
    transfer.transfer_to_reward_account(rewards_market_list)
    transfer.transfer_cancel()

    transfer.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    transfer.transfer_amount = 150
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_reward_account(rewards_market_list)
    transfer.transfer_cancel()

    transfer.transfer_to_account = vega_asset_id
    transfer.transfer_amount = 142
    transfer.transfer_to_reward_account(rewards_market_list)
    transfer.transfer_cancel()

    # Wait until the end of the epoch for the transfer to happen as this is a recurring transfer
    # which is processed after the epoch is finished
    utils.pause_until_new_epoch()
    # Now that the transfers have all executed, check if the transfers are calculated and dispatched correctly

    # Market 1 - All reward accounts should have a balance
    maker_fees_paid_for_market = transfer.calculate_transfer_amounts(
        amount=118, asset_id=context["AssetID"], part=40, total_parts=65
    )
    transfer.check_account_balance_from_events(
        event_type="Account",
        market_id=context["trading_rewards_market1"],
        account_type=accTypeDict.get("Reward_MakerPaidFees")["Name"],
        balance="72615384615384617200",
        asset_id=context["AssetID"],
    )
    transfer.check_account_balance_from_events(
        event_type="Account",
        market_id=context["trading_rewards_market1"],
        account_type=accTypeDict.get("Reward_MakerReceivedFees")["Name"],
        balance="67692307692307694000",
        asset_id=context["AssetID"],
    )
    transfer.check_account_balance_from_events(
        event_type="Account",
        market_id=context["trading_rewards_market1"],
        account_type=accTypeDict.get("Reward_LPFees")["Name"],
        balance="76307692307692309600",
        asset_id=context["AssetID"],
    )
    transfer.check_account_balance_from_events(
        event_type="Account",
        market_id=context["trading_rewards_market1"],
        account_type=accTypeDict.get("Reward_MarketProposer")["Name"],
        balance="37500000000000000000",
        asset_id=context["AssetID"],
    )

    # Market 2 - All reward accounts should have a balance
    transfer.check_account_balance_from_events(
        event_type="Account",
        market_id=context["trading_rewards_market2"],
        account_type=accTypeDict.get("Reward_MakerPaidFees")["Name"],
        balance="45384615384615382800",
        asset_id=context["AssetID"],
    )
    transfer.check_account_balance_from_events(
        event_type="Account",
        market_id=context["trading_rewards_market2"],
        account_type=accTypeDict.get("Reward_MakerReceivedFees")["Name"],
        balance="42307692307692306000",
        asset_id=context["AssetID"],
    )
    transfer.check_account_balance_from_events(
        event_type="Account",
        market_id=context["trading_rewards_market2"],
        account_type=accTypeDict.get("Reward_LPFees")["Name"],
        balance="47692307692307690400",
        asset_id=context["AssetID"],
    )
    transfer.check_account_balance_from_events(
        event_type="Account",
        market_id=context["trading_rewards_market2"],
        account_type=accTypeDict.get("Reward_MarketProposer")["Name"],
        balance="37500000000000000000",
        asset_id=context["AssetID"],
    )

    # Assert that the sum of the balances in the reward accounts add to the total dispatched
    # Assert the maker paid fees
    amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=118)
    maker_fees_paid_reward_total_market1 = 72615384615384617200
    maker_fees_paid_reward_total_market2 = 45384615384615382800
    assert (
        maker_fees_paid_reward_total_market1 + maker_fees_paid_reward_total_market2 == amount
    ), f"Taker fees Reward account balances don't add up to {amount}"

    # Assert the maker received fees
    amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=110)
    maker_fees_received_reward_total_market1 = 67692307692307694000
    maker_fees_received_reward_total_market2 = 42307692307692306000
    assert (
        maker_fees_received_reward_total_market1 + maker_fees_received_reward_total_market2 == amount
    ), f"Maker fees Reward account balances don't add up to {amount}"

    # Assert the LP Fees
    amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=124)
    assert (
        76307692307692309600 + 47692307692307690400 == amount
    ), f"LP fees Reward account balances don't add up to {amount}"

    # Assert the market proposer rewards
    amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=150)
    assert 37500000000000000000 * 4 == amount, f"Market proposer Reward account balances don't add up to {amount}"

    # Now check if the reward payouts are correct
    # Check Taker fees rewards
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["pubkeys"][new_traders[3]],
        amount="54461538461538462900",
        reward_type="ACCOUNT_TYPE_REWARD_MAKER_PAID_FEES",
        market_id=context["trading_rewards_market1"],
        asset_id=context["AssetID"],
        percentage_reward="75",
    )

    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["pubkeys"][new_traders[1]],
        amount="18153846153846154300",
        reward_type="ACCOUNT_TYPE_REWARD_MAKER_PAID_FEES",
        market_id=context["trading_rewards_market1"],
        asset_id=context["AssetID"],
        percentage_reward="25",
    )

    assert (
        54461538461538462900 + 18153846153846154300 == maker_fees_paid_reward_total_market1
    ), f"Taker fees rewards paid out don't match"

    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["pubkeys"][new_traders[3]],
        amount="36307692307692306240",
        reward_type="ACCOUNT_TYPE_REWARD_MAKER_PAID_FEES",
        market_id=context["trading_rewards_market2"],
        asset_id=context["AssetID"],
        percentage_reward="80",
    )

    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["pubkeys"][new_traders[1]],
        amount="9076923076923076560",
        reward_type="ACCOUNT_TYPE_REWARD_MAKER_PAID_FEES",
        market_id=context["trading_rewards_market2"],
        asset_id=context["AssetID"],
        percentage_reward="20",
    )

    assert (
        36307692307692306240 + 9076923076923076560 == maker_fees_paid_reward_total_market2
    ), f"Taker fees rewards paid out don't match"

    # Check Maker fees rewards
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["pubkeys"][new_traders[2]],
        amount="50769230769230770500",
        reward_type="ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES",
        market_id=context["trading_rewards_market1"],
        asset_id=context["AssetID"],
        percentage_reward="75",
    )

    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["pubkeys"][new_traders[0]],
        amount="16923076923076923500",
        reward_type="ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES",
        market_id=context["trading_rewards_market1"],
        asset_id=context["AssetID"],
        percentage_reward="25",
    )

    assert (
        50769230769230770500 + 16923076923076923500 == maker_fees_received_reward_total_market1
    ), f"Maker fees rewards paid out don't match"

    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["pubkeys"][new_traders[2]],
        amount="33846153846153844800",
        reward_type="ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES",
        market_id=context["trading_rewards_market2"],
        asset_id=context["AssetID"],
        percentage_reward="80",
    )

    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["pubkeys"][new_traders[0]],
        amount="8461538461538461200",
        reward_type="ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES",
        market_id=context["trading_rewards_market2"],
        asset_id=context["AssetID"],
        percentage_reward="20",
    )

    assert (
        33846153846153844800 + 8461538461538461200 == maker_fees_received_reward_total_market2
    ), f"Maker fees rewards paid out don't match"

    # Check the rewards payout for the LP provider
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount="76307692307692309600",
        reward_type="ACCOUNT_TYPE_REWARD_LP_RECEIVED_FEES",
        market_id=context["trading_rewards_market1"],
        asset_id=context["AssetID"],
        percentage_reward="100",
    )

    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount="47692307692307690400",
        reward_type="ACCOUNT_TYPE_REWARD_LP_RECEIVED_FEES",
        market_id=context["trading_rewards_market2"],
        asset_id=context["AssetID"],
        percentage_reward="100",
    )

    # Check the rewards payout for the Market Proposer
    # There will be 4 reward payouts for the 4 markets
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount="37500000000000000000",
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        market_id=context["MarketID"],
        asset_id=context["AssetID"],
        percentage_reward="100",
    )

    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount="37500000000000000000",
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        market_id=context["trading_rewards_market1"],
        asset_id=context["AssetID"],
        percentage_reward="100",
    )

    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount="37500000000000000000",
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        market_id=context["trading_rewards_market2"],
        asset_id=context["AssetID"],
        percentage_reward="100",
    )

    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount="37500000000000000000",
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        market_id=context["trading_rewards_market3"],
        asset_id=context["AssetID"],
        percentage_reward="100",
    )


def create_trade_for_market(
    context=None,
    market_id=None,
    buy_trader=None,
    sell_trader=None,
    size=None,
    price=None,
):
    # Create a Trade
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=size,
        price=price,
        side="Buy",
        trader=buy_trader,
        tforce="GTC",
    )
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=size,
        price=price,
        side="Sell",
        trader=sell_trader,
        tforce="GTC",
        confirm_datanode=True,
    )


def get_market_cumulative_trade_volume(market_id):
    market_cumulative_trade_volume = 0
    # Retrieve and store the market decimal places
    market_decimal_places = int(marketsTrading.get_market(marketId=market_id)["decimalPlaces"])
    market_scale_precision = 10**market_decimal_places
    market_settlement_asset = marketsTrading.get_product(market_id)["settlementAsset"]
    settlement_asset_quantum = int(astsMod.get_asset_by_id(asset=market_settlement_asset)["details"]["quantum"])
    # Retrieve the list of trades for the market and iterate and calculate size * price
    market_trades = marketsTrading.GetTradesForMarket(marketId=market_id)
    logging.info(f"List of trades for market {market_id} is {market_trades}")

    for trade in market_trades:
        market_cumulative_trade_volume = market_cumulative_trade_volume + (
            int(trade["size"]) / market_scale_precision * int(trade["price"]) / market_scale_precision
        )

    logging.info(f"Calculated market cumulative trade volume is {market_cumulative_trade_volume}")
    market_cumulative_trade_volume = market_cumulative_trade_volume * settlement_asset_quantum
    return market_cumulative_trade_volume


def calculate_market_threshold_value(market_id):
    # Retrieve the quantum value of the settlement asset and store for calcs
    market_settlement_asset = marketsTrading.get_product(market_id)["settlementAsset"]
    settlement_asset_quantum = int(astsMod.get_asset_by_id(asset=market_settlement_asset)["details"]["quantum"])
    logging.info(f"Settlement Asset quantum is {settlement_asset_quantum}")

    # Retrieve the rewards.marketCreationQuantumMultiple network param for calcs
    market_quantum_multiple = int(networkMod.return_network_param("rewards.marketCreationQuantumMultiple"))
    logging.info(
        f"Market Creation Quantum multiple param rewards.marketCreationQuantumMultiple value is {market_quantum_multiple} "
    )
    # Market threshold is the product of settlement quantum and network param rewards.marketCreationQuantumMultiple
    market_threshold = settlement_asset_quantum * market_quantum_multiple
    logging.info(f"Calculated market threshold for rewards payout is {market_threshold}")
    return market_threshold


@pytest.mark.full
@pytest.mark.trading_rewards
def test_multiple_rewards_from_several_reward_pools_with_different_payout_assets(context, proposer, check_epoch_30s):
    """
    Distributing market creation rewards - multiple asset rewards (0056-REWA-043)
    Rationale
    A market should be able to be rewarded multiple times if several reward pools are created with different payout assets.

    Setup
    Setup a market ETHUSDT settling in USDT.
    The value of marketCreationQuantumMultiple is 10^6 and quantum for USDT is 1. Setup and fund recurring reward
    account transfers using the market_proposer metric and USDT metric asset:
    Transfer 10000 $VEGA to ETHUSDT | market creation | $VEGA
    start trading in the market such that traded value for fee purposes in USDT is less than 10^6

    During epoch 2 let the traded value be greater than 10^6
    At the end of epoch 2 1000 VEGA rewards should be distributed to the market creator's general account balance.

    Expectation
    During epoch 3, transfer 20000 USDC to all | market creation | USDC
    At the end of epoch 3, the 20000 USDC rewards should be distributed again to the market creator's general balance.
    The reward pool balance should be 0.
    """
    astsMod.create_asset(context=context, asset_name="AssetID", quantum=10**18)
    proposal = governMod.NetworkParam(context, keyChange="spam.protection.max.proposals", valChange="5")
    proposal.propose(proposer)
    marketsTrading.traders(
        context=context,
        count=2,
        deposit=True,
        trader_type="rewards_trader45",
        update_balance=True,
        asset_to_deposit="AssetID",
        new_trader_set=True,
    )
    governMod.market(context=context, prefix="MarketID", create_new=True, asset_to_use="AssetID")
    governMod.param_change(context, keyChange="rewards.marketCreationQuantumMultiple", valChange="1000000")
    market_threshold = calculate_market_threshold_value(market_id=context["MarketID"])

    # Identify the accounts for the from and to accounts
    transfer1 = transferMod.Transfers()
    _, vega_asset_id = networkMod.return_VEGA_asset_details()
    # setup transfer1
    transfer1.recurring = True
    transfer1.transfer_to_account = context["AssetID"]
    transfer1.transfer_market = context["MarketID"]
    transfer1.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    transfer1.transfer_amount = 100
    transfer_amount1 = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=transfer1.transfer_amount)
    transfer1.transfer_asset = context["AssetID"]
    transfer1.transfer_to_reward_account(reward_market_list=[context["MarketID"]])
    logging.info("EPOCH 1")

    # start trading in the market such that trading volume in USDT is less than 10^6
    order_profile_dict = [
        {
            "market": context["MarketID"],
            "size": 995,
            "price": 1000,
            "side": "Buy",
            "trader": context["rewards_trader45"][0],
            "tforce": "GTC",
        },
        {
            "market": context["MarketID"],
            "size": 995,
            "price": 1000,
            "side": "Sell",
            "trader": context["rewards_trader45"][1],
            "tforce": "GTC",
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.market_check(context["MarketID"])
    passive_id = order_list[0][1]
    aggressive_id = order_list[1][1]
    marketsTrading.wait_for_trade(context["MarketID"], passive_id, aggressive_id, wait_time=60)
    utils.pause_until_new_epoch()

    logging.info("EPOCH 2")
    # Calculate cumulative volume of the market
    market_cumulative_trade_volume = get_market_cumulative_trade_volume(market_id=context["MarketID"])
    assert (
        market_cumulative_trade_volume < market_threshold
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume} < market threshold {market_threshold}"

    # During the epoch 2 let the traded value be greater than 10^6
    # Make another trade so that the marker cumulative trade value tips over the market threshold value
    order_profile_dict = [
        {
            "market": context["MarketID"],
            "size": 20,
            "price": 1000,
            "side": "Buy",
            "trader": context["rewards_trader45"][0],
            "tforce": "GTC",
        },
        {
            "market": context["MarketID"],
            "size": 20,
            "price": 1000,
            "side": "Sell",
            "trader": context["rewards_trader45"][1],
            "tforce": "GTC",
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.market_check(context["MarketID"])
    passive_id2 = order_list[0][1]
    aggressive_id2 = order_list[1][1]
    marketsTrading.wait_for_trade(context["MarketID"], passive_id2, aggressive_id2, wait_time=60)
    utils.pause_until_new_epoch()
    logging.info("EPOCH 3")
    # wait for epoch 2 to end
    market_cumulative_trade_volume = get_market_cumulative_trade_volume(market_id=context["MarketID"])
    assert market_cumulative_trade_volume > market_threshold
    # Ensure there are rewards payout
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount=str(transfer_amount1),
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        market_id=context["MarketID"],
        asset_id=context["AssetID"],
        percentage_reward="100",
    )
    # setup transfer2
    transfer2 = transferMod.Transfers()
    transfer2.recurring = True
    transfer2.transfer_to_account = context["AssetID"]
    transfer2.transfer_market = context["MarketID"]
    transfer2.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    transfer2.transfer_amount = 200
    transfer_amount_vega = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=transfer2.transfer_amount)
    transfer2.transfer_asset = vega_asset_id
    transfer2.transfer_to_reward_account(reward_market_list=[context["MarketID"]])
    logging.info("EPOCH 4")
    # Ensure there are rewards payout

    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount=str(transfer_amount_vega),
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        market_id=context["MarketID"],
        asset_id=vega_asset_id,
        percentage_reward="100",
    )

    transfer1.check_account_balance_from_events(
        event_type="Account",
        market_id=context["MarketID"],
        account_type=accTypeDict.get("Reward_MarketProposer")["Name"],
        balance="0",
        asset_id=context["AssetID"],
    )
    transfer1.transfer_cancel()
    transfer2.transfer_cancel()


@pytest.mark.full
@pytest.mark.trading_rewards
def test_reward_accounts_can_be_funded_at_a_later_epoch(context, check_epoch_30s):
    """
    0056-REWA-042
    Rationale
    Market goes above the threshold in trading value in an epoch before the reward account for the market for the reward
    type has any balance - proposer does receive reward even if account is funded at a later epoch.

    Setup
    Setup a market ETHUSDT settling in USDT.
    The value of marketCreationQuantumMultiple is 10^6 and quantum for USDT is 1.
    start trading in the market such that trading volume in USDT is less than 10^6

    During the epoch 2 let the traded value be greater than 10^6
    in Epoch 3 setup and fund multiple recurring reward account transfers using the market_proposer metric and USDT metric asset:
    Transfer 10000 $VEGA to ETHUSDT | market creation | $VEGA
    Transfer 20000 USDC to ETHUSDT | market creation | USDC

    Expectation
    At the end of epoch 3, a payout of 10000 VEGA and 20000 USDC is made for the market ETHUSDT to the creator's general
    account balance. The reward pool balance should be 0.
    """

    # Setup a market ETHUSDT settling in USDT.
    # The value of marketCreationQuantumMultiple is 10^6 and quantum for USDT is 1.
    astsMod.create_asset(context=context, asset_name="Rewards_AssetID", quantum=10**18)

    marketsTrading.traders(
        context=context,
        count=2,
        deposit=True,
        trader_type="late_rewards_trader",
        update_balance=True,
        asset_to_deposit="Rewards_AssetID",
        new_trader_set=True,
    )
    governMod.market(
        context=context,
        prefix="MarketID",
        create_new=True,
        asset_to_use="Rewards_AssetID",
    )
    governMod.param_change(context, keyChange="rewards.marketCreationQuantumMultiple", valChange="1000000")
    market_threshold = calculate_market_threshold_value(market_id=context["MarketID"])

    # start trading in the market such that trading volume in USDT is less than 10^6
    order_profile_dict = [
        {
            "market": context["MarketID"],
            "size": 995,
            "price": 1000,
            "side": "Buy",
            "trader": context["late_rewards_trader"][0],
            "tforce": "GTC",
        },
        {
            "market": context["MarketID"],
            "size": 995,
            "price": 1000,
            "side": "Sell",
            "trader": context["late_rewards_trader"][1],
            "tforce": "GTC",
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.market_check(context["MarketID"])
    passive_id = order_list[0][1]
    aggressive_id = order_list[1][1]
    marketsTrading.wait_for_trade(context["MarketID"], passive_id, aggressive_id, wait_time=60)

    utils.pause_until_new_epoch()
    logging.info("EPOCH 1")
    # wait for epoch 1 to end

    # Calculate cumulative volume of the market
    market_cumulative_trade_volume = get_market_cumulative_trade_volume(market_id=context["MarketID"])
    assert (
        market_cumulative_trade_volume < market_threshold
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume} < market threshold {market_threshold}"

    # During the epoch 2 let the traded value be greater than 10^6
    # Make another trade so that the marker cumulative trade value tips over the market threshold value
    order_profile_dict = [
        {
            "market": context["MarketID"],
            "size": 20,
            "price": 1000,
            "side": "Buy",
            "trader": context["late_rewards_trader"][0],
            "tforce": "GTC",
        },
        {
            "market": context["MarketID"],
            "size": 20,
            "price": 1000,
            "side": "Sell",
            "trader": context["late_rewards_trader"][1],
            "tforce": "GTC",
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

    marketsTrading.market_check(context["MarketID"])
    passive_id2 = order_list[0][1]
    aggressive_id2 = order_list[1][1]
    marketsTrading.wait_for_trade(context["MarketID"], passive_id, aggressive_id, wait_time=60)

    utils.pause_until_new_epoch()  # wait for epoch 2 to end
    logging.info("EPOCH 2")

    market_cumulative_trade_volume = get_market_cumulative_trade_volume(market_id=context["MarketID"])
    assert market_cumulative_trade_volume > market_threshold

    # Identify the accounts for the from and to accounts
    transfer1 = transferMod.Transfers()
    transfer2 = transferMod.Transfers()
    _, vega_asset_id = networkMod.return_VEGA_asset_details()
    # after epoch 2 is complete:
    # setup transfers
    transfer1.recurring = True
    transfer1.transfer_to_account = context["AssetID"]
    transfer1.transfer_market = context["MarketID"]
    transfer1.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]

    transfer2.recurring = True
    transfer2.transfer_to_account = context["AssetID"]
    transfer2.transfer_market = context["MarketID"]
    transfer2.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    # setup transfer VEGA
    transfer1.transfer_amount = 100
    transfer_amount1 = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=transfer1.transfer_amount)
    transfer1.transfer_asset = context["AssetID"]
    # setup transfer USDT
    transfer2.transfer_amount = 200
    transfer_amount_vega = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=transfer2.transfer_amount)
    transfer2.transfer_asset = vega_asset_id
    logging.info("EPOCH 3")
    utils.submit_transfers(
        transfers=[transfer1, transfer2],
        reward_market_lists=[[context["MarketID"]], [context["MarketID"]]],
    )

    utils.pause_until_new_epoch()  # wait for epoch 3 to end
    logging.info("EPOCH 4")

    # Ensure there are rewards payout
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount=str(transfer_amount1),
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        market_id=context["MarketID"],
        asset_id=context["AssetID"],
        percentage_reward="100",
    )

    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount=str(transfer_amount_vega),
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        market_id=context["MarketID"],
        asset_id=vega_asset_id,
        percentage_reward="100",
    )

    transfer1.check_account_balance_from_events(
        event_type="Account",
        market_id=context["MarketID"],
        account_type=accTypeDict.get("Reward_MarketProposer")["Name"],
        balance="0",
        asset_id=context["AssetID"],
    )
    transfer1.transfer_cancel()
    transfer2.transfer_cancel()


@pytest.mark.full
@pytest.mark.trading_rewards
def test_rewards_are_paid_to_different_parties_who_funded_them_from_eligible_markets(
    context, market, asset, check_epoch_30s
):
    """
    0056-REWA-044
    Rationale
    A market reward pool funded with the same asset by different parties should pay out to eligible markets as many
    times as there are parties, assuming threshold is reached.

    Setup
    Setup a market ETHUSDT settling in USDT.
    The value of marketCreationQuantumMultiple is 10^6 and quantum for USDT is 1.
    Setup and fund recurring reward account transfers using the market_proposer metric and USDT metric asset:
    Transfer 10000 $VEGA to ETHUSDT | market creation | $VEGA
    start trading in the market such that traded value for fee purposes in USDT is less than 10^6

    During the epoch 2 let the traded value be greater than 10^6
    Expectation
    At the end of epoch 2, 10000 VEGA rewards should be distributed to the proposer of the ETHUSDT market, bringing
    their general USDT balance to 10000. The reward account balance should be empty.  At the end of epoch 2, 10000 VEGA
    rewards should be distributed to the proposer of the ETHUSDT market, bringing their general USDT balance to 10000.
    The reward account balance should be empty.

    Then, at the end of epoch 3, the 10000 VEGA rewards should again be distributed to the proposer of ETHUSDT, bringing
    their general USDT balance to 20000.
    The reward account balance should again be empty
    During epoch 3, setup and fund multiple reward account for the market ETHUSDT with a different party:
    Transfer 10000 $VEGA to ETHUSDT | market creation | $VEGA

    Then, at the end of epoch 4, no further VEGA rewards should be distributed, the proposer of ETHUSDT's general USDT
    balance should stay at 20000. The reward account balance should still be empty, as there were no eligible markets so
    no transfer should occur.
    """
    astsMod.create_asset(context=context, asset_name="Rewards_AssetID", quantum=10**18)

    marketsTrading.traders(
        context=context,
        count=2,
        deposit=True,
        trader_type="late_rewards_trader",
        update_balance=True,
        asset_to_deposit="Rewards_AssetID",
        new_trader_set=True,
    )
    governMod.market(
        context=context,
        prefix="MarketID",
        create_new=True,
        asset_to_use="Rewards_AssetID",
    )
    governMod.param_change(context, keyChange="rewards.marketCreationQuantumMultiple", valChange="1000000")
    market_threshold = calculate_market_threshold_value(market_id=context["MarketID"])
    # setup recurring transfer to happen after epochs 2 and 3
    recurring_transfer_amnt = 100
    transfer = transferMod.Transfers(
        recurring=True,
        transfer_to_account=context["AssetID"],
        transfer_market=context["MarketID"],
        transfer_amount=recurring_transfer_amnt,
        transfer_asset=context["AssetID"],
    )
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    transfer_amount_scaled = astsMod.scale_to_asset_decimal_places(
        asset=context["AssetID"], amount=recurring_transfer_amnt
    )
    transfer.transfer_to_reward_account(reward_market_list=[context["MarketID"]])
    logging.info("EPOCH 1")
    # start trading in the market such that trading volume in USDT is less than 10^6
    order_profile_dict = [
        {
            "market": context["MarketID"],
            "size": 995,
            "price": 1000,
            "side": "Buy",
            "trader": context["late_rewards_trader"][0],
            "tforce": "GTC",
        },
        {
            "market": context["MarketID"],
            "size": 995,
            "price": 1000,
            "side": "Sell",
            "trader": context["late_rewards_trader"][1],
            "tforce": "GTC",
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.market_check(context["MarketID"])
    passive_id = order_list[0][1]
    aggressive_id = order_list[1][1]
    marketsTrading.wait_for_trade(context["MarketID"], passive_id, aggressive_id, wait_time=60)
    # wait for epoch 1 to end
    utils.pause_until_new_epoch()
    logging.info("EPOCH 2")
    # Calculate cumulative volume of the market
    market_cumulative_trade_volume = get_market_cumulative_trade_volume(market_id=context["MarketID"])
    assert (
        market_cumulative_trade_volume < market_threshold
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume} < market threshold {market_threshold}"
    # During the epoch 2 let the traded value be greater than 10^6
    # Make another trade so that the marker cumulative trade value tips over the market threshold value
    order_profile_dict = [
        {
            "market": context["MarketID"],
            "size": 20,
            "price": 1000,
            "side": "Buy",
            "trader": context["late_rewards_trader"][0],
            "tforce": "GTC",
        },
        {
            "market": context["MarketID"],
            "size": 20,
            "price": 1000,
            "side": "Sell",
            "trader": context["late_rewards_trader"][1],
            "tforce": "GTC",
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.market_check(context["MarketID"])
    passive_id2 = order_list[0][1]
    aggressive_id2 = order_list[1][1]
    marketsTrading.wait_for_trade(context["MarketID"], passive_id2, aggressive_id2, wait_time=60)
    utils.pause_until_new_epoch()
    logging.info("EPOCH 3")

    # Calculate cumulative volume of the market and make sure it is above threshold
    market_cumulative_trade_volume = get_market_cumulative_trade_volume(market_id=context["MarketID"])
    assert (
        market_cumulative_trade_volume > market_threshold
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume} > market threshold {market_threshold}"

    # Ensure there are rewards payout
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount=str(transfer_amount_scaled),
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        market_id=context["MarketID"],
        asset_id=context["AssetID"],
        percentage_reward="100",
    )

    transfer.check_account_balance_from_events(
        event_type="Account",
        market_id=context["MarketID"],
        account_type=accTypeDict.get("Reward_MarketProposer")["Name"],
        balance="0",
        asset_id=context["AssetID"],
    )
    utils.pause_until_new_epoch()
    logging.info("EPOCH 4")
    # Ensure there are rewards payout
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount=str(transfer_amount_scaled),
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        market_id=context["MarketID"],
        asset_id=context["AssetID"],
        percentage_reward="100",
    )

    transfer.check_account_balance_from_events(
        event_type="Account",
        market_id=context["MarketID"],
        account_type=accTypeDict.get("Reward_MarketProposer")["Name"],
        balance="0",
        asset_id=context["AssetID"],
    )
    transfer.transfer_cancel()


@pytest.mark.full
@pytest.mark.trading_rewards
def test_simultaneous_multiple_rewards_from_several_reward_pools_with_different_payout_assets(context, check_epoch_30s):
    """
    0056-REWA-045
    Rationale
    A market should be able to be rewarded multiple times if several reward pools are created with different payout assets.

    Setup
    Setup a market ETHUSDT settling in USDT.
    The value of marketCreationQuantumMultiple is 10^6 and quantum for USDT is 1.

    Setup and fund multiple recurring reward account transfers using the market_proposer metric and USDT metric asset:
    10000 $VEGA to ETHUSDT | market creation | $VEGA
    20000 USDC to all | market creation | USDC
    start trading in the market for one epoch such that traded value for fee purposes in USDT is less than 10^6
    During epoch 2 let the traded value be greater than 10^6

    Expectation
    At the end of epoch 1 no transfers should be made and all rewards accounts should remain at 0
    At the end of epoch 2
    the creator of ETHUSDT should receive both 10000 VEGA and 20000 USDC into their general account. The reward pool
    balance should be 0.
    """
    astsMod.create_asset(context=context, asset_name="Rewards_AssetID", quantum=10**18)

    marketsTrading.traders(
        context=context,
        count=2,
        deposit=True,
        trader_type="rewards_trader45",
        update_balance=True,
        asset_to_deposit="Rewards_AssetID",
        new_trader_set=True,
    )
    governMod.market(
        context=context,
        prefix="MarketID",
        create_new=True,
        asset_to_use="Rewards_AssetID",
    )
    governMod.param_change(context, keyChange="rewards.marketCreationQuantumMultiple", valChange="1000000")
    market_threshold = calculate_market_threshold_value(market_id=context["MarketID"])

    # Identify the accounts for the from and to accounts
    transfer1 = transferMod.Transfers()
    transfer2 = transferMod.Transfers()
    _, vega_asset_id = networkMod.return_VEGA_asset_details()
    # setup transfers
    transfer1.recurring = True
    transfer1.transfer_to_account = context["AssetID"]
    transfer1.transfer_market = context["MarketID"]
    transfer1.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]

    transfer2.recurring = True
    transfer2.transfer_to_account = context["AssetID"]
    transfer2.transfer_market = context["MarketID"]
    transfer2.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    # setup transfer VEGA
    transfer1.transfer_amount = 100
    transfer_amount1 = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=transfer1.transfer_amount)
    transfer1.transfer_asset = context["AssetID"]
    # setup transfer USDT
    transfer2.transfer_amount = 200
    transfer_amount_vega = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=transfer2.transfer_amount)
    transfer2.transfer_asset = vega_asset_id
    utils.submit_transfers(
        transfers=[transfer1, transfer2],
        reward_market_lists=[[context["MarketID"]], [context["MarketID"]]],
    )
    logging.info("EPOCH 1")

    # start trading in the market such that trading volume in USDT is less than 10^6
    order_profile_dict = [
        {
            "market": context["MarketID"],
            "size": 995,
            "price": 1000,
            "side": "Buy",
            "trader": context["rewards_trader45"][0],
            "tforce": "GTC",
        },
        {
            "market": context["MarketID"],
            "size": 995,
            "price": 1000,
            "side": "Sell",
            "trader": context["rewards_trader45"][1],
            "tforce": "GTC",
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.market_check(context["MarketID"])
    passive_id = order_list[0][1]
    aggressive_id = order_list[1][1]
    marketsTrading.wait_for_trade(context["MarketID"], passive_id, aggressive_id, wait_time=60)
    utils.pause_until_new_epoch()

    logging.info("EPOCH 2")
    # Calculate cumulative volume of the market
    market_cumulative_trade_volume = get_market_cumulative_trade_volume(market_id=context["MarketID"])
    assert (
        market_cumulative_trade_volume < market_threshold
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume} < market threshold {market_threshold}"

    # During the epoch 2 let the traded value be greater than 10^6
    # Make another trade so that the marker cumulative trade value tips over the market threshold value
    order_profile_dict = [
        {
            "market": context["MarketID"],
            "size": 20,
            "price": 1000,
            "side": "Buy",
            "trader": context["rewards_trader45"][0],
            "tforce": "GTC",
        },
        {
            "market": context["MarketID"],
            "size": 20,
            "price": 1000,
            "side": "Sell",
            "trader": context["rewards_trader45"][1],
            "tforce": "GTC",
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.market_check(context["MarketID"])
    passive_id2 = order_list[0][1]
    aggressive_id2 = order_list[1][1]
    marketsTrading.wait_for_trade(context["MarketID"], passive_id2, aggressive_id2, wait_time=60)

    utils.pause_until_new_epoch()  # wait for epoch 2 to end
    logging.info("EPOCH 3")
    market_cumulative_trade_volume = get_market_cumulative_trade_volume(market_id=context["MarketID"])
    assert market_cumulative_trade_volume > market_threshold

    # Ensure there are rewards payout
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount=str(transfer_amount1),
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        market_id=context["MarketID"],
        asset_id=context["AssetID"],
        percentage_reward="100",
    )

    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount=str(transfer_amount_vega),
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        market_id=context["MarketID"],
        asset_id=vega_asset_id,
        percentage_reward="100",
    )

    transfer1.check_account_balance_from_events(
        event_type="Account",
        market_id=context["MarketID"],
        account_type=accTypeDict.get("Reward_MarketProposer")["Name"],
        balance="0",
        asset_id=context["AssetID"],
    )
    transfer1.transfer_cancel()
    transfer2.transfer_cancel()


@pytest.mark.full
@pytest.mark.trading_rewards
def test_reward_accounts_cannot_be_topped_up_with_one_off_transfers(context, check_epoch_30s):
    """
    0056-REWA-049
    The following account types require metric-based distribution. As a one-off transfer cannot specify how it is
    rewarded, one-off transfers to metric-based reward pools must be rejected. A one-off transfer from a user to any of
    the following account types is rejected. No assets are transferred:

    ACCOUNT_TYPE_REWARD_LP_RECEIVED_FEES,
    ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES,
    ACCOUNT_TYPE_REWARD_TAKER_PAID_FEES,
    ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS
    """

    metric_based_reward_pools = [
        "Reward_LPFees",
        "Reward_MakerReceivedFees",
        "Reward_MakerPaidFees",
        "Reward_MarketProposer",
    ]

    # one-off transfers to metric-based reward pools must be rejected

    for pool in metric_based_reward_pools:
        rejected_transfer = transferMod.Transfers(
            transfer_to_account=context["AssetID"],
            recurring=False,
            transfer_amount=100,
            transfer_asset=context["AssetID"],
        )
        rejected_transfer.transfer_to_account_type = accTypeDict.get(pool)["Name"]
        failed = rejected_transfer.transfer_oneoff(confirm=False)
        assert (
            "transfers to metric-based reward accounts must be recurring transfers that specify a distribution metric"
            in failed
        )


@pytest.mark.full
@pytest.mark.trading_rewards
def test_rewards_are_not_paid_if_no_eligible_party(context, check_epoch_30s):
    """
    0057-TRAN-057
    A user's recurring transfer to a reward account does not occur if there are no parties eligible for a reward in the
    current epoch

    I set up a market ETHUSDT settling in USDT.
    The value of marketCreationQuantumMultiple is 10^6 and quantum for USDT is 1.
    I specify a start and no end epoch, and a factor of 1 to a reward account ETHUSDT | market creation | $VEGA

    In the first epoch no trading occurs and nothing is transferred to the reward account at the end of the epoch

    In the second epoch, 2 * 10^6 trading occurs, and at the end of the epoch the transfer to the reward account occurs

    At the end of the third epoch, no transfer occurs
    """
    astsMod.create_asset(context=context, asset_name="Rewards_AssetID", quantum=10**18)

    marketsTrading.traders(
        context=context,
        count=2,
        deposit=True,
        trader_type="rewards_trader",
        update_balance=True,
        asset_to_deposit="Rewards_AssetID",
        new_trader_set=True,
    )
    governMod.market(
        context=context,
        prefix="MarketID",
        create_new=True,
        asset_to_use="Rewards_AssetID",
    )
    governMod.param_change(context, keyChange="rewards.marketCreationQuantumMultiple", valChange="1000000")
    market_threshold = calculate_market_threshold_value(market_id=context["MarketID"])

    # setup recurring transfer to happen after epoch 2
    recurring_transfer_amnt = 10
    transfer = transferMod.Transfers(
        recurring=True,
        transfer_to_account=context["AssetID"],
        transfer_market=context["MarketID"],
        transfer_amount=recurring_transfer_amnt,
        transfer_asset=context["AssetID"],
    )
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    transfer_amount_scaled = astsMod.scale_to_asset_decimal_places(
        asset=context["AssetID"], amount=recurring_transfer_amnt
    )
    transfer.transfer_to_reward_account(reward_market_list=[context["MarketID"]])
    logging.info("EPOCH 1")
    # start trading in the market such that trading volume in USDT is less than 10^6
    order_profile_dict = [
        {
            "market": context["MarketID"],
            "size": 995,
            "price": 1000,
            "side": "Buy",
            "trader": context["rewards_trader"][0],
            "tforce": "GTC",
        },
        {
            "market": context["MarketID"],
            "size": 995,
            "price": 1000,
            "side": "Sell",
            "trader": context["rewards_trader"][1],
            "tforce": "GTC",
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.market_check(context["MarketID"])
    passive_id = order_list[0][1]
    aggressive_id = order_list[1][1]
    marketsTrading.wait_for_trade(context["MarketID"], passive_id, aggressive_id, wait_time=60)
    # wait for epoch 1 to end
    utils.pause_until_new_epoch()
    logging.info("EPOCH 2")
    # Ensure there are no rewards payout
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount=str(transfer_amount_scaled),
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        market_id=context["MarketID"],
        asset_id=context["AssetID"],
        percentage_reward="100",
        expected_events=0,
    )
    # Calculate cumulative volume of the market
    market_cumulative_trade_volume = get_market_cumulative_trade_volume(market_id=context["MarketID"])
    assert (
        market_cumulative_trade_volume < market_threshold
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume} < market threshold {market_threshold}"
    # During the epoch 2 let the traded value be greater than 10^6
    # Make another trade so that the marker cumulative trade value is twice the market threshold value
    order_profile_dict = [
        {
            "market": context["MarketID"],
            "size": 1005,
            "price": 1000,
            "side": "Buy",
            "trader": context["rewards_trader"][0],
            "tforce": "GTC",
        },
        {
            "market": context["MarketID"],
            "size": 1005,
            "price": 1000,
            "side": "Sell",
            "trader": context["rewards_trader"][1],
            "tforce": "GTC",
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.market_check(context["MarketID"])
    passive_id2 = order_list[0][1]
    aggressive_id2 = order_list[1][1]
    marketsTrading.wait_for_trade(context["MarketID"], passive_id2, aggressive_id2, wait_time=60)
    utils.pause_until_new_epoch()
    logging.info("EPOCH 3")

    # Calculate cumulative volume of the market and make sure it is above threshold
    market_cumulative_trade_volume = get_market_cumulative_trade_volume(market_id=context["MarketID"])
    assert (
        market_cumulative_trade_volume > market_threshold
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume} > market threshold {market_threshold}"

    # Ensure there are rewards payout
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount=str(transfer_amount_scaled),
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        market_id=context["MarketID"],
        asset_id=context["AssetID"],
        percentage_reward="100",
        expected_events=1,
    )

    transfer.check_account_balance_from_events(
        event_type="Account",
        market_id=context["MarketID"],
        account_type=accTypeDict.get("Reward_MarketProposer")["Name"],
        balance="0",
        asset_id=context["AssetID"],
    )
    utils.pause_until_new_epoch()
    logging.info("EPOCH 4")

    # Ensure there are no new rewards payout events
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount=str(transfer_amount_scaled),
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        market_id=context["MarketID"],
        asset_id=context["AssetID"],
        percentage_reward="100",
        expected_events=1,
    )

    transfer.check_account_balance_from_events(
        event_type="Account",
        market_id=context["MarketID"],
        account_type=accTypeDict.get("Reward_MarketProposer")["Name"],
        balance="0",
        asset_id=context["AssetID"],
    )
    transfer.transfer_cancel()


@pytest.mark.full
@pytest.mark.trading_rewards
@pytest.mark.transfers
def test_transfer_rejected(context, check_epoch_30s):
    """
    0057-TRAN-058
    A recurring transfer to a non-000000000...0, and an account type that a party cannot have, must be rejected
    """
    invalid_account_number = (
        "INVALID_ACCOUNT_NUMBER"  # set this to non 0x64 value and make sure transfer doesn't happen
    )
    astsMod.create_asset(context=context, asset_name="Rewards_AssetID", quantum=10**18)
    marketsTrading.traders(
        context=context,
        count=2,
        deposit=True,
        trader_type="rewards_trader",
        update_balance=True,
        asset_to_deposit="Rewards_AssetID",
        new_trader_set=True,
    )
    governMod.market(
        context=context,
        prefix="rejectMarketID",
        create_new=True,
        asset_to_use="Rewards_AssetID",
    )
    governMod.param_change(context, keyChange="rewards.marketCreationQuantumMultiple", valChange="1000000")
    market_threshold = calculate_market_threshold_value(market_id=context["rejectMarketID"])

    logging.info("EPOCH 1")
    # start trading in the market such that trading volume in USDT is more than 10^6
    order_profile_dict = [
        {
            "market": context["rejectMarketID"],
            "size": 1005,
            "price": 1000,
            "side": "Buy",
            "trader": context["rewards_trader"][0],
            "tforce": "GTC",
        },
        {
            "market": context["rejectMarketID"],
            "size": 1005,
            "price": 1000,
            "side": "Sell",
            "trader": context["rewards_trader"][1],
            "tforce": "GTC",
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.market_check(context["rejectMarketID"])
    passive_id = order_list[0][1]
    aggressive_id = order_list[1][1]
    marketsTrading.wait_for_trade(context["rejectMarketID"], passive_id, aggressive_id, wait_time=60)
    # wait for epoch 1 to end
    utils.pause_until_new_epoch()
    market_cumulative_trade_volume = get_market_cumulative_trade_volume(market_id=context["rejectMarketID"])
    assert market_cumulative_trade_volume > market_threshold
    logging.info("EPOCH 2")

    # setup recurring transfer to happen after epoch 2
    recurring_transfer_amnt = 10
    transfer = transferMod.Transfers(
        recurring=True,
        transfer_to_account=invalid_account_number,
        transfer_market=context["rejectMarketID"],
        transfer_amount=recurring_transfer_amnt,
        transfer_asset=context["AssetID"],
    )
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    transfer_amount_scaled = astsMod.scale_to_asset_decimal_places(
        asset=context["AssetID"], amount=recurring_transfer_amnt
    )
    transfer.transfer_to_reward_account(reward_market_list=[context["rejectMarketID"]], failure_expected=True)

    # check no events emitted for a proposer reward
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards",
        party_id=context["valid_proposer"][0][1],
        amount=str(transfer_amount_scaled),
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        market_id=context["rejectMarketID"],
        asset_id=context["AssetID"],
        percentage_reward=str(recurring_transfer_amnt),
        expected_events=0,
    )
    # check reward balance is 0
    transfer.check_account_balance_from_events(
        event_type="Account",
        market_id=context["rejectMarketID"],
        account_type=accTypeDict.get("Reward_MarketProposer")["Name"],
        balance="0",
        asset_id=context["AssetID"],
    )


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2532")
@pytest.mark.full
@pytest.mark.trading_rewards
def test_rewards_multiple_markets_eligible_one_already_paid(context, check_epoch_30s):
    """
    0056-REWA-046
    Rationale
    A market reward pool funded with the same asset by the sitame party with different market scopes should pay to all markets even if already paid

    Setup
    Setup a market ETHUSDT settling in USDT.
    Setup a market BTCDAI settling in DAI with a different proposing party.
    The value of marketCreationQuantumMultiple is 10^6 and quantum for both USDT and DAI is 1.
    Setup and fund recurring reward account transfers using the market_proposer metric and blank metric asset:
    Transfer 10000 $VEGA to ETHUSDT | market creation | $VEGA
    start trading in the market such that traded value for fee purposes in USDT is less than 10^6
    During epoch 2 let the traded value on ETHUSDT and BTCDAI be greater than 10^6
    During epoch 3, setup and fund recurring reward account transfers using the market_proposer metric and blank metric asset:
    Transfer 10000 $VEGA to all | market creation | $VEGA

    Expectation
    At the end of epoch 2, 10000 VEGA rewards should be distributed to only the ETHUSDT creator. The general account balance of the ETHUSDT creator
    should be 10000. The general account balance of the BTCDAI creator should be 0. The reward pool balance should be 0. At the end of epoch 3,
    10000 VEGA should be split between the BTCDAI creator and the ETHUSDT creator. The general account balance of the ETHUSDT creator should be 15000.
    The general account balance of the BTCDAI creator should be 5000. The reward pool balance should be 0.
    """

    # Setup
    governMod.param_change(context, keyChange="rewards.marketCreationQuantumMultiple", valChange="100000")
    _, vega_asset_id = networkMod.return_VEGA_asset_details()
    astsMod.create_asset(context=context, asset_name="USDT", quantum=10**18)
    astsMod.create_asset(context=context, asset_name="DAI", quantum=10**18)
    stakeholder_profile = (
        "market_proposer",
        2,
        int(networkMod.token_threshold(type="Market")),
    )
    proposers = [
        r[0]
        for r in networkMod.stakeholders(context, force_new=True, stakeholder_type=stakeholder_profile, deposit=False)
    ]

    marketsTrading.traders(
        context=context,
        count=2,
        deposit=True,
        trader_type="usdt_trader",
        asset_to_deposit="USDT",
        new_trader_set=True,
    )
    marketsTrading.traders(
        context=context,
        count=2,
        deposit=True,
        trader_type="dai_trader",
        asset_to_deposit="DAI",
        new_trader_set=True,
    )
    markets_lp_provider = marketsTrading.traders(
        context=context,
        deposit=False,
        trader_type="markets_lp_provider",
        new_trader_set=True,
    )[0]
    market1_creator = proposers[0]

    _market1 = governMod.Market(
        context,
        market1_creator,
        sla_provider=markets_lp_provider,
        assetId=context["USDT"],
    )
    _market1.propose(market1_creator)
    ordersMod.reset_market(context, _market1.id, asset_to_use="USDT")

    market2_creator = proposers[1]
    _market2 = governMod.Market(
        context,
        market2_creator,
        sla_provider=markets_lp_provider,
        assetId=context["DAI"],
    )
    _market2.propose(market2_creator)
    ordersMod.reset_market(context, _market2.id, asset_to_use="DAI")

    market_threshold1 = calculate_market_threshold_value(market_id=_market1.id)
    market_threshold2 = calculate_market_threshold_value(market_id=_market2.id)

    market1_creator_epoch1 = accountsMod.get_balances([market1_creator], asset=vega_asset_id)[0]
    market2_creator_epoch1 = accountsMod.get_balances([market2_creator], asset=vega_asset_id)[0]

    #######################################
    # EPOCH 1
    #######################################
    utils.pause_until_new_epoch()
    logging.info("EPOCH 1")
    epoch1 = networkMod.getEpochData().epoch.seq

    # Setup and fund recurring reward account transfers using the market_proposer metric and blank metric asset:
    # Transfer 10000 $VEGA to ETHUSDT | market creation | $VEGA
    # start next epoch
    transfer_scaled = astsMod.scale_to_asset_decimal_places(override_asset_precision=18, amount=12)
    transfer = transferMod.Transfers(
        recurring=True,
        transfer_to_account=vega_asset_id,
        transfer_market=_market1.id,
        transfer_amount=12,
        transfer_asset=vega_asset_id,
        transfer_to_account_type="Reward_MarketProposer",
        transfer_submitter=context["transfer_submitter"],
    )
    transfer.transfer_to_reward_account(reward_market_list=[_market1.id], asset_for_metric="")

    # start trading in the market such that trading volume in USDT is less than 10^6
    order_profile_dict = [
        {
            "market": _market1.id,
            "size": 1,
            "price": 1000,
            "side": "Buy",
            "trader": context["usdt_trader"][0],
            "tforce": "GTC",
        },
        {
            "market": _market1.id,
            "size": 1,
            "price": 1000,
            "side": "Sell",
            "trader": context["usdt_trader"][1],
            "tforce": "GTC",
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.GetTradesForMarket(_market1.id, wait=10, expected_count=2)

    market_trades1 = marketsTrading.get_trade_for_orders(orders=order_list)
    # Calculate cumulative volume of the market
    market_cumulative_trade_volume1 = get_market_cumulative_trade_volume(market_id=_market1.id)
    assert (
        market_cumulative_trade_volume1 < market_threshold1
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume1} < market threshold {market_threshold1}"

    #######################################
    # EPOCH 2
    #######################################

    utils.pause_until_new_epoch()
    logging.info("EPOCH 2")
    epoch2 = networkMod.getEpochData().epoch.seq
    assert epoch2 == epoch1 + 1

    # verify infra fee rewards for last epoch trading
    rewardMod.verify_validator_staking_pos_rewards(
        epoch1,
        transfer_asset=[],
        transfer_amnt=[],
        markets=[],
        trades=market_trades1,
        already_scaled=False,
    )

    # During epoch 2 let the traded value on ETHUSDT and BTCDAI be greater than 10^6
    # Make another trade so that the marker cumulative trade value tips over the market threshold values on both markets
    order_profile_dict = [
        {
            "market": _market1.id,
            "size": 1005,
            "price": 1000,
            "side": "Buy",
            "trader": context["usdt_trader"][0],
            "tforce": "GTC",
        },
        {
            "market": _market1.id,
            "size": 1005,
            "price": 1000,
            "side": "Sell",
            "trader": context["usdt_trader"][1],
            "tforce": "GTC",
        },
        {
            "market": _market2.id,
            "size": 1005,
            "price": 1000,
            "side": "Buy",
            "trader": context["dai_trader"][0],
            "tforce": "GTC",
        },
        {
            "market": _market2.id,
            "size": 1005,
            "price": 1000,
            "side": "Sell",
            "trader": context["dai_trader"][1],
            "tforce": "GTC",
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    passive_id2 = order_list[0][1]
    aggressive_id2 = order_list[1][1]
    marketsTrading.wait_for_trade(_market1.id, passive_id2, aggressive_id2, wait_time=10)
    passive_id2_2 = order_list[2][1]
    aggressive_id2_2 = order_list[3][1]
    marketsTrading.wait_for_trade(_market2.id, passive_id2_2, aggressive_id2_2, wait_time=10)

    market_cumulative_trade_volume1 = get_market_cumulative_trade_volume(market_id=_market1.id)
    assert (
        market_cumulative_trade_volume1 > market_threshold1
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume1} > market threshold {market_threshold1}"
    market_cumulative_trade_volume2 = get_market_cumulative_trade_volume(market_id=_market2.id)
    assert (
        market_cumulative_trade_volume2 > market_threshold2
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume2} > market threshold {market_threshold2}"

    #######################################
    # EPOCH 3
    #######################################
    utils.pause_until_new_epoch()
    logging.info("EPOCH 3")
    epoch3 = networkMod.getEpochData().epoch.seq
    assert epoch3 == epoch2 + 1

    # At the end of epoch 2, 10000 VEGA rewards should be distributed to only the ETHUSDT creator.
    # The general account balance of the ETHUSDT creator should be 10000
    # The general account balance of the BTCDAI creator should be 0.
    # The reward pool balance should be 0
    current_balance = rewardMod.get_api_asset_reward_pool(asset_id=vega_asset_id)
    market1_creator_bals_epoch2 = accountsMod.wait_for_balance_not(
        market1_creator_epoch1, market1_creator, asset=vega_asset_id, wait=10
    )
    market2_creator_bals_epoch2 = accountsMod.get_balances([market2_creator], asset=vega_asset_id)[0]

    assert current_balance == 0
    assert int(market1_creator_bals_epoch2) == int(transfer_scaled)
    assert int(market2_creator_bals_epoch2) == 0

    save_market1_balance = int(market1_creator_bals_epoch2)
    # only provide orders for prev epoch to establish reward payments
    market_trades1 = marketsTrading.get_trade_for_orders(orders=order_list)
    rewardMod.verify_validator_staking_pos_rewards(
        epoch2,
        transfer_asset=[vega_asset_id],
        transfer_amnt=[transfer_scaled],
        trades=market_trades1,
        markets=[_market1.id],
    )

    # Ensure ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS rewards are not paid out for market1 party
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards", party_id=_market2.id, expected_events=0, max_wait=5
    )

    # During epoch 3, setup and fund recurring reward account transfers using the market_proposer metric and blank metric asset:
    # Transfer 10000 $VEGA to all | market creation | $VEGA
    # forced to use test markets for market list to avoid distributing payments to out of scope markets
    transfer_scaled = astsMod.scale_to_asset_decimal_places(override_asset_precision=18, amount=50)
    transfer = transferMod.Transfers(
        recurring=True,
        transfer_to_account=vega_asset_id,
        transfer_amount=50,
        transfer_asset=vega_asset_id,
        transfer_to_account_type="Reward_MarketProposer",
        transfer_submitter=context["transfer_submitter"],
    )
    transfer.transfer_to_reward_account(reward_market_list=[_market1.id, _market2.id], asset_for_metric="")

    #######################################
    # EPOCH 4
    #######################################
    utils.pause_until_new_epoch()
    logging.info("EPOCH 4")
    epoch4 = networkMod.getEpochData().epoch.seq
    assert epoch4 == epoch3 + 1

    # At the end of epoch 3, 10000 VEGA should be split between the BTCDAI creator and the ETHUSDT creator.
    # The general account balance of the ETHUSDT creator should be 15000.
    # The general account balance of the BTCDAI creator should be 5000.
    # The reward pool balance should be 0.

    current_balance = rewardMod.get_api_asset_reward_pool(asset_id=vega_asset_id)
    market1_creator_bals_epoch4 = accountsMod.wait_for_balance_not(
        market1_creator_bals_epoch2, market1_creator, asset=vega_asset_id, wait=10
    )
    market2_creator_bals_epoch4 = accountsMod.wait_for_balance_not(
        market2_creator_bals_epoch2, market2_creator, asset=vega_asset_id, wait=10
    )

    assert current_balance == 0
    assert int(market1_creator_bals_epoch4) == (int(transfer_scaled) / 2) + save_market1_balance
    assert int(market2_creator_bals_epoch4) == int(transfer_scaled) / 2

    rewardMod.verify_validator_staking_pos_rewards(
        epoch3,
        transfer_asset=[vega_asset_id],
        transfer_amnt=[transfer_scaled],
        markets=[_market1.id, _market2.id],
    )
    transfer.transfer_cancel()


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2532")
@pytest.mark.full
@pytest.mark.trading_rewards
def test_rewards_multiple_markets_eligible_one_already_paid_specified_asset(context, check_epoch_30s):
    """
    0056-REWA-047
    Rationale
    A market reward pool funded with the same asset by the same party with different market scopes should pay to all markets even if already paid
    Setup
    Setup a market ETHUSDT settling in USDT.
    Setup a market BTCUSDT settling in USDT using a different proposing party.
    The value of marketCreationQuantumMultiple is 10^6 and quantum for USDTis 1.
    Setup and fund recurring reward account transfers for the market ETHUSDT, specifying USDT markets for the metric asset:
    Transfer 10000 $VEGA to ETHUSDT | market creation | $VEGA
    start trading in the market such that traded value for fee purposes in USDT is less than 10^6
    During epoch 2 let the traded value on ETHUSDT and BTCUSDT be greater than 10^6
    During epoch 3, setup and fund recurring reward account for all markets, leaving a blank metric asset, with the same party:
    Transfer 10000 $VEGA to all | market creation | $VEGA
    Expectation
    At the end of epoch 2 the full 10000 VEGA rewards should be distributed to only the ETHUSDT creator.
    At the end of epoch 3 the full 10000 VEGA rewards should be distributed to the BTCUSDT creator.

    At the end of epoch 2, 10000 VEGA rewards should be distributed to only the ETHUSDT creator.
    The general account balance of the ETHUSDT creator should be 10000. The general account balance of the BTCUSDT creator should be 0.
    The reward pool balance should be 0.

    At the end of epoch 3, 10000 VEGA should be distributed split between the BTCUSDT creator and the ETHUSDT creator.
    The general account balance of the ETHUSDT creator should be 15000. The general account balance of the BTCUSDT creator should be 5000.
    The reward pool balance should be 0.
    """
    governMod.param_change(context, keyChange="rewards.marketCreationQuantumMultiple", valChange="100000")
    _, vega_asset_id = networkMod.return_VEGA_asset_details()
    astsMod.create_asset(context=context, asset_name="USDT", quantum=10**18)
    astsMod.create_asset(context=context, asset_name="DAI", quantum=10**18)
    stakeholder_profile = (
        "market_proposer",
        2,
        int(networkMod.token_threshold(type="Market")),
    )
    proposers = [
        r[0]
        for r in networkMod.stakeholders(context, force_new=True, stakeholder_type=stakeholder_profile, deposit=False)
    ]

    marketsTrading.traders(
        context=context,
        count=2,
        deposit=True,
        trader_type="usdt_trader",
        asset_to_deposit="USDT",
        new_trader_set=True,
    )
    marketsTrading.traders(
        context=context,
        count=2,
        deposit=True,
        trader_type="dai_trader",
        asset_to_deposit="DAI",
        new_trader_set=True,
    )
    markets_lp_provider = marketsTrading.traders(
        context=context,
        deposit=False,
        trader_type="markets_lp_provider",
        new_trader_set=False,
    )[0]
    market1_creator = proposers[0]
    _market1 = governMod.Market(
        context,
        market1_creator,
        sla_provider=markets_lp_provider,
        assetId=context["USDT"],
    )
    _market1.propose(market1_creator)
    ordersMod.reset_market(context, _market1.id, asset_to_use="USDT")

    market2_creator = proposers[1]
    _market2 = governMod.Market(
        context,
        market2_creator,
        sla_provider=markets_lp_provider,
        assetId=context["DAI"],
    )
    _market2.propose(market2_creator)
    ordersMod.reset_market(context, _market2.id, asset_to_use="DAI")

    market_threshold1 = calculate_market_threshold_value(market_id=_market1.id)
    market_threshold2 = calculate_market_threshold_value(market_id=_market2.id)

    #######################################
    # EPOCH 1
    #######################################
    utils.pause_until_new_epoch()
    logging.info("EPOCH 1")
    epoch1 = networkMod.getEpochData().epoch.seq

    # Setup and fund recurring reward account transfers using the market_proposer metric and blank metric asset:
    # Transfer 10000 $VEGA to ETHUSDT | market creation | $VEGA
    # start next epoch
    transfer_scaled = astsMod.scale_to_asset_decimal_places(override_asset_precision=18, amount=12)
    transfer = transferMod.Transfers(
        recurring=True,
        transfer_to_account=vega_asset_id,
        transfer_market=_market1.id,
        transfer_amount=12,
        transfer_asset=vega_asset_id,
        transfer_to_account_type="Reward_MarketProposer",
        transfer_submitter=context["transfer_submitter"],
    )
    transfer.transfer_to_reward_account(reward_market_list=[_market1.id], asset_for_metric="")

    # start trading in the market such that trading volume in USDT is less than 10^6
    order_profile_dict = [
        {
            "market": _market1.id,
            "size": 1,
            "price": 1000,
            "side": "Buy",
            "trader": context["usdt_trader"][0],
            "tforce": "GTC",
            "confirm_order": True,
        },
        {
            "market": _market1.id,
            "size": 1,
            "price": 1000,
            "side": "Sell",
            "trader": context["usdt_trader"][1],
            "tforce": "GTC",
            "confirm_order": True,
        },
    ]

    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.GetTradesForMarket(_market1.id, wait=10, expected_count=2)

    market_trades1 = marketsTrading.get_trade_for_orders(orders=order_list)
    # Calculate cumulative volume of the market
    market_cumulative_trade_volume1 = get_market_cumulative_trade_volume(market_id=_market1.id)
    assert (
        market_cumulative_trade_volume1 < market_threshold1
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume1} < market threshold {market_threshold1}"

    #######################################
    # EPOCH 2
    #######################################

    utils.pause_until_new_epoch()
    logging.info("EPOCH 2")
    epoch2 = networkMod.getEpochData().epoch.seq
    assert epoch2 == epoch1 + 1

    # verify infra fee rewards for last epoch trading

    rewardMod.verify_validator_staking_pos_rewards(
        epoch1,
        transfer_asset=[],
        transfer_amnt=[],
        markets=[],
        trades=market_trades1,
        already_scaled=False,
    )

    # During epoch 2 let the traded value on ETHUSDT and BTCDAI be greater than 10^6
    # Make another trade so that the marker cumulative trade value tips over the market threshold values on both markets
    order_profile_dict = [
        {
            "market": _market1.id,
            "size": 1005,
            "price": 1000,
            "side": "Buy",
            "trader": context["usdt_trader"][0],
            "tforce": "GTC",
            "confirm_order": True,
        },
        {
            "market": _market1.id,
            "size": 1005,
            "price": 1000,
            "side": "Sell",
            "trader": context["usdt_trader"][1],
            "tforce": "GTC",
            "confirm_order": True,
        },
        {
            "market": _market2.id,
            "size": 1005,
            "price": 1000,
            "side": "Buy",
            "trader": context["dai_trader"][0],
            "tforce": "GTC",
            "confirm_order": True,
        },
        {
            "market": _market2.id,
            "size": 1005,
            "price": 1000,
            "side": "Sell",
            "trader": context["dai_trader"][1],
            "tforce": "GTC",
            "confirm_order": True,
        },
    ]
    # During epoch 2 let the traded value on ETHUSDT and BTCDAI be greater than 10^6
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.GetTradesForMarket(_market1.id, wait=10, expected_count=3)
    marketsTrading.GetTradesForMarket(_market2.id, wait=10, expected_count=2)
    market_trades1 = marketsTrading.get_trade_for_orders(orders=order_list)

    market_cumulative_trade_volume1 = get_market_cumulative_trade_volume(market_id=_market1.id)
    assert (
        market_cumulative_trade_volume1 > market_threshold1
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume1} > market threshold {market_threshold1}"
    market_cumulative_trade_volume2 = get_market_cumulative_trade_volume(market_id=_market2.id)
    assert (
        market_cumulative_trade_volume2 > market_threshold2
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume2} > market threshold {market_threshold2}"

    #######################################
    # EPOCH 3
    #######################################
    utils.pause_until_new_epoch()
    logging.info("EPOCH 3")
    epoch3 = networkMod.getEpochData().epoch.seq
    assert epoch3 == epoch2 + 1

    # At the end of epoch 2, 10000 VEGA rewards should be distributed to only the ETHUSDT creator.
    # The general account balance of the ETHUSDT creator should be 10000
    # The general account balance of the BTCDAI creator should be 0.
    # The reward pool balance should be 0
    current_balance = rewardMod.get_api_asset_reward_pool(asset_id=vega_asset_id)
    market1_creator_bals_epoch3 = accountsMod.get_balances([market1_creator], asset=vega_asset_id)[0]
    market2_creator_bals_epoch3 = accountsMod.get_balances([market2_creator], asset=vega_asset_id)[0]
    assert current_balance == 0
    assert int(market1_creator_bals_epoch3) == int(transfer_scaled)
    assert int(market2_creator_bals_epoch3) == 0

    # During epoch 3, setup and fund recurring reward account transfers using the market_proposer metric and blank metric asset:
    # Transfer 10000 $VEGA to all | market creation | $VEGA
    # forced to use test markets for market list to avoid distributing payments to out of scope markets
    transfer_scaled = astsMod.scale_to_asset_decimal_places(override_asset_precision=18, amount=50)
    transfer = transferMod.Transfers(
        recurring=True,
        transfer_to_account=vega_asset_id,
        transfer_amount=50,
        transfer_asset=vega_asset_id,
        transfer_to_account_type="Reward_MarketProposer",
        transfer_submitter=context["transfer_submitter"],
    )
    transfer.transfer_to_reward_account(reward_market_list=[_market1.id, _market2.id], asset_for_metric="")

    #######################################
    # EPOCH 4
    #######################################
    utils.pause_until_new_epoch()
    logging.info("EPOCH 4")
    epoch4 = networkMod.getEpochData().epoch.seq
    assert epoch4 == epoch3 + 1

    # At the end of epoch 3, 10000 VEGA should be split between the BTCDAI creator and the ETHUSDT creator.
    # The general account balance of the ETHUSDT creator should be 15000.
    # The general account balance of the BTCDAI creator should be 5000.
    # The reward pool balance should be 0.

    current_balance = rewardMod.get_api_asset_reward_pool(asset_id=vega_asset_id)
    market1_creator_bals = accountsMod.wait_for_balance_not(
        market1_creator_bals_epoch3, market1_creator, asset=vega_asset_id, wait=10
    )
    market2_creator_bals = accountsMod.wait_for_balance_not(
        market2_creator_bals_epoch3, market2_creator, asset=vega_asset_id, wait=10
    )

    assert current_balance == 0
    assert int(market1_creator_bals) == (int(transfer_scaled) / 2) + market1_creator_bals_epoch3
    assert int(market2_creator_bals) == int(transfer_scaled) / 2

    rewardMod.verify_validator_staking_pos_rewards(
        epoch3,
        transfer_asset=[vega_asset_id],
        transfer_amnt=[transfer_scaled],
        markets=[_market1.id, _market2.id],
    )

    # ensure transfer split equally between markets
    rewardMod.check_reward_payouts_from_events(
        "Rewards",
        party_id=context["pubkeys"][market1_creator],
        epoch_seq=epoch3,
        asset_id=vega_asset_id,
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        amount=int(transfer_scaled / 2),
    )
    rewardMod.check_reward_payouts_from_events(
        "Rewards",
        party_id=context["pubkeys"][market2_creator],
        epoch_seq=epoch3,
        asset_id=vega_asset_id,
        reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
        amount=int(transfer_scaled / 2),
    )
    transfer.transfer_cancel()


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2532")
@pytest.mark.full
@pytest.mark.trading_rewards
def test_distributing_market_creation_rewards_market_ineligible_through_metric_asset(context, check_epoch_30s):
    """
    0056-REWA-048
    Rationale
    A market reward pool funded with the a specific metric asset should not pay out to markets not trading in that asset
    Setup a market ETHUSDT settling in USDT.
    Setup a market BTCDAI settling in DAI with a different proposing party.
    The value of marketCreationQuantumMultiple is 10^6 and quantum for both USDT and DAI is 1.
    Setup and fund recurring reward account transfers using the market_proposer metric and USDT metric asset:
    Transfer 10000 $VEGA to ETHUSDT | market creation | $VEGA
    start trading in the market such that traded value for fee purposes in USDT is less than 10^6
    During epoch 2 let the traded value on ETHUSDT and BTCUSDT be greater than 10^6
    Expectation
    At the end of epoch 2, 10000 VEGA rewards should be distributed to only the ETHUSDT creator.
    The general account balance of the ETHUSDT creator should be 10000.
    The general account balance of the BTCDAI creator should be 0.
    The reward pool balance should be 0.
    """
    governMod.param_change(context, keyChange="rewards.marketCreationQuantumMultiple", valChange="100000")
    _, vega_asset_id = networkMod.return_VEGA_asset_details()
    astsMod.create_asset(context=context, asset_name="USDT", quantum=10**18)
    astsMod.create_asset(context=context, asset_name="DAI", quantum=10**18)
    stakeholder_profile = (
        "market_proposer",
        2,
        int(networkMod.token_threshold(type="Market")),
    )
    proposers = [
        r[0]
        for r in networkMod.stakeholders(context, stakeholder_type=stakeholder_profile, deposit=False, force_new=True)
    ]

    marketsTrading.traders(
        context=context,
        count=2,
        deposit=True,
        trader_type="usdt_trader",
        asset_to_deposit="USDT",
        new_trader_set=True,
    )
    marketsTrading.traders(
        context=context,
        count=2,
        deposit=True,
        trader_type="dai_trader",
        asset_to_deposit="DAI",
        new_trader_set=True,
    )
    markets_lp_provider = marketsTrading.traders(
        context=context,
        deposit=False,
        trader_type="markets_lp_provider",
        new_trader_set=False,
    )[0]
    market1_creator = proposers[0]
    market2_creator = proposers[1]

    m1 = accountsMod.get_balances([market1_creator], asset=vega_asset_id)[0]
    m2 = accountsMod.get_balances([market2_creator], asset=vega_asset_id)[0]
    logging.info(f"Epoch 1 pre market {m1} {m2}")

    _market1 = governMod.Market(
        context,
        market1_creator,
        sla_provider=markets_lp_provider,
        assetId=context["USDT"],
    )
    _market1.propose(market1_creator)
    ordersMod.reset_market(context, _market1.id, asset_to_use="USDT")

    _market2 = governMod.Market(
        context,
        market2_creator,
        sla_provider=markets_lp_provider,
        assetId=context["DAI"],
    )
    _market2.propose(market2_creator)
    ordersMod.reset_market(context, _market2.id, asset_to_use="DAI")

    market_threshold1 = calculate_market_threshold_value(market_id=_market1.id)
    market_threshold2 = calculate_market_threshold_value(market_id=_market2.id)

    #######################################
    # EPOCH 1
    #######################################
    utils.pause_until_new_epoch()
    logging.info("EPOCH 1")
    epoch1 = networkMod.getEpochData().epoch.seq

    # Setup and fund recurring reward account transfers using the market_proposer metric and USDT metric asset:
    # Transfer 10000 $VEGA to ETHUSDT | market creation | $VEGA
    # start next epoch
    transfer_scaled = astsMod.scale_to_asset_decimal_places(override_asset_precision=18, amount=123)
    transfer = transferMod.Transfers(
        recurring=True,
        transfer_to_account=vega_asset_id,
        transfer_market=_market1.id,
        transfer_amount=123,
        transfer_asset=vega_asset_id,
        transfer_to_account_type="Reward_MarketProposer",
        transfer_submitter=context["transfer_submitter"],
    )
    transfer.transfer_to_reward_account(reward_market_list=[_market1.id], asset_for_metric=context["USDT"])

    m1 = accountsMod.get_balances([market1_creator], asset=vega_asset_id)[0]
    m2 = accountsMod.get_balances([market2_creator], asset=vega_asset_id)[0]
    logging.info(f"Epoch 1 pre orders {m1} {m2}")

    # start trading in the market such that trading volume in USDT is less than 10^6
    order_profile_dict = [
        {
            "market": _market1.id,
            "size": 1,
            "price": 1000,
            "side": "Buy",
            "trader": context["usdt_trader"][0],
            "tforce": "GTC",
            "confirm_order": True,
        },
        {
            "market": _market1.id,
            "size": 1,
            "price": 1000,
            "side": "Sell",
            "trader": context["usdt_trader"][1],
            "tforce": "GTC",
            "confirm_order": True,
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.GetTradesForMarket(_market1.id, wait=30, expected_count=2)
    market_trades1 = marketsTrading.get_trade_for_orders(orders=order_list)
    # Calculate cumulative volume of the market
    market_cumulative_trade_volume1 = get_market_cumulative_trade_volume(market_id=_market1.id)
    assert (
        market_cumulative_trade_volume1 < market_threshold1
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume1} < market threshold {market_threshold1}"

    m1 = accountsMod.get_balances([market1_creator], asset=vega_asset_id)[0]
    m2 = accountsMod.get_balances([market2_creator], asset=vega_asset_id)[0]
    logging.info(f"Epoch 1 post orders {m1} {m2}")

    #######################################
    # EPOCH 2
    #######################################

    utils.pause_until_new_epoch()
    logging.info("EPOCH 2")
    epoch2 = networkMod.getEpochData().epoch.seq
    assert epoch2 == epoch1 + 1

    market1_creator_bals_epoch2 = accountsMod.get_balances([market1_creator], asset=vega_asset_id)[0]
    market2_creator_bals_epoch2 = accountsMod.get_balances([market2_creator], asset=vega_asset_id)[0]
    logging.info(f"Epoch 2 {market1_creator_bals_epoch2} {market2_creator_bals_epoch2}")

    # verify infra fee rewards for last epoch trading

    rewardMod.verify_validator_staking_pos_rewards(
        epoch1,
        transfer_asset=[],
        transfer_amnt=[],
        already_scaled=False,
        trades=market_trades1,
    )

    # During epoch 2 let the traded value on ETHUSDT and BTCUSDT be greater than 10^6
    # Make another trade so that the marker cumulative trade value tips over the market threshold values on both markets
    order_profile_dict = [
        {
            "market": _market1.id,
            "size": 1005,
            "price": 1000,
            "side": "Buy",
            "trader": context["usdt_trader"][0],
            "tforce": "GTC",
            "confirm_order": True,
        },
        {
            "market": _market2.id,
            "size": 1005,
            "price": 1000,
            "side": "Buy",
            "trader": context["dai_trader"][0],
            "tforce": "GTC",
            "confirm_order": True,
        },
        {
            "market": _market1.id,
            "size": 1005,
            "price": 1000,
            "side": "Sell",
            "trader": context["usdt_trader"][1],
            "tforce": "GTC",
            "confirm_order": True,
        },
        {
            "market": _market2.id,
            "size": 1005,
            "price": 1000,
            "side": "Sell",
            "trader": context["dai_trader"][1],
            "tforce": "GTC",
            "confirm_order": True,
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.GetTradesForMarket(_market1.id, wait=10, expected_count=3)
    marketsTrading.GetTradesForMarket(_market2.id, wait=10, expected_count=2)
    # During epoch 2 let the traded value on ETHUSDT and BTCDAI be greater than 10^6
    market_cumulative_trade_volume1 = get_market_cumulative_trade_volume(market_id=_market1.id)
    assert (
        market_cumulative_trade_volume1 > market_threshold1
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume1} > market threshold {market_threshold1}"
    market_cumulative_trade_volume2 = get_market_cumulative_trade_volume(market_id=_market2.id)
    assert (
        market_cumulative_trade_volume2 > market_threshold2
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume2} > market threshold {market_threshold2}"

    #######################################
    # EPOCH 3
    #######################################
    utils.pause_until_new_epoch()
    logging.info("EPOCH 3")
    epoch3 = networkMod.getEpochData().epoch.seq
    assert epoch3 == epoch2 + 1

    m1 = accountsMod.get_balances([market1_creator], asset=vega_asset_id)[0]
    m2 = accountsMod.get_balances([market2_creator], asset=vega_asset_id)[0]
    logging.info(f"Epoch 2 {m1} {m2}")

    # At the end of epoch 2, 10000 VEGA rewards should be distributed to only the ETHUSDT creator.
    # The general account balance of the ETHUSDT creator should be 10000
    # The general account balance of the BTCDAI creator should be 0.
    # The reward pool balance should be 0
    current_balance = rewardMod.get_api_asset_reward_pool(asset_id=vega_asset_id)
    market1_creator_bals = accountsMod.wait_for_balance_not(
        market1_creator_bals_epoch2, market1_creator, asset=vega_asset_id, wait=10
    )
    market2_creator_bals = accountsMod.get_balances([market2_creator], asset=vega_asset_id)[0]

    assert current_balance == 0
    assert int(market1_creator_bals) == int(transfer_scaled)
    assert int(market2_creator_bals) == 0

    save_market1_balance = int(market1_creator_bals)

    # only provide orders for prev epoch to establish reward payments
    market_trades1 = marketsTrading.get_trade_for_orders(orders=order_list)
    rewardMod.verify_validator_staking_pos_rewards(
        epoch2,
        transfer_asset=[vega_asset_id],
        transfer_amnt=[transfer_scaled],
        trades=market_trades1,  # + market_trades2,
        markets=[_market1.id],
    )

    # Ensure ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS rewards are not paid out for market1 party
    rewardMod.check_reward_payouts_from_events_no_epoch(
        event_type="Rewards", party_id=_market2.id, expected_events=0, max_wait=5
    )
    transfer.transfer_cancel()


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2532")
@pytest.mark.full
@pytest.mark.trading_rewards
def test_updating_the_network_parameter_rewards_marketCreationQuantumMultiple(context, check_epoch_30s):
    """
    0056-REWA-050
    Setup
    Setup a market ETHUSDT settling in USDT.
    The value of marketCreationQuantumMultiple is 10^6 and quantum for USDT is 1.
    Setup and fund recurring reward account transfers using the market_proposer metric and USDT metric asset:
    Transfer 10000 $VEGA to ETHUSDT | market creation | $VEGA
    During epoch 1 start trading such that traded value for fee purposes in USDT is less than 10^6 but greater than 10^5
    During epoch 2 update the value of marketCreationQuantumMultiple via governance to 10^5.
    Expectation
    At the end of epoch 2, 10000 VEGA rewards should be distributed to the ETHUSDT creator.
    The general account balance of the ETHUSDT creator should be 10000. The reward pool balance should be 0.
    """
    governMod.param_change(context, keyChange="rewards.marketCreationQuantumMultiple", valChange="10000")
    _, vega_asset_id = networkMod.return_VEGA_asset_details()
    astsMod.create_asset(context=context, asset_name="USDT", quantum=10**18)
    stakeholder_profile = (
        "market_proposer",
        2,
        int(networkMod.token_threshold(type="Market")),
    )
    proposers = [
        r[0]
        for r in networkMod.stakeholders(context, stakeholder_type=stakeholder_profile, deposit=False, force_new=True)
    ]

    marketsTrading.traders(
        context=context,
        count=2,
        deposit=True,
        trader_type="usdt_trader",
        asset_to_deposit="USDT",
        new_trader_set=True,
    )
    markets_lp_provider = marketsTrading.traders(
        context=context,
        deposit=False,
        trader_type="markets_lp_provider",
        new_trader_set=False,
    )[0]
    market1_creator = proposers[0]
    _market1 = governMod.Market(
        context,
        market1_creator,
        sla_provider=markets_lp_provider,
        assetId=context["USDT"],
    )
    _market1.propose(market1_creator)
    ordersMod.reset_market(context, _market1.id, asset_to_use="USDT")

    market_threshold1 = calculate_market_threshold_value(market_id=_market1.id)
    logging.info(f"{market_threshold1=}")

    #######################################
    # EPOCH 1
    #######################################
    utils.pause_until_new_epoch()
    logging.info("EPOCH 1")
    epoch1 = networkMod.getEpochData().epoch.seq

    market1_creator_bals_epoch1 = accountsMod.get_balances([market1_creator], asset=vega_asset_id)[0]
    # Setup and fund recurring reward account transfers using the market_proposer metric and USDT metric asset:
    # Transfer 10000 $VEGA to ETHUSDT | market creation | $VEGA
    # start next epoch
    transfer_scaled = astsMod.scale_to_asset_decimal_places(override_asset_precision=18, amount=123)
    transfer = transferMod.Transfers(
        recurring=True,
        transfer_to_account=vega_asset_id,
        transfer_market=_market1.id,
        transfer_amount=123,
        transfer_asset=vega_asset_id,
        transfer_to_account_type="Reward_MarketProposer",
        transfer_submitter=context["transfer_submitter"],
    )
    transfer.transfer_to_reward_account(reward_market_list=[_market1.id], asset_for_metric=context["USDT"])

    # start trading in the market such that trading volume in USDT is less than 10^6
    order_profile_dict = [
        {
            "market": _market1.id,
            "size": 1,
            "price": 1000,
            "side": "Buy",
            "trader": context["usdt_trader"][0],
            "tforce": "GTC",
            "confirm_order": True,
        },
        {
            "market": _market1.id,
            "size": 1,
            "price": 1000,
            "side": "Sell",
            "trader": context["usdt_trader"][1],
            "tforce": "GTC",
            "confirm_order": True,
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.GetTradesForMarket(_market1.id, wait=30, expected_count=2)
    market_trades1 = marketsTrading.get_trade_for_orders(orders=order_list)
    # Calculate cumulative volume of the market
    market_cumulative_trade_volume1 = get_market_cumulative_trade_volume(market_id=_market1.id)
    assert (
        market_cumulative_trade_volume1 < market_threshold1
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume1} < market threshold {market_threshold1}"

    #######################################
    # EPOCH 2
    #######################################

    utils.pause_until_new_epoch()
    logging.info("EPOCH 2")
    epoch2 = networkMod.getEpochData().epoch.seq
    assert epoch2 == epoch1 + 1

    # verify infra fee rewards for last epoch trading

    rewardMod.verify_validator_staking_pos_rewards(
        epoch1,
        transfer_asset=[],
        transfer_amnt=[],
        trades=market_trades1,
        already_scaled=False,
    )

    # During epoch 2 update the value of marketCreationQuantumMultiple via governance to 10^5.
    governMod.param_change(context, keyChange="rewards.marketCreationQuantumMultiple", valChange="900")

    market_threshold1 = calculate_market_threshold_value(market_id=_market1.id)
    logging.info(f"Post param change {market_threshold1=}")

    market_cumulative_trade_volume1 = get_market_cumulative_trade_volume(market_id=_market1.id)

    assert (
        market_cumulative_trade_volume1 > market_threshold1
    ), f"Expected cumulative trade volume {market_cumulative_trade_volume1} to be now > market threshold {market_threshold1}"

    #######################################
    # EPOCH 3
    #######################################

    utils.pause_until_new_epoch()
    logging.info("EPOCH 3")
    epoch3 = networkMod.getEpochData().epoch.seq
    assert epoch3 == epoch2 + 1

    # At the end of epoch 2, 10000 VEGA rewards should be distributed to only the ETHUSDT creator.
    # The general account balance of the ETHUSDT creator should be 10000
    # The general account balance of the BTCDAI creator should be 0.
    # The reward pool balance should be 0
    current_balance = rewardMod.get_api_asset_reward_pool(asset_id=vega_asset_id)
    market1_creator_bals = accountsMod.wait_for_balance_not(
        market1_creator_bals_epoch1, market1_creator, asset=vega_asset_id, wait=10
    )

    assert current_balance == 0
    assert int(market1_creator_bals) == int(transfer_scaled)

    # only provide orders for prev epoch to establish reward payments
    market_trades1 = marketsTrading.get_trade_for_orders(orders=order_list)
    rewardMod.verify_validator_staking_pos_rewards(
        epoch2,
        transfer_asset=[vega_asset_id],
        transfer_amnt=[transfer_scaled],
        markets=[_market1.id],
    )
    transfer.transfer_cancel()


@pytest.mark.full
@pytest.mark.graphql_frontend_queries
@pytest.mark.dehistory
def test_graphql_queries(context, proposer):
    # Create the Market
    governMod.market(context=context, create_new=True)
    marketsTrading.traders(
        context=context,
        count=2,
        deposit=True,
        trader_type="stop_order_trader",
        new_trader_set=True,
    )

    # Create a new data node from dehistory using latest segment and let it begin processing new blocks
    new_dehistory_datanode = networkMod.add_datanode(
        context=context, datanode_start_block="FROM_LATEST", core_node_start_block="FROM_OLD_SNAPSHOT"
    )

    new_dehistory_datanode_home = new_dehistory_datanode.get_datanode_home()

    restored_dehistory_node_url = settings.get_restored_datanode_url(datanode_index=new_dehistory_datanode.get_index())

    # Wait for the datanode to start properly before proceeding with the test
    networkMod.wait_for_datanode_to_start(datanode_home=new_dehistory_datanode_home)
    new_dehistory_datanode.wait_until_ready()

    # Check and make sure that the restored node is approximately on the same block as the golden node
    networkMod.wait_for_restored_datanode_block_height_to_catchup(datanode_home=new_dehistory_datanode)

    # To troubleshoot - print history segments of all data nodes available
    logging.info("Printing history segment before the test.")
    networkMod.get_history_segments_of_all_datanodes()

    # Place an order for a trader , for the stop order to be successful
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=960,
        side="Buy",
        trader=context["stop_order_trader"][0],
        tforce="GTC",
    )

    # Place an order for a trader , for the orders related graph ql queries to return data
    iceberg_ord_ref, iceberg_order_id = ordersMod.iceberg_order_submit(
        context,
        market=context["MarketID"],
        price=960,
        size=5,
        side="Buy",
        trader=context["stop_order_trader"][0],
        tforce="GTC",
        expireInSecs=0,
        confirm_order=True,
        confirm_status=True,
        peak_size=2,
        minimum_visible_size=1,
        post_only=False,
        reduce_only=False,
    )

    context["order_id"] = iceberg_order_id
    context["oracle_spec_id"] = marketsTrading.get_market(marketId=context["MarketID"])["tradableInstrument"][
        "instrument"
    ]["future"]["dataSourceSpecForSettlementData"]["id"]

    # Create a new erc20 asset for the erc20ListAssetBundle and ExplorerUpdateAssetSignatureBundle graphql to return meaningful data
    erc20_asset = astsMod.create_listed_asset(proposer=proposer)
    erc20_updated_asset = astsMod.create_listed_updated_asset(proposer=proposer)
    context["erc20_asset_id"] = erc20_asset.id
    context["erc20_update_asset_id"] = erc20_updated_asset.id
    context["erc20_update_proposal_id"] = erc20_updated_asset.current_proposal.id

    # Place a stop order for the trader so that the stop orders related graphql queries return valid data
    stop_ord_ref, stop_ord_id = ordersMod.stop_order_submit(
        market_id=context["MarketID"],
        price=1300,
        size=10,
        side="Sell",
        trader=context["stop_order_trader"][0],
        tforce="FOK",
        expire_in_secs=300,
        rises_above_price=None,
        falls_below_price=None,
        post_only=False,
        reduce_only=True,
    )
    context["stop_order_id"] = stop_ord_id[0]

    # Create a new referral program
    update_referral_program = governMod.CreateReferralProgram()
    update_referral_program.propose(proposer)
    context["referral_program_id"] = update_referral_program.id

    referral_set = teamsMod.ReferralSet(referer=proposer, referee=context["stop_order_trader"][0])
    referral_set.create_referral_code()
    context["referral_code"] = referral_set.referral_set_id

    input_params = apiMod.get_graphlql_input_parameters(context=context)

    # Identify and get the golden datanode details
    golden_datanode_index, golden_datanode_home = networkMod.get_source_datanode_details()

    # Wait for a fresh epoch to start so that the data retrieved from source and restored data node are the same
    utils.pause_until_new_epoch()

    # Call the test to run all the existing frontend graphql queries for all the restored datanodes
    test_graphql_front_end_queries(
        context=context, input_params=input_params, restored_datanode=restored_dehistory_node_url, assert_queries=True
    )

    # After running the graphql tests , compare the database row counts and table hashes
    utils.get_database_row_count_and_table_hash(
        golden_dn_index=golden_datanode_index, restored_dn_index=new_dehistory_datanode.get_index()
    )

    # To troubleshoot - print history segments of all data nodes available
    logging.info("Printing history segment at end of test.")
    networkMod.get_history_segments_of_all_datanodes()


@pytest.mark.full
@pytest.mark.trading
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/8335")
def test_invalid_transfer_assets(context):
    """
    Ensure wallet does not reject transfer with unknown asset_for_metric assetID
    But does reject for unknown transfer_asset
    """

    invalid_id = "111111ed8e65be6317dfc5a169b2d929f89c0992cacbbf232d78b0670a470c9c"

    transfer = transferMod.Transfers()
    transfer.already_scaled = True

    transfer.recurring = True

    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerPaidFees")["Name"]
    transfer.transfer_amount = 1 * (10**18)

    transfer.transfer_asset = invalid_id
    resp = transfer.transfer_to_reward_account(failure_expected=True)
    assert "could not transfer funds, asset does not exist" in resp

    resp = transfer.transfer_to_reward_account(asset_for_metric="bad_format", failure_expected=True)
    assert "should be a valid vega ID" in resp

    transfer.transfer_asset = "bad_format"
    resp = transfer.transfer_to_reward_account(failure_expected=True)
    assert "should be a valid vega ID" in resp

    transfer.transfer_asset = context["AssetID"]
    resp = transfer.transfer_to_reward_account(asset_for_metric=invalid_id)
    assert "should be a valid vega ID" in resp

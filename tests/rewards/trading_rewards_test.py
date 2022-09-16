import json
import logging
import time

import pytest

from modules.assetsMod import astsMod
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.transferMod import transferMod
from modules.acctsMod import accountsMod
from modules.govMod import governMod
from modules.utils import utils
from modules.vegacapsule import network
from settings import *
from modules.orderMod.ordersMod import limit_order_submit


def add_aprec(asset, amount):
    return astsMod.scale_to_asset_decimal_places(asset=asset, amount=amount)


@pytest.fixture(scope='module', autouse=True)
def rewards_asset_setup(context):
    # USDT -> AssetID in this test

    astsMod.create_asset(context=context, create_new=True)

    # Create the Market
    governMod.market(context=context, create_new=True)
    networkMod.stakeholders(context, force_new=True,
                            stakeholder_type=('trader', 2, governMod.token_threshold(type='NetworkParam')))

    # Deposit tokens for the traders to be used for the rewards transfers
    deposit_asset_id_tokens = 500

    token = network.Token()

    network.ERC20Bridge().erc20_deposits(context, token, context["trader"][0][0], networkMod.get_eth_accounts()[8],
                                         deposit_asset_id_tokens,
                                         True, True)

    governMod.param_change(context, keyChange='validators.epoch.length', valChange="30s")
    utils.pause_until_new_epoch()


@pytest.mark.full
@pytest.mark.trading_rewards
def test_transfers_to_metric_based_reward_accounts_must_be_recurring_transfers(context):
    """
    0056-REWA-001
    Funding of reward accounts
    As a user I can transfer funds from a general account I control to reward account.
    """
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    # Identify the accounts for the from and to accounts
    transfer = transferMod.Transfers()

    transfer.transfer_market = context["MarketID"]

    transfer.transfer_from_account = context["trader"][0][0]
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerPaidFees")["Name"]
    transfer.transfer_amount = str(143)
    transfer.transfer_asset = asset = context["AssetID"]
    transfer.transfer_to_reward_account()
    transfer.transfer_amount = str(156)
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account()
    assert 'transfers to metric-based reward accounts must be recurring transfers that specify a distribution metric' in transfer.wallet_response

    transfer.transfer_from_account = context["trader"][0][0]
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerReceivedFees")["Name"]
    transfer.transfer_amount = str(132)
    transfer.transfer_asset = asset = context["AssetID"]
    assert 'transfers to metric-based reward accounts must be recurring transfers that specify a distribution metric' in transfer.wallet_response

    transfer.transfer_amount = str(165)
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account()

    transfer.transfer_from_account = context["trader"][0][0]
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_LPFees")["Name"]
    transfer.transfer_amount = str(112)
    transfer.transfer_asset = asset = context["AssetID"]
    assert 'transfers to metric-based reward accounts must be recurring transfers that specify a distribution metric' in transfer.wallet_response

    transfer.transfer_amount = str(148)
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account()

    transfer.transfer_from_account = context["trader"][0][0]
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    transfer.transfer_amount = str(165)
    transfer.transfer_asset = asset = context["AssetID"]
    assert 'transfers to metric-based reward accounts must be recurring transfers that specify a distribution metric' in transfer.wallet_response

    transfer.transfer_amount = str(127)
    transfer.transfer_asset = vega_asset_id
    assert 'transfers to metric-based reward accounts must be recurring transfers that specify a distribution metric' in transfer.wallet_response

@pytest.mark.full
@pytest.mark.trading_rewards
def test_funding_reward_accounts_recurring(context):
    """
    0056-REWA-001
    Funding of reward accounts
    As a user I can transfer funds from a general account I control to reward account.
    """
    utils.pause_until_new_epoch()
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    # Identify the accounts for the from and to accounts
    transfer = transferMod.Transfers()
    transfer.transfer_from_account = context["trader"][0][0]

    # Make sure there is a trade for the market in this epoch to make sure the reward transfers materialise
    # and money movement into the reward acc actually happens
    # Create a Trade
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=context["MarketID"],
                                                           size=1,
                                                           price=960,
                                                           side="Buy",
                                                           trader=context["trader"][0][0],
                                                           tforce="GTC",
                                                           )
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(context,
                                                             market=context["MarketID"],
                                                             size=1,
                                                             price=960,
                                                             side="Sell",
                                                             trader=context["trader"][1][0],
                                                             tforce="GTC",
                                                             confirm_datanode=True
                                                             )

    # All set - perform the transfer
    # All set - perform the transfer one for each type of reward account
    transfer.recurring = True

    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerPaidFees")["Name"]
    transfer.transfer_amount = 18.34
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_to_reward_account()

    transfer.transfer_to_account = vega_asset_id
    transfer.transfer_amount = 86.56
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account()

    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerReceivedFees")["Name"]
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_amount = 110.25

    transfer.transfer_to_reward_account()

    transfer.transfer_amount = 60.36
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_account = vega_asset_id
    transfer.transfer_to_reward_account()

    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_LPFees")["Name"]
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_amount = 24.76
    transfer.transfer_to_reward_account()

    transfer.transfer_amount = 74.564
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_account = vega_asset_id
    transfer.transfer_to_reward_account()

    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_amount = 32.567
    transfer.transfer_to_reward_account()

    transfer.transfer_amount = 42.32
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_account = vega_asset_id
    transfer.transfer_to_reward_account()

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=32.567)
    transfer.txHash = ""
    transfer.check_account_balance_from_events(event_type="Account", market_id=context["MarketID"],
                                               account_type="Reward_MarketProposer", balance=str(transfer_amount),
                                               asset_id=context["AssetID"])


@pytest.mark.full
@pytest.mark.trading_rewards
@pytest.mark.trading_rewards_bug
@pytest.mark.trading_market_creation
def test_distribute_market_proposer_rewards_no_eligibility(context, traders):
    """
    0056-REWA-040
    Distributing market creation rewards - no eligibility

    Rationale
    Market has been trading but not yet eligible for proposer bonus.

    Setup
    Set up a market ETHUSDT settling in USDT.
    The value of marketCreationQuantumMultiple is 10^6 and quantum for USDT is 1.
    Setup and fund multiple reward account for the market ETHUSDT:
    Transfer 10000 AssetID to ETHUSDT | market creation | AssetID
    Transfer 20000 USDT to ETHUSDT | market creation | USDT
    Start trading in the market such that trading volume in USDT is less than 10^6

    Expectation
    At the end of the epoch no payout has been made for the market ETHUSDT and the reward account balances should remain unchanged.
    """

    # Create the Market
    ordersMod.reset_market(context=context, market=context["MarketID"])
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    # Set epoch length to a higher number
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="30s")
    utils.pause_until_new_epoch()
    now = int(networkMod.get_api_epoch_data()["seq"])

    transfer = transferMod.Transfers()

    # Identify the accounts for the from and to accounts
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_market = context['MarketID']
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    transfer.transfer_amount = 100
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_to_reward_account()

    transfer.transfer_amount = 20
    transfer.transfer_asset = vega_asset_id
    transfer.recurring = True
    transfer.transfer_to_reward_account()

    order_profile_dict = [
        {"market": context["MarketID"], 'size': 999, 'price': 1000, 'side': 'Buy', 'trader': context["trader"][0][0],
         'tforce': 'GTC'},
        {"market": context["MarketID"], 'size': 999, 'price': 1000, 'side': 'Sell', 'trader': context["trader"][1][0],
         'tforce': 'GTC'},
    ]
    utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

    # First epoch end
    utils.wait_for_epoch(target_epoch=now + 1)

    # Ensure there is NO rewards payout
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount=0, reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=transfer.transfer_market, asset_id=transfer.transfer_asset,
                                              expected_events=0)
    # Waiting for 3 epochs just to prove that the market proposer rewards are paid 3 times - will remove later
    utils.pause_until_new_epoch(no_epochs=3)


@pytest.mark.full
@pytest.mark.trading_rewards
@pytest.mark.trading_market_creation
def test_distribute_market_proposer_rewards_one_market(context):
    """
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

    transfer = transferMod.Transfers()

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    # Create the asset with the corect value for quantum
    astsMod.create_asset(context=context, asset_name="Rewards_AssetID", quantum=1000000000000000000)
    # Create traders with balances for the newly created asset
    marketsTrading.traders(context=context, count=2, deposit=True, trader_type="rewards_trader", update_balance=True, asset_to_deposit="Rewards_AssetID", new_trader_set=True)
    # Create the new Market with the above asset - existing markets can not be reused for this test
    governMod.market(context=context, prefix="MarketID", create_new=True, asset_to_use="Rewards_AssetID")

    # Set the market creation quantum multiplied network param
    governMod.param_change(context, keyChange='rewards.marketCreationQuantumMultiple', valChange="1000000")

    # Calculate and get the market threshold value for the market proposer rewards to be paid
    market_threshold = calculate_market_threshold_value(market_id=context['MarketID'])

    # Set epoch length to a higher number
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="30s")
    utils.pause_until_new_epoch()

    # Identify the accounts for the from and to accounts
    transfer.recurring = True
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_market = context['MarketID']
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    transfer.transfer_amount = 100
    transfer_amount1 = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=100)
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_to_reward_account(reward_market_list=[context['MarketID']])

    transfer.transfer_amount = 200
    transfer_amount_vega = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=200)
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account(reward_market_list=[context['MarketID']])

    # Place a trade so that the market cumulative trade value is just below the market threshold value
    order_profile_dict = [
        {"market": context["MarketID"], 'size': 995, 'price': 1000, 'side': 'Buy', 'trader': context["rewards_trader"][0],
         'tforce': 'GTC'},
        {"market": context["MarketID"], 'size': 995, 'price': 1000, 'side': 'Sell', 'trader': context["rewards_trader"][1],
         'tforce': 'GTC'},
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

    marketsTrading.market_check(context["MarketID"])
    passive_id = order_list[0][1]
    aggressive_id = order_list[1][1]
    marketsTrading.wait_for_trade(context["MarketID"], passive_id, aggressive_id, wait_time=60)

    # Calculate cumulative volume of the market
    market_cumulative_trade_volume = get_market_cumulative_trade_volume(market_id=context["MarketID"])
    assert market_cumulative_trade_volume < market_threshold, f"Expected cumulative trade volume {market_cumulative_trade_volume} < market threshold {market_threshold}"

    # The market cumulative trade volume is less than the market threshold - so NO rewards are paid out
    # Ensure there are NO rewards payout
    # utils.pause_until_new_epoch()
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount=str(transfer_amount1),
                                              reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=context["MarketID"], asset_id=context["AssetID"],
                                              expected_events=0)

    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount=str(transfer_amount_vega),
                                              reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=context["MarketID"], asset_id=vega_asset_id,
                                              expected_events=0)

    # Now place another trade so that the marker cumulative trade value tips over the market threshold value
    order_profile_dict = [
        {"market": context["MarketID"], 'size': 3, 'price': 1000, 'side': 'Buy', 'trader': context["rewards_trader"][0],
         'tforce': 'GTC'},
        {"market": context["MarketID"], 'size': 3, 'price': 1000, 'side': 'Sell', 'trader': context["rewards_trader"][1],
         'tforce': 'GTC'},
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

    marketsTrading.market_check(context["MarketID"])
    passive_id = order_list[0][1]
    aggressive_id = order_list[1][1]
    marketsTrading.wait_for_trade(context["MarketID"], passive_id, aggressive_id, wait_time=60)
    marketsTrading.WaitTradeByOrderId(passive_id, wait=10)
    marketsTrading.WaitTradeByOrderId(aggressive_id, wait=10)

    utils.pause_until_new_epoch()

    market_cumulative_trade_volume = get_market_cumulative_trade_volume(market_id=context["MarketID"])
    assert market_cumulative_trade_volume > market_threshold, f"Expected cumulative trade volume {market_cumulative_trade_volume} > market threshold {market_threshold}"

    # The market cumulative trade volume is greater than the market threshold - so rewards are paid out
    # Ensure there are rewards payout
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount=str(transfer_amount1),
                                              reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=context["MarketID"], asset_id=context["AssetID"],
                                              percentage_reward="100")

    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount=str(transfer_amount_vega),
                                              reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=context["MarketID"], asset_id=vega_asset_id,
                                              percentage_reward="100")

    # Now place another recurring transfer for the same market creation rewards
    transfer.transfer_amount = 35
    transfer_amount1 = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=35)
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_to_reward_account(reward_market_list=[context['MarketID']])

    transfer.transfer_amount = 45
    transfer_amount_vega = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=45)
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account(reward_market_list=[context['MarketID']])

    # Market Proposer rewards are paid out only once
    # As the reward has been paid out already, there will be no more market proposer rewards paid out for this market
    # Ensure there are NO rewards payout
    utils.pause_until_new_epoch()
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount=str(transfer_amount1),
                                              reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=context["MarketID"], asset_id=context["AssetID"],
                                              expected_events=0)

    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount=str(transfer_amount_vega),
                                              reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=context["MarketID"], asset_id=vega_asset_id,
                                              expected_events=0)


@pytest.mark.skip(reason='https://github.com/vegaprotocol/vega/issues/5537')
@pytest.mark.full
def test_transfer_to_market_insurance_account(context):
    """
    When a market opens for trading, there is an insurance account that is able to be used by that market for THE settlement asset of that market. (0013-ACCT-020)
    Only transfer requests move money in or out of the insurance account. (0013-ACCT-PENDING-021)
    """
    # First set the networkMod params
    # Reset networkMod param to something reasonable

    transfer = transferMod.Transfers()

    governMod.param_change(context, keyChange='validators.epoch.length', valChange="30s")
    utils.pause_until_new_epoch()

    # Create the Market
    governMod.market(context=context, create_new=True)

    # Retrieve and check that one Insurance account is created for the  market / asset combination
    market_insurance_accounts = accountsMod.get_market_accounts(market_id=context["MarketID"],
                                                                acct_type="Insurance",
                                                                asset_id=context["AssetID"])

    assert market_insurance_accounts["marketId"] == context["MarketID"]
    assert market_insurance_accounts["asset"] == context["AssetID"]
    assert market_insurance_accounts["type"] == "ACCOUNT_TYPE_INSURANCE"

    # Create the Transfer
    insurance_account_type = "Insurance"
    # Identify the accounts for the from and to accounts
    transfer.transfer_from_account = context["trader"][0][0]
    transfer.transfer_to_account = context["MarketID"]
    transfer.transfer_to_account_type = insurance_account_type
    # All set - perform the transfer
    # below transfer NOt working - Defect Raised - https://github.com/vegaprotocol/vega/issues/5537
    transfer.transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1432)
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_to_reward_account()

    # Wait for an epoch to pass
    utils.pause_until_new_epoch()

    # TODO: Now check for account balances


@pytest.mark.full
@pytest.mark.trading_rewards
def test_distribute_market_proposer_rewards_two_markets(context):
    """
    Disribute Market Proposer Rewards
    """
    # First set the networkMod params
    # Reset networkMod param to something reasonable

    transfer = transferMod.Transfers()

    governMod.param_change(context, keyChange='validators.epoch.length', valChange="1m")
    utils.pause_until_new_epoch()

    # Create the Markets
    governMod.market(context=context, prefix="Rewards_Market1", create_new=True)

    # We need a new proposer for the second market - so save and clear out those values from context
    market1_proposer = context["valid_proposer"][0][1]
    logging.info(f"Market1 Proposer is {market1_proposer}")
    networkMod.stakeholders(context=context, force_new=True)
    # Create the second market
    governMod.market(context=context, prefix="Rewards_Market2", create_new=True)
    market2_proposer = context["valid_proposer"][0][1]
    logging.info(f"Market2 Proposer is {market2_proposer}")

    # Create the Transfer
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    # Identify the accounts for the from and to accounts
    transfer.transfer_from_account = context["trader"][0][0]
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_market = context["Rewards_Market1"]
    # All set - perform the transfers

    transfer_amount1 = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=176)
    transfer.transfer_amount = transfer_amount1
    transfer.transfer_to_reward_account()

    transfer_amount2 = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=132)
    transfer.transfer_amount = transfer_amount2

    transfer.transfer_market = context["Rewards_Market2"]
    transfer.transfer_to_reward_account()

    # Wait for an epoch to pass
    utils.pause_until_new_epoch()

    # Ensure the rewards are paid out - check events
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=market1_proposer,
                                              amount=str(transfer_amount1),
                                              reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=context["Rewards_Market1"], asset_id=context["AssetID"],
                                              percentage_reward="100")

    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=market2_proposer,
                                              amount=str(transfer_amount2),
                                              reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=context["Rewards_Market2"], asset_id=context["AssetID"],
                                              percentage_reward="100")


@pytest.mark.full
@pytest.mark.trading_rewards
@pytest.mark.trading_market_creation
def test_distribute_market_proposer_rewards_missed_opportunity(context):
    """
    0056-REWA-042
    Disribute Market Proposer Rewards - missed opportunity

    Rationale
    Market goes above the threshold in trading value in an epoch before the reward account for the market for the reward type has any balance - therefore the proposer will not get compensated, not now, not ever.

    Setup
    Setup a market ETHUSDT settling in USDT.
    The value of marketCreationQuantumMultiple is 10^6 and quantum for USDT is 1.
    Start trading in the market such that trading volume in USDT is less than 10^6
    During the epoch 2 let the traded value be greater than 10^6
    in Epoch 3 setup and fund multiple reward account for the market ETHUSDT:
    Transfer 10000 $VEGA to ETHUSDT | market creation | $VEGA
    Transfer 20000 USDC to ETHUSDT | market creation | USDC

    Expectation
    At the end of the epoch 2 and at the end of epoch 3 no payout has been made for the market ETHUSDT and the reward account balances should remain unchanged.
    """

    transfer = transferMod.Transfers()

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    # Set epoch length to a higher number
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="30s")
    utils.pause_until_new_epoch()
    now = int(networkMod.get_api_epoch_data()["seq"])

    # Create the Market
    ordersMod.reset_market(context=context, market=context["MarketID"])

    # Identify the accounts for the from and to accounts
    reward_account_type = "Reward_MarketProposer"
    transfer_to_account = context["AssetID"]

    order_profile_dict = [
        {"market": context["MarketID"], 'size': 999, 'price': 1000, 'side': 'Buy', 'trader': context["trader"][0][0],
         'tforce': 'GTC'},
        {"market": context["MarketID"], 'size': 999, 'price': 1000, 'side': 'Sell', 'trader': context["trader"][1][0],
         'tforce': 'GTC'},
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

    marketsTrading.market_check(context["MarketID"])
    passive_id = order_list[0][1]
    aggressive_id = order_list[1][1]
    marketsTrading.wait_for_trade(context["MarketID"], passive_id, aggressive_id, wait_time=60)
    transfer.txHash = ""  # no transfer took place

    # Ensure there is NO rewards payout
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount="0", reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=context["MarketID"], asset_id=context["AssetID"],
                                              percentage_reward="100")

    # First epoch end
    utils.wait_for_epoch(target_epoch=now + 1)

    order_profile_dict = [
        {"market": context["MarketID"], 'size': 1001, 'price': 1000, 'side': 'Buy', 'trader': context["trader"][0][0],
         'tforce': 'GTC'},
        {"market": context["MarketID"], 'size': 1001, 'price': 1000, 'side': 'Sell', 'trader': context["trader"][1][0],
         'tforce': 'GTC'},
    ]
    utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

    # Ensure there are rewards payout
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount=0, reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=context["MarketID"], asset_id=context["AssetID"],
                                              expected_events=0)

    # Second epoch end
    utils.wait_for_epoch(target_epoch=now + 2)

    # Ensure there are NO rewards payout
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount=0, reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=context["MarketID"], asset_id=context["AssetID"],
                                              expected_events=0)

    # Third epoch end
    utils.wait_for_epoch(target_epoch=now + 3)

    transfer.transfer_amount = 100
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_reward_account()

    transfer.transfer_amount = 200
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account()

    # Ensure there are no rewards payout
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount=0, reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=context["MarketID"], asset_id=context["AssetID"],
                                              expected_events=0)


@pytest.mark.full
@pytest.mark.trading_rewards
@pytest.mark.demo
def test_distribute_fees_rewards_demo(context):
    """
    0056-REWA-010
    Disribute Trading Rewards
    """
    # First set the networkMod params
    # Reset networkMod param to something reasonable

    transfer = transferMod.Transfers()

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    governMod.param_change(context, keyChange='validators.epoch.length', valChange="2m")
    utils.pause_until_new_epoch()

    # Create some Traders with balances
    new_traders = marketsTrading.traders(context, count=2, new_trader_set=True, deposit=True)
    # Create the Market
    governMod.market(context=context, create_new=True)

    # Create a Trade
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=context["MarketID"],
                                                           size=10,
                                                           price=960,
                                                           side="Buy",
                                                           trader=new_traders[0],
                                                           tforce="GTC",
                                                           )
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(context,
                                                             market=context["MarketID"],
                                                             size=10,
                                                             price=960,
                                                             side="Sell",
                                                             trader=new_traders[1],
                                                             tforce="GTC",
                                                             confirm_datanode=True
                                                             )

    # Create another Trade
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=context["MarketID"],
                                                           size=20,
                                                           price=965,
                                                           side="Buy",
                                                           trader=new_traders[1],
                                                           tforce="GTC",
                                                           )
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(context,
                                                             market=context["MarketID"],
                                                             size=20,
                                                             price=965,
                                                             side="Sell",
                                                             trader=new_traders[0],
                                                             tforce="GTC",
                                                             confirm_datanode=True
                                                             )
    # time.sleep(10)
    # The above will create some trades , get the list of trades for the market and extract the fees elements
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    test_trade = next((t for t in market_trades), None)

    # Make a Transfer
    # Create the Transfer
    # Identify the accounts for the from and to accounts
    transfer.transfer_from_account = context["trader"][0][0]
    logging.info(f"Transfer FROM pubkey is {context['trader'][0][1]}")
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

    transfer.transfer_amount = 176
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account()

    # Transfers to the All Fess Paid Rewards Accounts
    transfer.transfer_amount = 123
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerPaidFees")["Name"]
    transfer.transfer_to_reward_account()

    transfer.transfer_amount = 187
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account()

    # Transfers to the Maker Fees Received Rewards Accounts
    transfer.transfer_amount = 134
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerReceivedFees")["Name"]
    transfer.transfer_to_reward_account()

    transfer.transfer_amount = 165
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account()

    # Transfers to the Liquidity Provision Fees Received Rewards Accounts
    transfer.transfer_amount = 145
    transfer.transfer_asset = context["AssetID"]
    transfer.transfer_to_account_type = accTypeDict.get("Reward_LPFees")["Name"]
    transfer.transfer_to_reward_account()

    transfer.transfer_amount = 129
    transfer.transfer_asset = vega_asset_id
    transfer.transfer_to_reward_account()

    # Wait for an epoch to pass
    utils.pause_until_new_epoch(no_epochs=1)
    # TODO : Add the reward payout checks here - next PR


@pytest.mark.full
@pytest.mark.trading_rewards
def test_trading_rewards_with_trading_activity_but_unfunded_reward_accounts(context):
    """
    0056-REWA-011, 0056-REWA-021, 0056-REWA-031
    Trading rewards are not paid out if no funds are available in the corresponding reward accounts
    """
    # First set the networkMod params
    # Reset networkMod param to something reasonable

    transfer = transferMod.Transfers()

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    governMod.param_change(context, keyChange='validators.epoch.length', valChange="30s")
    utils.pause_until_new_epoch()

    # Create some Traders with balances
    new_traders = marketsTrading.traders(context, count=2, new_trader_set=True, deposit=True)
    # Create the Market
    governMod.market(context=context, create_new=True)

    # Create a Trade
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=context["MarketID"],
                                                           size=10,
                                                           price=960,
                                                           side="Buy",
                                                           trader=new_traders[0],
                                                           tforce="GTC",
                                                           )
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(context,
                                                             market=context["MarketID"],
                                                             size=10,
                                                             price=960,
                                                             side="Sell",
                                                             trader=new_traders[1],
                                                             tforce="GTC",
                                                             confirm_datanode=True
                                                             )

    # The above will create some trades , get the list of trades for the market and extract the fees elements
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    test_trade = next((t for t in market_trades if t['buyOrder'] == ord_id_buy), None)
    assert test_trade, f"Could not find trade for order {ord_id_buy}. Trade did no execute (?)"

    # As this is a new market created by the test, there will be NO funds in the reward accounts for the market

    # Now wait for the epoch to end
    utils.pause_until_new_epoch()

    # Now check and asset that NO reward payments have been made to the above parties
    # Check Trader 1 to ensure NO rewards are paid out
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[0]],
                                              expected_events=0)

    # Check Trader 2 to ensure NO rewards are paid out
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[1]],
                                              expected_events=0)

    # Check Liquidity provider (in this instance is the proposer of the market) to ensure NO rewards are paid out
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              expected_events=0)


@pytest.mark.full
@pytest.mark.trading_rewards
def test_trading_rewards_with_funded_reward_accounts_but_no_trading_activity(context):
    """
    0056-REWA-012, 0056-REWA-022, 0056-REWA-032
    Trading rewards are not paid out if there is NO trading activity
    even thought there are funds available in the corresponding reward accounts
    """
    # First set the networkMod params
    # Reset networkMod param to something reasonable

    transfer = transferMod.Transfers()

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    governMod.param_change(context, keyChange='validators.epoch.length', valChange="30s")
    utils.pause_until_new_epoch()

    # Create some Traders with balances
    new_traders = marketsTrading.traders(context, count=2, new_trader_set=True, deposit=True)
    # Create the Market
    governMod.market(context=context, create_new=True)

    # Create a Trade
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=context["MarketID"],
                                                           size=10,
                                                           price=960,
                                                           side="Buy",
                                                           trader=new_traders[0],
                                                           tforce="GTC",
                                                           )
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(context,
                                                             market=context["MarketID"],
                                                             size=10,
                                                             price=960,
                                                             side="Sell",
                                                             trader=new_traders[1],
                                                             tforce="GTC",
                                                             confirm_datanode=True
                                                             )

    # The above will create some trades , get the list of trades for the market and extract the fees elements
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    test_trade = next((t for t in market_trades if t['buyOrder'] == ord_id_buy), None)
    assert test_trade, f"Could not find trade for order {ord_id_buy}. Trade did not execute (?)"

    # Trade has happened in the current epoch, now wait for the current epoch to finish
    utils.pause_until_new_epoch()

    # Now that we are in the new epoch , fund all the reward accounts
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_asset = context["AssetID"]
    # Transfers to the All Fess Paid Rewards Accounts
    transfer.transfer_amount = 1234
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerPaidFees")["Name"]
    transfer.transfer_market = context["MarketID"]
    transfer.transfer_to_reward_account()

    # Transfers to the Maker Fees Received Rewards Accounts
    transfer.transfer_amount = 1342
    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerReceivedFees")["Name"]
    transfer.transfer_to_reward_account()

    # Transfers to the Liquidity Provision Fees Received Rewards Accounts
    transfer_amount = 1456
    transfer.transfer_to_account_type = accTypeDict.get("Reward_LPFees")["Name"]
    transfer.transfer_to_reward_account()

    # Now all the reward accounts are funded
    # Now wait for the current epoch to end
    utils.pause_until_new_epoch()

    # Check and asset that NO reward payments have been made to the above parties as NO trading activity has happened
    # Check Trader 1 to ensure NO rewards are paid out
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[0]],
                                              expected_events=0)

    # Check Trader 2 to ensure NO rewards are paid out
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[1]],
                                              expected_events=0)

    # Check Liquidity provider (in this instance is the proposer of the market) to ensure NO rewards are paid out
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              expected_events=0)


@pytest.mark.full
@pytest.mark.trading_rewards
def test_trading_rewards_multiple_markets_multiple_traders_multiple_rewards(context):
    """
    0056-REWA-001, 0056-REWA-002, 0056-REWA-010,0056-REWA-013,0056-REWA-020,0056-REWA-023,0056-REWA-030,0056-REWA-033
    """
    # First set the networkMod params
    # Reset networkMod param to something reasonable

    transfer = transferMod.Transfers()

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    governMod.param_change(context, keyChange='validators.epoch.length', valChange="60s")
    governMod.param_change(context, keyChange='transfer.fee.factor', valChange="0")
    utils.pause_until_new_epoch()

    # First create 4 traders for the trading rewards to be paid out to
    new_traders = marketsTrading.traders(context, count=4, new_trader_set=True, deposit=True)

    # Then we need 3 markets
    governMod.market(context=context, create_new=True, prefix="trading_rewards_market1")
    governMod.market(context=context, create_new=True, prefix="trading_rewards_market2")
    governMod.market(context=context, create_new=True, prefix="trading_rewards_market3")

    # Now we have everything , so then create trades in each market, so that we can pay out trading rewards
    # Create a trade for trading rewards market 1
    create_trade_for_market(context=context, market_id=context["trading_rewards_market1"], buy_trader=new_traders[0],
                            sell_trader=new_traders[1], size=10, price=960)
    create_trade_for_market(context=context, market_id=context["trading_rewards_market1"], buy_trader=new_traders[2],
                            sell_trader=new_traders[3], size=30, price=960)

    # Create trades for trading rewards market 2
    create_trade_for_market(context=context, market_id=context["trading_rewards_market2"], buy_trader=new_traders[0],
                            sell_trader=new_traders[1], size=5, price=960)
    create_trade_for_market(context=context, market_id=context["trading_rewards_market2"], buy_trader=new_traders[2],
                            sell_trader=new_traders[3], size=20, price=960)

    # Identify the accounts for the from and to accounts
    transfer.transfer_from_account = context["trader"][0][0]
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_market = context["MarketID"]
    # Identify and create the list of markets that we want to pay rewards for
    rewards_market_list = [context["MarketID"], context["trading_rewards_market1"], context["trading_rewards_market2"]]
    # Now that we have the trades in place , now place the recurring transfers
    # All set - perform the transfer one for each type of reward account
    transfer.recurring = True

    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerPaidFees")["Name"]
    transfer.transfer_amount = 118
    transfer.transfer_to_reward_account(rewards_market_list)
    transfer.transfer_to_account = vega_asset_id
    transfer.transfer_amount = 186
    transfer.transfer_to_reward_account(rewards_market_list)

    transfer.transfer_to_account_type = accTypeDict.get("Reward_MakerReceivedFees")["Name"]
    transfer.transfer_amount = 110
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_reward_account(rewards_market_list)
    transfer.transfer_to_account = vega_asset_id
    transfer.transfer_amount = 160
    transfer.transfer_to_reward_account(rewards_market_list)

    transfer.transfer_to_account_type = accTypeDict.get("Reward_LPFees")["Name"]
    transfer.transfer_amount = 124
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_reward_account(rewards_market_list)
    transfer.transfer_to_account = vega_asset_id
    transfer.transfer_amount = 174
    transfer.transfer_to_reward_account(rewards_market_list)

    transfer.transfer_to_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    transfer.transfer_amount = 150
    transfer.transfer_to_account = context["AssetID"]
    transfer.transfer_to_reward_account(rewards_market_list)
    transfer.transfer_to_account = vega_asset_id
    transfer.transfer_amount = 142
    transfer.transfer_to_reward_account(rewards_market_list)

    # Wait until the end of the epoch for the transfer to happen as this is a recurring transfer
    # which is processed after the epoch is finished
    utils.pause_until_new_epoch()
    # Now that the transfers have all executed, check if the transfers are calculated and dispatched correctly
    # Default Market - this should NOT have any transfers dispatched as there is NO trading in the epoch under test
    # However , there will be a transfer dispatch for the market proposer reward
    transfer.check_account_balance_from_events(event_type="Account", market_id=context["MarketID"],
                                               account_type=accTypeDict.get("Reward_MarketProposer")["Name"],
                                               balance="37500000000000000000",
                                               asset_id=context["AssetID"])

    # Market 1 - All reward accounts should have a balance
    maker_fees_paid_for_market = transfer.calculate_transfer_amounts(amount=118, asset_id=context["AssetID"], part=40,
                                                                total_parts=65)
    transfer.check_account_balance_from_events(event_type="Account", market_id=context["trading_rewards_market1"],
                                               account_type=accTypeDict.get("Reward_MakerPaidFees")["Name"],
                                               balance="72615384615384617200",
                                               asset_id=context["AssetID"])
    transfer.check_account_balance_from_events(event_type="Account", market_id=context["trading_rewards_market1"],
                                               account_type=accTypeDict.get("Reward_MakerReceivedFees")["Name"],
                                               balance="67692307692307694000",
                                               asset_id=context["AssetID"])
    transfer.check_account_balance_from_events(event_type="Account", market_id=context["trading_rewards_market1"],
                                               account_type=accTypeDict.get("Reward_LPFees")["Name"],
                                               balance="76307692307692309600",
                                               asset_id=context["AssetID"])
    transfer.check_account_balance_from_events(event_type="Account", market_id=context["trading_rewards_market1"],
                                               account_type=accTypeDict.get("Reward_MarketProposer")["Name"],
                                               balance="37500000000000000000",
                                               asset_id=context["AssetID"])

    # Market 2 - All reward accounts should have a balance
    transfer.check_account_balance_from_events(event_type="Account", market_id=context["trading_rewards_market2"],
                                               account_type=accTypeDict.get("Reward_MakerPaidFees")["Name"],
                                               balance="45384615384615382800",
                                               asset_id=context["AssetID"])
    transfer.check_account_balance_from_events(event_type="Account", market_id=context["trading_rewards_market2"],
                                               account_type=accTypeDict.get("Reward_MakerReceivedFees")["Name"],
                                               balance="42307692307692306000",
                                               asset_id=context["AssetID"])
    transfer.check_account_balance_from_events(event_type="Account", market_id=context["trading_rewards_market2"],
                                               account_type=accTypeDict.get("Reward_LPFees")["Name"],
                                               balance="47692307692307690400",
                                               asset_id=context["AssetID"])
    transfer.check_account_balance_from_events(event_type="Account", market_id=context["trading_rewards_market2"],
                                               account_type=accTypeDict.get("Reward_MarketProposer")["Name"],
                                               balance="37500000000000000000",
                                               asset_id=context["AssetID"])

    # Assert that the sum of the balances in the reward accounts add to the total dispatched
    # Assert the maker paid fees
    amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=118)
    maker_fees_paid_reward_total_market1 = 72615384615384617200
    maker_fees_paid_reward_total_market2 = 45384615384615382800
    assert maker_fees_paid_reward_total_market1 + maker_fees_paid_reward_total_market2 == amount, f"Taker fees Reward account balances don't add up to {amount}"

    # Assert the maker received fees
    amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=110)
    maker_fees_received_reward_total_market1 = 67692307692307694000
    maker_fees_received_reward_total_market2 = 42307692307692306000
    assert maker_fees_received_reward_total_market1 + maker_fees_received_reward_total_market2 == amount, f"Maker fees Reward account balances don't add up to {amount}"

    # Assert the LP Fees
    amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=124)
    assert 76307692307692309600 + 47692307692307690400 == amount, f"LP fees Reward account balances don't add up to {amount}"

    # Assert the market proposer rewards
    amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=150)
    assert 37500000000000000000 * 4 == amount, f"Market proposer Reward account balances don't add up to {amount}"

    # Now check if the reward payouts are correct
    # Check Taker fees rewards
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[3]],
                                              amount="54461538461538462900",
                                              reward_type="ACCOUNT_TYPE_REWARD_MAKER_PAID_FEES",
                                              market_id=context["trading_rewards_market1"], asset_id=context["AssetID"],
                                              percentage_reward="75")

    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[1]],
                                              amount="18153846153846154300",
                                              reward_type="ACCOUNT_TYPE_REWARD_MAKER_PAID_FEES",
                                              market_id=context["trading_rewards_market1"], asset_id=context["AssetID"],
                                              percentage_reward="25")

    assert 54461538461538462900 + 18153846153846154300 == maker_fees_paid_reward_total_market1, f"Taker fees rewards paid out don't match"

    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[3]],
                                              amount="36307692307692306240",
                                              reward_type="ACCOUNT_TYPE_REWARD_MAKER_PAID_FEES",
                                              market_id=context["trading_rewards_market2"], asset_id=context["AssetID"],
                                              percentage_reward="80")

    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[1]],
                                              amount="9076923076923076560",
                                              reward_type="ACCOUNT_TYPE_REWARD_MAKER_PAID_FEES",
                                              market_id=context["trading_rewards_market2"], asset_id=context["AssetID"],
                                              percentage_reward="20")

    assert 36307692307692306240 + 9076923076923076560 == maker_fees_paid_reward_total_market2, f"Taker fees rewards paid out don't match"

    # Check Maker fees rewards
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[2]],
                                              amount="50769230769230770500",
                                              reward_type="ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES",
                                              market_id=context["trading_rewards_market1"], asset_id=context["AssetID"],
                                              percentage_reward="75")

    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[0]],
                                              amount="16923076923076923500",
                                              reward_type="ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES",
                                              market_id=context["trading_rewards_market1"], asset_id=context["AssetID"],
                                              percentage_reward="25")

    assert 50769230769230770500 + 16923076923076923500 == maker_fees_received_reward_total_market1, f"Maker fees rewards paid out don't match"

    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[2]],
                                              amount="33846153846153844800",
                                              reward_type="ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES",
                                              market_id=context["trading_rewards_market2"], asset_id=context["AssetID"],
                                              percentage_reward="80")

    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[0]],
                                              amount="8461538461538461200",
                                              reward_type="ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES",
                                              market_id=context["trading_rewards_market2"], asset_id=context["AssetID"],
                                              percentage_reward="20")

    assert 33846153846153844800 + 8461538461538461200 == maker_fees_received_reward_total_market2, f"Maker fees rewards paid out don't match"

    # Check the rewards payout for the LP provider
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount="76307692307692309600",
                                              reward_type="ACCOUNT_TYPE_REWARD_LP_RECEIVED_FEES",
                                              market_id=context["trading_rewards_market1"], asset_id=context["AssetID"],
                                              percentage_reward="100")

    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount="47692307692307690400",
                                              reward_type="ACCOUNT_TYPE_REWARD_LP_RECEIVED_FEES",
                                              market_id=context["trading_rewards_market2"], asset_id=context["AssetID"],
                                              percentage_reward="100")

    # Check the rewards payout for the Market Proposer
    # There will be 4 reward payouts for the 4 markets
    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount="37500000000000000000",
                                              reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=context["MarketID"], asset_id=context["AssetID"],
                                              percentage_reward="100")

    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount="37500000000000000000",
                                              reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=context["trading_rewards_market1"], asset_id=context["AssetID"],
                                              percentage_reward="100")

    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount="37500000000000000000",
                                              reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=context["trading_rewards_market2"], asset_id=context["AssetID"],
                                              percentage_reward="100")

    transfer.check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                              amount="37500000000000000000",
                                              reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                              market_id=context["trading_rewards_market3"], asset_id=context["AssetID"],
                                              percentage_reward="100")


def create_trade_for_market(context=None, market_id=None, buy_trader=None, sell_trader=None, size=None, price=None):
    # Create a Trade
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=market_id,
                                                           size=size,
                                                           price=price,
                                                           side="Buy",
                                                           trader=buy_trader,
                                                           tforce="GTC",
                                                           )
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(context,
                                                             market=market_id,
                                                             size=size,
                                                             price=price,
                                                             side="Sell",
                                                             trader=sell_trader,
                                                             tforce="GTC",
                                                             confirm_datanode=True
                                                             )


def get_market_cumulative_trade_volume(market_id):
    market_cumulative_trade_volume = 0
    # Retrieve and store the market decimal places
    market_decimal_places = int(marketsTrading.get_market(marketId=market_id)["decimalPlaces"])
    market_scale_precision = 10 ** market_decimal_places
    market_details = marketsTrading.get_market(marketId=market_id)
    market_settlement_asset = market_details["tradableInstrument"]["instrument"]["future"]["settlementAsset"]
    settlement_asset_quantum = int(astsMod.get_asset_by_id(asset=market_settlement_asset)["details"]["quantum"])
    # Retrieve the list of trades for the market and iterate and calculate size * price
    market_trades = marketsTrading.GetTradesForMarket(marketId=market_id)
    logging.info(f"List of trades for market {market_id} is {market_trades}")

    for trade in market_trades:
        market_cumulative_trade_volume = market_cumulative_trade_volume + (
                int(trade["size"]) / market_scale_precision * int(trade["price"]) / market_scale_precision)

    logging.info(f"Calculated market cumulative trade volume is {market_cumulative_trade_volume}")
    market_cumulative_trade_volume = market_cumulative_trade_volume * settlement_asset_quantum
    return market_cumulative_trade_volume


def calculate_market_threshold_value(market_id):
    # Retrieve the quantum value of the settlement asset and store for calcs
    market_details = marketsTrading.get_market(marketId=market_id)
    market_settlement_asset = market_details["tradableInstrument"]["instrument"]["future"]["settlementAsset"]
    settlement_asset_quantum = int(astsMod.get_asset_by_id(asset=market_settlement_asset)["details"]["quantum"])
    logging.info(f"Settlement Asset quantum is {settlement_asset_quantum}")

    # Retrieve the rewards.marketCreationQuantumMultiple network param for calcs
    market_quantum_multiple = int(networkMod.return_network_param("rewards.marketCreationQuantumMultiple"))
    logging.info(f"Market Creation Quantum multiple param rewards.marketCreationQuantumMultiple value is {market_quantum_multiple} ")
    # Market threshold is the product of settlement quantum and network param rewards.marketCreationQuantumMultiple
    market_threshold = settlement_asset_quantum * market_quantum_multiple
    logging.info(f"Calculated market threshold for rewards payout is {market_threshold}")
    return market_threshold


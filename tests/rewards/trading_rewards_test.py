import json
import time

import pytest

from modules.assetsMod import astsMod
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.bankingMod import bankingMod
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
    #USDT -> AssetID in this test
    astsMod.create_asset(context=context, create_new=True)


    # Create the Market
    governMod.market(context=context)
    networkMod.stakeholders(context, force_new=True,
                           stakeholder_type=('trader', 2, governMod.token_threshold(type='NetworkParam')))

    # Deposit tokens for the traders to be used for the rewards transfers
    deposit_asset_id_tokens = 5000

    token = network.Token()

    network.ERC20Bridge().erc20_deposits(context, token, context["trader"][0][0], networkMod.get_eth_accounts()[8],
                                             deposit_asset_id_tokens,
                                             True, True)

@pytest.mark.full
@pytest.mark.trading_rewards
def test_funding_reward_accounts_oneoff(context):
    """
    0056-REWA-001
    Funding of reward accounts
    As a user I can transfer funds from a general account I control to reward account.
    """
    # Wait for a fresh epoch to start the tests
    utils.pause_until_new_epoch()

    # Reset networkMod param to something reasonable
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="30s")
    utils.pause_until_new_epoch()

    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["AssetID"]

    # All set - perform the transfer one for each type of reward account
    initiate_transfer(context=context, transfer_to_account=transfer_to_account, account_type="Reward_TakerFees",
                      transfer_amount1=143, transfer_amount2=156, recurring=False)

    initiate_transfer(context=context, transfer_to_account=transfer_to_account, account_type="Reward_MakerFees",
                      transfer_amount1=132, transfer_amount2=165, recurring=False)

    initiate_transfer(context=context, transfer_to_account=transfer_to_account, account_type="Reward_LPFees",
                      transfer_amount1=112, transfer_amount2=148, recurring=False)

    initiate_transfer(context=context, transfer_to_account=transfer_to_account, account_type="Reward_MarketProposer",
                      transfer_amount1=165, transfer_amount2=127, recurring=False)


@pytest.mark.full
@pytest.mark.trading_rewards
def test_funding_reward_accounts_recurring(context):
    """
    0056-REWA-001
    Funding of reward accounts
    As a user I can transfer funds from a general account I control to reward account.
    """
    # Wait for a fresh epoch to start the tests
    utils.pause_until_new_epoch()

    # Reset networkMod param to something reasonable
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="30s")
    utils.pause_until_new_epoch()

    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["AssetID"]

    # Make sure there is a trade for the market in this epoch to make sure the reward transfers materialise
    # and money movement into the reward acc actually happens
    # Create a Trade
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=context["MarketID"],
                                                           size=10,
                                                           price=960,
                                                           side="Buy",
                                                           trader=context["trader"][0][0],
                                                           tforce="GTC",
                                                           )
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(context,
                                                             market=context["MarketID"],
                                                             size=10,
                                                             price=960,
                                                             side="Sell",
                                                             trader=context["trader"][1][0],
                                                             tforce="GTC",
                                                             confirm_datanode=True
                                                             )

    # All set - perform the transfer
    # All set - perform the transfer one for each type of reward account
    initiate_transfer(context=context, transfer_to_account=transfer_to_account, account_type="Reward_TakerFees",
                      transfer_amount1=118.34, transfer_amount2=186.56, recurring=True)

    initiate_transfer(context=context, transfer_to_account=transfer_to_account, account_type="Reward_MakerFees",
                      transfer_amount1=110.25, transfer_amount2=160.36, recurring=True)

    initiate_transfer(context=context, transfer_to_account=transfer_to_account, account_type="Reward_LPFees",
                      transfer_amount1=124.76, transfer_amount2=174.564, recurring=True)

    initiate_transfer(context=context, transfer_to_account=transfer_to_account, account_type="Reward_MarketProposer",
                      transfer_amount1=132.567, transfer_amount2=142.32, recurring=True)

    # Wait until the end of the epoch for the transfer to happen as this is a recurring transfer
    # which is processed after the epoch is finished
    utils.pause_until_new_epoch()

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    # Check the reward account balances from the events
    check_reward_account_balances(context=context, account_type="Reward_TakerFees", transfer_amount1=118.34,
                                  transfer_amount2=186.56)
    check_reward_account_balances(context=context, account_type="Reward_MakerFees", transfer_amount1=110.25,
                                  transfer_amount2=160.36)
    check_reward_account_balances(context=context, account_type="Reward_LPFees", transfer_amount1=124.76,
                                  transfer_amount2=174.564)

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=132.567)
    check_account_balance_from_events(event_type="Account", market_id=context["MarketID"],
                                      account_type="Reward_MarketProposer", balance=str(transfer_amount),
                                      asset_id=context["AssetID"])


@pytest.mark.full
@pytest.mark.trading_rewards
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
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    # Create the Market
    ordersMod.reset_market(context=context, market=context["MarketID"])

    # Set epoch length to a higher number
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="30s")
    utils.pause_until_new_epoch()
    now = int(networkMod.get_api_epoch_data()["seq"])

    # Create the Market
    ordersMod.reset_market(context=context, market=context["MarketID"])
    # Identify the accounts for the from and to accounts
    transfer_to_account = context["AssetID"]
    reward_account_type = "Reward_MarketProposer"

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=10000)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type=reward_account_type,
                               transfer_amount=transfer_amount)

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=20000)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=vega_asset_id, account_type=reward_account_type,
                               transfer_amount=transfer_amount)

    order_profile_dict = [
        {"market": context["MarketID"], 'size': 999, 'price': 1000, 'side': 'Buy', 'trader': context["trader"][0][0], 'tforce': 'GTC'},
        {"market": context["MarketID"], 'size': 999, 'price': 1000, 'side': 'Sell', 'trader': context["trader"][1][0], 'tforce': 'GTC'},
    ]
    utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

    # First epoch end
    utils.wait_for_epoch(target_epoch=now + 1)


    # Ensure there is NO rewards payout
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                     amount=0, reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                     market_id=context["MarketID"], asset_id=context["AssetID"], expected_events=0)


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
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    # Deposit tokens for the traders to be used for the rewards transfers
    deposit_asset_id_tokens = 5000

    token = network.Token()

    network.ERC20Bridge().erc20_deposits(context, token, context["trader"][0][0], networkMod.get_eth_accounts()[8],
                                         deposit_asset_id_tokens,
                                         True, True)

    # Create the Market
    ordersMod.reset_market(context=context, market=context["MarketID"])

    # Set epoch length to a higher number
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="30s")
    utils.pause_until_new_epoch()
    now = int(networkMod.get_api_epoch_data()["seq"])

    # Identify the accounts for the from and to accounts
    reward_account_type = "Reward_MarketProposer"
    transfer_to_account = context["AssetID"]

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=100)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type=reward_account_type,
                               transfer_amount=transfer_amount)

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=200)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=vega_asset_id, account_type="Reward_MarketProposer",
                               transfer_amount=transfer_amount)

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

    # The above will create some trades , get the list of trades for the market and extract the fees elements
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    test_trade = next((t for t in market_trades), None)
    logging.info(f"List of Trades for Market is {market_trades}")
    logging.info(f"Test trade is {test_trade}")

    # Ensure there is NO rewards payout
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                     amount="0", reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                     market_id=context["MarketID"], asset_id=context["AssetID"],
                                     percentage_reward="100")

    # First epoch end
    utils.wait_for_epoch(target_epoch=now + 1)

    order_profile_dict = [
        {"market": context["MarketID"], 'size': 2, 'price': 1000, 'side': 'Buy', 'trader': context["trader"][0][0],
         'tforce': 'GTC'},
        {"market": context["MarketID"], 'size': 2, 'price': 1000, 'side': 'Sell', 'trader': context["trader"][1][0],
         'tforce': 'GTC'},
    ]
    utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

    # Ensure there are rewards payout
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                     amount=0, reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                     market_id=context["MarketID"], asset_id=context["AssetID"], expected_events=0)


    # Second epoch end
    utils.wait_for_epoch(target_epoch=now + 2)

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=100)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type=reward_account_type,
                               transfer_amount=transfer_amount)

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=200)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=vega_asset_id, account_type=reward_account_type,
                               transfer_amount=transfer_amount)

    # Ensure there are rewards payout
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                     amount=0, reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                     market_id=context["MarketID"], asset_id=context["AssetID"], expected_events=0)

    # Third epoch end
    utils.wait_for_epoch(target_epoch=now + 3)


@pytest.mark.skip(reason='https://github.com/vegaprotocol/vega/issues/5537')
@pytest.mark.full
def test_transfer_to_market_insurance_account(context):
    """
    When a market opens for trading, there is an insurance account that is able to be used by that market for THE settlement asset of that market. (0013-ACCT-020)
    Only transfer requests move money in or out of the insurance account. (0013-ACCT-PENDING-021)
    """
    # First set the networkMod params
    # Reset networkMod param to something reasonable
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
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["MarketID"]

    # All set - perform the transfer
    # below transfer NOt working - Defect Raised - https://github.com/vegaprotocol/vega/issues/5537
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1432)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type=insurance_account_type,
                               transfer_amount=transfer_amount)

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
    reward_account_type = "Reward_MarketProposer"
    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["AssetID"]

    # All set - perform the transfers

    transfer_amount1 = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1765)
    transfer_to_reward_account(context=context, market_id=context["Rewards_Market1"],
                               transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type=reward_account_type,
                               transfer_amount=transfer_amount1)

    transfer_amount2 = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1329)
    transfer_to_reward_account(context=context, market_id=context["Rewards_Market2"],
                               transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type=reward_account_type,
                               transfer_amount=transfer_amount2)

    # Wait for an epoch to pass
    utils.pause_until_new_epoch()

    # Ensure the rewards are paid out - check events
    check_reward_payouts_from_events(event_type="Rewards", party_id=market1_proposer,
                                     amount=str(transfer_amount1), reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                     market_id=context["Rewards_Market1"], asset_id=context["AssetID"],
                                     percentage_reward="100")

    check_reward_payouts_from_events(event_type="Rewards", party_id=market2_proposer,
                                     amount=str(transfer_amount2), reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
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

    # The above will create some trades , get the list of trades for the market and extract the fees elements
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    test_trade = next((t for t in market_trades), None)
    logging.info(f"List of Trades for Market is {market_trades}")
    logging.info(f"Test trade is {test_trade}")

    # Ensure there is NO rewards payout
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                     amount="0", reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                     market_id=context["MarketID"], asset_id=context["AssetID"],
                                     percentage_reward="100")

    # First epoch end
    utils.wait_for_epoch(target_epoch=now + 1)

    order_profile_dict = [
        {"market": context["MarketID"], 'size': 2, 'price': 1000, 'side': 'Buy', 'trader': context["trader"][0][0],
         'tforce': 'GTC'},
        {"market": context["MarketID"], 'size': 2, 'price': 1000, 'side': 'Sell', 'trader': context["trader"][1][0],
         'tforce': 'GTC'},
    ]
    utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

    # Ensure there are rewards payout
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                     amount=0, reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                     market_id=context["MarketID"], asset_id=context["AssetID"], expected_events=0)

    # Second epoch end
    utils.wait_for_epoch(target_epoch=now + 2)

    # Ensure there are rewards payout
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                     amount=0, reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                     market_id=context["MarketID"], asset_id=context["AssetID"], expected_events=0)

    # Third epoch end
    utils.wait_for_epoch(target_epoch=now + 3)

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=100)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type=reward_account_type,
                               transfer_amount=transfer_amount)

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=200)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=vega_asset_id, account_type=reward_account_type,
                               transfer_amount=transfer_amount)

    # Ensure there are rewards payout
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                     amount=0, reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                     market_id=context["MarketID"], asset_id=context["AssetID"], expected_events=0)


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
    logging.info(f"List of Trades for Market is {market_trades}")
    logging.info(f"Test trade is {test_trade}")

    # Make a Transfer
    # Create the Transfer
    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    logging.info(f"Transfer FROM pubkey is {context['trader'][0][1]}")
    transfer_to_account = context["AssetID"]
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    # All set - perform the transfer to all 4 Reward Accounts
    # Transfers to the Market Proposer Rewards Accounts
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1122)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type="Reward_MarketProposer",
                               transfer_amount=transfer_amount)

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=1768)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=vega_asset_id, account_type="Reward_MarketProposer",
                               transfer_amount=transfer_amount)

    # Transfers to the All Fess Paid Rewards Accounts
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1234)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type="Reward_TakerFees",
                               transfer_amount=transfer_amount)

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=1876)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=vega_asset_id, account_type="Reward_TakerFees", transfer_amount=transfer_amount)

    # Transfers to the Maker Fees Received Rewards Accounts
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1342)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type="Reward_MakerFees",
                               transfer_amount=transfer_amount)

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=1654)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=vega_asset_id, account_type="Reward_MakerFees", transfer_amount=transfer_amount)

    # Transfers to the Liquidity Provision Fees Received Rewards Accounts
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1456)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type="Reward_LPFees",
                               transfer_amount=transfer_amount)

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=1298)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=vega_asset_id, account_type="Reward_LPFees", transfer_amount=transfer_amount)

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
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[0]],
                                     expected_events=0)

    # Check Trader 2 to ensure NO rewards are paid out
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[1]],
                                     expected_events=0)

    # Check Liquidity provider (in this instance is the proposer of the market) to ensure NO rewards are paid out
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1], expected_events=0)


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
    transfer_to_account = context["AssetID"]
    # Transfers to the All Fess Paid Rewards Accounts
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1234)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type="Reward_TakerFees",
                               transfer_amount=transfer_amount)

    # Transfers to the Maker Fees Received Rewards Accounts
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1342)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type="Reward_MakerFees",
                               transfer_amount=transfer_amount)

    # Transfers to the Liquidity Provision Fees Received Rewards Accounts
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1456)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type="Reward_LPFees",
                               transfer_amount=transfer_amount)

    # Now all the reward accounts are funded
    # Now wait for the current epoch to end
    utils.pause_until_new_epoch()

    # Check and asset that NO reward payments have been made to the above parties as NO trading activity has happened
    # Check Trader 1 to ensure NO rewards are paid out
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[0]],
                                     expected_events=0)

    # Check Trader 2 to ensure NO rewards are paid out
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[1]],
                                     expected_events=0)

    # Check Liquidity provider (in this instance is the proposer of the market) to ensure NO rewards are paid out
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1], expected_events=0)


@pytest.mark.full
@pytest.mark.trading_rewards
def test_trading_rewards_multiple_markets_multiple_traders_multiple_rewards(context):
    """
    0056-REWA-001, 0056-REWA-002, 0056-REWA-010,0056-REWA-013,0056-REWA-020,0056-REWA-023,0056-REWA-030,0056-REWA-033
    """
    # First set the networkMod params
    # Reset networkMod param to something reasonable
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
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["AssetID"]

    # Identify and create the list of markets that we want to pay rewards for
    rewards_market_list = [context["MarketID"], context["trading_rewards_market1"], context["trading_rewards_market2"]]
    rewards_market_list = []
    # Now that we have the trades in place , now place the recurring transfers
    # All set - perform the transfer one for each type of reward account

    initiate_transfer(context=context, transfer_to_account=transfer_to_account, account_type="Reward_TakerFees",
                      transfer_amount1=118, transfer_amount2=186, recurring=True, market_list=rewards_market_list)

    initiate_transfer(context=context, transfer_to_account=transfer_to_account, account_type="Reward_MakerFees",
                      transfer_amount1=110, transfer_amount2=160, recurring=True, market_list=rewards_market_list)

    initiate_transfer(context=context, transfer_to_account=transfer_to_account, account_type="Reward_LPFees",
                      transfer_amount1=124, transfer_amount2=174, recurring=True, market_list=rewards_market_list)

    initiate_transfer(context=context, transfer_to_account=transfer_to_account, account_type="Reward_MarketProposer",
                      transfer_amount1=150, transfer_amount2=142, recurring=True, market_list=rewards_market_list)

    # Wait until the end of the epoch for the transfer to happen as this is a recurring transfer
    # which is processed after the epoch is finished
    utils.pause_until_new_epoch()
    # Now that the transfers have all executed, check if the transfers are calculated and dispatched correctly
    # Default Market - this should NOT have any transfers dispatched as there is NO trading in the epoch under test
    # However , there will be a transfer dispatch for the market proposer reward
    check_account_balance_from_events(event_type="Account", market_id=context["MarketID"],
                                      account_type="Reward_MarketProposer", balance="37500000000000000000",
                                      asset_id=context["AssetID"])

    # Market 1 - All reward accounts should have a balance
    taker_fees_for_market = calculate_transfer_amounts(amount=118, asset_id=context["AssetID"], part=40, total_parts=65)
    check_account_balance_from_events(event_type="Account", market_id=context["trading_rewards_market1"],
                                      account_type="Reward_TakerFees", balance="72615384615384617200",
                                      asset_id=context["AssetID"])
    check_account_balance_from_events(event_type="Account", market_id=context["trading_rewards_market1"],
                                      account_type="Reward_MakerFees", balance="67692307692307694000",
                                      asset_id=context["AssetID"])
    check_account_balance_from_events(event_type="Account", market_id=context["trading_rewards_market1"],
                                      account_type="Reward_LPFees", balance="76307692307692309600",
                                      asset_id=context["AssetID"])
    check_account_balance_from_events(event_type="Account", market_id=context["trading_rewards_market1"],
                                      account_type="Reward_MarketProposer", balance="37500000000000000000",
                                      asset_id=context["AssetID"])

    # Market 2 - All reward accounts should have a balance
    check_account_balance_from_events(event_type="Account", market_id=context["trading_rewards_market2"],
                                      account_type="Reward_TakerFees", balance="45384615384615382800",
                                      asset_id=context["AssetID"])
    check_account_balance_from_events(event_type="Account", market_id=context["trading_rewards_market2"],
                                      account_type="Reward_MakerFees", balance="42307692307692306000",
                                      asset_id=context["AssetID"])
    check_account_balance_from_events(event_type="Account", market_id=context["trading_rewards_market2"],
                                      account_type="Reward_LPFees", balance="47692307692307690400",
                                      asset_id=context["AssetID"])
    check_account_balance_from_events(event_type="Account", market_id=context["trading_rewards_market2"],
                                      account_type="Reward_MarketProposer", balance="37500000000000000000",
                                      asset_id=context["AssetID"])

    # Assert that the sum of the balances in the reward accounts add to the total dispatched
    # Assert the taker fees
    amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=118)
    taker_fees_reward_total_market1 = 72615384615384617200
    taker_fees_reward_total_market2 = 45384615384615382800
    assert taker_fees_reward_total_market1 + taker_fees_reward_total_market2 == amount, f"Taker fees Reward account balances don't add up to {amount}"

    # Assert the Maker fees
    amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=110)
    maker_fees_reward_total_market1 = 67692307692307694000
    maker_fees_reward_total_market2 = 42307692307692306000
    assert maker_fees_reward_total_market1 + maker_fees_reward_total_market2 == amount, f"Maker fees Reward account balances don't add up to {amount}"

    # Assert the LP Fees
    amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=124)
    assert 76307692307692309600 + 47692307692307690400 == amount, f"LP fees Reward account balances don't add up to {amount}"

    # Assert the market proposer rewards
    amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=150)
    assert 37500000000000000000 * 4 == amount, f"Market proposer Reward account balances don't add up to {amount}"

    # Now check if the reward payouts are correct
    # Check Taker fees rewards
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[3]],
                                     amount="54461538461538462900", reward_type="ACCOUNT_TYPE_REWARD_TAKER_PAID_FEES",
                                     market_id=context["trading_rewards_market1"], asset_id=context["AssetID"],
                                     percentage_reward="75")

    check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[1]],
                                     amount="18153846153846154300", reward_type="ACCOUNT_TYPE_REWARD_TAKER_PAID_FEES",
                                     market_id=context["trading_rewards_market1"], asset_id=context["AssetID"],
                                     percentage_reward="25")

    assert 54461538461538462900 + 18153846153846154300 == taker_fees_reward_total_market1, f"Taker fees rewards paid out don't match"

    check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[3]],
                                     amount="36307692307692306240", reward_type="ACCOUNT_TYPE_REWARD_TAKER_PAID_FEES",
                                     market_id=context["trading_rewards_market2"], asset_id=context["AssetID"],
                                     percentage_reward="80")

    check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[1]],
                                     amount="9076923076923076560", reward_type="ACCOUNT_TYPE_REWARD_TAKER_PAID_FEES",
                                     market_id=context["trading_rewards_market2"], asset_id=context["AssetID"],
                                     percentage_reward="20")

    assert 36307692307692306240 + 9076923076923076560 == taker_fees_reward_total_market2, f"Taker fees rewards paid out don't match"

    # Check Maker fees rewards
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[2]],
                                     amount="50769230769230770500",
                                     reward_type="ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES",
                                     market_id=context["trading_rewards_market1"], asset_id=context["AssetID"],
                                     percentage_reward="75")

    check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[0]],
                                     amount="16923076923076923500",
                                     reward_type="ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES",
                                     market_id=context["trading_rewards_market1"], asset_id=context["AssetID"],
                                     percentage_reward="25")

    assert 50769230769230770500 + 16923076923076923500 == maker_fees_reward_total_market1, f"Maker fees rewards paid out don't match"

    check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[2]],
                                     amount="33846153846153844800",
                                     reward_type="ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES",
                                     market_id=context["trading_rewards_market2"], asset_id=context["AssetID"],
                                     percentage_reward="80")

    check_reward_payouts_from_events(event_type="Rewards", party_id=context["pubkeys"][new_traders[0]],
                                     amount="8461538461538461200",
                                     reward_type="ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES",
                                     market_id=context["trading_rewards_market2"], asset_id=context["AssetID"],
                                     percentage_reward="20")

    assert 33846153846153844800 + 8461538461538461200 == maker_fees_reward_total_market2, f"Maker fees rewards paid out don't match"

    # Check the rewards payout for the LP provider
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                     amount="76307692307692309600", reward_type="ACCOUNT_TYPE_REWARD_LP_RECEIVED_FEES",
                                     market_id=context["trading_rewards_market1"], asset_id=context["AssetID"],
                                     percentage_reward="100")

    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                     amount="47692307692307690400", reward_type="ACCOUNT_TYPE_REWARD_LP_RECEIVED_FEES",
                                     market_id=context["trading_rewards_market2"], asset_id=context["AssetID"],
                                     percentage_reward="100")

    # Check the rewards payout for the Market Proposer
    # There will be 4 reward payouts for the 4 markets
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                     amount="37500000000000000000", reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                     market_id=context["MarketID"], asset_id=context["AssetID"],
                                     percentage_reward="100")

    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                     amount="37500000000000000000", reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                     market_id=context["trading_rewards_market1"], asset_id=context["AssetID"],
                                     percentage_reward="100")

    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                     amount="37500000000000000000", reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                     market_id=context["trading_rewards_market2"], asset_id=context["AssetID"],
                                     percentage_reward="100")

    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                     amount="37500000000000000000", reward_type="ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                                     market_id=context["trading_rewards_market3"], asset_id=context["AssetID"],
                                     percentage_reward="100")


def calculate_transfer_amounts(amount=None, asset_id=None, part=None, total_parts=None):
    amount = astsMod.scale_to_asset_decimal_places(asset=asset_id, amount=amount)
    transfer_amount = int(part / total_parts * amount)
    return transfer_amount


def check_account_balance_from_events(event_type=None, max_wait=5, market_id=None, account_type=None, balance=None,
                                      asset_id=None):
    account_type = accTypeDict.get(account_type)["Name"]

    if market_id is None:
        search_list = [account_type, balance, asset_id]
    else:
        search_list = [account_type, balance, asset_id, market_id]
    account_balances = utils.scan_events(busEventTypeDict.get(event_type)["Name"],
                                         tmout=time.time() + max_wait,
                                         marketId=market_id,
                                         search_list=search_list
                                         )

    # Assert the data
    for acc_balance in account_balances:
        logging.info(f"Reward Acc {account_type} is {acc_balance}")
        acc_balance = json.loads(acc_balance)
        assert acc_balance["account"]["balance"] == balance
        assert acc_balance["account"]["asset"] == asset_id
        if market_id is None:
            assert acc_balance["account"]["marketId"] == "!"
        else:
            assert acc_balance["account"]["marketId"] == market_id
        assert acc_balance["account"]["type"] == account_type


def check_reward_payouts_from_events(event_type=None, max_wait=5, party_id=None, amount=None,
                                     reward_type=None, market_id=None,
                                     asset_id=None, percentage_reward=None, expected_events=None):
    if amount is None and asset_id is None:
        search_list = [party_id]
    else:
        search_list = [party_id, amount, asset_id, reward_type, market_id]
    reward_payouts = utils.scan_events(busEventTypeDict.get(event_type)["Name"],
                                       tmout=time.time() + max_wait,
                                       search_list=search_list
                                       )

    # Assert the data
    if expected_events == 0:
        assert reward_payouts == [], f"Expected no events BUT received {reward_payouts}"
    else:
        for reward_payout in reward_payouts:
            logging.info(f"Reward Payout is {reward_payout}")
            reward_payout = json.loads(reward_payout)
            assert reward_payout["rewardPayout"]["party"] == party_id
            assert reward_payout["rewardPayout"]["asset"] == asset_id
            assert reward_payout["rewardPayout"]["amount"] == amount
            assert reward_payout["rewardPayout"]["percentOfTotalReward"] == percentage_reward


def transfer_to_reward_account(context=None, market_id=None, transfer_to_account=None, account_type=None,
                               asset_id=None, transfer_amount=None, recurring=False, reward_market_list=None):
    transfers = bankingMod.Transfers(context=context,
                                     transfer_to_account=transfer_to_account,
                                     transfer_asset=asset_id,
                                     transfer_market=market_id,
                                     transfer_to_account_type=account_type,
                                     transfer_amount=str(transfer_amount))
    if recurring is False:
        transfers.transfer_oneoff()
        # If one off transfer to reward accounts , they will NOT have the market ID
        check_account_balance_from_events(event_type="Account", market_id=None,
                                          account_type=account_type, balance=str(transfer_amount),
                                          asset_id=asset_id)
    else:
        epoch = networkMod.getEpochData()
        start_epoch = epoch.epoch.seq
        transfers.transfer_recurring_with_dispatch_strategy(transfer_start_epoch=start_epoch,
                                                            transfer_number_of_recurrences=3,
                                                            transfer_factor="1", reward_market_list=reward_market_list)
        # In case of recursive transfers , the individual reward acc balance should be checked separately from the tests


def initiate_transfer(context=None, transfer_to_account=None, account_type=None, transfer_amount1=None,
                      transfer_amount2=None, recurring=False, market_list=None):
    # The below transfer is from a user's general account to an asset's/market Reward account
    # The transfer is in the same asset as the actual asset

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=transfer_amount1)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type=account_type,
                               transfer_amount=transfer_amount, recurring=recurring, reward_market_list=market_list)

    # All set - perform the transfer - VEGA tokens
    # The below transfer is a transfer to VEGA tokens from a user's general account to an asset's/market Reward account
    # The transfer is in VEGA tokens for the asset/market
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=transfer_amount2)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=vega_asset_id,
                               asset_id=vega_asset_id, account_type=account_type, transfer_amount=transfer_amount,
                               recurring=recurring, reward_market_list=market_list)


def check_reward_account_balances(context=None, account_type=None, transfer_amount1=None, transfer_amount2=None):
    # Check the reward account balance from the events
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=transfer_amount1)
    check_account_balance_from_events(event_type="Account", market_id=context["MarketID"],
                                      account_type=account_type, balance=str(transfer_amount),
                                      asset_id=context["AssetID"])

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    # Check the reward account balance from the events
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=transfer_amount2)
    check_account_balance_from_events(event_type="Account", market_id=context["MarketID"],
                                      account_type=account_type, balance=str(transfer_amount),
                                      asset_id=vega_asset_id)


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

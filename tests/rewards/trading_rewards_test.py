from decimal import Decimal
import cmd
import logging
import time
import json
import calendar

import pytest

from modules.assetsMod import astsMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.bankingMod import bankingMod
from modules.acctsMod import accountsMod
from modules.govMod import governMod
from modules.utils import utils
from modules.apiMod import apiMod
from modules.walletMod import walletsMod
from modules.smartContractsMod import contractMod
from managers import layer
from modules.govMod.governMod import Market, NetworkParam, Genesis
from settings import *

np = Genesis()

prep_data = layer.Prep_data()


def add_aprec(asset, amount):
    return astsMod.scale_to_asset_decimal_places(asset=asset, amount=amount)


@pytest.fixture(scope='module', autouse=True)
def rewards_asset_setup(context):
    # Create a new Asset for the rewards tests to use
    prep_data.create_asset(context=context, create_new=True)
    # Create the Market
    prep_data.market(context=context)
    prep_data.stakeholders(context, force_new=True,
                           stakeholder_type=('trader', 2, governMod.token_threshold(type='np')))
    # Deposit Vega tokens for the trader to be used for the rewards transfer
    deposit_vega_tokens = 1000
    contractMod.erc20_deposits(context, context["trader"][0][0], contractMod.get_eth_accounts()[8], deposit_vega_tokens,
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

    # Reset network param to something reasonable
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

    # Reset network param to something reasonable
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
                      transfer_amount1=118, transfer_amount2=186, recurring=True)

    initiate_transfer(context=context, transfer_to_account=transfer_to_account, account_type="Reward_MakerFees",
                      transfer_amount1=110, transfer_amount2=160, recurring=True)

    initiate_transfer(context=context, transfer_to_account=transfer_to_account, account_type="Reward_LPFees",
                      transfer_amount1=124, transfer_amount2=174, recurring=True)

    initiate_transfer(context=context, transfer_to_account=transfer_to_account, account_type="Reward_MarketProposer",
                      transfer_amount1=132, transfer_amount2=142, recurring=True)

    # Wait until the end of the epoch for the transfer to happen as this is a recurring transfer
    # which is processed after the epoch is finished
    utils.pause_until_new_epoch()

    vega_asset_id = contractMod.return_erc20_asset_id()[1]

    # Check the reward account balances from the events
    check_reward_account_balances(context=context, account_type="Reward_TakerFees", transfer_amount1=118,
                                  transfer_amount2=186)
    check_reward_account_balances(context=context, account_type="Reward_MakerFees", transfer_amount1=110,
                                  transfer_amount2=160)
    check_reward_account_balances(context=context, account_type="Reward_LPFees", transfer_amount1=124,
                                  transfer_amount2=174)

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=132)
    check_account_balance_from_events(event_type="Account", market_id=context["MarketID"],
                                      account_type="Reward_MarketProposer", balance=str(transfer_amount),
                                      asset_id=context["AssetID"])


@pytest.mark.full
@pytest.mark.trading_rewards
def test_distribute_market_proposer_rewards_one_market(context):
    """
    0056-REWA-041
    Distributing market creation rewards - eligible are paid no more than once
    """
    # First set the network params
    # Reset network param to something reasonable
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="30s")
    utils.pause_until_new_epoch()

    # Create the Market
    prep_data.market(context=context, create_new=True)

    # Create the Transfer
    # reward_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    reward_account_type = "Reward_MarketProposer"
    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["AssetID"]

    # All set - perform the transfer

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1432)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type=reward_account_type,
                               transfer_amount=transfer_amount)

    # Wait for an epoch to pass
    utils.pause_until_new_epoch()

    # Ensure the rewards are paid out - check events
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][0],
                                     amount=str(transfer_amount), asset_id=context["AssetID"],
                                     percentage_reward="100")

    # Make another transfer
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1765)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type=reward_account_type,
                               transfer_amount=transfer_amount)
    # Wait for another epoch
    utils.pause_until_new_epoch()

    # Ensure there is NO rewards payout
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][0],
                                     amount=str(transfer_amount), asset_id=context["AssetID"])


@pytest.mark.full
@pytest.mark.trading_rewards
def test_distribute_market_proposer_rewards_two_markets(context):
    """
    0056-REWA-004
    Disribute Market Proposer Rewards
    """
    # First set the network params
    # Reset network param to something reasonable
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="1m")
    utils.pause_until_new_epoch()

    # Create the Markets
    prep_data.market(context=context, prefix="Rewards_Market1", create_new=True)

    # We need a new proposer for the second market - so save and clear out those values from context
    market1_proposer = context["valid_proposer"][0][1]
    logging.info(f"Market1 Proposer is {market1_proposer}")
    prep_data.stakeholders(context=context, force_new=True)
    # Create the second market
    prep_data.market(context=context, prefix="Rewards_Market2", create_new=True)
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
                                     amount=str(transfer_amount1), asset_id=context["AssetID"],
                                     percentage_reward="100")

    check_reward_payouts_from_events(event_type="Rewards", party_id=market2_proposer,
                                     amount=str(transfer_amount2), asset_id=context["AssetID"],
                                     percentage_reward="100")


@pytest.mark.full
@pytest.mark.trading_rewards
def test_distribute_market_proposer_rewards_missed_opportunity(context):
    """
    0056-REWA-042
    Disribute Market Proposer Rewards - missed opportunity
    """
    # First set the network params
    # Reset network param to something reasonable
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="10s")
    utils.pause_until_new_epoch()

    # Create the Market
    prep_data.market(context=context, create_new=True)

    # Wait for the epoch to pass , so that the reward opportunity is missed
    utils.pause_until_new_epoch(no_epochs=5)

    # Create the Transfer
    reward_account_type = "Reward_MarketProposer"
    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["AssetID"]

    # All set - perform the transfer

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1443)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type=reward_account_type,
                               transfer_amount=transfer_amount)

    # Wait for an epoch to pass
    utils.pause_until_new_epoch()

    # Ensure the rewards are NOT paid out - check events
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                     amount=str(transfer_amount), asset_id=context["AssetID"],
                                     percentage_reward="100", expected_events=0)


@pytest.mark.full
@pytest.mark.trading_rewards
@pytest.mark.demo
def test_distribute_fees_rewards_demo(context):
    """
    0056-REWA-010
    Disribute Trading Rewards
    """
    # First set the network params
    # Reset network param to something reasonable
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="2m")
    utils.pause_until_new_epoch()

    # Create some Traders with balances
    new_traders = prep_data.traders(context, count=2, new_trader_set=True, deposit=True)
    # Create the Market
    prep_data.market(context=context, create_new=True)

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
    vega_asset_id = contractMod.return_erc20_asset_id()[1]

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
    # First set the network params
    # Reset network param to something reasonable
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="30s")
    utils.pause_until_new_epoch()

    # Create some Traders with balances
    new_traders = prep_data.traders(context, count=2, new_trader_set=True, deposit=True)
    # Create the Market
    prep_data.market(context=context, create_new=True)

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
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][0], expected_events=0)


@pytest.mark.full
@pytest.mark.trading_rewards
def test_trading_rewards_with_funded_reward_accounts_but_no_trading_activity(context):
    """
    0056-REWA-012, 0056-REWA-022, 0056-REWA-032
    Trading rewards are not paid out if there is NO trading activity
    even thought there are funds available in the corresponding reward accounts
    """
    # First set the network params
    # Reset network param to something reasonable
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="30s")
    utils.pause_until_new_epoch()

    # Create some Traders with balances
    new_traders = prep_data.traders(context, count=2, new_trader_set=True, deposit=True)
    # Create the Market
    prep_data.market(context=context, create_new=True)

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
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][0], expected_events=0)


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
                                     asset_id=None, percentage_reward=None, expected_events=None):
    if amount is None and asset_id is None:
        search_list = [party_id]
    else:
        search_list = [party_id, amount, asset_id]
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
                               asset_id=None, transfer_amount=None, recurring=False):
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
        epoch = apiMod.getEpochData()
        start_epoch = epoch.epoch.seq
        transfers.transfer_recurring_with_dispatch_strategy(transfer_start_epoch=start_epoch,
                                                            transfer_number_of_recurrences=3,
                                                            transfer_factor="1")
        # In case of recursive transfers , the individual reward acc balance should be checked separately from the tests


def initiate_transfer(context=None, transfer_to_account=None, account_type=None, transfer_amount1=None,
                      transfer_amount2=None, recurring=False):
    # The below transfer is from a user's general account to an asset's/market Reward account
    # The transfer is in the same asset as the actual asset

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=transfer_amount1)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               asset_id=context["AssetID"], account_type=account_type,
                               transfer_amount=transfer_amount, recurring=recurring)

    # All set - perform the transfer - VEGA tokens
    # The below transfer is a transfer to VEGA tokens from a user's general account to an asset's/market Reward account
    # The transfer is in VEGA tokens for the asset/market
    vega_asset_id = contractMod.return_erc20_asset_id()[1]

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=transfer_amount2)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=vega_asset_id,
                               asset_id=vega_asset_id, account_type=account_type, transfer_amount=transfer_amount,
                               recurring=recurring)


def check_reward_account_balances(context=None, account_type=None, transfer_amount1=None, transfer_amount2=None):
    # Check the reward account balance from the events
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=transfer_amount1)
    check_account_balance_from_events(event_type="Account", market_id=context["MarketID"],
                                      account_type=account_type, balance=str(transfer_amount),
                                      asset_id=context["AssetID"])

    vega_asset_id = contractMod.return_erc20_asset_id()[1]
    # Check the reward account balance from the events
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=transfer_amount2)
    check_account_balance_from_events(event_type="Account", market_id=context["MarketID"],
                                      account_type=account_type, balance=str(transfer_amount),
                                      asset_id=vega_asset_id)

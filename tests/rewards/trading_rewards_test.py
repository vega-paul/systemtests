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
def transfers_asset_setup(context):
    # Create a new Asset for the transfers tests to use
    if 'AssetID' in context:
        logging.info(f"AssetID before reset in transfer tests is {context['AssetID']}")
        context.pop('AssetID')
    prep_data.create_asset(context=context, create_new=True)


@pytest.fixture(autouse=True)
def transfers_setup(context):
    prep_data.traders(context, count=1, deposit=False, deposit_amount=0, new_trader_set=True,
                      trader_type='no_balance_trader')
    prep_data.stakeholders(context, force_new=True,
                           stakeholder_type=('trader', 2, governMod.token_threshold(type='np')))

    return


@pytest.mark.parametrize(
    "order_param",
    (
            ["Reward_TakerFees"],
            ["Reward_MakerFees"],
            ["Reward_LPFees"],
            ["Reward_MarketProposer"]
    ),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.trading_rewards
def test_funding_reward_accounts(context, order_param):
    """
    0056-REWA-001
    Funding of reward accounts
    As a user I can transfer funds from a general account I control to reward account.
    """
    # Identify the Reward Account Type
    reward_account_type = accTypeDict.get(order_param[0])["Name"]
    logging.info(f"Reward Account Type mapping - {order_param[0]} is {reward_account_type}")

    # Wait for a fresh epoch to start the tests
    utils.pause_until_new_epoch()

    # Reset network param to something reasonable
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="15s")
    utils.pause_until_new_epoch()

    # Create the Market
    prep_data.market(context=context)

    # governMod.param_change(context, keyChange='market.liquidityProvision.minLpStakeQuantumMultiple', valChange="100000000000000000")

    # Deposit Vega tokens for the trader to be used for the transfer
    vega_asset_id = contractMod.return_erc20_asset_id()[1]
    deposit_vega_tokens = 100000
    contractMod.erc20_deposits(context, context["trader"][0][0], contractMod.get_eth_accounts()[8], deposit_vega_tokens,
                               True, True)

    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["AssetID"]

    # All set - perform the transfer
    # The below transfer is from a user's general account to an asset's/market Reward account
    # The transfer is in the same asset as the actual asset

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1432)
    transfers = bankingMod.transfers(context=context,
                                     transfer_to_account=transfer_to_account,
                                     transfer_market=context["MarketID"],
                                     transfer_to_account_type=order_param[0],
                                     transfer_amount=str(transfer_amount))

    transfers.transfer_oneoff()

    check_account_balance_from_events(event_type="Account", market_id=context["MarketID"],
                                      account_type=reward_account_type, balance=str(transfer_amount),
                                      asset_id=context["AssetID"])

    # All set - perform the transfer - VEGA tokens
    # The below transfer is a transfer to VEGA tokens from a user's general account to an asset's/market Reward account
    # The transfer is in VEGA tokens for the asset/market

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=1524)
    transfers = bankingMod.transfers(context=context,
                                     transfer_to_account=transfer_to_account,
                                     transfer_asset=vega_asset_id,
                                     transfer_market=context["MarketID"],
                                     transfer_to_account_type=order_param[0],
                                     transfer_amount=str(transfer_amount))

    transfers.transfer_oneoff()

    check_account_balance_from_events(event_type="Account", market_id=context["MarketID"],
                                      account_type=reward_account_type, balance=str(transfer_amount),
                                      asset_id=vega_asset_id)


def test_distribute_market_proposer_rewards_one_market(context):
    """
    0056-REWA-004
    Disribute Market Proposer Rewards
    """
    # First set the network params
    # Reset network param to something reasonable
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="1m")
    utils.pause_until_new_epoch()

    # Create the Market
    prep_data.market(context=context, create_new=True)

    # Create the Transfer
    reward_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["AssetID"]

    # All set - perform the transfer

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1432)
    transfers = bankingMod.transfers(context=context,
                                     transfer_to_account=transfer_to_account,
                                     transfer_market=context["MarketID"],
                                     transfer_to_account_type="Reward_MarketProposer",
                                     transfer_amount=str(transfer_amount))

    transfers.transfer_oneoff()

    check_account_balance_from_events(event_type="Account", market_id=context["MarketID"],
                                      account_type=reward_account_type, balance=str(transfer_amount),
                                      asset_id=context["AssetID"])

    # Wait for an epoch to pass
    utils.pause_until_new_epoch()

    # Ensure the rewards are paid out - check events
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][0],
                                     amount=str(transfer_amount), asset_id=context["AssetID"],
                                     percentage_reward="100")

    # Make another transfer
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1765)
    transfer_to_reward_account(context=context, transfer_to_account=transfer_to_account,
                               account_type=reward_account_type, transfer_amount=transfer_amount)
    # Wait for another epoch
    utils.pause_until_new_epoch()

    # Ensure there is NO rewards payout
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][0],
                                     amount=str(transfer_amount), asset_id=context["AssetID"])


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
    reward_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["AssetID"]

    # All set - perform the transfers

    transfer_amount1 = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1765)
    transfer_to_reward_account(context=context, market_id=context["Rewards_Market1"], transfer_to_account=transfer_to_account,
                               account_type=reward_account_type, transfer_amount=transfer_amount1)

    transfer_amount2 = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1329)
    transfer_to_reward_account(context=context, market_id=context["Rewards_Market2"],
                               transfer_to_account=transfer_to_account,
                               account_type=reward_account_type, transfer_amount=transfer_amount2)

    # Wait for an epoch to pass
    utils.pause_until_new_epoch()

    # Ensure the rewards are paid out - check events
    check_reward_payouts_from_events(event_type="Rewards", party_id=market1_proposer,
                                     amount=str(transfer_amount1), asset_id=context["AssetID"],
                                     percentage_reward="100")

    check_reward_payouts_from_events(event_type="Rewards", party_id=market2_proposer,
                                     amount=str(transfer_amount2), asset_id=context["AssetID"],
                                     percentage_reward="100")


def test_distribute_market_proposer_rewards_missed_opportunity(context):
    """
    0056-REWA-004
    Disribute Market Proposer Rewards
    """
    # First set the network params
    # Reset network param to something reasonable
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="10s")
    utils.pause_until_new_epoch()

    # Create the Market
    prep_data.market(context=context, create_new=True)

    # Wait for the epoch to pass , so that the reward opportunity is missed
    utils.pause_until_new_epoch(no_epochs=2)

    # Create the Transfer
    reward_account_type = accTypeDict.get("Reward_MarketProposer")["Name"]
    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["AssetID"]

    # All set - perform the transfer

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1443)
    transfer_to_reward_account(context=context, market_id=context["MarketID"], transfer_to_account=transfer_to_account,
                               account_type=reward_account_type, transfer_amount=transfer_amount)

    # Wait for an epoch to pass
    utils.pause_until_new_epoch()

    # Ensure the rewards are NOT paid out - check events
    check_reward_payouts_from_events(event_type="Rewards", party_id=context["valid_proposer"][0][1],
                                     amount=str(transfer_amount), asset_id=context["AssetID"],
                                     percentage_reward="100", expected_events=0)


def check_account_balance_from_events(event_type=None, max_wait=10, market_id=None, account_type=None, balance=None,
                                      asset_id=None):
    account_balances = utils.scan_events(busEventTypeDict.get(event_type)["Name"],
                                         tmout=time.time() + max_wait,
                                         marketId=market_id,
                                         search_list=[
                                             account_type,
                                             balance,
                                             asset_id,
                                             market_id]
                                         )

    # Assert the data
    for acc_balance in account_balances:
        logging.info(f"Reward Acc {account_type} is {acc_balance}")
        acc_balance = json.loads(acc_balance)
        assert acc_balance["account"]["balance"] == balance
        assert acc_balance["account"]["asset"] == asset_id
        assert acc_balance["account"]["marketId"] == market_id
        assert acc_balance["account"]["type"] == account_type


def check_reward_payouts_from_events(event_type=None, max_wait=10, party_id=None, amount=None,
                                     asset_id=None, percentage_reward=None, expected_events=None):
    reward_payouts = utils.scan_events(busEventTypeDict.get(event_type)["Name"],
                                       tmout=time.time() + max_wait,
                                       search_list=[
                                           party_id,
                                           amount,
                                           asset_id]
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


def transfer_to_reward_account(context=None, market_id=None, transfer_to_account=None, account_type=None, transfer_amount=None):
    transfers = bankingMod.transfers(context=context,
                                     transfer_to_account=transfer_to_account,
                                     transfer_market=market_id,
                                     transfer_to_account_type="Reward_MarketProposer",
                                     transfer_amount=str(transfer_amount))

    transfers.transfer_oneoff()

    check_account_balance_from_events(event_type="Account", market_id=market_id,
                                      account_type=account_type, balance=str(transfer_amount),
                                      asset_id=context["AssetID"])


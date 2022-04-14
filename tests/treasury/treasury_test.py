import time

import pytest
from managers import layer
import logging
from modules.assetsMod import astsMod
from modules.acctsMod.accountsMod import get_balances
from modules.apiMod import apiMod

prep_data = layer.Prep_data()
from settings import VEGA_POOL_ADDR
from modules.smartContractsMod import contractMod
from modules.utils import utils
from modules.govMod.governMod import Genesis

genesis = Genesis()


@pytest.mark.skip(reason="duplicate. remove this test when test_rewards is fixed")
def test_treasury_topup_via_erc_20_transfer(context):
    """
    This test uses VEGA asset created by the network and charged with governance
    0055-TREA-001 - Depositing funds via the ERC20 bridge directly to the Validators Rewards account"""
    eth_accounts = contractMod.get_eth_accounts()
    main_eth_account, test_eth_account1, test_eth_account2 = eth_accounts[0], eth_accounts[1], eth_accounts[2]
    context['test_eth_account1'] = test_eth_account1
    context['test_eth_account2'] = test_eth_account2
    context['main_eth_account'] = main_eth_account
    token_instance = contractMod.contract_info()['token'][0]
    validators_epoch_length = genesis.validators_epoch_length
    if validators_epoch_length != "1m":
        reset_epoch_length = True
        utils.reset_epoch(context, epoch_len='1m')
        validators_epoch_length = '1m'
    contractMod.setup_reward_pool(context, wait_for_balance=True, precision=True)
    logging.info(f'\n context:\n{context}')


@pytest.mark.full
@pytest.mark.treasury
def test_treasury_topup_via_deposit(context):
    """
    This test uses a standard asset instead of the ERC20 default one, just to prove the same behavior works for all assets

    0055-TREA-002 - Treasury account is created automatically with the asset
    0055-TREA-003 Results in the balance of the Network Treasury account for the asset being equal to the amount of the asset that was deposited
    0055-TREA-004 The Network Treasury accounts API includes the new account
    0055-TREA-005, 0055-TREA-007 The Network Treasury accounts API returns the correct balance for the new account
    0055-TREA-006 Increments the balance of the Network Treasury account for the asset by the amount of the asset that was deposited
    0055-TREA-008 - SKIPPED as per business decision
    0055-TREA-009 - SKIPPED as per business decision
    """
    new_asset = prep_data.create_asset(context, asset_name="test_reward_topup")
    # 0055-TREA-002
    # 0055-TREA-004
    # 0055-TREA-005
    initial_rewards_account_balance = apiMod.get_global_rewards_account(context["test_reward_topup"])["balance"]
    assert initial_rewards_account_balance == '0'
    top_up = 5
    astsMod.TreasuryDepositAsset(context,
                                 pubKey=VEGA_POOL_ADDR,
                                 assetId=context["test_reward_topup"],
                                 partyId=context["valid_proposer"][0][0],
                                 amount=top_up)
    # 0055-TREA-003
    # 0055-TREA-006
    # 0055-TREA-007
    topped_up_rewards_account_balance = apiMod.get_global_rewards_account(context["test_reward_topup"])["balance"]
    assert topped_up_rewards_account_balance == str(top_up*10**18)

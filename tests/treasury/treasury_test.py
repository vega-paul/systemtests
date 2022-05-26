import logging
import time

import pytest
from managers import layer
from modules.assetsMod import astsMod
from modules.apiMod import apiMod
from modules.utils import utils

prep_data = layer.Prep_data()
from settings import VEGA_POOL_ADDR
from modules.smartContractsMod import contractMod


@pytest.mark.full
@pytest.mark.treasury
def test_treasury_topup_via_erc_20_transfer():
    """
    This test uses VEGA asset created by the network and charged with governance
    0055-TREA-001 - Depositing funds via the ERC20 bridge directly to the Validators Rewards account"""
    rewards_eth_wallet = contractMod.get_eth_accounts()[0]
    token_instance = contractMod.contract_info()['token'][0]
    tokens = 349
    deposit_logs = contractMod.ERC20Deposit(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=VEGA_POOL_ADDR,
        test_eth_account=rewards_eth_wallet,
        main_eth_account=rewards_eth_wallet,
        no_of_tokens_to_mint_override=contractMod.erc20_token_formatter(token_instance, fixed=tokens)
    )
    _, asset_id = contractMod.return_erc20_asset_id()
    scaled_balance = astsMod.scale_to_asset_decimal_places(asset_id, tokens)

    assert deposit_logs["amount"] == scaled_balance


@pytest.mark.full
@pytest.mark.treasury
def test_treasury_topup_via_deposit_to_normal_asset(context):
    """
    This test uses a standard asset instead of the ERC20 default one, just to prove the same behavior works for all assets

    0055-TREA-002 - Treasury account is created automatically with the asset
    0055-TREA-003 - Results in the balance of the Network Treasury account for the asset being equal to the amount of the asset that was deposited
    0055-TREA-004 - The Network Treasury accounts API includes the new account
    0055-TREA-005, 0055-TREA-007 - The Network Treasury accounts API returns the correct balance for the new account
    0055-TREA-006 - Increments the balance of the Network Treasury account for the asset by the amount of the asset that was deposited
    0055-TREA-008 - SKIPPED as per business decision
    0055-TREA-009 - SKIPPED as per business decision
    """
    new_asset = prep_data.create_asset(context, asset_name="test_reward_topup_"+utils.stringRand(3), create_new=True)
    # 0055-TREA-002
    # 0055-TREA-004
    # 0055-TREA-005
    time.sleep(2)  # make sure there is time on the CI/CD to create the reward account
    initial_rewards_account_balance = apiMod.get_api_asset_reward_pool(new_asset)
    assert initial_rewards_account_balance == 0
    top_up = 5
    astsMod.deposit_to_treasury_account(pubKey=VEGA_POOL_ADDR,
                                   assetId=new_asset,
                                   amount=top_up)
    # 0055-TREA-003
    # 0055-TREA-006
    # 0055-TREA-007
    final_balance = apiMod.get_api_asset_reward_pool(new_asset)
    assert final_balance == astsMod.scale_to_asset_decimal_places(new_asset, top_up)

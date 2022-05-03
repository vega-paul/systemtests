import pytest
from managers import layer
import logging
from modules.assetsMod import astsMod
from modules.apiMod import apiMod

prep_data = layer.Prep_data()
from settings import VEGA_POOL_ADDR
from modules.smartContractsMod import contractMod
from modules.govMod.governMod import Genesis

genesis = Genesis()


@pytest.mark.full
@pytest.mark.treasury
def test_treasury_topup_via_erc_20_transfer(context):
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
    asset_id = apiMod.get_api_assets()["assets"][1]["id"]

    assert deposit_logs['user_address'] == rewards_eth_wallet
    assert deposit_logs['amount'] == astsMod.scale_to_asset_decimal_places(asset_id, tokens)


@pytest.mark.full
@pytest.mark.treasury
def test_treasury_topup_via_deposit_to_normal_asset(context):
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
    new_asset = prep_data.create_asset(context, asset_name="test_reward_topup", create_new=True)
    # 0055-TREA-002
    # 0055-TREA-004
    # 0055-TREA-005
    logging.info(context)
    logging.info(new_asset)
    initial_rewards_account_balance = apiMod.get_global_rewards_account(new_asset)["balance"]
    assert initial_rewards_account_balance == '0'
    top_up = 5
    astsMod.treasury_deposit_asset(pubKey=VEGA_POOL_ADDR,
                                   assetId=context["test_reward_topup"],
                                   amount=top_up)
    # 0055-TREA-003
    # 0055-TREA-006
    # 0055-TREA-007
    topped_up_rewards_account_balance = apiMod.get_global_rewards_account(context["test_reward_topup"])["balance"]
    assert topped_up_rewards_account_balance == str(astsMod.scale_to_asset_decimal_places(new_asset, top_up))


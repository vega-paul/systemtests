import time
import pytest
from modules.assetsMod import astsMod
from modules.networkMod import networkMod
from modules.utils import utils
from modules.vegacapsule import network
from settings import VEGA_POOL_ADDR


@pytest.mark.full
@pytest.mark.treasury
def test_treasury_topup_via_erc_20_transfer(context):
    """
    This test uses VEGA asset created by the networkMod and charged with governance
    0055-TREA-001 - Depositing funds via the ERC20 bridge directly to the Validators Rewards account"""
    rewards_eth_wallet = networkMod.get_eth_accounts()[0]
    token = network.Token()
    bridge = network.ERC20Bridge()
    tokens = 349
    deposit_logs = bridge.erc20_deposit_workflow(
        token,
        wallet_public_key=VEGA_POOL_ADDR,
        test_eth_account=rewards_eth_wallet,
        no_of_tokens_to_mint_override=token.erc20_token_formatter(fixed=tokens)
    )
    _, asset_id = networkMod.return_VEGA_asset_details()
    scaled_balance = astsMod.scale_to_asset_decimal_places(asset_id, tokens)

    assert deposit_logs["amount"] == scaled_balance


@pytest.mark.full
@pytest.mark.treasury
@pytest.mark.treasury_topup_via_deposit_to_normal_asset
def test_treasury_topup_via_deposit_to_normal_asset(context):
    """
    This test uses a standard asset instead of the ERC20 default one, just to prove the same behavior works for all assets

    0055-TREA-002 - Treasury account is created automatically with the asset
    0055-TREA-003 - Results in the balance of the Network Treasury account for the asset being equal to the amount of the asset that was deposited
    0055-TREA-004 - The Network Treasury accounts API includes the new account
    0055-TREA-005, 0055-TREA-007 - The Network Treasury accounts API returns the correct balance for the new account
    0055-TREA-006 - Increments the balance of the Network Treasury account for the asset by the amount of the asset that was deposited
    """
    new_asset = astsMod.create_asset(context, asset_name="test_reward_topup_" + utils.stringRand(3), create_new=True)
    # 0055-TREA-002
    # 0055-TREA-004
    # 0055-TREA-005
    time.sleep(2)  # make sure there is time on the CI/CD to create the reward account
    initial_rewards_account_balance = networkMod.get_api_asset_reward_pool(new_asset)
    assert initial_rewards_account_balance == 0
    top_up = 5
    astsMod.deposit_to_treasury_account(pubKey=VEGA_POOL_ADDR,
                                        assetId=new_asset,
                                        amount=top_up)
    # 0055-TREA-003
    # 0055-TREA-006
    # 0055-TREA-007
    final_balance = networkMod.get_api_asset_reward_pool(new_asset)
    assert final_balance == astsMod.scale_to_asset_decimal_places(new_asset, top_up)


@pytest.mark.full
@pytest.mark.treasury
@pytest.mark.treasury_account_balances_restored_after_network_restart
def test_treasury_account_balances_restored_after_network_restart(context):
    """
        0055-TREA-010 - The network treasury account balances are restored after a network restart
    """
    new_asset = astsMod.create_asset(context, asset_name="test_network_restart_" + utils.stringRand(3), create_new=True)
    time.sleep(2)  # make sure there is time on the CI/CD to create the reward account

    initial_rewards_account_balance = networkMod.get_api_asset_reward_pool(new_asset)
    assert initial_rewards_account_balance == 0
    top_up = 5
    astsMod.deposit_to_treasury_account(pubKey=VEGA_POOL_ADDR,
                                        assetId=new_asset,
                                        amount=top_up)

    #network restart
    network.Network.restart_network_from_checkpoint()
    # Just check that the networkMod still appears "active". Other tests validate data/functionality etc...
    utils.pause_until_new_epoch()

    #get account balance after restart
    after_restart_account_balance = networkMod.get_api_asset_reward_pool(new_asset)

    #assert that The network treasury account balances are restored after a network restart
    assert after_restart_account_balance == astsMod.scale_to_asset_decimal_places(new_asset, top_up)



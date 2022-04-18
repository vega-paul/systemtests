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


def test_treasury_topup_via_erc_20_transfer(context):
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
    contractMod.setup_reward_pool(context, wait_for_balance=True)

    context['mismatches'] = 0
    rewards_eth_wallet = main_eth_account
    tokens = 100
    vega_pool = '0' * 64
    deposit_logs = contractMod.ERC20Deposit(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=vega_pool,
        test_eth_account=rewards_eth_wallet,
        main_eth_account=context['main_eth_account'],
        no_of_tokens_to_mint_override=contractMod.erc20_token_formatter(token_instance, fixed=tokens)
    )
    context["rewards_eth_wallet"] = rewards_eth_wallet
    logging.info(f'\n context:\n{context}')


def test_sweetwater_deposit():
    """
    0055-TREA-001
    """


@pytest.mark.tre
def test_treasury_topup_via_deposit(context):
    """0055-TREA-002 - momentarily we will use an internal VEGA asset which behaves exactly like an ERC20 one"""

    # Deposit funds via the ERC20 bridge to the Network Treasury account (i.e. zero address) when there is no Network Treasury account for the asset being deposited:
    # todo: Creates a Network Treasury account for that asset (0055-TREA-002)
    #  how do I point to the zero address?

    new_asset = prep_data.create_asset(context, asset_name="romanpool")

    logging.info("*" * 50 + "\n\n")
    logging.info(f'\ncontext: \n{context}')


    global_rewards_account = apiMod.get_global_rewards_account(context["romanpool"])
    assert global_rewards_account["balance"] == '0'
    top_up = 5
    astsMod.DepositAsset(context,
                         pubKey=VEGA_POOL_ADDR,
                         assetId=context["romanpool"],
                         partyId=context["valid_proposer"][0][0],
                         amount=top_up,
                         acct_type="Reward")
    all_globals = apiMod.get_global_rewards_accounts()
    logging.info(f"asset id: {context['romanpool']}")
    logging.info(f"all reward accounts: {all_globals}")

    assert global_rewards_account["balance"] == '5000000000000000000'


    # Results in the balance of the Network Treasury account for the asset being equal to the amount of the asset that was deposited (0055-TREA-003)
    # todo: how do I query this via API?

    # The Network Treasury accounts API includes the new account (0055-TREA-004)
    # todo: this needs to be queried BEFORE and AFTER the new account creation to show the difference
    #  HOW, if the account creation is automatic?


    # The Network Treasury accounts API returns the correct balance for the new account (0055-TREA-005)
    # todo: is this not the same with 0055-TREA-003 above?



    """
    
    top_up2 = [(context["valid_proposer"][0][0], 1500)]
    prep_data.deposit_assets(context, partys=top_up2, asset=context["settlement_asset_for_treasury"])

    time.sleep(5)
    logging.info(f'\ncontext: \n{context}')
    balance_trader2 = get_balances(traders=[context["valid_proposer"][0][0], ], asset='settlement_asset_for_treasury')
    logging.info(f"\n balance trader 1: \n {balance_trader2}")
"""
def test_deposit_via_erc20_for_existing_account():
    """0055-TREA-006...."""
    # Depositing funds via the ERC20 bridge to the Network Treasury account (i.e. zero address) when there is already a Network Treasury account for the asset being deposited:

    # todo: create an asset as a precondition

    # Increments the balance of the Network Treasury account for the asset by the amount of the asset that was deposited (0055-TREA-006)
    # todo: that means doubling the asset value and is prevented by "account sufficiently funded" behavior.
    #  how to overcome?

    # The Network Treasury accounts API returns the correct balance for the new account (0055-TREA-007)
    # todo: query the API before and after the asset top up to see the difference

    # No party can withdraw assets from the Network Treasury account via the ERC20 bridge (0055-TREA-008)
    # todo: how to simulate a forced withdrawal that fails if the bridge doesn't know about parties?

    # No party can use assets in the Network Treasury account as margin or transfer them to another account on Vega (0055-TREA-009)
    # todo: PRECONDITION -> to even have a margin account, a market must be created and some trade needs to happen
    #  to do a transfer, TWO accounts are necessary (e.g. one more trader added to the market?)
    #  to attempt using treasury for transfer from trader A to trader B, do I try a transfer with a larger amount that trader A has available?

    # The network treasury account balances are restored after a network restart (0055-TREA-010)
    # todo: how do I restart the network in test if this is handled by vega capsule?
import time

import pytest
from managers import layer
import logging

from modules.acctsMod.accountsMod import get_balances
prep_data = layer.Prep_data()



def test_sweetwater_deposit():
    """
    0055-TREA-001
    """


@pytest.mark.tre
def test_deposit_via_erc20_for_new_account(context):
    """
    0055-TREA-002 - ...."""

    # Deposit funds via the ERC20 bridge to the Network Treasury account (i.e. zero address) when there is no Network Treasury account for the asset being deposited:
    # todo: Creates a Network Treasury account for that asset (0055-TREA-002)
    #  isn't this DONE AUTOMATICALLY on test setup by the next line of code?
    #  how do I point to the zero address?
    # logging.info(f'\ncontext: \n{context["asset_id"]}')

    new_asset = prep_data.create_asset(context, asset_name='settlement_asset_for_treasury', decimals=5, create_new=True)
    logging.info(f'\ncontext: \n{context}')

    logging.info("*"*50+"\n\n")
    top_up1 = [(context["valid_proposer"][0][0], 100000000)]
    prep_data.deposit_assets(context, partys=top_up1, asset=context["settlement_asset_for_treasury"])
    logging.info("*" * 50 + "\n\n")
    logging.info("topup again:\n")

    prep_data.deposit_assets(context, partys=top_up1, asset=context["settlement_asset_for_treasury"])
    logging.info("*" * 50 + "\n\n")


    time.sleep(5)
    logging.info(f'\ncontext: \n{context}')
    balance_trader1 = get_balances(traders=[context["valid_proposer"][0][0], ], asset=context["settlement_asset_for_treasury"])

    logging.info(f"\n balance trader 1: \n {balance_trader1}")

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
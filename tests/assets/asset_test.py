import time
import pytest
from modules.walletMod import walletsMod
from modules.assetsMod import astsMod
from modules.acctsMod import accountsMod
from modules.apiMod.apiMod import get_api
from modules.utils import utils
from settings import *

import logging

api = get_api()


@pytest.fixture(autouse=True, scope="module")
def setup(context):
    astsMod.create_asset(context)


@pytest.mark.full
@pytest.mark.smoke
def test_Withdraw_Enacted_BuiltIn_Asset(context):
    """
    Withdraw funds of the newly created (Enacted) Asset
    Every party that deposits an asset on Vega will have an asset account created for that asset. (0013-ACCT-003)
    Only one general asset account exists per party per asset. (0013-ACCT-004)
    When a party deposits collateral onto Vega, the asset account will increase in balance by the same amount. (0013-ACCT-005)
    When a party withdraws collateral onto Vega, the asset account for that asset will decrease in balance by the same amount. (0013-ACCT-006)
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    logging.info("Step1. Deposit 200 for the Enacted Asset - GTK")
    astsMod.deposit_asset(context=context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=200)
    # Retrieve party accounts to asset one general account for the party for the asset has been created
    trader_accounts = accountsMod.get_api_accounts(party_id=pubKey, type="General", asset=context["AssetID"])[
        "accounts"
    ]
    assert len(trader_accounts) == 1, f"Expected 1 account for party, received {len(trader_accounts)} accounts"

    logging.info("Step2. Withdraw 100 for the Enacted Asset - GTK")
    astsMod.WithdrawAsset(context, trader=ruser, assetId=context["AssetID"], amount="100")
    logging.info("Step2. Check asset balance = 100")
    accbal = int(accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID"]))

    i = 0
    expbal = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=100)
    while accbal != expbal:
        time.sleep(1)
        i += 1
        accbal = int((accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID"])))
        if i > 30:
            assert False, f"General acc bal: {accbal}, Exp: {expbal}"

    # Once again retrieve party accounts to asset one general account for the party for the asset has been created
    trader_accounts = accountsMod.get_api_accounts(party_id=pubKey, type="General", asset=context["AssetID"])[
        "accounts"
    ]
    assert len(trader_accounts) == 1, f"Expected 1 account for party, received {len(trader_accounts)} accounts"


from modules.govMod import governMod


def test_create_internal_asset(context):
    astsMod.create_asset(context, asset_name=utils.stringRand(10))
    governMod.market(context, create_new=True, continuous=False)
    utils.reset_epoch(context, epoch_len="4s")

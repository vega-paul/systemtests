import time
from modules.walletMod import walletsMod
from modules.assetsMod import astsMod
from modules.acctsMod import accountsMod
from modules.utils import utils
from settings import *
import managers.layer

import logging


prep_data = managers.layer.Prep_data()

import pytest


# @pytest.mark.stackoverflow
# def test_checkficture(context):
#     assert context =="hello", 'failed'

@pytest.mark.full
@pytest.mark.smoke
def test_Withdraw_Enacted_BuiltIn_Asset(context):
    """
    Withdraw funds of the newly created (Enacted) Asset
    """

    prep_data.assets(context)
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    logging.info("Step1. Deposit 200 for the Enacted Asset - GTK")
    astsMod.DepositAsset(
        context=context, partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=200
    )
    logging.info("Step2. Withdraw 100 for the Enacted Asset - GTK")
    astsMod.WithdrawAsset(context, trader=ruser, assetId=context["AssetID_Enacted"], amount="100")
    logging.info("Step2. Check asset balance = 100")
    accbal = int(accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID_Enacted"]))

    i = 0
    while accbal != 100:
        time.sleep(1)
        i += 1
        accbal = int((accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID_Enacted"])))
        if i > 30:
            assert False, f"General acc bal: {accbal}, Exp: 100"

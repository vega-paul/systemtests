import json
import logging
import math
import random
import time

import grpc

import modules
import requests
from google.protobuf.json_format import MessageToDict, MessageToJson
import modules.utils.utils as utils
from modules import grpc_stub_trd_data
from modules.acctsMod import accountsMod
from modules.apiMod import apiMod
import modules.marketTrad as marketTrad
from modules.walletMod import walletsMod
from settings import *
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from vegaapiclient.generated.vega.commands.v1 import commands as cmd
from decimal import Decimal

def faucet_mint(key: str, asset: str, amount: str):
    faucet_url = BASE_URL["faucetserver"]
    prec_amount = scale_to_asset_decimal_places(asset, amount)
    req = {"amount": str(prec_amount), "asset": asset, "party": key}
    logging.info(f"Minting {amount} - party {key} requesting {prec_amount} of {asset}")
    now = time.time()
    response = ''
    c = 0
    while now + 30 > time.time():
        response = requests.post(f"{faucet_url}/api/v1/mint", json=req)
        logging.info(f"Faucet response {response.text}")
        if response.status_code != 200 and c % 5 == 0:
            logging.info(f"Minting unsuccessful {faucet_url} {req} {response.status_code} {response.text}")
        else:
            break
        c += 1
    return response


def GetDepositsForParty(context, partyId=None):
    request = trd.DepositsRequest(
        party_id=context["pubkeys"][partyId]
    )
    response = grpc_stub_trd_data().Deposits(request)
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True)
        )
        return jsons
    else:
        assert False, "Unable to submit Deposits request for the party"


def GetWithdrawalsForParty(context, partyId=None):
    request = trd.WithdrawalsRequest(
        party_id=context["pubkeys"][partyId]
    )
    response = grpc_stub_trd_data().Withdrawals(request)
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True)
        )
        # print(jsons)
        return jsons
    else:
        assert False, "Unable to submit Withdrawals request for the party"


def DepositAsset(context,
                 tDict=None,
                 partyId=None,
                 pubKey=None,
                 assetId=None,
                 amount=None
                 ):

    pre_balance = accountsMod.GetPartyAccountBal(context, partyId, "General", assetId)
    expected_final_bal = scale_to_asset_decimal_places(asset=assetId, amount=amount) + pre_balance
    logging.info(f"Party {pubKey} asset balance {pre_balance} amount={amount} expected final bal={expected_final_bal}")
    if tDict:
        for trdr, pkey in tDict.items():
            assert faucet_mint(pkey, assetId, amount)
    else:
        if pubKey == None:
            pubKey = context['pubkeys'][partyId]
        response = faucet_mint(pubKey, assetId, str(amount))
        if str(response.text).rstrip("\n") == '{"success":true}':
            accBal = 0
            now = time.time()
            while accBal != expected_final_bal and now + 40 > time.time():
                accBal = utils.formatNumber(accountsMod.GetPartyAccountBal(context, partyId, "General", assetId))
            assert accBal == expected_final_bal, f"Unable to verify deposit of {amount}, actual {accBal} != expected {expected_final_bal}"
            logging.info(f"Deposit confirmed - balance now {expected_final_bal}")
        else:
            return f"Deposit asset: {assetId} failed {response.text}"

    return pubKey, assetId, expected_final_bal


def TreasuryDepositAsset(context: dict,
                 partyId: str,
                 pubKey: str,
                 assetId: str,
                 amount: int
                 ):
    """Deposit funds on a given asset's relevant treasury account

    Params:
        context: global test context object
        partyId: party adding the funds
        pubKey: address to where the funds are sent
        assetId: the asset that is topped up
        amount: amount of tokens deposited
    Returns:
        public key
        assetID
        expected final balance
        """

    expected_final_bal = (amount + int(apiMod.get_global_rewards_account(assetId)["balance"] or 0))*10**18

    response = faucet_mint(pubKey, assetId, str(amount))
    if str(response.text).rstrip("\n") == '{"success":true}':
        accBal = 0
        now = time.time()
        while accBal != expected_final_bal and now + 30 > time.time():
            accBal = int(apiMod.get_global_rewards_account(assetId)["balance"] or 0)
            logging.info(f'Account balance is {accBal}')
            time.sleep(0.5)
        assert accBal == expected_final_bal, f"Deposit failed, {accBal} != {expected_final_bal}"
        logging.info(f"Deposit confirmed - balance now {expected_final_bal}")
    else:
        return f"Deposit asset: {assetId} failed {response.text}"

    return pubKey, assetId, expected_final_bal


def TreasuryDepositAsset(context: dict,
                 partyId: str,
                 pubKey: str,
                 assetId: str,
                 amount: int
                 ):
    """Deposit funds on a given asset

    Params:
        context: global test context object
        partyId: party adding the funds
        pubKey: address to where the funds are sent
        assetId: the asset that is topped up
        amount: amount of tokens deposited
    Returns:
        public key
        assetID
        expected final balance
        """

    expected_final_bal = (amount + int(apiMod.get_global_rewards_account(assetId)["balance"] or 0))*10**18

    response = faucet_mint(pubKey, assetId, str(amount))
    if str(response.text).rstrip("\n") == '{"success":true}':
        accBal = 0
        now = time.time()
        while accBal != expected_final_bal and now + 30 > time.time():
            accBal = int(apiMod.get_global_rewards_account(assetId)["balance"] or 0)
            logging.info(f'Account balance is {accBal}')
            time.sleep(0.5)
        assert accBal == expected_final_bal, f"Deposit failed, {accBal} != {expected_final_bal}"
        logging.info(f"Deposit confirmed - balance now {expected_final_bal}")
    else:
        return f"Deposit asset: {assetId} failed {response.text}"

    return pubKey, assetId, expected_final_bal


def WithdrawAsset(
        context,
        trader=None,
        assetId=None,
        amount=None,
        invalidWithdraw=None,
        erc20_address="0xb8e34B54399348ea8bA32016E2882BD1b2356C87",
        already_scaled=False
):
    withdraw = cmd.WithdrawSubmission()
    if assetId:
        withdraw.asset = assetId
    if amount:
        if already_scaled:
            withdraw.amount = str(amount)
        else:
            withdraw.amount = str(scale_to_asset_decimal_places(assetId, amount))
    withdraw.ext.erc20.receiver_address = erc20_address
    req = {
        "withdrawSubmission": MessageToDict(
            withdraw, including_default_value_fields=True
        )
    }
    err = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"Submitted WithdrawAsset:{assetId} amount:{str(withdraw.amount)} err:{err}")

    if invalidWithdraw:
        return
    assert accountsMod.GetPartyAccountBal(context, trader, "General", assetId) is not None


def ExceptionWithdrawAsset(
        context, trader=None, assetId=None, amount=None, errMsg=None
):
    request = cmd.WithdrawSubmission()
    if assetId:
        request.asset = assetId
    if amount:
        try:
            request.amount = str(amount)
        except ValueError as e:
            return str(e)
    req = {
        "withdrawSubmission": MessageToDict(
            request, including_default_value_fields=True
        )
    }
    resp = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    try:
        return json.dumps(resp["errors"])
    except KeyError:
        return resp


def GetRandomBuiltInAssetId():
    request = trd.AssetsRequest()
    response = grpc_stub_trd_data().Assets(request)
    jsons = json.loads(
        MessageToJson(response, including_default_value_fields=True)
    )
    i = 0
    while i <= 10:
        ri = random.randint(0, len(jsons.get("assets")) - 1)
        if "assets" in jsons:
            if "builtinAsset" in jsons["assets"][ri]["details"]:
                return jsons["assets"][ri]["id"]
        else:
            assert False, "Unable to get list of Vega Assets"
        i += 1
    return None


def GetRandomERC20AssetId(g):
    request = trd.AssetsRequest()
    response = grpc_stub_trd_data().Assets(request)
    jsons = json.loads(
        MessageToJson(response, including_default_value_fields=True)
    )
    erc20Assets = [
        x for x in jsons.get("assets") if "erc20" in x["details"]
    ]
    assert len(erc20Assets) > 0, "No ERC20 assets"
    ri = random.randint(0, len(erc20Assets) - 1)
    return erc20Assets[ri]["id"]


def GetERC20AssetId(symbol=None):
    request = trd.AssetsRequest()
    response = grpc_stub_trd_data().Assets(request)
    jsons = json.loads(
        MessageToJson(response, including_default_value_fields=True)
    )
    erc20Asset = [
        x
        for x in jsons.get("assets")
        # if "erc20" in x["details"] and x["symbol"] == symbol
        if x["details"]["symbol"] == symbol
           and "erc20" in x.get("details", {})
    ]
    assert len(erc20Asset) > 0, f"No ERC20 asset with symbol: {symbol}"
    return erc20Asset[0]["id"]


def get_asset_by_id(asset):
    now = time.time()
    request = trd.AssetByIDRequest(id=asset)
    while time.time() < now + 20:
        try:
            response = grpc_stub_trd_data().AssetByID(request)
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            return jsons['asset']
        except grpc.RpcError:
            logging.debug(f"AssetByID response not ready yet {asset}")
            continue


def scale_to_asset_decimal_places(asset=None, amount=None, override_asset_precision=None):
    if amount is None: return
    amount = Decimal(amount)
    if asset is None: return amount
    if override_asset_precision is None:
        asset_precision = int(get_asset_by_id(asset=asset)['details']['decimals'])
    else:
        asset_precision = override_asset_precision
    precision_amount = int(('%.{0}f'.format(asset_precision) % amount).replace('.', ''))
    return precision_amount



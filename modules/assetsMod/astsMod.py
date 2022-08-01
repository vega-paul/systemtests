import json
import random
import time
from decimal import Decimal

import grpc
import requests
from google.protobuf.json_format import MessageToDict, MessageToJson
import modules.utils.utils as utils
from modules.acctsMod import accountsMod
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.networkMod import networkMod
from modules.walletMod import walletsMod
from settings import *
from vegaapiclient.generated.vega.commands.v1 import commands as cmd


api = apiMod.API()


def faucet_mint(key: str, asset: str, amount: str, add_precision=True):
    faucet_url = BASE_URL["faucetserver"]
    if add_precision:
        prec_amount = scale_to_asset_decimal_places(asset, amount)
    else:
        prec_amount = amount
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
    request = api.trd.DepositsRequest(
        party_id=context["pubkeys"][partyId]
    )
    response = api.grpc_stub_trd_data.Deposits(request)
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True)
        )
        return jsons
    else:
        assert False, "Unable to submit Deposits request for the party"


def GetWithdrawalsForParty(context, partyId=None):
    request = api.trd.WithdrawalsRequest(
        party_id=context["pubkeys"][partyId]
    )
    response = api.grpc_stub_trd_data.Withdrawals(request)
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True)
        )
        # print(jsons)
        return jsons
    else:
        assert False, "Unable to submit Withdrawals request for the party"


def deposit_asset(context=None,
                  t_dict=None,
                  trader_id=None,
                  pubKey=None,
                  asset_id=None,
                  amount=None,
                  add_precision=True,
                  ):
    if context is None:
        context = get_context()
    asset = get_asset_by_id(asset_id)
    if 'builtinAsset' in asset["details"]:
        return deposit_internal_asset(context, t_dict=t_dict, trader_id=trader_id, pubKey=pubKey, asset_id=asset_id,
                                      amount=amount, add_precision=add_precision)
    else:
        assert not t_dict, "t_dict not supported for ERC20 assets. Please use deposit_assets() to parallelise."
        return deposit_erc20_asset(trader_id=trader_id, pubKey=pubKey, asset_id=asset_id, amount=amount,
                                   add_precision=add_precision)


def deposit_internal_asset(context,
                           t_dict=None,
                           trader_id=None,
                           pubKey=None,
                           asset_id=None,
                           amount=None,
                           add_precision=True,
                           ):
    pre_balance = accountsMod.GetPartyAccountBal(context, trader_id, "General", asset_id)
    if add_precision:
        expected_final_bal = scale_to_asset_decimal_places(asset=asset_id, amount=amount) + pre_balance
    else:
        expected_final_bal = amount
    logging.info(f"Party {pubKey} asset balance {pre_balance} amount={amount} expected final bal={expected_final_bal}")
    if t_dict:
        for trdr, pkey in t_dict.items():
            assert faucet_mint(pkey, asset_id, amount, add_precision)
    else:
        if pubKey == None:
            pubKey = context['pubkeys'][trader_id]
        response = faucet_mint(pubKey, asset_id, str(amount), add_precision)
        if str(response.text).rstrip("\n") == '{"success":true}':
            accBal = 0
            now = time.time()
            if trader_id is None:
                trader_id = utils.inverse_trader_lookup(context, pubkey=pubKey)
            while accBal != expected_final_bal and now + 40 > time.time():
                accBal = utils.formatNumber(accountsMod.GetPartyAccountBal(context, trader_id, "General", asset_id))
            assert accBal == expected_final_bal, f"Unable to verify deposit of {amount}, actual {accBal} != expected {expected_final_bal}"
            logging.info(f"Deposit confirmed - balance now {expected_final_bal}")
        else:
            return f"Deposit asset: {asset_id} failed {response.text}"

    return pubKey, asset_id, expected_final_bal


def deposit_erc20_asset(trader_id=None,
                        pubKey=None,
                        asset_id=None,
                        amount=None,
                        add_precision=True,
                        ):
    assert not (trader_id and pubKey) and (trader_id or pubKey), "Please specify one of trader id and pubkey."
    if trader_id:
        pubKey = utils.trader_lookup(trader_id)
    asset = get_asset_by_id(asset_id)
    assert "erc20" in asset["details"], f"This doesn't appear to be an erc20 asset: ID: {asset_id} Asset: {asset}"
    contract_address = asset["details"]["erc20"]["contractAddress"]
    from modules.govMod import governMod
    asset = governMod.ERC20Asset(get_context(), vega_asset_id=asset_id, contract_address=contract_address)
    asset.deposit_asset(pubKey, amount, add_precision=add_precision)



def deposit_to_treasury_account(
        pubKey: str,
        assetId: str,
        amount: int
):
    """Deposit funds on a given asset's relevant treasury account

    Params:
        pubKey: address to where the funds are sent
        assetId: the asset that is topped up
        amount: amount of tokens deposited
    Returns:
        public key
        assetID
        expected final balance
        """
    reward_acc_balance = networkMod.get_api_asset_reward_pool(assetId)
    expected_final_bal = scale_to_asset_decimal_places(assetId, amount=reward_acc_balance + amount)
    logging.info(f"\nTREASURY account expected final balance :{expected_final_bal}")
    response = faucet_mint(pubKey, assetId, str(amount))
    if str(response.text).rstrip("\n") == '{"success":true}':
        accBal = 0
        now = time.time()
        while accBal != expected_final_bal and now + 30 > time.time():
            accBal = networkMod.get_api_asset_reward_pool(assetId)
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
    resp = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"Submitted WithdrawAsset:{assetId} amount:{str(withdraw.amount)} err:{resp}")

    if invalidWithdraw:
        return

    assert "txHash" in resp
    tx_hash = resp['txHash']
    logging.info(f"Withdraw transaction hash: {tx_hash}")
    assert accountsMod.GetPartyAccountBal(context, trader, "General", assetId) is not None
    return tx_hash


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
    request = api.trd.AssetsRequest()
    response = api.grpc_stub_trd_data.Assets(request)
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
    request = api.trd.AssetsRequest()
    response = api.grpc_stub_trd_data.Assets(request)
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
    request = api.trd.AssetsRequest()
    response = api.grpc_stub_trd_data.Assets(request)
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
    request = api.trd.AssetByIDRequest(id=asset)
    while time.time() <= now + 20:
        try:
            response = api.grpc_stub_trd_data.AssetByID(request)
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            return jsons['asset']
        except grpc.RpcError:
            logging.debug(f"AssetByID response not ready yet {asset}")
            continue


def scale_to_asset_decimal_places(asset=None, amount=None, override_asset_precision=None):
    if amount is None:
        raise AssertionError(f"Must provide a value for amount, not {amount}")
    # First convert the amount into a decimal type. (If given float values, *some* convert nicely if you cast them
    # to string first). Really we want integer or string values to be passed to this function anyway, but we can try
    # to be as helpful as possible.
    amount = Decimal(str(amount))
    if asset is None and override_asset_precision is None:
        return amount
    if override_asset_precision is None:
        asset_full = get_asset_by_id(asset=asset)
        assert asset_full is not None, f"could not find asset {asset} to be able to scale decimal places"
        asset_precision = int(get_asset_by_id(asset=asset)['details']['decimals'])
    else:
        asset_precision = override_asset_precision
    precision_amount = amount * Decimal(10) ** Decimal(asset_precision)
    assert precision_amount == int(precision_amount), f"Should not need to round: {precision_amount}"
    return int(precision_amount)


def get_api_assets():
    request = api.trd.AssetsRequest()
    response = api.grpc_stub_trd_data.Assets(request)
    jsons = json.loads(
        MessageToJson(response, including_default_value_fields=True)
    )
    return jsons


def create_asset(context, state="Enacted", asset_name="AssetID", create_new=False, **kwargs
):
    create_new = create_new and not USE_CACHE
    logging.info(f"Create asset - {asset_name} force create {create_new}")
    if asset_name not in context or create_new:
        logging.info("Create asset - checking for stakeholders")
        stakeholder_type_to_use = "valid_proposer"
        stakeholders = context.get(stakeholder_type_to_use, [])
        if len(stakeholders) == 0:
            stakeholder_type = (
                stakeholder_type_to_use,
                2,
                int(governMod.token_threshold(type="Asset")),
            )
            stakeholders = networkMod.stakeholders(
                context, stakeholder_type, force_new=False, deposit=True, asset_to_deposit=asset_name
            )
        logging.info(
            f"Create asset - {stakeholder_type_to_use} stakeholders available"
        )
        proposer = stakeholders[0][0]
        if not asset_name in context:
            logging.info("Create asset - in progress")
            asset = governMod.Asset(context, **kwargs)
            asset.propose(proposer, state=state)
            try:
                assetId = asset.id
            except AttributeError:
                raise AssertionError(f"Asset proposal failed")
            context[asset_name] = assetId
        found_asset = context[asset_name]

    else:
        logging.info(f"Create asset - found {context[asset_name]} skip create")
        found_asset = context[asset_name]
    logging.info(f"Create asset - complete {found_asset}")
    return found_asset


def deposit_assets(context, partys, asset="AssetID"):
    if not asset in context:
        logging.info(f"Deposit asset - not found in context so creating {asset} asset")
        create_asset(context, asset_name=asset)
    bals = accountsMod.get_balances([party[0] for party in partys], asset=context[asset])
    reqd_partys = []
    deposit_worker_tasks = []
    for idx, p in enumerate(partys):
        if bals[idx] < scale_to_asset_decimal_places(asset=context[asset], amount=p[1]):
            reqd_partys.append(p)
        else:
            logging.info(f"Deposit asset - deposit rejected - {p[0]} already has adequate balance")
    if len(reqd_partys) > 0:
        pool_instance = utils.return_pool(workers=len(reqd_partys))
        logging.info(
            f"Deposit asset - in progress processsing={[tuple for tuple in reqd_partys]} asset {context[asset]}")
        deposit_worker_tasks = pool_instance.starmap(deposit_asset,
                                                     [(context, None, tuple[0],
                                                       context["pubkeys"][tuple[0]],
                                                       context[asset],
                                                       tuple[1]) for
                                                      tuple in reqd_partys])
        pool_instance.close()
        pool_instance.join()
    logging.info(f"Deposit asset - {asset} complete {len(reqd_partys)} traders processed")
    return deposit_worker_tasks

def deposit_assets_by_profile(deposit_profile_dict):
    """
    Deposits assets to each account in parallel. Takes a dict with params for deposit_asset function.
    """
    for args in deposit_profile_dict:
        deposit_asset(**args)


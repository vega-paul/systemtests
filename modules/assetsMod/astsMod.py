import json
import random
import time
from decimal import Decimal

import grpc
import requests
from google.protobuf.json_format import MessageToDict
import modules.utils.utils as utils
from modules.acctsMod import accountsMod
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.networkMod import networkMod
from modules.rewardMod import rewardMod
from modules.walletMod import walletsMod
from settings import *
from vega.commands.v1 import commands_pb2 as cmd


api = apiMod.get_api()


def faucet_mint(pub_key: str, asset: str, amount: str, add_precision=True):
    faucet_url = get_base_url()["faucetserver"]
    if add_precision:
        prec_amount = scale_to_asset_decimal_places(asset, amount)
    else:
        prec_amount = amount
    req = {"amount": str(prec_amount), "asset": asset, "party": pub_key}
    logging.info(f"Minting {amount} - party {pub_key} requesting {prec_amount} of {asset}")
    now = time.time()
    minted = False
    c = 0
    while now + 30 >= time.time():
        response = requests.post(f"{faucet_url}/api/v1/mint", json=req)
        logging.info(f"Faucet response {response.text}")
        if response.status_code != 200 and c % 5 == 0:
            logging.info(f"Minting unsuccessful {faucet_url} {req} {response.status_code} {response.text}")
        else:
            minted = True
            break
        c += 1
    if minted:
        logging.info(f"Successfully minted {pub_key=} {asset=} {amount=}")
    else:
        raise Exception(f"Minting unsuccessful {faucet_url} {req} {response.status_code} {response.text}")
    return response


def GetDepositsForParty(context, partyId=None):
    request = api.trd_v2.ListDepositsRequest(party_id=context["pubkeys"][partyId])
    response = api.grpc_stub_trd_data_v2.ListDeposits(request)
    if response:
        deposits = [MessageToDict(edge.node, including_default_value_fields=True) for edge in response.deposits.edges]
        return {"deposits": deposits}
    else:
        assert False, "Unable to submit Deposits request for the party"


def GetWithdrawalsForParty(context, partyId=None):
    request = api.trd_v2.ListWithdrawalsRequest(party_id=context["pubkeys"][partyId])
    response = api.grpc_stub_trd_data_v2.ListWithdrawals(request)
    if response:
        withdrawals = [
            MessageToDict(edge.node, including_default_value_fields=True) for edge in response.withdrawals.edges
        ]
        return {"withdrawals": withdrawals}
    else:
        assert False, "Unable to submit Deposits request for the party"


def deposit_asset(
    context=None,
    t_dict=None,
    trader_id=None,
    pubKey=None,
    asset_id=None,
    amount=None,
    add_precision=True,
    eth_index=0,
    asset_name=None,
    quantum=None,
):
    if context is None:
        context = get_context()

    if asset_name is not None:
        if not asset_name in context:
            asset_id = create_asset(context, asset_name, quantum=quantum)
        else:
            asset_id = context[asset_name]
    asset = get_asset_by_id(asset_id)
    if "builtinAsset" in asset["details"]:
        return deposit_internal_asset(
            context,
            t_dict=t_dict,
            trader_id=trader_id,
            pubKey=pubKey,
            asset_id=asset_id,
            amount=amount,
            add_precision=add_precision,
        )
    else:
        assert not t_dict, "t_dict not supported for ERC20 assets. Please use deposit_assets() to parallelise."
        return deposit_erc20_asset(
            trader_id=trader_id,
            pubKey=pubKey,
            asset_id=asset_id,
            amount=amount,
            add_precision=add_precision,
            eth_index=eth_index,
        )


def deposit_internal_asset(
    context,
    t_dict=None,
    trader_id=None,
    pubKey=None,
    asset_id=None,
    amount=None,
    add_precision=True,
):
    pre_balance = accountsMod.GetPartyAccountBal(context, trader_id, "General", asset_id)

    if add_precision:
        scaled_amount = scale_to_asset_decimal_places(asset=asset_id, amount=amount)
        expected_final_bal = scaled_amount + pre_balance
    else:
        scaled_amount = amount
        expected_final_bal = amount
    logging.info(f"Party {pubKey} asset balance {pre_balance} amount={amount} expected final bal={expected_final_bal}")
    if t_dict:
        for trdr, pkey in t_dict.items():
            assert faucet_mint(pkey, asset_id, amount, add_precision)
    else:
        if pubKey == None:
            pubKey = context["pubkeys"][trader_id]
        response = faucet_mint(pubKey, asset_id, str(amount), add_precision)
        if str(response.text).rstrip("\n") == '{"success":true}':
            accBal = 0
            now = time.time()
            if trader_id is None:
                trader_id = utils.inverse_trader_lookup(context, pubkey=pubKey)
            while accBal != expected_final_bal and now + 60 > time.time():
                accBal = utils.formatNumber(accountsMod.GetPartyAccountBal(context, trader_id, "General", asset_id))

            if accBal != expected_final_bal:
                # if pre/post balance dont match check the ledger entries to
                # to confirm the pre/post balance
                logging.info(
                    f"{accBal=} did not match {expected_final_bal=} - Checking ledger entries for pre/post balance of General account"
                )
                if accBal == 0:
                    logging.info(f"General account balance is still 0, lets try one more time to get new balance")
                    accBal = accountsMod.wait_for_balances_greater([trader_id], [0], "General", asset_id)

                check_general_account_balance_from_ledger(context, trader_id, accBal, scaled_amount)
            logging.info(f"Deposit confirmed - balance now {expected_final_bal}")
        else:
            return f"Deposit asset: {asset_id} failed {response.text}"

    return pubKey, asset_id, amount


def check_general_account_balance_from_ledger(context, trader_id, new_balance: int, scaled_top_up):
    pre_top_up_balance = None
    track_balances = False
    evt_type = busEventTypeDict.get("Txfer")["Name"]
    general_account_type = accTypeDict.get("General")["Name"]
    external_account_type = accTypeDict.get("External")["Name"]

    party_id = context["pubkeys"][trader_id]
    ledger_events = utils.scan_events(evt_type, search_list=[party_id, general_account_type])
    # useful for debugging
    logging.info(f"All ledger events retrieved for party {party_id=}: {ledger_events=}")
    # start from the latest entry
    found_previous_balance = False
    for event in ledger_events[::-1]:
        json_event = json.loads(event)

        for row in json_event["ledgerMovements"]["ledgerMovements"]:
            if (
                row["entries"][0]["fromAccount"]["type"] == external_account_type
                and int(row["entries"][0]["toAccountBalance"]) == new_balance
            ):
                if new_balance == scaled_top_up:
                    # assume previous balance is 0
                    logging.info(f"Previous balance for {party_id=} is 0")
                    pre_top_up_balance = 0
                    found_previous_balance = True
                    break

                # work backwards to get the pre-topup general account balance
                logging.info(
                    f"Found ledger for topped up general account balance {new_balance=} {party_id=},looking for the previous balance"
                )
                track_balances = True
                continue

            if track_balances:
                if (
                    "owner" in row["entries"][0]["fromAccount"]
                    and row["entries"][0]["fromAccount"]["type"] == general_account_type
                    and row["entries"][0]["fromAccount"]["owner"] == party_id
                ):
                    pre_top_up_balance = int(row["entries"][0]["fromAccountBalance"])
                    logging.info(
                        f"Found previous general account balance post deduction {pre_top_up_balance=} {party_id=}"
                    )
                    found_previous_balance = True
                    # dont break the inner loop, there could be more rows to parse in this event

                elif (
                    "owner" in row["entries"][0]["toAccount"]
                    and row["entries"][0]["toAccount"]["type"] == general_account_type
                    and row["entries"][0]["toAccount"]["owner"] == party_id
                ):
                    pre_top_up_balance = int(row["entries"][0]["toAccountBalance"])
                    logging.info(
                        f"Found previous general account balance post reward {pre_top_up_balance=} {party_id=}"
                    )
                    found_previous_balance = True
                    # dont break the inner loop, there could be more rows to parse in this event

        if found_previous_balance:
            break

    assert (
        pre_top_up_balance is not None
    ), f"From Ledger entries for {party_id=} did not find the general account balance before top up"
    expected_final_bal = pre_top_up_balance + scaled_top_up
    assert (
        new_balance == expected_final_bal
    ), f"Unable to verify deposit of {scaled_top_up}, {new_balance=} != {expected_final_bal=} {party_id=}"
    logging.info(f"Deposit confirmed for {party_id=} - balance now {expected_final_bal}")


def deposit_erc20_asset(trader_id=None, pubKey=None, asset_id=None, amount=None, add_precision=True, eth_index=0):
    assert trader_id or pubKey, "Please specify one of trader id and pubkey."
    if trader_id and pubKey is None:
        pubKey = utils.trader_lookup(trader_id)
    asset = get_asset_by_id(asset_id)
    assert "erc20" in asset["details"], f"This doesn't appear to be an erc20 asset: ID: {asset_id} Asset: {asset}"
    contract_address = asset["details"]["erc20"]["contractAddress"]
    from modules.govMod import governMod

    asset = governMod.ERC20Asset(vega_asset_id=asset_id, contract_address=contract_address)
    asset.deposit_asset(pubKey, amount, add_precision=add_precision, eth_index=eth_index)


def deposit_to_treasury_account(pubKey: str, assetId: str, amount: int):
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
    reward_acc_balance = rewardMod.get_api_asset_reward_pool(assetId)
    expected_final_bal = scale_to_asset_decimal_places(assetId, amount=reward_acc_balance + amount)
    logging.info(f"\nTREASURY account expected final balance :{expected_final_bal}")
    response = faucet_mint(pubKey, assetId, str(amount))
    if str(response.text).rstrip("\n") == '{"success":true}':
        accBal = 0
        now = time.time()
        while accBal != expected_final_bal and now + 30 > time.time():
            accBal = rewardMod.get_api_asset_reward_pool(assetId)
            logging.info(f"Account balance is {accBal}")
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
    already_scaled=False,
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
    req = {"withdrawSubmission": MessageToDict(withdraw, including_default_value_fields=True)}
    resp = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)

    if invalidWithdraw:
        return

    assert "txHash" in resp
    tx_hash = resp["txHash"]
    logging.info(f"Withdraw transaction hash: {tx_hash}")
    assert accountsMod.GetPartyAccountBal(context, trader, "General", assetId) is not None
    return tx_hash


def ExceptionWithdrawAsset(context, trader=None, assetId=None, amount=None, errMsg=None):
    request = cmd.WithdrawSubmission()
    if assetId:
        request.asset = assetId
    if amount:
        try:
            request.amount = str(amount)
        except ValueError as e:
            return str(e)
    req = {"withdrawSubmission": MessageToDict(request, including_default_value_fields=True)}
    resp = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    try:
        return json.dumps(resp["errors"])
    except KeyError:
        return resp


def list_assets():
    request = api.trd_v2.ListAssetsRequest()
    response = api.grpc_stub_trd_data_v2.ListAssets(request)
    if response:
        assets = [MessageToDict(edge.node, including_default_value_fields=True) for edge in response.assets.edges]
        return assets
    else:
        assert False, "Unable to list assets"


def GetRandomBuiltInAssetId():
    assets = list_assets()
    builtin_assets = [a for a in assets if "builtinAsset" in a["details"]]
    if len(builtin_assets) == 0:
        return None
    return random.choice(builtin_assets)["id"]


def GetRandomERC20AssetId():
    assets = list_assets()
    erc20_assets = [a for a in assets if "erc20" in a["details"]]
    if len(erc20_assets) == 0:
        return None
    return random.choice(erc20_assets)["id"]


def GetERC20AssetId(symbol=None):
    assets = list_assets()
    our_assets = [a for a in assets if "erc20" in a["details"] and a["details"]["symbol"] == symbol]
    assert len(our_assets) > 0, f"No ERC20 asset with symbol: {symbol}"
    return our_assets[0]["id"]


def get_asset_by_id(asset, timeout=20):
    now = time.time()
    request = api.trd_v2.GetAssetRequest(asset_id=asset)
    while time.time() <= now + timeout:
        try:
            response = api.grpc_stub_trd_data_v2.GetAsset(request)
            return MessageToDict(response.asset, including_default_value_fields=True)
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
        asset_precision = int(asset_full["details"]["decimals"])
    else:
        asset_precision = override_asset_precision
    precision_amount = amount * Decimal(10) ** Decimal(asset_precision)
    assert precision_amount == int(precision_amount), f"Should not need to round: {precision_amount}"
    return int(precision_amount)


def get_api_assets():
    return {"assets": list_assets()}


def create_asset(
    context, asset_name="AssetID", state="Enacted", stakeholder_type_to_use=None, create_new=False, **kwargs
):
    if asset_name in context and not create_new:
        logging.info(f"Asset for this name [{asset_name}] already created so returning key")
        return context[asset_name]
    logging.info(f"Create Asset [{asset_name}] - checking for stakeholders")
    if stakeholder_type_to_use == None:
        stakeholder_type_to_use = "valid_proposer"
    stakeholders = context.get(stakeholder_type_to_use, [])
    if not stakeholders:
        # create stakeholder to propose asset if none available - we only need one
        stakeholders = [networkMod.set_stake_holder(context, governMod.token_threshold("Asset"), already_scaled=True)]
    logging.info(f"Create Asset [{asset_name}] - proposer will be '{stakeholder_type_to_use}'")
    proposer = stakeholders[0][0]
    logging.info(f"Create Asset [{asset_name}]  - in progress")
    asset = governMod.Asset(**kwargs, name=asset_name)
    asset.propose(proposer, state=state)
    try:
        assetId = asset.id
    except AttributeError:
        raise AssertionError(f"Asset proposal failed")
    context[asset_name] = assetId
    logging.info(f"Create Asset [{asset_name}]  - complete")
    return assetId


def deposit_assets(context, partys, asset="AssetID", add_precision=True):
    if not asset in context:
        logging.info(f"Deposit [Asset] - not found in context so creating {asset} asset {add_precision=}")
        create_asset(context, asset_name=asset)
    bals = accountsMod.get_balances([party[0] for party in partys], asset=context[asset])
    reqd_partys = []
    deposit_worker_tasks = []
    for idx, p in enumerate(partys):
        if add_precision:
            scaled_amount = scale_to_asset_decimal_places(asset=context[asset], amount=p[1])
        else:
            scaled_amount = p[1]
        if bals[idx] < scaled_amount:
            reqd_partys.append(p)
        else:
            logging.info(f"Deposit [Asset] - deposit rejected - {p[0]} already has adequate balance")
    if len(reqd_partys) > 0:
        pool_instance = utils.return_pool(workers=len(reqd_partys))
        logging.info(
            f"Deposit [Asset] - in progress processsing={[tuple for tuple in reqd_partys]} asset {context[asset]}"
        )

        # Here we need to ensure unique eth accounts are used to issue tokens to wallets
        deposit_worker_tasks = pool_instance.starmap(
            deposit_asset,
            [
                (context, None, tuple[0], context["pubkeys"][tuple[0]], context[asset], tuple[1], add_precision, idx)
                for idx, tuple in enumerate(reqd_partys)
            ],
        )
        pool_instance.close()
        pool_instance.join()
    logging.info(f"Deposit [Asset] - {asset} complete {len(reqd_partys)} traders processed")
    return deposit_worker_tasks


def deposit_assets_by_profile(deposit_profile_dict):
    """
    Deposits assets to each trader general account.
    Takes a dict with params for deposit_asset function.
    """
    for args in deposit_profile_dict:
        deposit_asset(**args)


def create_unlisted_asset(name="Test Asset", sym="TEST", contract_address=None, decimals=18):
    as_withdraw_thresh = scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(
        name=name,
        sym=sym,
        contract_address=contract_address,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
        decimals=decimals,
    )
    # Create the token in ganache
    erc20_asset.deploy_contract()

    logging.info(f"Created unlisted {erc20_asset=}")
    return erc20_asset


def create_listed_asset(proposer, name="Test Asset", sym="TEST", contract_address=None, decimals=18):
    as_withdraw_thresh = scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(
        name=name,
        sym=sym,
        contract_address=contract_address,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
        decimals=decimals,
    )
    # Create the token in ganache
    erc20_asset.deploy_contract()

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)
    erc20_asset.list_asset()

    logging.info(f"Created listed erc20 asset {erc20_asset=}")
    return erc20_asset


def create_listed_updated_asset(proposer, name="Test Asset", sym="TEST", contract_address=None, decimals=18):
    as_withdraw_thresh = scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(
        name=name,
        sym=sym,
        contract_address=contract_address,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
        decimals=decimals,
    )
    # Create the token in ganache
    erc20_asset.deploy_contract()

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)
    erc20_asset.list_asset()

    new_life_limit = scale_to_asset_decimal_places(amount=500000000, override_asset_precision=18)
    erc20_asset.lifetime_limit = new_life_limit
    erc20_asset.update_propose(proposer)
    erc20_asset.set_asset_limits()

    logging.info(f"Created listed and erc20 updated asset  {erc20_asset=}")
    return erc20_asset

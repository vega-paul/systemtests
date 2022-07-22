import json
import time
import grpc
import pandas as pd
from decimal import Decimal
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from modules.apiMod import apiMod
from modules import marketTrad, exceptionHandler
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from settings import *
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd

api = apiMod.API()

def accounts_subscribe_req(market, pubKey, asset, type="General"):
    accounts_sub_req = trd.AccountsSubscribeRequest(
        market_id=market, party_id=pubKey, asset=asset
    )
    accounts_sub_req.type = accTypeDict.get(type)["Val"]

    return api.grpc_stub_trd_data.AccountsSubscribe(accounts_sub_req, timeout=12)


def transfers_subscribe_req():
    return api.grpc_stub_trd_data.TransferResponsesSubscribe(Empty(), timeout=5)


def CheckBalTransfers(tstrm=None, txfrRef=None, asset=None, accType=None, bal=None
    ):

    for tsub in tstrm:
        txfers = tsub.response.Transfers
        for txfer in txfers:
            # print(txfer)
            if txfer.reference == txferTypeDict.get(txfrRef)["Name"]:
                # print(txfer)
                balances = tsub.response.balances
                for balance in balances:
                    # print(balance.account.owner)
                    # print(balance.account.asset)
                    # print(balance.account.type)
                    # print(balance.balance)
                    if balance.account.asset == asset:
                        if (
                                balance.account.type
                                == accTypeDict.get(accType)["Val"]
                        ):
                            assert balance.balance == bal
                            return True
        return None


def GetAccBalance(context, market, trader, asset, type="General"):
    pubKey = context["pubkeys"][trader]
    logging.info(f"Retrieving account balance for {trader}: {pubKey}, {asset}, {type}")
    accs = accounts_subscribe_req(market, context["pubkeys"][trader], asset, type)
    try:
        for acc in accs:
            if (
                    acc.account.asset == asset
                    and acc.account.type == type
            ):
                return acc.account.balance
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
            return None
        raise


def GetAccBalances(context, traders, market=None, asset=None, type="General"):
    """TODO: GetAccBalance (the function this relies on) Possibly doesn't even work since refactor, and/or
    recent version of vega. Consider using get_balances() instead."""
    balances = []
    for trader in traders:
        balances.append(GetAccBalance(context, market, trader, asset, type))
    return balances


def get_balances(traders,
                 type="ACCOUNT_TYPE_GENERAL",
                 asset=None,
                 market=None
                 ):
    """Retrieves the asset balances for traders. Uses direct API calls in apiMod, where GetAccBalances uses
    subscribe requests. TODO: GetAccBalances Possibly doesn't even work.

    traders: list of 10 character long alphanumeric strings
    asset: asset id, 64 character long alphanumeric string, as returned by the context dictionary,
    """
    balances = []
    if asset:
        assert len(asset) == 64 and isinstance(asset, str), f"asset value: {asset}"
    for trader in traders:
        assert len(trader) == 10 and isinstance(trader, str), f"trader value: {trader}"
    for trader in traders:
        trader_accounts = get_api_accounts(party_id=get_context()['pubkeys'][trader])
        try:
            accounts = trader_accounts["accounts"]
            logging.info(f"Found trader accounts: {accounts}")
            logging.info(f"Ignoring accounts which are not: {type}")
            accounts = [account for account in accounts if account["type"] == type]
            if asset:
                logging.info(f"Ignoring accounts which are not asset: {asset}")
                accounts = [account for account in accounts if account["asset"] == asset]
            if market:
                if asset is None:
                    market_details = marketsTrading.get_market(marketId=market)
                    asset = market_details["tradableInstrument"]["instrument"]["future"]["settlementAsset"]
                    logging.info(f"Asset is {asset}")
                logging.info(f"Ignoring accounts which are not market: {market}")
                accounts = [account for account in accounts if account["marketId"] == market]
            if len(accounts) == 0:
                logging.info(f"Found no account of that type for trader {trader}.")
                balances.append(0)
                continue
            assert len(accounts) == 1, f"Found {accounts}"
            balance = int(accounts[0]["balance"])
            logging.info(f"Retrieved balance for trader: {trader} : {balance}")
            balances.append(balance)
        except KeyError:
            logging.info(f"Found no accounts of any type for trader {trader}.")
            balances.append(0)
            continue
    return balances


def wait_for_balances_greater(traders,
                              comparison_balances,
                              type="ACCOUNT_TYPE_GENERAL",
                              asset=None,
                              market=None,
                              wait=5,
                              ):
    assert len(traders) == len(comparison_balances)
    now = time.time()
    balances = None
    while now + wait > time.time():
        balances = get_balances(traders, type, asset, market)
        logging.info(f"Found balances: {balances}")
        results = [a > b for a, b in zip(balances, comparison_balances)]
        if all(results):
            return
        time.sleep(0.2)
    raise AssertionError(f"Balances for traders not greater than comparison balances. {traders}, {balances}, {comparison_balances}")


def wait_for_balance_not(balance, trader, type="ACCOUNT_TYPE_GENERAL", asset=None, market=None, wait=5):
    now = time.time()
    c = 0
    while now + wait > time.time():
        new_balance = get_balances([trader], type, asset, market)[0]
        c += 1
        if c % 5 == 0:
            logging.info(f"Found balance: {new_balance}")
        if new_balance != balance:
            logging.info(f"Balance took {time.time() - now}s to change")
            return new_balance
        time.sleep(0.2)
    raise AssertionError(f"Balance for trader never changed. {trader}, {balance}")


def CheckAccBalances(traders, start_balances, diff=None, wait=0, asset=None):
    """Checks that the second balances have been modified by the list of diffs."""
    new_balances = get_balances(traders, asset=asset)
    if diff is None:
        diff = [0]*len(start_balances)
    assert len(start_balances) == len(new_balances) == len(diff)
    balance_decimal = [Decimal(bal) for bal in start_balances]
    diff_decimal = [Decimal(dif) for dif in diff]
    expected_balances = [b + d for b, d in zip(balance_decimal, diff_decimal)]
    logging.info(f"Expecting {expected_balances} to equal {new_balances}")
    now = time.time()
    c = 0
    while time.time() <= now + wait and expected_balances != new_balances:
        time.sleep(0.2)
        c += 1
        if c % 10 == 0:
            logging.info(f"Waiting for {expected_balances} to equal {new_balances}")
        new_balances = get_balances(traders, asset=asset)
    assert expected_balances == new_balances


def GetSubStreamAcc(stream, asset, acctype, bal):
    try:
        for acc in stream:
            # print(acc)
            if (
                    acc.account.asset == asset
                    and acc.account.type == accTypeDict.get(acctype)["Val"]
            ):
                if int(acc.account.balance) == int(bal):
                    # print("Balance matches for acc: ", acc)
                    return True
        return False
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
            return None


# @pytest.fixture(scope='module')
# def AccSubStream():
#     def _AccSubStream(stream, asset, acctype):
#         try:
#             for acc in stream:
#                 # print("account is: ", acc)
#                 if acc.asset == asset and \
#                         acc.type == conftest.accTypeDict.get(acctype)['Val']:
#                     return acc.balance
#             return False
#         except grpc.RpcError as e:
#             if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
#                 assert False, "No account balance for asset: {}".format(
#                     asset
#                 )
#
#     return _AccSubStream


def CheckMarketAcctBal(marketId, acctype, asset, balance):
    checked = False
    start = time.time()
    while time.time() - start <= max_wait:
        req = trd.MarketAccountsRequest(market_id=marketId, asset=asset)
        response = api.grpc_stub_trd_data.MarketAccounts(req)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True)
        )
        # print("MarketAccounts: ", jsons)
        for i in range(0, len(jsons["accounts"])):
            if (
                    jsons["accounts"][i]["type"]
                    == accTypeDict.get(acctype)["Name"]
                    and jsons["accounts"][i]["asset"] == asset
            ):
                if jsons["accounts"][i]["balance"] == str(int(balance)):
                    checked = True
                    break
        if checked:
            break
        time.sleep(1)
    # print("MarketAccounts: ", jsons)
    assert checked, "{} account bal not: {} for market: {}".format(
        acctype, balance, marketId
    )


def GetMarketAcctBal(marketId, acctype, asset):
    req = trd.MarketAccountsRequest(market_id=marketId, asset=asset)
    response = api.grpc_stub_trd_data.MarketAccounts(req)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    for i in range(0, len(jsons["accounts"])):
        if (
                jsons["accounts"][i]["type"]
                == accTypeDict.get(acctype)["Name"]
                and jsons["accounts"][i]["asset"] == asset
        ):
            return int(jsons["accounts"][i]["balance"])
    assert False, "Account type: {} not found for market: {}, asset: {}".format(
        acctype, marketId, asset
    )


def get_market_accounts(market_id=None, acct_type=None, asset_id=None):
    req = trd.MarketAccountsRequest(market_id=market_id, asset=asset_id)
    response = api.grpc_stub_trd_data.MarketAccounts(req)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    if acct_type is None or asset_id is None:
        return jsons["accounts"]

    for i in range(0, len(jsons["accounts"])):
        if (
                jsons["accounts"][i]["type"]
                == accTypeDict.get(acct_type)["Name"]
                and jsons["accounts"][i]["asset"] == asset_id
        ):
            return jsons["accounts"][i]
    assert False, "Account type: {} not found for market: {}, asset: {}".format(
        acct_type, market_id, asset_id
    )


def GetPartyAccountBal(context, trader, accType, asset, marketId=None):
    assert asset is not None, f"Cannot search for balance and remove precision without asset"
    request = trd.PartyAccountsRequest(party_id=context["pubkeys"][trader], market_id=marketId)
    response = api.grpc_stub_trd_data.PartyAccounts(request)
    pk = context["pubkeys"][trader]
    jsons = json.loads(
        MessageToJson(response, including_default_value_fields=True)
    )
    df_accounts = pd.json_normalize(jsons['accounts'])
    if not df_accounts.empty:
        df_accounts_sel = df_accounts.loc[(df_accounts['owner'] == pk) & (df_accounts['asset'] == asset) &
                                          (df_accounts['type'] == accTypeDict.get(accType)["Name"])]
        if marketId:
            df_accounts_sel = df_accounts_sel.loc[(df_accounts['marketId'] == marketId)]
        if not df_accounts_sel.empty:
            bal = int(df_accounts_sel.balance.iloc[0])
            return bal
    return 0


def CheckTraderAcctBal(context, trader, asset, kind, balance):
    request = trd.PartyAccountsRequest(party_id=context["pubkeys"][trader])
    response = api.grpc_stub_trd_data.PartyAccounts(request)
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True)
        )
        i = 0
        checked = False
        # print(jsons['accounts'])
        for i in range(0, len(jsons["accounts"])):
            assert jsons["accounts"][i]["owner"] == context["pubkeys"][trader]
            if (
                    jsons["accounts"][i]["asset"] == asset
                    and jsons["accounts"][i]["type"]
                    == accTypeDict.get(kind)["Name"]
            ):
                assert jsons["accounts"][i]["balance"] == str(
                    balance
                ), "Expected Balance for: %s : %s, Got: %s" % (
                    jsons["accounts"][i]["asset"],
                    balance,
                    jsons["accounts"][i]["balance"],
                )
                checked = True
        assert checked, "Account for asset: %s not found" % asset
    else:
        assert False


def GetInfraAccountBal(assetId, max_wait=5, expected_bal=None):
    start = time.time()
    balance = 0
    while time.time() - start <= max_wait:
        request = trd.FeeInfrastructureAccountsRequest(asset=assetId)
        response = api.grpc_stub_trd_data.FeeInfrastructureAccounts(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            # print(jsons)
            for i in range(0, len(jsons["accounts"])):
                if (
                        jsons["accounts"][i]["asset"] == assetId
                        and jsons["accounts"][i]["type"]
                        == accTypeDict.get("Infra")["Name"]
                ):
                    balance = jsons["accounts"][i]["balance"]
        else:
            balance = 0
        if expected_bal is not None:
            if int(expected_bal) == int(balance):
                return int(balance)
        else:
            return int(balance)
        time.sleep(0.2)
    if expected_bal is not None:
        raise AssertionError(f"Balance was not as expected in timeout: Found {balance}, expected {expected_bal}")
    assert False, "Failure - No Infrastructure acc for Asset: {}".format(assetId)


def WaitUpdatePartyAccountBal(context, party=None, accType=None, assetId=None, expbal=None, timeout=15):
    i = 0
    accbal = int((GetPartyAccountBal(context, party, accType, assetId)))
    now = time.time()
    while accbal != expbal:
        if i % 10 == 0:
            logging.info(f"Checking party/asset balance Found actual balance to be {accbal} for {party} {assetId}")
        time.sleep(0.2)
        i += 1
        accbal = (GetPartyAccountBal(context, party, accType, assetId))
        if time.time() > now + timeout:
            assert False, f"{accType} acc bal: {accbal}, Exp: {expbal}"


def calc_trade_impact(buyer_pubkey, seller_pubkey, trade):
    """
    Buyers new bal = starting bal - scaled trade value (38800) + maker fee (156) + scaled settlement value (40)
    Sellers new bal = starting bal + scaled trade value (38800) - (infra fee 39 + liq fee 11640 + make fee 156) - scaled settlement value (40)
    """
    buyer_fees = trade['buyerFee'].values()
    seller_fees = trade['sellerFee'].values()


def get_api_accounts(party_id, type=None, asset=None, market=None, epoch_safe=False):
    if epoch_safe:
        # If the calling code cares about rewards, we want to wait a couple blocks to give the networkMod time to sort itself out.
        epoch_data = networkMod.getEpochData()
        epoch_start = float(epoch_data.epoch.timestamps.start_time) / 1000000000
        epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
        now = time.time()
        vegatime = networkMod.get_vega_time() / 1000000000
        logging.info(vegatime)
        logging.info(epoch_start)
        logging.info(vegatime-epoch_start)
        # Account balances take some time (blocks) to update rewards after an epoch.
        while vegatime - epoch_start < 2 and time.time() - now < 5:
            assert epoch_expiry - epoch_start >= 2.5, "Danger of infinite loop."
            logging.info(f"Waiting until vega reports we're > 2 seconds into current epoch. Current time: {vegatime}")
            time.sleep(0.2)
            vegatime = networkMod.get_vega_time() / 1000000000
        logging.info(f"Time since epoch start: {vegatime - epoch_start}")
        assert vegatime - epoch_start > 2, "Possibly not still making blocks?"
    try:
        request = trd.PartyAccountsRequest(party_id=party_id, type=type, asset=asset, market_id=market)
        response = api.grpc_stub_trd_data.PartyAccounts(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            return {}
    except Exception as e:
        raise e
    assert response is not None
    return json.loads(MessageToJson(response, including_default_value_fields=True))

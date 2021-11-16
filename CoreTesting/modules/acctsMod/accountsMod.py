import grpc
import json
import time
import pytest
import pandas as pd
from google.protobuf.json_format import MessageToJson
from google.protobuf.empty_pb2 import Empty
from CoreTesting import conftest

from vegaapiclient.generated.data_node.api.v1 import trading_data as trd

import logging

LOGGER = logging.getLogger(__name__)


@pytest.fixture(scope="module")
def accounts_subscribe_req(grpc_stub_trd_data):
    def _accounts_subscribe_req(market, pubKey, asset):
        accounts_sub_req = trd.AccountsSubscribeRequest(
            market_id=market, party_id=pubKey, asset=asset
        )
        accounts_sub_req.type = conftest.accTypeDict.get("General")["Val"]
        return grpc_stub_trd_data.AccountsSubscribe(accounts_sub_req, timeout=12)

    return _accounts_subscribe_req


@pytest.fixture(scope="module")
def transfers_subscribe_req(grpc_stub_trd_data):
    def _transfers_subscribe_req():
        return grpc_stub_trd_data.TransferResponsesSubscribe(Empty(), timeout=5)

    return _transfers_subscribe_req


@pytest.fixture(scope="module")
def CheckBalTransfers(transfers_subscribe_req):
    def _CheckBalTransfers(
            tstrm=None, txfrRef=None, asset=None, accType=None, bal=None
    ):

        for tsub in tstrm:
            # print(tsub)
            # print(dir(tsub))
            # print(type(tsub))
            txfers = tsub.response.transfers
            for txfer in txfers:
                # print(txfer)
                if txfer.reference == conftest.txferTypeDict.get(txfrRef)["Name"]:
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
                                    == conftest.accTypeDict.get(accType)["Val"]
                            ):
                                assert balance.balance == bal
                                return True
        return None

    return _CheckBalTransfers


@pytest.fixture(scope="module")
def GetAccBalance(accounts_subscribe_req, context):
    def _GetAccBalance(market, trader, asset):
        accs = accounts_subscribe_req(market, context["walletsPubKeys"][trader], asset)
        try:
            for acc in accs:
                # print(acc)
                if (
                        acc.account.asset == asset
                        and acc.account.type == conftest.accTypeDict.get("General")["Val"]
                ):
                    return acc.account.balance
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
                return None

    return _GetAccBalance


@pytest.fixture(scope="module")
def GetSubStreamAcc():
    def _GetSubStreamAcc(stream, asset, acctype, bal):
        try:
            for acc in stream:
                # print(acc)
                if (
                        acc.account.asset == asset
                        and acc.account.type == conftest.accTypeDict.get(acctype)["Val"]
                ):
                    if int(acc.account.balance) == int(bal):
                        # print("Balance matches for acc: ", acc)
                        return True
            return False
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
                return None

    return _GetSubStreamAcc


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


@pytest.fixture(scope="module")
def CheckMarketAcctBal(grpc_stub_trd_data):
    def _CheckMarketAcctBal(marketId, acctype, asset, balance):
        checked = False
        start = time.time()
        while time.time() - start < conftest.max_wait:
            req = trd.MarketAccountsRequest(market_id=marketId, asset=asset)
            response = grpc_stub_trd_data.MarketAccounts(req)
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            # print("MarketAccounts: ", jsons)
            for i in range(0, len(jsons["accounts"])):
                if (
                        jsons["accounts"][i]["type"]
                        == conftest.accTypeDict.get(acctype)["Name"]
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

    return _CheckMarketAcctBal


@pytest.fixture(scope="module")
def GetMarketAcctBal(grpc_stub_trd_data):
    def _GetMarketAcctBal(marketId, acctype, asset):
        req = trd.MarketAccountsRequest(market_id=marketId, asset=asset)
        response = grpc_stub_trd_data.MarketAccounts(req)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        for i in range(0, len(jsons["accounts"])):
            if (
                    jsons["accounts"][i]["type"]
                    == conftest.accTypeDict.get(acctype)["Name"]
                    and jsons["accounts"][i]["asset"] == asset
            ):
                return int(jsons["accounts"][i]["balance"])
        assert False, "Account type: {} not found for market: {}, asset: {}".format(
            acctype, marketId, asset
        )

    return _GetMarketAcctBal


@pytest.fixture(scope="module")
def GetPartyAccountBal(grpc_stub_trd_data, data_grpc_channel, context):
    def _GetPartyAccountBal(trader, accType, asset, marketId=None):
        # start = time.time()
        # while time.time() - start < conftest.max_wait:
        request = trd.PartyAccountsRequest(party_id=context["walletsPubKeys"][trader])
        # request.type = conftest.accTypeDict.get("Unspecified")["Val"]
        response = grpc_stub_trd_data.PartyAccounts(request)
        pk = context["walletsPubKeys"][trader]
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True)
        )
        df_accounts = pd.json_normalize(jsons['accounts'])
        if not df_accounts.empty:
            df_accounts_sel = df_accounts.loc[(df_accounts['owner'] == pk) & (df_accounts['asset'] == asset) &
                                              (df_accounts['type'] == conftest.accTypeDict.get(accType)["Name"])]
            if not df_accounts_sel.empty:
                return int(df_accounts_sel.balance.iloc[0])
        return 0

        #
        #     # LOGGER.info("Party %s account balance %s" % (trader, response))
        #     if response:
        #         print(response)
        #         jsons = json.loads(
        #             MessageToJson(response, including_default_value_fields=True)
        #         )
        #         # print(jsons['accounts'])
        #         for i in range(0, len(jsons["accounts"])):
        #             # print(jsons['accounts'][i])
        #             assert (
        #                 jsons["accounts"][i]["owner"] == context["walletsPubKeys"][trader]
        #             )
        #             if (
        #                 jsons["accounts"][i]["type"]
        #                 == conftest.accTypeDict.get(accType)["Name"]
        #             ):
        #                 if jsons["accounts"][i].get("asset") == str(asset):
        #                     if marketId:
        #                         if jsons["accounts"][i]["marketId"] == marketId:
        #                             return jsons["accounts"][i]["balance"]
        #                     else:
        #                         return jsons["accounts"][i]["balance"]
        #     time.sleep(1)
        # return None

    return _GetPartyAccountBal


@pytest.fixture(scope="module")
def CheckTraderAcctBal(grpc_stub_trd_data, context):
    def _CheckTraderAcctBal(trader, asset, kind, balance):
        request = trd.PartyAccountsRequest(party_id=context["walletsPubKeys"][trader])
        response = grpc_stub_trd_data.PartyAccounts(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            i = 0
            checked = False
            # print(jsons['accounts'])
            for i in range(0, len(jsons["accounts"])):
                assert jsons["accounts"][i]["owner"] == context["walletsPubKeys"][trader]
                if (
                        jsons["accounts"][i]["asset"] == asset
                        and jsons["accounts"][i]["type"]
                        == conftest.accTypeDict.get(kind)["Name"]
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

    return _CheckTraderAcctBal


@pytest.fixture(scope="module")
def GetInfraAccountBal(grpc_stub_trd_data):
    def _GetInfraAccBal(assetId):
        # time.sleep(4)
        start = time.time()
        while time.time() - start < conftest.max_wait:
            request = trd.FeeInfrastructureAccountsRequest(asset=assetId)
            response = grpc_stub_trd_data.FeeInfrastructureAccounts(request)
            if response:
                jsons = json.loads(
                    MessageToJson(response, including_default_value_fields=True)
                )
                # print(jsons)
                for i in range(0, len(jsons["accounts"])):
                    if (
                            jsons["accounts"][i]["asset"] == assetId
                            and jsons["accounts"][i]["type"]
                            == conftest.accTypeDict.get("Infra")["Name"]
                    ):
                        return int(jsons["accounts"][i]["balance"])
            time.sleep(1)
        assert False, "Failure - No Infrastructure acc for Asset: {}".format(assetId)

    return _GetInfraAccBal


@pytest.fixture(scope="module")
def WaitUpdatePartyAccountBal(GetPartyAccountBal):
    def _WaitUpdatePartyAccountBal(party=None, accType=None, assetId=None, expbal=None):
        i = 0
        accbal = int((GetPartyAccountBal(party, accType, assetId)))
        while accbal != expbal:
            time.sleep(1)
            i += 1
            accbal = int((GetPartyAccountBal(party, accType, assetId)))
            if i > 15:
                assert False, f"{accType} acc bal: {accbal}, Exp: {expbal}"

    return _WaitUpdatePartyAccountBal

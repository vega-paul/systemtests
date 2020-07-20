import binascii
import grpc
import json
import os
import pytest
import random
import string
import sys
from google.protobuf.json_format import MessageToJson
from google.protobuf.empty_pb2 import Empty
from concurrent.futures import ThreadPoolExecutor


from proto import (
    governance as gov,
    vega as vega_pb2
)
from proto.api import (
    trading as trd,
    trading_grpc
)
from .trading import trades  # noqa: F401


pytest_plugins = 'grpcTesting.modules.orderMod.ordersMod', \
                 'grpcTesting.modules.walletMod.walletsMod', \
                 'grpcTesting.modules.govMod.governMod', \
                 'grpcTesting.modules.marketTrad.marketsTrading', \
                 'grpcTesting.modules.acctsMod.accountsMod'


_executor = ThreadPoolExecutor(2)
vt_req = trd.VegaTimeResponse()
max_wait = 20

ENVS = {
    "devnet": {
        "grpc_node": "n04.d.vega.xyz:3002",
        "walletserver": "https://wallet.d.vega.xyz"
    },
    "local": {
        "grpc_node": "127.0.0.1:3002",
        "walletserver": "http://127.0.0.1:1789"
    }
}

ENV = "local"

walletsPubKeys = {}
orders = {}
good_pass = "Password1$"
bad_pass = "Iambad1$"

statusDict = {
    'Invalid': vega_pb2.Order.Status.STATUS_INVALID,
    'Stopped': vega_pb2.Order.Status.STATUS_STOPPED,
    'Active': vega_pb2.Order.Status.STATUS_ACTIVE,
    'Expired': vega_pb2.Order.Status.STATUS_EXPIRED,
    'Cancelled': vega_pb2.Order.Status.STATUS_CANCELLED,
    'Filled': vega_pb2.Order.Status.STATUS_FILLED,
    'Rejected': vega_pb2.Order.Status.STATUS_REJECTED,
    'PartiallyFilled': vega_pb2.Order.Status.STATUS_PARTIALLY_FILLED
}

statusStrD = {
    'Invalid': vega_pb2.Order.Status.Name(0),
    'Active': vega_pb2.Order.Status.Name(1),
    'Expired': vega_pb2.Order.Status.Name(2),
    'Cancelled': vega_pb2.Order.Status.Name(3),
    'Stopped': vega_pb2.Order.Status.Name(4),
    'Filled': vega_pb2.Order.Status.Name(5),
    'Rejected': vega_pb2.Order.Status.Name(6),
    'PartiallyFilled': vega_pb2.Order.Status.Name(7)
}

orderTypeDict = {
    'Unspecified': vega_pb2.Order.Type.TYPE_UNSPECIFIED,
    'Limit': vega_pb2.Order.Type.TYPE_LIMIT,
    'Market': vega_pb2.Order.Type.TYPE_MARKET,
    'Network': vega_pb2.Order.Type.TYPE_NETWORK
}

orderTypeStrD = {
    'Unspecified': vega_pb2.Order.Type.Name(0),
    'Limit': vega_pb2.Order.Type.Name(1),
    'Market': vega_pb2.Order.Type.Name(2),
    'Network': vega_pb2.Order.Type.Name(3)
}

tifDict = {
    'Unspecified': vega_pb2.Order.TimeInForce.TIF_UNSPECIFIED,
    'GTC': vega_pb2.Order.TimeInForce.TIF_GTC,
    'GTT': vega_pb2.Order.TimeInForce.TIF_GTT,
    'IOC': vega_pb2.Order.TimeInForce.TIF_IOC,
    'FOK': vega_pb2.Order.TimeInForce.TIF_FOK
}

tifStrD = {
    'Unspecified': vega_pb2.Order.TimeInForce.Name(0),
    'GTC': vega_pb2.Order.TimeInForce.Name(1),
    'GTT': vega_pb2.Order.TimeInForce.Name(2),
    'IOC': vega_pb2.Order.TimeInForce.Name(3),
    'FOK': vega_pb2.Order.TimeInForce.Name(4)
}

sideDict = {
    'Unspecified': vega_pb2.Side.SIDE_UNSPECIFIED,
    'Buy': vega_pb2.Side.SIDE_BUY,
    'Sell': vega_pb2.Side.SIDE_SELL
}

sideStrD = {
    'Unspecified': vega_pb2.Side.Name(0),
    'Buy': vega_pb2.Side.Name(1),
    'Sell': vega_pb2.Side.Name(2)
}

tradeTypeDict = {
    'Unspecified': vega_pb2.Trade.Type.TYPE_UNSPECIFIED,
    'Default': vega_pb2.Trade.Type.TYPE_DEFAULT,
    'CloseOutGood': vega_pb2.Trade.Type.TYPE_NETWORK_CLOSE_OUT_GOOD,
    'CloseOutBad': vega_pb2.Trade.Type.TYPE_NETWORK_CLOSE_OUT_BAD
}

tradeTypeStrD = {
    'Unspecified': vega_pb2.Trade.Type.Name(0),
    'Default': vega_pb2.Trade.Type.Name(1),
    'CloseOutGood': vega_pb2.Trade.Type.Name(2),
    'CloseOutBad': vega_pb2.Trade.Type.Name(3)
}

accTypeDict = {
    'Unspecified': vega_pb2.AccountType.ACCOUNT_TYPE_UNSPECIFIED,
    'Insurance': vega_pb2.AccountType.ACCOUNT_TYPE_INSURANCE,
    'Settlement': vega_pb2.AccountType.ACCOUNT_TYPE_SETTLEMENT,
    'Margin': vega_pb2.AccountType.ACCOUNT_TYPE_MARGIN,
    'General': vega_pb2.AccountType.ACCOUNT_TYPE_GENERAL
}

accTypeStrD = {
    'Unspecified': vega_pb2.AccountType.Name(0),
    'Insurance': vega_pb2.AccountType.Name(1),
    'Settlement': vega_pb2.AccountType.Name(2),
    'Margin': vega_pb2.AccountType.Name(3),
    'General': vega_pb2.AccountType.Name(4)
}

proposalStateDict = {
    'Unspecified': gov.Proposal.State.STATE_UNSPECIFIED,
    'Failed': gov.Proposal.State.STATE_FAILED,
    'Open': gov.Proposal.State.STATE_OPEN,
    'Passed': gov.Proposal.State.STATE_PASSED,
    'Rejected': gov.Proposal.State.STATE_REJECTED,
    'Declined': gov.Proposal.State.STATE_DECLINED,
    'Enacted': gov.Proposal.State.STATE_ENACTED
}

proposalStateStrD = {
    'Unspecified': gov.Proposal.State.Name(0),
    'Failed': gov.Proposal.State.Name(1),
    'Open': gov.Proposal.State.Name(2),
    'Passed': gov.Proposal.State.Name(3),
    'Rejected': gov.Proposal.State.Name(4),
    'Declined': gov.Proposal.State.Name(5),
    'Enacted': gov.Proposal.State.Name(6)
}

proposalVoteDict = {
    'Unspecified': gov.Vote.Value.VALUE_UNSPECIFIED,
    'No': gov.Vote.Value.VALUE_NO,
    'Yes': gov.Vote.Value.VALUE_YES
}

proposalVoteStrD = {
    'UNSPECIFIED': gov.Vote.Value.Name(0),
    'NO': gov.Vote.Value.Name(1),
    'YES': gov.Vote.Value.Name(2)
}

orderErrorDict = {
    'MarginCheckFailed':
        vega_pb2.OrderError.ORDER_ERROR_MARGIN_CHECK_FAILED,
    'InvalidMarketId':
        vega_pb2.OrderError.ORDER_ERROR_INVALID_MARKET_ID
}

orderErrorStrD = {
    'MarginCheckFailed':
        vega_pb2.OrderError.Name(14),
    'InvalidMarketId':
        vega_pb2.OrderError.Name(1)
}


@pytest.fixture(scope='session')
def grpc_channel():
    channel = grpc.insecure_channel(ENVS[ENV]["grpc_node"])
    try:
        grpc.channel_ready_future(channel).result(timeout=10)
    except grpc.FutureTimeoutError:
        sys.exit('Error connecting to server')
    yield channel


@pytest.fixture(scope='session')
def grpc_stub_trd_data(grpc_channel):
    return trading_grpc.trading_dataStub(grpc_channel)


@pytest.fixture(scope='session')
def grpc_stub_trd(grpc_channel):
    return trading_grpc.tradingStub(grpc_channel)


# def votes_subscribe_req(pubKey, grpc_stub_trd_data):
#     #def _votes_subscribe_req(pubKey):
#         votes_sub_req = trd.ObservePartyVotesRequest(
#             partyID=pubKey)
#         return grpc_stub_trd_data.ObservePartyVotes(
#             votes_sub_req, timeout=5)
#
#     #return _votes_subscribe_req
#
#
#
# def party_proposals_subscribe_req(pubKey, grpc_stub_trd_data):
#     #def _party_proposals_sub_req(pubKey):
#         pprop_sub_req = trd.ObservePartyProposalsRequest(
#             partyID=pubKey)
#         return grpc_stub_trd_data.ObservePartyProposals(
#             pprop_sub_req, timeout=7)
#
#     #return _party_proposals_sub_req


@pytest.fixture(scope='module')
def param_req(request):
    return request.param


@pytest.fixture
def order_param(request):
    return request.param


def stringRand(size):
    return ''.join(random.SystemRandom().choice(
        string.ascii_uppercase + string.digits)
                   for _ in range(size))


@pytest.fixture(scope='module')
def AddSecsToVegaTime(grpc_stub_trd_data):
    def _AddSecsToVegaTime(secs):
        return int(
            grpc_stub_trd_data.GetVegaTime(
                vt_req).timestamp) + int(secs) \
               * 1000000000

    return _AddSecsToVegaTime


@pytest.fixture(scope='module')
def AddSubVegaTime(grpc_stub_trd_data):
    def _AddSubNanoSeconds(secs):
        if secs > 0:
            return int(
                grpc_stub_trd_data.GetVegaTime(
                    Empty()).timestamp) + int(secs) \
                   * 1000000000
        elif secs < 0:
            newTime = int(
                grpc_stub_trd_data.GetVegaTime(
                    Empty()).timestamp) - abs(int(secs)) \
                      * 1000000000
            # print(newTime)
            return newTime
        else:
            return None

    return _AddSubNanoSeconds


@pytest.fixture(scope='module')
def Get_Party_OpenVolume(grpc_stub_trd_data):
    def _Get_Party_OpenVolume(trader):
        request = trd.PositionsByPartyRequest(
            partyID=walletsPubKeys[trader])
        response = grpc_stub_trd_data.PositionsByParty(request)
        jsons = json.loads(MessageToJson(response,
                                         including_default_value_fields=True))
        print(jsons)
        return abs(int(jsons['positions'][0]['openVolume']))

    return _Get_Party_OpenVolume


@pytest.fixture(scope='module')
def Exception_Withdrawal(grpc_stub_trd):
    def _Exception_Withdrawal(
            trader, amt,
            asset, errMsg):
        if trader not in walletsPubKeys:
            pubKey = binascii.b2a_hex(os.urandom(64))
        else:
            pubKey = walletsPubKeys[trader]
        request = trd.WithdrawRequest(
            withdraw=vega_pb2.Withdraw(
                partyID=pubKey,
                amount=amt,
                asset=asset))
        response = grpc_stub_trd.Withdraw(request)
        js = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        print(js)

        # with pytest.raises(ValueError) as e_info:
        #     try:
        #         grpc_stub_trd.Withdraw(request)
        #     except grpc.RpcError as e:
        #         if e.code() == grpc.StatusCode.INTERNAL:
        #             exceptionHandler.get_status_metadata(e)
        #         else:
        #             raise e
        #     except Exception as e:
        #         raise e
        # assert errMsg in str(e_info.value)

    return _Exception_Withdrawal

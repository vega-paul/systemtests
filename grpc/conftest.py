import base64
import binascii
import calendar
import grpc
import json
import os
import pytest
import random
import requests
import string
import sys
import time
import asyncio

from typing import Any, Dict, List
from google.protobuf.json_format import MessageToJson
from google.protobuf.empty_pb2 import Empty
from concurrent.futures import ThreadPoolExecutor


from proto import (
    governance as gov,
    markets as mrkt,
    vega as vega_pb2
)
from proto.api import (
    trading as trd,
    trading_grpc
)
import exceptionHandler

_executor = ThreadPoolExecutor(2)
vt_req = trd.VegaTimeResponse()
max_wait = 20

ENVS = {
    "devnet": {
        "grpc_node": "geo.d.vega.xyz:3002",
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


def random_metadata() -> List[Dict[str, str]]:
    return [
        {
            "key": "".join(
                random.choice(string.ascii_uppercase)
                for i in range(10)),
            "value": "".join(
                random.choice(string.ascii_lowercase)
                for i in range(10))
        }
    ]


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


@pytest.fixture(scope='module')
def testuser1():
    return "testusernumberone"


@pytest.fixture(scope='module')
def orders_subscribe_req(grpc_stub_trd_data):
    def _orders_subscribe_req(market, pubKey):
        orders_sub_req = trd.OrdersSubscribeRequest(
            marketID=market, partyID=pubKey)
        ord_subs = grpc_stub_trd_data.OrdersSubscribe(
            orders_sub_req, timeout=10)
        return ord_subs

    return _orders_subscribe_req


@pytest.fixture(scope='module')
def accounts_subscribe_req(grpc_stub_trd_data):
    def _accounts_subscribe_req(market, pubKey, asset):
        accounts_sub_req = trd.AccountsSubscribeRequest(
            marketID=market, partyID=pubKey, asset=asset)
        accounts_sub_req.type = accTypeDict.get('General')
        return grpc_stub_trd_data.AccountsSubscribe(
            accounts_sub_req, timeout=5)

    return _accounts_subscribe_req


@pytest.fixture(scope='module')
def marginlevs_subscribe_req(grpc_stub_trd_data):
    def _marginlevs_subscribe_req(market, pubKey):
        margins_sub_req = trd.MarginLevelsSubscribeRequest(
            marketID=market, partyID=pubKey)

        return grpc_stub_trd_data.MarginLevelsSubscribe(
            margins_sub_req, timeout=5)

    return _marginlevs_subscribe_req


@pytest.fixture(scope='module')
def positions_subscribe_req(grpc_stub_trd_data):
    def _positions_subscribe_req(pubKey):
        pos_sub_req = trd.PositionsSubscribeRequest(
            partyID=pubKey)
        return grpc_stub_trd_data.PositionsSubscribe(
            pos_sub_req, timeout=3)

    return _positions_subscribe_req


@pytest.fixture(scope='module')
def transfers_subscribe_req(grpc_stub_trd_data):
    def _transfers_subscribe_req():
        gpe = Empty()
        return grpc_stub_trd_data.TransferResponsesSubscribe(
            gpe, timeout=3)

    return _transfers_subscribe_req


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
                    vt_req).timestamp) + int(secs) \
                   * 1000000000
        elif secs < 0:
            newTime = int(
                grpc_stub_trd_data.GetVegaTime(
                    vt_req).timestamp) - abs(int(secs)) \
                      * 1000000000
            print(newTime)
            return newTime
        else:
            return None

    return _AddSubNanoSeconds


class WalletClient(object):

    def __init__(
            self,
            url: str
    ):
        self.token = ""
        self.url = url

        self._httpsession = requests.Session()

    def _header(self) -> Dict[str, Any]:
        if self.token == "":
            raise Exception("not logged in")
        return {"Authorization": "Bearer " + self.token}

    def create(
            self,
            walletname: str,
            passphrase: str
    ) -> requests.Response:
        """
        Create a wallet using a wallet name and a passphrase. If a wallet
        already exists, the action fails. Otherwise, a JWT (json web token) is
        returned.
        """
        req = {
            "wallet": walletname,
            "passphrase": passphrase
        }
        url = "{}/api/v1/wallets".format(self.url)
        r = self._httpsession.post(url, json=req)
        if r.status_code != 200:
            self.token = ""
        else:
            self.token = r.json()["token"]
        return r

    def login(
            self,
            walletname: str,
            passphrase: str
    ) -> requests.Response:
        """
        Log in to an existing wallet. If the wallet does not exist, or if the
        passphrase is incorrect, the action fails. Otherwise, a JWN (json web
        token) is returned.
        """
        req = {
            "wallet": walletname,
            "passphrase": passphrase
        }
        url = "{}/api/v1/auth/token".format(self.url)
        r = self._httpsession.post(url, json=req)
        if r.status_code == 200:
            self.token = r.json()["token"]
        else:
            self.token = ""
        return r

    def logout(self) -> requests.Response:
        """
        Log out from a wallet. The token is deleted from the WalletClient
        object.
        """
        url = "{}/api/v1/auth/token".format(self.url)
        r = self._httpsession.delete(url, headers=self._header())
        if r.status_code == 200:
            self.token = ""
        return r

    def getkey(
            self,
            pubKey: str
    ) -> requests.Response:
        """
        Get keypair information (excluding private key).

        pubKey must be a hex-encoded string.
        """
        url = "{}/api/v1/keys/{}".format(self.url, pubKey)
        return self._httpsession.get(url, headers=self._header())

    def taintkey(
            self,
            pubKey: str,
            passphrase: str
    ) -> requests.Response:
        """
        Label a keypair as tainted.

        pubKey must be a hex-encoded string.
        """
        req = {
            "passphrase": passphrase
        }
        url = "{}/api/v1/keys/{}/taint".format(self.url, pubKey)
        return self._httpsession.put(url, headers=self._header(), json=req)

    def listkeys(self) -> requests.Response:
        """
        List information (excluding private keys) on all keypairs.
        """
        url = "{}/api/v1/keys".format(self.url)
        return self._httpsession.get(url, headers=self._header())

    def generatekey(
            self,
            passphrase: str,
            metadata: List[Dict[str, str]]
    ) -> requests.Response:
        """
        Generate a new keypair with the given metadata.
        """
        req = {
            "passphrase": passphrase,
            "meta": metadata
        }
        url = "{}/api/v1/keys".format(self.url)
        return self._httpsession.post(url, headers=self._header(), json=req)

    def signtx(self, tx, pubKey) -> requests.Response:
        """
        Sign a transaction.

        tx must be a base64-encoded string, e.g.
        tx = base64.b64encode(b"someblob").decode("ascii")

        pubKey must be a hex-encoded string.
        """
        req = {
            "tx": tx,
            "pubKey": pubKey,
            "propagate": False
        }
        url = "{}/api/v1/messages".format(self.url)
        return self._httpsession.post(url, headers=self._header(), json=req)

    def updatekeymetadata(
            self,
            pubKey: str,
            passphrase: str,
            metadata: List[Dict[str, str]]
    ) -> requests.Response:
        """
        Update the metadata for a keypair. Any existing metadata is removed,
        and replaced with the supplied metadata.

        pubKey must be a hex-encoded string.
        """
        req = {
            "passphrase": passphrase,
            "meta": metadata
        }
        url = "{}/api/v1/keys/{}/metadata".format(self.url, pubKey)
        return self._httpsession.put(url, headers=self._header(), json=req)


@pytest.fixture(scope='module')
def wallet_sign_tx():
    def _wallet_sign_tx(wname, wpass, tnx, pubKey):
        wallet = WalletClient(ENVS[ENV]["walletserver"])
        r = wallet.login(wname, wpass)
        if r.status_code != 200:
            # sys.exit("Failed to login")
            return r.text
        else:
            r = wallet.signtx(tnx, pubKey)
            if r.status_code != 200:
                # sys.exit("Failed to sign tx")
                return r.text
            return r.json()["signedTx"]

    return _wallet_sign_tx


@pytest.fixture(scope='session')
def wallet_create_auth():
    def _wallet_create_auth(wname, wpass):
        wallet = WalletClient(ENVS[ENV]["walletserver"])

        # attempt login
        r = wallet.login(wname, wpass)
        if r.status_code != 200:
            # failed. try creating a wallet
            r = wallet.create(wname, wpass)
            if r.status_code != 200:
                print(r.status_code)
                print(r.text)
                sys.exit("Failed to login or create a wallet")

        # get list of keypairs
        r = wallet.listkeys()
        if r.status_code != 200:
            sys.exit("Failed to list wallet keypairs")

        keypairs = r.json()["keys"]
        if len(keypairs) == 0:
            # zero keypairs. create one.
            r = wallet.generatekey(wpass, [])
            if r.status_code != 200:
                sys.exit("Failed to generate keypair")
            pubKey = r.json()["key"].get('pub')
        else:
            # one or more keypairs. use the zeroth one.
            pubKey = keypairs[0]['pub']
        return pubKey

    return _wallet_create_auth


@pytest.fixture(scope='module')
def wallet_sign_submit_tnx(grpc_stub_trd,
                           wallet_sign_tx):
    def _wallet_sign_submit_tnx(trader, prep_resp):
        # Sign the tx
        resp = wallet_sign_tx(trader, good_pass,
                              base64.b64encode(prep_resp.blob).decode("ascii"),
                              walletsPubKeys[trader])

        if 'data' in resp and 'sig' in resp and 'pubKey' in resp:
            # Submit the signed transaction
            req = trd.SubmitTransactionRequest(
                tx=vega_pb2.SignedBundle(
                    data=base64.b64decode(resp["data"]),
                    sig=base64.b64decode(resp["sig"]),
                    pubKey=binascii.unhexlify(resp["pubKey"])
                )
            )
        else:
            return "Missing signature arguments - unable to submit"
        response = grpc_stub_trd.SubmitTransaction(req)
        if not response.success:
            assert False
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        assert jsons.get('success')

    return _wallet_sign_submit_tnx


@pytest.fixture(scope='module')
def wallet_new_token():
    def _wallet_new_token(wname, wpass):
        wallet = WalletClient(ENVS[ENV]["walletserver"])

        # attempt login
        r = wallet.login(wname, wpass)
        if r.status_code != 200:
            # failed. try creating a wallet
            r = wallet.create(wname, wpass)
            if r.status_code != 200:
                sys.exit("Failed to login or create a wallet")

        # get list of keypairs
        r = wallet.listkeys()
        if r.status_code != 200:
            sys.exit("Failed to list wallet keypairs")

        r = wallet.generatekey(wpass, [])
        if r.status_code != 200:
            sys.exit("Failed to generate keypair")
        pubKey = r.json()["key"].get('pub')
        return pubKey

    return _wallet_new_token


@pytest.fixture(scope='module')
def GenNewKeyAddFunds(grpc_stub_trd):
    def _GenNewKeyAddFunds(trader, amount):
        wcli = WalletClient(ENVS[ENV]["walletserver"])
        wcli.login(trader, good_pass)
        meta = random_metadata()
        r = wcli.generatekey(good_pass, meta)
        walletsPubKeys[trader] = r.json()["key"].get('pub')
        # print(walletsPubKeys[trader])
        req = trd.NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(
                traderID=walletsPubKeys[trader],
                amount=amount)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert str(response).rstrip('\n') == "submitted: true"

    return _GenNewKeyAddFunds


@pytest.fixture(scope='module')
def AddWalletFunds(grpc_stub_trd, wallet_create_auth):
    def _AddWalletFunds(trader, amount):
        pubKey = wallet_create_auth(trader, good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(
                traderID=pubKey,
                amount=amount)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert str(response).rstrip('\n') == "submitted: true"
        walletsPubKeys[trader] = pubKey

    return _AddWalletFunds


@pytest.fixture(scope='module')
def Limit_Order_Submit(grpc_stub_trd, grpc_stub_trd_data,
                       wallet_sign_submit_tnx):
    def _Limit_Order_Submit(
            market, size, side, price,
            trader, tforce, expireInSecs=None):
        request = trd.SubmitOrderRequest(
            submission=vega_pb2.OrderSubmission(
                marketID=market))
        request.submission.type = orderTypeDict.get('Limit')
        request.submission.timeInForce = tifDict.get(tforce)
        request.submission.side = sideDict.get(side)
        request.submission.size = size
        request.submission.price = price
        request.submission.partyID = walletsPubKeys[trader]
        # print(walletsPubKeys[trader])
        if expireInSecs:
            request.submission.expiresAt = int(
                grpc_stub_trd_data.GetVegaTime(
                    vt_req).timestamp) + int(expireInSecs) \
                                           * 1000000000  # 120000000000
        response = grpc_stub_trd.PrepareSubmitOrder(request)
        jsons = json.loads(
            MessageToJson(response,
                          including_default_value_fields=True))
        assert (jsons['blob'] != '')
        assert jsons['submitID'] != '', \
            'No submitID for order: %s' % jsons
        ord_ref = jsons['submitID']
        wallet_sign_submit_tnx(trader, response)
        return ord_ref

    return _Limit_Order_Submit


@pytest.fixture(scope='module')
def Market_Order_Submit(grpc_stub_trd, wallet_sign_submit_tnx):
    def _Market_Order_Submit(market, size,
                             side, trader,
                             tforce):
        req = trd.SubmitOrderRequest(
            submission=vega_pb2.OrderSubmission(marketID=market))
        req.submission.type = orderTypeDict.get('Market')
        req.submission.timeInForce = tifDict.get(tforce)
        req.submission.side = sideDict.get(side)
        req.submission.partyID = walletsPubKeys[trader]
        req.submission.size = size
        response = grpc_stub_trd.PrepareSubmitOrder(req)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        assert (jsons['blob'] != '')
        assert jsons['submitID'] != '', \
            'No submitID for order: %s' % jsons
        ord_ref = jsons['submitID']
        wallet_sign_submit_tnx(trader, response)
        return ord_ref

    return _Market_Order_Submit


@pytest.fixture(scope='module')
def Generic_Market_Order(grpc_stub_trd, wallet_sign_submit_tnx):
    def _Generic_Market_Order(market, size,
                              side, trader,
                              tforce, kind):
        req = trd.SubmitOrderRequest(
            submission=vega_pb2.OrderSubmission(marketID=market))
        req.submission.type = orderTypeDict.get(kind)
        req.submission.timeInForce = tifDict.get(tforce)
        req.submission.side = sideDict.get(side)
        req.submission.partyID = walletsPubKeys[trader]
        req.submission.size = size
        response = grpc_stub_trd.PrepareSubmitOrder(req)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        print(jsons)
        assert (jsons['blob'] != '')
        assert jsons['submitID'] != '', \
            'No submitID for order: %s' % jsons
        ord_ref = jsons['submitID']
        wallet_sign_submit_tnx(trader, response)
        return ord_ref

    return _Generic_Market_Order


@pytest.fixture(scope='module')
def GetAccBalance(accounts_subscribe_req):
    def _GetAccBalance(market, trader, asset):
        accs = accounts_subscribe_req(
            market, walletsPubKeys[trader], asset)
        try:
            for acc in accs:
                if acc.asset == asset and \
                        acc.type == accTypeDict.get('General'):
                    return acc.balance
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
                return None

    return _GetAccBalance


@pytest.fixture(scope='module')
def CheckOrderOnStream(orders_subscribe_req,
                       Get_Order_ByRef):
    def _CheckOrderOnStream(market, trader, status=None,
                            tforce=None, ordtype=None,
                            ordRef=None, price=None,
                            size=None, side=None,
                            remaining=None, reason=None,
                            expiresAt=None,
                            amendVer=None):
        if not ordRef:
            return None
        try:
            ords_sub = orders_subscribe_req(
                market, walletsPubKeys[trader])

            for ordStream in ords_sub:
                # print(dir(ordStream))
                for i in range(0, len(ordStream.orders)):
                    print(ordStream.orders[i])
                    if ordStream.orders[i].reference == ordRef:
                        if status:
                            assert \
                                ordStream.orders[i].status == \
                                statusDict.get(status), \
                                "Order status mismatch: %s" \
                                % ordStream.orders[i].id
                        if ordtype:
                            assert \
                                ordStream.orders[i].type \
                                == orderTypeDict.get(ordtype), \
                                "Order type mismatch: %s" \
                                % ordStream.orders[i].id
                        if tforce:
                            assert \
                                ordStream.orders[i].timeInForce \
                                == tifDict.get(tforce), \
                                "Order TiF mismatch: %s" \
                                % ordStream.orders[i].id
                        if price:
                            assert ordStream.orders[i].price == price, \
                                "Order Price mismatch: %s" \
                                % ordStream.orders[i].id
                        if size:
                            assert ordStream.orders[i].size == size, \
                                "Order Size mismatch: %s" \
                                % ordStream.orders[i].id
                        if side:
                            assert ordStream.orders[i].side == \
                                   sideDict.get(side), "Order Side mismatch \
                            : %s" % ordStream.orders[i].id
                        if remaining:
                            assert \
                                ordStream.orders[i].remaining == remaining, \
                                "Order remaining mismatch: %s" \
                                % ordStream.orders[i].id
                        if reason:
                            # print(ordStream.orders[i].reason)
                            assert \
                                ordStream.orders[i].reason == \
                                orderErrorDict.get(reason), \
                                "Order Reason mismatch: %s" \
                                % ordStream.orders[i].id
                        if expiresAt:
                            assert \
                                ordStream.orders[i].expiresAt == expiresAt, \
                                "Order expiresAt mismatch: %s" \
                                % ordStream.orders[i].id
                        if amendVer:
                            assert \
                                ordStream.orders[i].updatedAt != '', \
                                "Order updatedAt not set"
                            assert \
                                ordStream.orders[i].version == int(amendVer), \
                                "Order version not set"
                        return ordStream.orders[i].id
                break
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
                order = Get_Order_ByRef(ordRef)
                print(order)
                if 'id' in order:
                    return order['id']
                return None
        return None

    return _CheckOrderOnStream


@pytest.fixture(scope='module')
def Verify_Order(grpc_stub_trd, grpc_stub_trd_data):
    def _Verify_Order(order, id=None, marketId=None,
                      partyId=None,
                      size=None,
                      price=None,
                      status=None,
                      remaining=None,
                      side=None,
                      tif=None,
                      kind=None,
                      reason=None,
                      version=None):
        print(order)
        if id:
            assert order['id'] == id, 'Order ID mismatch'
        if marketId:
            assert order['marketID'] == marketId, \
                'Market ID mismatch: %s' % order['id']
        if partyId:
            if partyId in walletsPubKeys:
                assert order['partyID'] == walletsPubKeys[partyId], \
                    'PartyId mismatch: %s' % order['id']
            else:
                assert order['partyID'] == partyId, \
                    'PartyId mismatch: %s' % order['id']
        if size:
            assert order['size'] == size, \
                'Size mismatch: %s' % order['id']
        if price:
            assert order['price'] == price, \
                'Price mismatch: %s' % order['id']
        if remaining:
            assert order['remaining'] == remaining, \
                'Remaining mismatch: %s' % order['id']
        if status:
            assert order['status'] == statusStrD.get(status), \
                'Status mismatch: %s' % order['id']
        if reason:
            assert order['reason'] == orderErrorStrD.get(reason), \
                'Reason mismatch: %s' % order['id']
        if tif:
            assert order['timeInForce'] == tifStrD.get(tif), \
                'TiF mismatch: %s' % order['id']
        if side:
            assert order['side'] == sideStrD.get(side), \
                'Side mismatch: %s' % order['id']
        if kind:
            assert order['type'] == orderTypeStrD.get(kind), \
                'Type mismatch: %s' % order['id']
        if version:
            assert order['version'] == version, \
                'Version mismatch'
            assert order['updatedAt'] != '', \
                'updatedAt not set for order: %s' % order['id']

    return _Verify_Order


@pytest.fixture(scope='module')
def Cancel_Order(grpc_stub_trd, wallet_sign_submit_tnx):
    def _Cancel_Order(market, trader, orderId):
        request = trd.CancelOrderRequest(
            cancellation=vega_pb2.OrderCancellation(
                partyID=walletsPubKeys[trader],
                marketID=market,
                orderID=orderId))
        response = grpc_stub_trd.PrepareCancelOrder(request)
        json_resp = json.loads(
            MessageToJson(response,
                          including_default_value_fields=True))
        print(json_resp)
        wallet_sign_submit_tnx(trader, response)

    return _Cancel_Order


@pytest.fixture(scope='module')
def Exception_Order_Cancellation(grpc_stub_trd):
    def _Exception_Order_Cancellation(
            market, trader,
            orderId, errMsg):
        request = trd.CancelOrderRequest(
            cancellation=vega_pb2.OrderCancellation(
            ))
        if market:
            request.cancellation.marketID = market
        if trader:
            if trader not in walletsPubKeys:
                request.cancellation.partyID = binascii.b2a_hex(os.urandom(64))
            else:
                request.cancellation.partyID = walletsPubKeys[trader]
        if orderId:
            request.cancellation.orderID = orderId
        # partyID = pubKey,
        # marketID = market,
        # orderID = orderId
        with pytest.raises(ValueError) as e_info:
            try:
                grpc_stub_trd.PrepareCancelOrder(request)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
        assert errMsg in str(e_info.value)

    return _Exception_Order_Cancellation


@pytest.fixture(scope='module')
def Limit_Order_Submit_Exception(grpc_stub_trd, grpc_stub_trd_data):
    def _Limit_Order_Submit_Exception(
            market, size, side, price,
            trader, tforce, errMsg=None, expireInSecs=None):
        if trader not in walletsPubKeys:
            pubKey = binascii.b2a_hex(os.urandom(64))
        else:
            pubKey = walletsPubKeys[trader]
        request = trd.SubmitOrderRequest(
            submission=vega_pb2.OrderSubmission(marketID=market))
        request.submission.type = orderTypeDict.get('Limit')
        request.submission.timeInForce = tifDict.get(tforce)
        request.submission.side = sideDict.get(side)
        request.submission.size = size
        try:
            request.submission.price = price
        except ValueError as e:
            return str(e)
        request.submission.partyID = pubKey
        if expireInSecs:
            request.submission.expiresAt = int(
                grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) \
                                           + int(expireInSecs) \
                                           * 1000000000  # 120000000000
        if trader not in walletsPubKeys:
            response = grpc_stub_trd.PrepareSubmitOrder(request)
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True))
            assert jsons['submitID'] != ''
            return jsons['submitID']
        else:
            with pytest.raises(ValueError) as e_info:
                try:
                    grpc_stub_trd.PrepareSubmitOrder(request)
                except grpc.RpcError as e:
                    if e.code() == grpc.StatusCode.INTERNAL:
                        exceptionHandler.get_status_metadata(e)
                    else:
                        raise e
                except Exception as e:
                    raise e
            assert errMsg in str(e_info.value)

    return _Limit_Order_Submit_Exception


@pytest.fixture(scope='module')
def Get_Order_ById(grpc_stub_trd_data):
    def _Get_Order_ById(orderId, ver=0):
        request = trd.OrderByIDRequest(
            orderID=str(orderId),
            version=ver)
        try:
            response = grpc_stub_trd_data.OrderByID(request)
            jsons = json.loads(
                MessageToJson(
                    response, including_default_value_fields=True))
            return jsons
        except grpc.RpcError as e:
            return str(e)

    return _Get_Order_ById


@pytest.fixture(scope='module')
def Get_Order_ByRef(grpc_stub_trd_data):
    def _Get_Order_ByRef(ref_id):
        request = trd.OrderByReferenceIDRequest(
            referenceID=str(ref_id))
        try:
            response = grpc_stub_trd_data.OrderByReferenceID(request)
            jsons = json.loads(
                MessageToJson(
                    response, including_default_value_fields=True))
            return jsons
        except grpc.RpcError as e:
            return str(e)

    return _Get_Order_ByRef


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


@pytest.fixture(scope='module')
def Amend_Order(grpc_stub_trd, Amend_Order_Request,
                wallet_sign_submit_tnx):
    def _Amend_Order(market, trader, orderId, price=None,
                     sizeDelta=None, expireInSecs=None,
                     timeInForce=None):
        request = Amend_Order_Request(market=market,
                                      trader=trader,
                                      orderId=orderId,
                                      price=price,
                                      sizeDelta=sizeDelta,
                                      expireInSecs=expireInSecs,
                                      timeInForce=timeInForce)
        print(orderId)
        try:
            response = grpc_stub_trd.PrepareAmendOrder(request)
            json_resp = json.loads(
                MessageToJson(response,
                              including_default_value_fields=True))
            print(json_resp)
        except ValueError as e:
            return str(e)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(e)
        wallet_sign_submit_tnx(trader, response)
        # time.sleep(2)

    return _Amend_Order


@pytest.fixture(scope='module')
def Amend_Order_Request(grpc_stub_trd,
                        grpc_stub_trd_data,
                        AddSubVegaTime):
    def _Amend_Order_Request(market, trader,
                             orderId,
                             price=None,
                             sizeDelta=None, expireInSecs=None,
                             timeInForce=None):
        if not orderId:
            assert False, 'Order id must be specified'
        request = trd.AmendOrderRequest(
            amendment=vega_pb2.OrderAmendment(
                partyID=walletsPubKeys[trader],
                marketID=market,
                orderID=orderId))
        if price:
            try:
                request.amendment.price.value = price
            except ValueError as e:
                return str(e)
        if sizeDelta:
            request.amendment.sizeDelta = sizeDelta
        if timeInForce:
            request.amendment.timeInForce = tifDict.get(timeInForce)
        if expireInSecs:
            request.amendment.expiresAt.value = AddSubVegaTime(expireInSecs)
        return request

    return _Amend_Order_Request


@pytest.fixture(scope='module')
def Exception_Amend_Order(grpc_stub_trd, Amend_Order_Request,
                          wallet_sign_tx):
    def _Exception_Amend_Order(market, trader,
                               orderId,
                               errMsg=None,
                               price=None,
                               sizeDelta=None, expireInSecs=None,
                               timeInForce=None):
        request = Amend_Order_Request(market=market,
                                      trader=trader,
                                      orderId=orderId,
                                      price=price,
                                      sizeDelta=sizeDelta,
                                      expireInSecs=expireInSecs,
                                      timeInForce=timeInForce)
        if isinstance(request, str):
            assert errMsg in request
            return
        # request.amendment.price.value = price
        with pytest.raises(ValueError) as e_info:
            try:
                response = grpc_stub_trd.PrepareAmendOrder(request)
                json_resp = json.loads(
                    MessageToJson(response,
                                  including_default_value_fields=True))
                print(json_resp)
                # assert json_resp == 'abc'
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
        assert errMsg in str(e_info.value)

    return _Exception_Amend_Order


@pytest.fixture(scope='module')
def PrepSub_Market_Order(grpc_stub_trd):
    def _PrepSub_Market_Order(marketId, trader):
        req = trd.SubmitOrderRequest(
            submission=vega_pb2.OrderSubmission(marketID=marketId))
        req.submission.type = orderTypeDict.get('Market')
        req.submission.side = sideDict.get('Buy')
        req.submission.timeInForce = tifDict.get('FOK')
        req.submission.partyID = walletsPubKeys[trader]
        req.submission.size = 10
        response = grpc_stub_trd.PrepareSubmitOrder(req)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        assert (jsons['blob'] != '')
        return response

    return _PrepSub_Market_Order


@pytest.fixture(scope='module')
def PrepSub_Args_Order(grpc_stub_trd):
    def _PrepSub_BadArgs_Order(marketId=None,
                               trader=None,
                               ordType=None,
                               side=None,
                               size=None,
                               tif=None,
                               errMsg=None):
        req = trd.SubmitOrderRequest(
            submission=vega_pb2.OrderSubmission())
        if marketId:
            req.submission.marketID = marketId
        if ordType:
            req.submission.type = orderTypeDict.get(ordType)
        if side:
            req.submission.side = sideDict.get(side)
            # vega_pb2.Side.Buy
        if tif:
            req.submission.timeInForce = tifDict.get(tif)
            # vega_pb2.Order.TimeInForce.FOK
        if trader:
            req.submission.partyID = walletsPubKeys[trader]
        if size:
            try:
                req.submission.size = size
            except ValueError as e:
                assert errMsg in str(e)
                return
        with pytest.raises(ValueError) as e_info:
            try:
                grpc_stub_trd.PrepareSubmitOrder(req)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
        assert errMsg in str(e_info.value)

    return _PrepSub_BadArgs_Order


@pytest.fixture(scope='module')
def NewMarket_Proposal_Chain_Submission(grpc_stub_trd,
                                        grpc_stub_trd_data,
                                        wallet_sign_submit_tnx,
                                        ):
    def _NewMarket_Proposal_Chain_Submission(trader,
                                             ref,
                                             marketId,
                                             tickSize,
                                             closeTimeOffSec,
                                             enactTimeOffSec,
                                             validTimeOffSec,
                                             name,
                                             ins_id,
                                             ins_code,
                                             ins_name,
                                             ins_base,
                                             ins_quote,
                                             ins_markprice,
                                             f_maturity,
                                             f_asset,
                                             eth_contrId,
                                             eth_evt,
                                             eth_val,
                                             sfac_slev,
                                             sfac_imrg,
                                             sfac_crel,
                                             rmod_ravp,
                                             rmod_tau,
                                             rmodp_r,
                                             rmodp_sgm,
                                             rmodp_mu,
                                             dec
                                             ):
        tags = []
        tags.extend(['asset_class:fx/crypto', 'product:futures'])
        if trader not in walletsPubKeys:
            pubKey = binascii.b2a_hex(os.urandom(64))
        else:
            pubKey = walletsPubKeys[trader]

        # async def party_proposals_sub(pubKey, grpc_stub_trd_data):
        #     pprop_sub_req = trd.ObservePartyProposalsRequest(
        #         partyID=pubKey)
        #     return grpc_stub_trd_data.ObservePartyProposals(
        #         pprop_sub_req, timeout=3)
        #
        # loop = asyncio.new_event_loop()
        # # done, _ = await asyncio.get_event_loop().run_until_complete(
        # #                                     party_proposals_sub(
        # #                                     walletsPubKeys[trader],
        # #                                     grpc_stub_trd_data))
        # #ptask = loop.create_task(party_proposals_sub(walletsPubKeys[trader],
        # #                                               grpc_stub_trd_data))
        # # future = asyncio.run_coroutine_threadsafe(
        # party_proposals_sub(walletsPubKeys[trader],
        # #     grpc_stub_trd_data), loop)
        # pprops = await loop.run_in_executor(_executor,
        #                                     party_proposals_sub,
        #                                     walletsPubKeys[trader],
        #                                     grpc_stub_trd_data)
        # done = await ptask
        request = trd.PrepareProposalRequest(
            partyID=pubKey,
            # reference=stringRand(15),
            proposal=gov.ProposalTerms(
                closingTimestamp=calendar.timegm(
                    time.gmtime()) + closeTimeOffSec,
                enactmentTimestamp=calendar.timegm(
                    time.gmtime()) + enactTimeOffSec,
                validationTimestamp=calendar.timegm(
                    time.gmtime()) + validTimeOffSec,
                newMarket=gov.NewMarket(
                    changes=gov.NewMarketConfiguration(
                        instrument=gov.InstrumentConfiguration(
                            code=ins_code,  # 'CRYPTO:GBPUSD/AUG20',
                            name=ins_name,  # 'Aug 2020 GBP vs USD future',
                            baseName=ins_base,  # 'GBP',
                            quoteName=ins_quote,  # 'USD',
                            # metadata=gov.NewMarketConfiguration.metadata(
                            #    tags=tags),
                            future=gov.FutureProduct(
                                maturity=f_maturity,
                                # '2020-08-30T22:59:59Z',
                                asset=f_asset  # 'VUSD',
                                # ethereumEvent=mrkt.EthereumEvent(
                                #    contractID=eth_contrId,
                                # '0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
                                #    event=eth_evt,  # 'price_changed',
                                #    value=eth_val)
                            )),  # 126000))),
                        # marginCalculation=mrkt.MarginCalculator(
                        #     scalingFactors=mrkt.ScalingFactors(
                        #         searchLevel=sfac_slev,  # 1.1,
                        #         initialMargin=sfac_imrg,  # 1.2,
                        #         collateralRelease=sfac_crel)),
                        # # 1.4)),
                        logNormal=mrkt.LogNormalRiskModel(
                            riskAversionParameter=rmod_ravp,
                            # 0.01,
                            tau=rmod_tau,
                            # 0.00011407711613050422,
                            params=mrkt.LogNormalModelParams(
                                r=rmodp_r,  # 0.016,
                                sigma=rmodp_sgm,  # 0.09,
                                mu=rmodp_mu)),  # 0.1
                        decimalPlaces=dec,  # 5,
                        continuous=mrkt.ContinuousTrading(tickSize=tickSize))

                )))
        if ref:
            request.reference = ref
        response = grpc_stub_trd.PrepareProposal(request)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        assert jsons['blob'] != ''
        if trader not in walletsPubKeys:
            trader = random.choice(list(walletsPubKeys.keys()))
        wallet_sign_submit_tnx(trader, response)
        # result = pprops.result()
        # #done, pending = await asyncio.wait({ptask})
        # #print(result)
        # #print(dir(result))
        # assert pprops.done() == True
        # #assert False
        # return pprops

    return _NewMarket_Proposal_Chain_Submission


@pytest.fixture(scope='module')
def Exception_NewMarket_Proposal(grpc_stub_trd,
                                 grpc_stub_trd_data,
                                 ):
    def _Exception_NewMarket_Proposal(errMsg,
                                      trader,
                                      ref,
                                      marketId,
                                      tickSize,
                                      closeTimeOffSec,
                                      enactTimeOffSec,
                                      validTimeOffSec,
                                      name,
                                      ins_id,
                                      ins_code,
                                      ins_name,
                                      ins_base,
                                      ins_quote,
                                      ins_markprice,
                                      f_maturity,
                                      f_asset,
                                      eth_contrId,
                                      eth_evt,
                                      eth_val,
                                      sfac_slev,
                                      sfac_imrg,
                                      sfac_crel,
                                      rmod_ravp,
                                      rmod_tau,
                                      rmodp_r,
                                      rmodp_sgm,
                                      rmodp_mu,
                                      dec
                                      ):
        tags = []
        tags.extend(['asset_class:fx/crypto', 'product:futures'])
        request = trd.PrepareProposalRequest(
            partyID=walletsPubKeys[trader],
            # reference=stringRand(15),
            proposal=gov.ProposalTerms(
                closingTimestamp=calendar.timegm(
                    time.gmtime()) + closeTimeOffSec,
                enactmentTimestamp=calendar.timegm(
                    time.gmtime()) + enactTimeOffSec,
                validationTimestamp=calendar.timegm(
                    time.gmtime()) + validTimeOffSec,
                newMarket=gov.NewMarket(
                    changes=gov.NewMarketConfiguration(
                        instrument=gov.InstrumentConfiguration(
                            code=ins_code,  # 'CRYPTO:GBPUSD/AUG20',
                            name=ins_name,  # 'Aug 2020 GBP vs USD future',
                            baseName=ins_base,  # 'GBP',
                            quoteName=ins_quote,  # 'USD',
                            # metadata=gov.NewMarketConfiguration.metadata(
                            #    tags=tags),
                            # initialMarkPrice=ins_markprice,  # 130000,
                            future=gov.FutureProduct(
                                maturity=f_maturity,
                                # '2020-08-30T22:59:59Z',
                                asset=f_asset  # 'VUSD',
                                # ethereumEvent=mrkt.EthereumEvent(
                                #    contractID=eth_contrId,
                                # '0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
                                #    event=eth_evt,  # 'price_changed',
                                #    value=eth_val)
                            )),  # 126000))),
                        # marginCalculation=mrkt.MarginCalculator(
                        #     scalingFactors=mrkt.ScalingFactors(
                        #         searchLevel=sfac_slev,  # 1.1,
                        #         initialMargin=sfac_imrg,  # 1.2,
                        #         collateralRelease=sfac_crel)),
                        # # 1.4)),
                        logNormal=mrkt.LogNormalRiskModel(
                            riskAversionParameter=rmod_ravp,
                            # 0.01,
                            tau=rmod_tau,
                            # 0.00011407711613050422,
                            params=mrkt.LogNormalModelParams(
                                r=rmodp_r,  # 0.016,
                                sigma=rmodp_sgm,  # 0.09,
                                mu=rmodp_mu)),  # 0.1
                        decimalPlaces=dec,  # 5,
                        continuous=mrkt.ContinuousTrading(tickSize=tickSize)
                    )))
        )
        if ref:
            request.reference = ref
        with pytest.raises(ValueError) as e_info:
            try:
                grpc_stub_trd.PrepareProposal(request)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL or \
                        e.code() == grpc.StatusCode.INVALID_ARGUMENT:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
        assert errMsg in str(e_info.value)
        # response = grpc_stub_trd.PrepareProposal(request)
        # jsons = json.loads(
        #     MessageToJson(response, including_default_value_fields=True))
        # assert jsons['blob'] != ''
        # #
        # wcli = WalletClient(ENVS[ENV]["walletserver"])
        # wcli.login(trader, good_pass)
        # resp = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
        #                    walletsPubKeys[trader])
        # if 'signedTx' in resp.json():
        #     signed_tnx = resp.json()["signedTx"]
        #     req = trd.SubmitTransactionRequest(
        #         tx=vega_pb2.SignedBundle(
        #             data=base64.b64decode(signed_tnx.get("data")),
        #             sig=base64.b64decode(signed_tnx.get("sig")),
        #             pubKey=binascii.unhexlify(
        #                 walletsPubKeys[trader])
        #         ))
        #     resp = grpc_stub_trd.SubmitTransaction(req)
        #     jsons = json.loads(
        #         MessageToJson(resp, including_default_value_fields=True))
        #     print(jsons)
        #     assert jsons.get('success')

    return _Exception_NewMarket_Proposal


@pytest.fixture(scope='session')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


# @pytest.fixture(scope='module')
# def party_votes_sub(pubKey,grpc_stub_trd_data):
#     #def _get_party_votes_stream(pubKey):
#         votes_sub_req = trd.ObservePartyVotesRequest(
#             partyID=pubKey)
#         return grpc_stub_trd_data.ObservePartyVotes(
#             votes_sub_req, timeout=5)
# return _get_party_votes_stream


# @pytest.fixture(scope='module')
# def party_proposals_sub(pubKey,grpc_stub_trd_data):
#     #def _get_party_prop_stream(pubKey):
#         pprop_sub_req = trd.ObservePartyProposalsRequest(
#             partyID=pubKey)
#         return grpc_stub_trd_data.ObservePartyProposals(
#             pprop_sub_req, timeout=5)
# return _get_party_prop_stream


@pytest.fixture(scope='module')
def Vote_Proposal_Chain_Submission(grpc_stub_trd,
                                   grpc_stub_trd_data,
                                   wallet_sign_submit_tnx,
                                   CheckVoteForProposalId):
    def _Vote_Proposal_Chain_Submission(vstrm,
                                        trader,
                                        propID,
                                        voteYN):
        # voteVal = None
        # def party_votes_sub(pubKey, grpc_stub_trd_data):
        #     # def _get_party_votes_stream(pubKey):
        #     votes_sub_req = trd.ObservePartyVotesRequest(
        #         partyID=pubKey)
        #     return grpc_stub_trd_data.ObservePartyVotes(
        #         votes_sub_req, timeout=5)
        # loop = asyncio.get_event_loop()
        # vstrm = await loop.run_in_executor(_executor,
        #                                    party_votes_sub,
        #                                    walletsPubKeys[trader],
        #                                    grpc_stub_trd_data)
        time.sleep(2)
        if voteYN.lower() == 'y':
            voteVal = proposalVoteDict.get('Yes')
        elif voteYN.lower() == 'n':
            voteVal = proposalVoteDict.get('No')
        else:
            voteVal = proposalVoteDict.get('Unspecified')
        request = trd.PrepareVoteRequest(vote=gov.Vote(
            value=voteVal,
            partyID=walletsPubKeys[trader],
            proposalID=propID))
        print(request)
        response = grpc_stub_trd.PrepareVote(request)
        wallet_sign_submit_tnx(trader, response)
        try:
            for vote in vstrm:
                print(vote)
                assert vote.partyID == walletsPubKeys[trader]
                if vote.proposalID == propID and \
                        vote.value == voteVal:
                    assert vote.timestamp != ''
                    return True
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
                # req = grpc_stub_trd.GetVotesByPartyRequest(
                #     partyId=walletsPubKeys[trader])
                # votes = grpc_stub_trd.GetVotes(req)
                if voteYN.lower() == 'y':
                    voteArr = 'yes'
                elif voteYN.lower() == 'n':
                    voteArr = 'no'
                vf = CheckVoteForProposalId(
                    trader, propID, voteArr)
                return vf
        return None

    return _Vote_Proposal_Chain_Submission


@pytest.fixture(scope='module')
def Exception_Vote_Proposal(grpc_stub_trd
                            ):
    def _Exception_Vote_Proposal(errMsg,
                                 trader,
                                 propID,
                                 voteYN):
        # voteVal = None
        if voteYN.lower() == 'y':
            voteVal = proposalVoteDict.get('Yes')
        elif voteYN.lower() == 'n':
            voteVal = proposalVoteDict.get('No')
        else:
            voteVal = proposalVoteDict.get('Unspecified')
        request = trd.PrepareVoteRequest(vote=gov.Vote(
            value=voteVal,
            partyID=walletsPubKeys[trader],
            proposalID=propID))
        with pytest.raises(ValueError) as e_info:
            try:
                grpc_stub_trd.PrepareVote(request)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
        assert errMsg in str(e_info.value)

    return _Exception_Vote_Proposal


@pytest.fixture(scope='module')
def CheckVoteForProposalId(grpc_stub_trd_data):
    def _CheckVoteForProposalId(trader, propId, vote):
        req = trd.GetProposalByIDRequest(proposalID=propId)
        resp = grpc_stub_trd_data.GetProposalByID(req)
        jsons = json.loads(
            MessageToJson(resp, including_default_value_fields=True))
        print("Check vote proposal json is: ", jsons)
        voteCheck = False
        print(vote)
        vl = jsons['data'][vote]
        print(vl)
        if vl:
            for j in range(0, len(jsons['data'][vote])):
                if jsons['data'][vote][j]['partyID'] == \
                        walletsPubKeys[trader] and \
                        jsons['data'][vote][j]['proposalID'] == propId and \
                        jsons['data'][vote][j]['value'] \
                        == proposalVoteStrD.get(vote.upper()):
                    voteCheck = True
        return voteCheck

    return _CheckVoteForProposalId


@pytest.fixture(scope='module')
def GetVoteCountForProposalId(grpc_stub_trd_data):
    def _GetVoteCountForProposalId(propId, vote, partyId=None):
        req = trd.GetProposalByIDRequest(proposalID=propId)
        resp = grpc_stub_trd_data.GetProposalByID(req)
        jsons = json.loads(
            MessageToJson(resp, including_default_value_fields=True))
        print("json is: ", jsons)
        voteCount = 0
        vl = jsons['data'][vote]
        print(vl)
        if vl:
            for j in range(0, len(jsons['data'][vote])):
                if partyId:
                    if jsons['data'][vote][j]['partyID'] == \
                            walletsPubKeys[partyId] and \
                            jsons['data'][vote][j]['value'] == \
                            proposalVoteStrD.get(vote.upper()):
                        voteCount += 1
                else:
                    voteCount += 1
        return voteCount

    return _GetVoteCountForProposalId


@pytest.fixture(scope='module')
def GetVoteCountForParty(grpc_stub_trd_data):
    def _GetVoteCountForParty(propId, party, vote):
        req = trd.GetProposalByIDRequest(proposalID=propId)
        resp = grpc_stub_trd_data.GetProposalByID(req)
        jsons = json.loads(
            MessageToJson(resp, including_default_value_fields=True))
        print("json is: ", jsons)
        voteCount = 0
        vl = jsons['data'][vote]
        print(vl)
        if vl:
            for j in range(0, len(jsons['data'][vote])):
                voteCount += 1
        return voteCount

    return _GetVoteCountForParty


@pytest.fixture(scope='module')
def GetIdAssertProposal(grpc_stub_trd_data):
    def _GetIdAssertProposal(stream=None,
                             ref=None,
                             state=None,
                             partyId=None):
        # for fut in stream:
        #    print("return value is {}".format(fut.result()))
        print(dir(stream))
        for pprop in stream:
            print('Pprop is: ', pprop)
            if pprop.proposal.reference == ref and \
                    pprop.proposal.state == proposalStateDict.get(state):
                assert pprop.proposal.partyID == walletsPubKeys[partyId]
                return pprop.proposal.ID
        req = trd.GetProposalByReferenceRequest(Reference=ref)
        try:
            resp = grpc_stub_trd_data.GetProposalByReference(req)
            jsons = json.loads(
                MessageToJson(
                    resp, including_default_value_fields=True))
            print(jsons)
        except grpc.RpcError as e:
            print(str(e))
            assert False, str(e)
        if ref:
            assert jsons['data']['proposal']['reference'] == ref
        if state:
            assert jsons['data']['proposal']['state'] == \
                   proposalStateStrD.get(state)
        assert jsons['data']['proposal']['ID'] != ''
        if partyId and partyId in walletsPubKeys:
            assert jsons['data']['proposal']['partyID'] == \
                   walletsPubKeys[partyId]
            return jsons['data']['proposal']['ID']
        return None

    return _GetIdAssertProposal


@pytest.fixture(scope='module')
def CheckFinalProposalState(grpc_stub_trd_data):
    def _CheckFinalProposalState(ref,
                                 state,
                                 partyId=None):
        start = time.time()
        while time.time() - start < max_wait:
            req = trd.GetProposalByReferenceRequest(Reference=ref)
            resp = grpc_stub_trd_data.GetProposalByReference(req)
            jsons = json.loads(
                MessageToJson(resp, including_default_value_fields=True))
            print(jsons)
            # if ref:
            assert jsons['data']['proposal']['reference'] == ref
            assert jsons['data']['proposal']['ID'] != ''
            # if state:
            if partyId and partyId in walletsPubKeys:
                assert jsons['data']['proposal']['partyID'] == \
                       walletsPubKeys[partyId]
            if jsons['data']['proposal']['state'] \
                    == proposalStateStrD.get(state):
                return jsons['data']['proposal']['ID']
            time.sleep(5)
        return None

    return _CheckFinalProposalState


@pytest.fixture(scope='module')
def CheckTransfers(transfers_subscribe_req):
    def _CheckTransfers():
        trans_sub = transfers_subscribe_req()

        for tsub in trans_sub:
            print(dir(tsub))
            print(tsub)
            assert tsub == 'abc'

    return _CheckTransfers


@pytest.fixture(scope='module')
def CheckSubMarginLevels(margins_subscribe_req):
    def _CheckMarginLevels(marketId,
                           party,
                           asset,
                           initMargin):
        m_sub = margins_subscribe_req(marketId, party)
        for lev in m_sub:
            assert lev.asset == asset
            assert lev.initialMargin == int(initMargin)

    return _CheckMarginLevels


@pytest.fixture(scope='module')
def CheckMarginLevels(grpc_stub_trd_data):
    def _CheckMarginLevels(market, pubKey, asset, initMargin):
        margin_lev_req = trd.MarginLevelsRequest(
            marketID=market,
            partyID=pubKey)

        resp = grpc_stub_trd_data.MarginLevels(
            margin_lev_req)
        jsons = json.loads(
            MessageToJson(resp, including_default_value_fields=True))
        # print(dir(lev))
        print(jsons)
        checked = False
        for i in range(0, len(jsons['marginLevels'])):
            if jsons['marginLevels'][i]['asset'] == asset:
                assert jsons['marginLevels'][i]['initialMargin'] == initMargin
                checked = True
        assert checked, "Margin levels not found"

    return _CheckMarginLevels


@pytest.fixture(scope='module')
def AssertMarkPrice(grpc_stub_trd_data):
    def _AssertMarkPrice(marketId,
                         new_price):
        request = trd.MarketsDataResponse()
        response = grpc_stub_trd_data.MarketsData(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True))
            print(jsons)
            checked = False
            for i in range(0, len(jsons['marketsData'])):
                if jsons['marketsData'][i]['market'] == marketId:
                    assert jsons['marketsData'][i]['markPrice'] == new_price
                    checked = True
            assert checked, "No Mark Price"
        else:
            assert False, "No Mark Price"

    return _AssertMarkPrice


@pytest.fixture(scope='module')
def GetMarkPrice(grpc_stub_trd_data):
    def _GetMarkPrice(marketId):
        request = trd.MarketsDataResponse()
        response = grpc_stub_trd_data.MarketsData(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True))
            print(jsons)
            for i in range(0, len(jsons['marketsData'])):
                if jsons['marketsData'][i]['market'] == marketId:
                    return jsons['marketsData'][i]['markPrice']

        return None

    return _GetMarkPrice


@pytest.fixture(scope='module')
def CheckTradeByOrderId(grpc_stub_trd_data):
    def _CheckTradeByOrderId(direction=None,
                             orderId=None,
                             buyer=None,
                             seller=None,
                             price=None,
                             size=None):
        request = trd.TradesByOrderRequest(orderID=orderId)
        try:
            response = grpc_stub_trd_data.TradesByOrder(request)
            print(response)
        except grpc.RpcError as e:
            assert False, str(e)
        jsons = json.loads(MessageToJson(response,
                                         including_default_value_fields=True))
        print(jsons)
        if not jsons['trades']:
            return None
        if direction:
            if direction.lower() == 'sell':
                assert (jsons['trades'][0]['sellOrder'] == orderId)
            elif direction.lower() == 'buy':
                assert (jsons['trades'][0]['buyOrder'] == orderId)
        if buyer:
            assert (jsons['trades'][0]['buyer'] ==
                    walletsPubKeys[buyer])
        if seller:
            assert (jsons['trades'][0]['seller'] ==
                    walletsPubKeys[seller])
        if price:
            assert (jsons['trades'][0]['price'] == price)
        if size:
            assert (jsons['trades'][0]['size'] == size)

    return _CheckTradeByOrderId


@pytest.fixture(scope='module')
def CheckMarketAcctBal(grpc_stub_trd_data):
    def _CheckMarketAcctBal(marketId,
                            acctype,
                            asset,
                            balance):
        req = trd.MarketAccountsRequest(marketID=marketId,
                                        asset=asset)
        response = grpc_stub_trd_data.MarketAccounts(req)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        print(jsons)
        checked = False
        for i in range(0, len(jsons['accounts'])):
            if jsons['accounts'][i]['type'] == accTypeStrD.get(acctype):
                assert jsons['accounts'][i]['asset'] == 'VUSD'
                assert jsons['accounts'][i]['balance'] == balance
                checked = True
        assert checked, "No account found"

    return _CheckMarketAcctBal


@pytest.fixture(scope='session')
def GetPartyAccountBal(grpc_stub_trd_data):
    def _GetPartyAccountBal(trader, accType, asset):
        request = trd.PartyAccountsRequest(partyID=walletsPubKeys[trader])
        response = grpc_stub_trd_data.PartyAccounts(request)
        if response:
            jsons = json.loads(
                MessageToJson(
                    response, including_default_value_fields=True))
            # print(jsons['accounts'])
            for i in range(0, len(jsons['accounts'])):

                assert jsons['accounts'][i]['owner'] == walletsPubKeys[trader]
                if jsons['accounts'][i]['type'] == accTypeStrD.get(accType) \
                        and jsons['accounts'][i]['asset'] == asset:
                    return jsons['accounts'][i]['balance']
        return None

    return _GetPartyAccountBal


@pytest.fixture(scope='module')
def AssertLastTrade(grpc_stub_trd_data):
    def _AssertLastTrade(marketId,
                         price,
                         buyer,
                         seller,
                         size):

        request = trd.LastTradeRequest(marketID=marketId)
        response = grpc_stub_trd_data.LastTrade(request)
        jsons = json.loads(MessageToJson(response,
                                         including_default_value_fields=True))
        print(jsons)
        if marketId:
            assert (jsons['trade']['marketID'] ==
                    marketId)
        if price:
            assert jsons['trade']['price'] == price
        if buyer:
            if buyer in walletsPubKeys:
                assert jsons['trade']['buyer'] == walletsPubKeys[buyer]
            else:
                assert jsons['trade']['buyer'] == buyer
        if seller:
            if seller in walletsPubKeys:
                assert jsons['trade']['seller'] == walletsPubKeys[seller]
            else:
                assert jsons['trade']['seller'] == seller
        if size:
            assert jsons['trade']['size'] == size

    return _AssertLastTrade


@pytest.fixture(scope='module')
def CheckTraderAcctBal(grpc_stub_trd_data):
    def _CheckTraderAcctBal(trader,
                            asset,
                            kind,
                            balance):
        request = trd.PartyAccountsRequest(
            partyID=walletsPubKeys[trader])
        response = grpc_stub_trd_data.PartyAccounts(request)
        if response:
            jsons = json.loads(
                MessageToJson(
                    response, including_default_value_fields=True))
            i = 0
            checked = False
            print(jsons['accounts'])
            for i in range(0, len(jsons['accounts'])):
                assert (jsons['accounts'][i]['owner'] ==
                        walletsPubKeys[trader])
                if jsons['accounts'][i]['asset'] == asset and \
                        jsons['accounts'][i]['type'] == accTypeStrD.get(kind):
                    assert jsons['accounts'][i]['balance'] == str(balance), \
                        "Expected Balance for: %s : %s, Got: %s" % \
                        (jsons['accounts'][i]['asset'], balance,
                         jsons['accounts'][i]['balance'])
                    checked = True
            assert checked, "Account for asset: %s not found" % asset
        else:
            assert False

    return _CheckTraderAcctBal


@pytest.fixture(scope='module')
def CheckTradesForParty(grpc_stub_trd_data):
    def _CheckNetworkTradesForParty(partyId,
                                    direction,
                                    nettradeType):
        request = trd.TradesByPartyRequest(
            partyID=walletsPubKeys[partyId])
        response = grpc_stub_trd_data.TradesByParty(request)
        jsons = json.loads(MessageToJson(response,
                                         including_default_value_fields=True))
        print(jsons)
        net_ords_cnt = 0
        for i in range(0, len(jsons['trades'])):
            if jsons['trades'][i][direction] == 'network':
                net_ords_cnt += 1
                assert \
                    jsons['trades'][i]['type'] \
                    == tradeTypeStrD.get(nettradeType)
        return net_ords_cnt

    return _CheckNetworkTradesForParty


@pytest.fixture(scope='module')
def CheckPositionsForParty(grpc_stub_trd_data):
    def _CheckPositionsForParty(trader,
                                openVolume=None,
                                unrealisedPNL=None,
                                realisedPNL=None,
                                averageEntryPrice=None):
        request = trd.PositionsByPartyRequest(
            partyID=walletsPubKeys[trader])
        response = grpc_stub_trd_data.PositionsByParty(request)
        jsons = json.loads(MessageToJson(response,
                                         including_default_value_fields=True))
        print(jsons)
        if openVolume:
            assert \
                abs(int(jsons['positions'][0]['openVolume'])) == openVolume, \
                'OpenVolume not matching'
        if unrealisedPNL:
            assert \
                abs(int(jsons['positions'][0]['unrealisedPNL'])) \
                == unrealisedPNL, \
                'Unrealised PNL not matching'
        if realisedPNL:
            assert int(jsons['positions'][0]['realisedPNL']) == realisedPNL, \
                'Realised PNL not matching'
        if averageEntryPrice:
            assert \
                int(jsons['positions'][0]['averageEntryPrice']) \
                == averageEntryPrice

    return _CheckPositionsForParty


@pytest.fixture(scope='module')
def CheckNetworkOrder(grpc_stub_trd, grpc_stub_trd_data):
    def _CheckNetworkOrder(
            partyId=None,
            side=None):
        request = trd.OrdersByPartyRequest(
            partyID=walletsPubKeys[partyId])
        response = grpc_stub_trd_data.OrdersByParty(request)
        jsons = json.loads(
            MessageToJson(
                response, including_default_value_fields=True))
        net_ords_cnt = 0
        print(jsons)
        for i in range(0, len(jsons['orders'])):
            if jsons['orders'][i]['type'] == \
                    orderTypeStrD.get('Network'):
                net_ords_cnt += 1
                assert \
                    jsons['orders'][i]['side'] \
                    == sideStrD.get(side)
                assert \
                    jsons['orders'][i]['status'] \
                    == statusStrD.get('Filled')
                assert jsons['orders'][i]['reference'] \
                    .startswith('distressed')
                assert \
                    jsons['orders'][i]['timeInForce'] \
                    == tifStrD.get('FOK')
                assert jsons['orders'][i]['remaining'] == '0'
        return net_ords_cnt

    return _CheckNetworkOrder


@pytest.fixture(scope='module')
def GetActiveNetworkOrder(grpc_stub_trd, grpc_stub_trd_data):
    def _GetActiveNetworkOrder():
        request = trd.OrdersByPartyRequest(
            partyID='network')
        response = grpc_stub_trd_data.OrdersByParty(request)
        jsons = json.loads(
            MessageToJson(
                response, including_default_value_fields=True))

        print(jsons)
        for i in range(0, len(jsons['orders'])):
            if jsons['orders'][i]['type'] == \
                    orderTypeStrD.get('Network'):
                if jsons['orders'][i]['status'] \
                        == statusStrD.get('Active'):
                    return jsons['orders'][i]['id']
        return None

    return _GetActiveNetworkOrder


@pytest.fixture(scope='module')
def MarketDepthLoop():
    def _MarketDepthLoop(jsons, depth, direction):
        for i in range(len(depth)):
            assert jsons[direction][i]['price'] \
                   == depth[i].get('price')
            assert \
                jsons[direction][i]['numberOfOrders'] \
                == depth[i].get('numberOfOrders')
            assert \
                jsons[direction][i]['volume'] \
                == depth[i].get('volume')
            assert \
                jsons[direction][i]['cumulativeVolume'] \
                == depth[i].get('cumulativeVolume')

    return _MarketDepthLoop


@pytest.fixture(scope='module')
def CheckMarketDepth(grpc_stub_trd_data,
                     MarketDepthLoop):
    def _CheckMarketDepth(marketId,
                          buydepth=None,
                          selldepth=None
                          ):
        request = trd.MarketDepthRequest(marketID=marketId,
                                         )
        response = grpc_stub_trd_data.MarketDepth(request)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        if jsons:
            print(jsons)
            assert (jsons['marketID'] == marketId)
            if buydepth:
                MarketDepthLoop(jsons, buydepth, 'buy')
            else:
                assert jsons['buy'] == []
            if selldepth:
                MarketDepthLoop(jsons, selldepth, 'sell')
            else:
                assert jsons['sell'] == []
                # for i in range(selldepth):
                #     assert jsons['sell'][i]['price'] \
                #            == selldepth[i].get('price')
                #     assert \
                #         jsons['sell'][i]['numberOfOrders']\
                #         == selldepth[i].get('numberOfOrders')
                #     assert \
                #         jsons['sell'][i]['volume']\
                #         == selldepth[i].get('volume')
                #     assert \
                #         jsons['sell'][i]['cumulativeVolume']\
                #         == selldepth[i].get('cumulativeVolume')
        else:
            assert False, "Couldn't get MarketDepth for market: %s" % marketId

    return _CheckMarketDepth


@pytest.fixture(scope='module')
def GetStatistics(grpc_stub_trd_data):
    def _GetStatistics():
        gpe = Empty()
        vtime = grpc_stub_trd_data.GetVegaTime(gpe).timestamp
        print(vtime)
        #
        # req = trd. Statistics()
        response = grpc_stub_trd_data.Statistics(gpe)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True))
            print(jsons)
            assert jsons == 'abc'

    return _GetStatistics

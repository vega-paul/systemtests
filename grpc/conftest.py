import sys
import hackPEP8 as hackPEP  # noqa: F401
import grpc
import pytest
import base64
import binascii
import json
import requests
import string
import random
import os
from typing import Any, Dict, List
from google.protobuf.json_format import MessageToJson
# with hackPEP.context():
import vega_pb2
import trading_pb2 as trd
import exceptionHandler

vt_req = trd.VegaTimeResponse()

ENVS = {
    "devnet": {
        "grpc_node": "geo.d.vega.xyz:3002",
        "authv1server": "https://auth.d.vega.xyz",
        "authv2server": "https://wallet.d.vega.xyz"
    },
    "local": {
        "grpc_node": "127.0.0.1:3002",
        "authv1server": "http://127.0.0.1:12345",
        "authv2server": "http://127.0.0.1:1789"
    }
}

ENV = "local"


@pytest.fixture(scope='module', autouse=True)
def vega_tendermint_start_up():
    #      # os.system('rm -rf "$HOME/.vega/"*[r,e]store')
    #      # os.system('/src/go/bin/vega node &')
    #      # os.system('/src/tendermint/tendermint_v.0.32.9 unsafe_reset_all')
    #      # os.system('/src/tendermint/tendermint_v.0.32.9 node &')
    #      # os.system('/src/go/bin/vega wallet service run &')
    #
    pass
    # os.system('rm -rf "$HOME/.vega/"[r,e]*store')
    # os.system('$HOME/go/bin/vega node &')
    # os.system('$HOME/tendermint/tendermint_v.0.32.9 unsafe_reset_all')
    # os.system('$HOME/tendermint/tendermint_v.0.32.9 node &')
    # os.system('$HOME/go/bin/vega wallet service run &')
    # time.sleep(10)
    # yield
    # os.system('pkill vega')
    # os.system('pkill tendermint_v.0.32.9')


tradersTokenDict = {}
good_pass = "Password1$"
bad_pass = "Iambad1$"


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


@pytest.fixture(scope='module')
def grpc_channel():
    channel = grpc.insecure_channel(ENVS[ENV]["grpc_node"])
    try:
        grpc.channel_ready_future(channel).result(timeout=10)
    except grpc.FutureTimeoutError:
        sys.exit('Error connecting to server')
    yield channel


@pytest.fixture(scope='module')
def grpc_stub_trd_data(grpc_channel):
    from trading_pb2_grpc import trading_dataStub
    return trading_dataStub(grpc_channel)


@pytest.fixture(scope='module')
def grpc_stub_trd(grpc_channel):
    from trading_pb2_grpc import tradingStub
    return tradingStub(grpc_channel)


@pytest.fixture(scope='module')
def testuser1():
    return "testusernumberone"


@pytest.fixture(scope='module')
def orders_subscribe_req(grpc_stub_trd_data):
    def _orders_subscribe_req(market, pubKey):
        orders_sub_req = trd.OrdersSubscribeRequest(
            marketID=market, partyID=pubKey)
        return grpc_stub_trd_data.OrdersSubscribe(orders_sub_req)

    return _orders_subscribe_req


@pytest.fixture(scope='module')
def accounts_subscribe_req(grpc_stub_trd_data):
    def _accounts_subscribe_req(market, pubKey, asset):
        accounts_sub_req = trd.AccountsSubscribeRequest(
            marketID=market, partyID=pubKey, asset=asset)
        accounts_sub_req.type = vega_pb2.AccountType.GENERAL
        return grpc_stub_trd_data.AccountsSubscribe(accounts_sub_req)

    return _accounts_subscribe_req


@pytest.fixture(scope='module')
def param_req(request):
    return request.param


def stringRand(size):
    return ''.join(random.SystemRandom().choice(
        string.ascii_uppercase + string.digits)
                   for _ in range(size))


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
        wallet = WalletClient(ENVS[ENV]["authv2server"])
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


@pytest.fixture(scope='module')
def wallet_create_auth():
    def _wallet_create_auth(wname, wpass):
        wallet = WalletClient(ENVS[ENV]["authv2server"])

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
def wallet_new_token():
    def _wallet_new_token(wname, wpass):
        wallet = WalletClient(ENVS[ENV]["authv2server"])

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
        wcli = WalletClient(ENVS[ENV]["authv2server"])
        wcli.login(trader, good_pass)
        meta = random_metadata()
        r = wcli.generatekey(good_pass, meta)
        tradersTokenDict[trader] = r.json()["key"].get('pub')
        req = trd.NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(
                traderID=tradersTokenDict[trader],
                amount=amount)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert str(response).rstrip('\n') == "submitted: true"

    return _GenNewKeyAddFunds


@pytest.fixture(scope='module')
def Limit_Order_Submit(grpc_stub_trd, grpc_stub_trd_data,
                       wallet_sign_tx):
    def _Limit_Order_Submit(
            market, size, side, price,
            trader, tforce, expireInSecs=None):
        request = trd.SubmitOrderRequest(
            submission=vega_pb2.OrderSubmission(
                marketID=market))
        request.submission.type = vega_pb2.Order.Type.LIMIT
        if tforce == vega_pb2.Order.TimeInForce.GTT:
            oType = 'GTT'
        elif tforce == vega_pb2.Order.TimeInForce.GTC:
            oType = 'GTC'
        else:
            assert False, 'Limit Order type not valid'
        request.submission.timeInForce = tforce
        if side == 'Buy':
            request.submission.side = vega_pb2.Side.Buy
        elif side == 'Sell':
            request.submission.side = vega_pb2.Side.Sell
        request.submission.size = size
        request.submission.price = price
        request.submission.partyID = tradersTokenDict[trader]
        print(tradersTokenDict[trader])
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
        # assert (jsons['pendingOrder']['id'] == '')
        # assert (jsons['pendingOrder']['partyID']
        #         == tradersTokenDict[trader])
        # assert (jsons['pendingOrder']['type'] == 'LIMIT')
        # assert (jsons['pendingOrder']['marketID'] == market)
        # assert (jsons['pendingOrder']['size'] == str(size))
        # assert (jsons['pendingOrder']['price'] == str(price))
        # assert (jsons['pendingOrder']['status'] == 'Active')
        # assert (jsons['pendingOrder']['side'] == side)
        # assert (jsons['pendingOrder']['timeInForce'] == oType)
        # ord_ref = jsons['pendingOrder']['reference']
        assert jsons['submitID'] != ''
        ord_ref = jsons['submitID']
        # Sign the tx
        resp = wallet_sign_tx(trader, good_pass,
                              base64.b64encode(response.blob).decode("ascii"),
                              tradersTokenDict[trader])

        # Submit the signed transaction
        req = trd.SubmitTransactionRequest(
            tx=vega_pb2.SignedBundle(
                data=base64.b64decode(resp["data"]),
                sig=base64.b64decode(resp["sig"]),
                pubKey=binascii.unhexlify(resp["pubKey"])
            )
        )
        response = grpc_stub_trd.SubmitTransaction(req)
        if not response.success:
            sys.exit("Failed to submit tx")
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        assert jsons.get('success')
        return ord_ref

    return _Limit_Order_Submit


@pytest.fixture(scope='module')
def Market_Order_Submit(grpc_stub_trd, wallet_sign_tx):
    def _Market_Order_Submit(market, size,
                             side, trader,
                             tforce):
        req = trd.SubmitOrderRequest(
            submission=vega_pb2.OrderSubmission(marketID=market))
        req.submission.type = vega_pb2.Order.Type.MARKET
        req.submission.timeInForce = tforce
        if side == 'Sell':
            req.submission.side = vega_pb2.Side.Sell
        elif side == 'Buy':
            req.submission.side = vega_pb2.Side.Buy
        req.submission.partyID = tradersTokenDict[trader]
        req.submission.size = size
        response = grpc_stub_trd.PrepareSubmitOrder(req)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        if tforce == vega_pb2.Order.TimeInForce.FOK:
            oType = 'FOK'
        elif vega_pb2.Order.TimeInForce.IOC:
            oType = 'IOC'
        else:
            assert False, 'Market Order type not valid'
        print(jsons)
        assert (jsons['blob'] != '')
        # assert (jsons['pendingOrder']['id'] == '')
        # assert (jsons['pendingOrder']['partyID'] == tradersTokenDict[trader])
        # assert (jsons['pendingOrder']['type'] == 'MARKET')
        # assert (jsons['pendingOrder']['marketID'] == market)
        # assert (jsons['pendingOrder']['size'] == str(size))
        # assert (jsons['pendingOrder']['price'] == '0')
        # assert (jsons['pendingOrder']['status'] == 'Active')
        # assert (jsons['pendingOrder']['side'] == side)
        # assert (jsons['pendingOrder']['timeInForce'] == oType)
        assert jsons['submitID'] != ''
        ord_ref = jsons['submitID']
        # Sign the tx
        resp = wallet_sign_tx(trader, good_pass,
                              base64.b64encode(response.blob).decode("ascii"),
                              tradersTokenDict[trader])
        # Submit the signed transaction
        req = trd.SubmitTransactionRequest(
            tx=vega_pb2.SignedBundle(
                data=base64.b64decode(resp["data"]),
                sig=base64.b64decode(resp["sig"]),
                pubKey=binascii.unhexlify(resp["pubKey"])
            )
        )
        response = grpc_stub_trd.SubmitTransaction(req)
        if not response.success:
            sys.exit("Failed to submit tx")
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        assert jsons.get('success')
        return ord_ref

    return _Market_Order_Submit


@pytest.fixture(scope='module')
def GetAccBalance(accounts_subscribe_req):
    def _GetAccBalance(market, trader, asset):
        accs = accounts_subscribe_req(
            market, tradersTokenDict[trader], asset)
        for acc in accs:
            if acc.asset == asset and acc.type == vega_pb2.AccountType.GENERAL:
                return acc.balance
            if accs.done():
                break

    return _GetAccBalance


@pytest.fixture(scope='module')
def CheckOrderOnStream(orders_subscribe_req):
    def _CheckOrderOnStream(market, trader, status,
                            tforce, ordtype,
                            ordRef=None, price=None,
                            size=None,
                            remaining=None, reason=None):
        for ordStream in orders_subscribe_req(
                market, tradersTokenDict[trader]):
            for i in range(0, len(ordStream.orders)):
                # print(ordStream.orders[i])
                if ordStream.orders[i].reference == ordRef:
                    # assert ordStream.orders[i].reference == ordRef
                    # if ordStream.orders[i].status
                    # == vega_pb2.Order.Status.Filled:
                    # print(ordStream.orders[i])
                    assert ordStream.orders[i].status == status
                    # assert ordStream.orders[i].type
                    # == vega_pb2.Order.Type.LIMIT
                    assert ordStream.orders[i].type == ordtype
                    # assert ordStream.orders[i].timeInForce
                    # == vega_pb2.Order.TimeInForce.GTT
                    assert ordStream.orders[i].timeInForce == tforce
                    if price:
                        assert ordStream.orders[i].price == price
                    if size:
                        assert ordStream.orders[i].size == size
                    if remaining:
                        assert ordStream.orders[i].remaining == remaining
                    if reason:
                        assert ordStream.orders[i].reason == reason
                    return ordStream.orders[i].id
            break
        return None

    return _CheckOrderOnStream


@pytest.fixture(scope='module')
def ValidateOrderId(orders_subscribe_req):
    def _ValidateOrderId(ordId, market=None,
                         trader=None, status=None,
                         tforce=None, ordtype=None,
                         subId=None, price=None,
                         size=None,
                         remaining=None, reason=None):
        for ordStream in orders_subscribe_req(
                market, tradersTokenDict[trader]):
            for i in range(0, len(ordStream.orders)):
                # print(ordStream.orders[i])
                if ordStream.orders[i].id == ordId:
                    if subId:
                        assert ordStream.orders[i].reference == subId
                    # if ordStream.orders[i].status
                    # == vega_pb2.Order.Status.Filled:
                    # print(ordStream.orders[i])
                    if status:
                        assert ordStream.orders[i].status == status
                    # assert ordStream.orders[i].type
                    # == vega_pb2.Order.Type.LIMIT
                    if ordtype:
                        assert ordStream.orders[i].type == ordtype
                    # assert ordStream.orders[i].timeInForce
                    # == vega_pb2.Order.TimeInForce.GTT
                    if tforce:
                        assert ordStream.orders[i].timeInForce == tforce
                    if price:
                        assert ordStream.orders[i].price == price
                    if size:
                        assert ordStream.orders[i].size == size
                    if remaining:
                        assert ordStream.orders[i].remaining == remaining
                    if reason:
                        assert ordStream.orders[i].reason == reason
                    return True
            break
        return False

    return _ValidateOrderId


@pytest.fixture(scope='module')
def Cancel_Order(grpc_stub_trd, wallet_sign_tx):
    def _Cancel_Order(market, trader, orderId):
        request = trd.CancelOrderRequest(
            cancellation=vega_pb2.OrderCancellation(
                partyID=tradersTokenDict[trader],
                marketID=market,
                orderID=orderId))
        response = grpc_stub_trd.PrepareCancelOrder(request)
        json_resp = json.loads(
            MessageToJson(response,
                          including_default_value_fields=True))
        print(json_resp)
        resp = wallet_sign_tx(trader, good_pass,
                              base64.b64encode(response.blob).decode("ascii"),
                              tradersTokenDict[trader])
        # Submit the signed transaction
        req = trd.SubmitTransactionRequest(
            tx=vega_pb2.SignedBundle(
                data=base64.b64decode(resp["data"]),
                sig=base64.b64decode(resp["sig"]),
                pubKey=binascii.unhexlify(resp["pubKey"])
            )
        )
        response = grpc_stub_trd.SubmitTransaction(req)
        if not response.success:
            sys.exit("Failed to submit tx")
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        assert jsons.get('success')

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
            if trader not in tradersTokenDict:
                request.cancellation.partyID = binascii.b2a_hex(os.urandom(64))
            else:
                request.cancellation.partyID = tradersTokenDict[trader]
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
        if trader not in tradersTokenDict:
            pubKey = "39c5f3ba130789ac4967fcb37" \
                     "98fde310455444d07444b1d550061efb4fd2ae9"
        else:
            pubKey = tradersTokenDict[trader]
        request = trd.SubmitOrderRequest(
            submission=vega_pb2.OrderSubmission(marketID=market))
        request.submission.type = vega_pb2.Order.Type.LIMIT
        request.submission.timeInForce = tforce
        if side == 'Buy':
            request.submission.side = vega_pb2.Side.Buy
        elif side == 'Sell':
            request.submission.side = vega_pb2.Side.Sell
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
        if pubKey == "39c5f3ba130789ac4967fcb3798fd" \
                     "e310455444d07444b1d550061efb4fd2ae9":
            response = grpc_stub_trd.PrepareSubmitOrder(request)
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True))
            # print(jsons)
            # assert (jsons['pendingOrder']['id'] == '')
            # return jsons['pendingOrder']['reference']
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
    def _Get_Order_ById(orderId, ver=1):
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
def Exception_Withdrawal(grpc_stub_trd):
    def _Exception_Withdrawal(
            trader, amt,
            asset, errMsg):
        if trader not in tradersTokenDict:
            pubKey = binascii.b2a_hex(os.urandom(64))
        else:
            pubKey = tradersTokenDict[trader]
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
def Amend_Order_Request(grpc_stub_trd,
                        grpc_stub_trd_data):
    def _Amend_Order_Request(market, trader,
                             orderId,
                             price=None,
                             sizeDelta=None, expireInSecs=None,
                             timeInForce=None):
        request = trd.AmendOrderRequest(
            amendment=vega_pb2.OrderAmendment(
                partyID=tradersTokenDict[trader],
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
            request.amendment.timeInForce = timeInForce
        if expireInSecs:
            request.amendment.expiresAt.value = int(
                grpc_stub_trd_data.GetVegaTime(
                    vt_req).timestamp) + int(expireInSecs) \
                                          * 1000000000
        return request

    return _Amend_Order_Request


@pytest.fixture(scope='module')
def Amend_Order(grpc_stub_trd, Amend_Order_Request,
                wallet_sign_tx):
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
        response = grpc_stub_trd.PrepareAmendOrder(request)
        json_resp = json.loads(
            MessageToJson(response,
                          including_default_value_fields=True))
        print(json_resp)
        # assert (json_resp['pendingOrder']['status'] == 'Active')
        resp = wallet_sign_tx(trader, good_pass,
                              base64.b64encode(response.blob).decode("ascii"),
                              tradersTokenDict[trader])
        # Submit the signed transaction
        req = trd.SubmitTransactionRequest(
            tx=vega_pb2.SignedBundle(
                data=base64.b64decode(resp["data"]),
                sig=base64.b64decode(resp["sig"]),
                pubKey=binascii.unhexlify(resp["pubKey"])
            )
        )
        response = grpc_stub_trd.SubmitTransaction(req)
        if not response.success:
            sys.exit("Failed to submit tx")
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        assert jsons.get('success')

    return _Amend_Order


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
        request.amendment.price.value = price
        with pytest.raises(ValueError) as e_info:
            try:
                grpc_stub_trd.PrepareAmendOrder(request)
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
        req.submission.type = vega_pb2.Order.Type.MARKET
        req.submission.side = vega_pb2.Side.Buy
        req.submission.timeInForce = vega_pb2.Order.TimeInForce.FOK
        req.submission.partyID = tradersTokenDict[trader]
        req.submission.size = 10
        response = grpc_stub_trd.PrepareSubmitOrder(req)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        assert (jsons['blob'] != '')
        return response

    return _PrepSub_Market_Order


@pytest.fixture(scope='module')
def PrepSub_Args_Order(grpc_stub_trd):
    def _PrepSub_BadArgs_Order(marketId,
                               trader,
                               ordType,
                               side,
                               size,
                               tif,
                               errMsg):
        req = trd.SubmitOrderRequest(
            submission=vega_pb2.OrderSubmission())
        if marketId:
            req.submission.marketID = marketId
        if ordType:
            req.submission.type = ordType  # vega_pb2.Order.Type.MARKET
        if side:
            req.submission.side = side
            # vega_pb2.Side.Buy
        if tif:
            req.submission.timeInForce = tif
            # vega_pb2.Order.TimeInForce.FOK
        if trader:
            req.submission.partyID = tradersTokenDict[trader]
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
        # response = grpc_stub_trd.PrepareSubmitOrder(req)
        # jsons = json.loads(
        #     MessageToJson(response, including_default_value_fields=True))
        # print(jsons)
        # assert(jsons == 'abc')
        # return response

    return _PrepSub_BadArgs_Order

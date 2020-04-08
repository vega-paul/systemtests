import conftest
import pytest
import vega_pb2
import trading_pb2 as trd
import binascii
import base64
import random
import string
from typing import Dict, List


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


vt_req = trd.VegaTimeResponse()

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                traders=['wt_1', 'wt_2']):
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(traderID=pubKey,
                                               amount=1)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert str(response).rstrip('\n') == "submitted: true"
        conftest.tradersTokenDict[trader] = pubKey
        print(trader, "-", pubKey)


def test_Login_Fail(wallet_create_auth):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    r = wcli.login('wt_1', conftest.bad_pass)
    assert r.status_code == 403


def test_Logout_GetKey(wallet_create_auth):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    wcli.logout()
    with pytest.raises(Exception) as e_info:
        try:
            wcli.getkey(conftest.tradersTokenDict['wt_1'])
        except Exception as e:
            raise e
    assert 'not logged in' in str(e_info.value)


def test_Logout_SignTnx(wallet_sign_tx, grpc_stub_trd):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    wcli.logout()
    req = trd.SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID=MarketID))
    req.submission.type = vega_pb2.Order.Type.MARKET
    req.submission.side = vega_pb2.Side.Buy
    req.submission.timeInForce = vega_pb2.Order.TimeInForce.FOK
    req.submission.partyID = conftest.tradersTokenDict['wt_1']
    req.submission.size = 10
    response = grpc_stub_trd.PrepareSubmitOrder(req)
    with pytest.raises(Exception) as e_info:
        try:
            # Sign the tx
            wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                        conftest.tradersTokenDict['wt_1'])
        except Exception as e:
            raise e
    assert 'not logged in' in str(e_info.value)


def test_SignTnxSubmitPubKeyNotSame(wallet_sign_tx, grpc_stub_trd,
                                    Limit_Order_Submit):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    wcli.login('wt_1', conftest.good_pass)
    req = trd.SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID=MarketID))
    req.submission.type = vega_pb2.Order.Type.MARKET
    req.submission.side = vega_pb2.Side.Buy
    req.submission.timeInForce = vega_pb2.Order.TimeInForce.FOK
    req.submission.partyID = conftest.tradersTokenDict['wt_1']
    req.submission.size = 10
    response = grpc_stub_trd.PrepareSubmitOrder(req)
    new_key = wcli.getkey(conftest.tradersTokenDict['wt_1'])
    if new_key.json()["key"].get('tainted'):
        meta = random_metadata()
        r = wcli.generatekey(conftest.good_pass, meta)
        conftest.tradersTokenDict['wt_1'] = r.json()["key"].get('pub')
    resp = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                       conftest.tradersTokenDict['wt_1'])
    if 'signedTx' in resp.json():
        signed_tnx = resp.json()["signedTx"]
        req = trd.SubmitTransactionRequest(
            tx=vega_pb2.SignedBundle(
                data=base64.b64decode(signed_tnx.get("data")),
                sig=base64.b64decode(signed_tnx.get("sig")),
                pubKey=binascii.unhexlify(
                    conftest.tradersTokenDict['wt_2'])
            ))
        with pytest.raises(Exception) as e_info:
            try:
                # Sign the tx
                grpc_stub_trd.SubmitTransaction(req)
            except Exception as e:
                raise e
        assert 'error' in str(e_info.value)
    else:
        assert False, resp.json()


def test_SignTnxNotLoggedIn(wallet_sign_tx, grpc_stub_trd):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    wcli.login('wt_1', conftest.good_pass)
    req = trd.SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID=MarketID))
    req.submission.type = vega_pb2.Order.Type.MARKET
    req.submission.side = vega_pb2.Side.Buy
    req.submission.timeInForce = vega_pb2.Order.TimeInForce.FOK
    req.submission.partyID = conftest.tradersTokenDict['wt_1']
    req.submission.size = 10
    response = grpc_stub_trd.PrepareSubmitOrder(req)
    r = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                    conftest.tradersTokenDict['wt_2'])
    assert r.status_code == 403
    assert r.text == '{"error":"public key does not exist"}'


def test_TaintKey_SignTnx(wallet_sign_tx, grpc_stub_trd):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    print(conftest.tradersTokenDict['wt_1'])
    wcli.taintkey(conftest.tradersTokenDict['wt_1'],
                  conftest.good_pass)
    req = trd.SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID=MarketID))
    req.submission.type = vega_pb2.Order.Type.MARKET
    req.submission.side = vega_pb2.Side.Buy
    req.submission.timeInForce = vega_pb2.Order.TimeInForce.FOK
    req.submission.partyID = conftest.tradersTokenDict['wt_1']
    req.submission.size = 10
    response = grpc_stub_trd.PrepareSubmitOrder(req)
    r = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                    conftest.tradersTokenDict['wt_1'])
    assert r.status_code == 403
    assert r.text == '{"error":"public key is tainted"}'
    # wcli.generatekey(conftest.good_pass, "[]")

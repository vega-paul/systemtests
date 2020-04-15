import conftest
import pytest
import vega_pb2
import trading_pb2 as trd
import binascii
import base64
import random
import os
import string
from google.protobuf.json_format import MessageToJson
import json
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
alt_MarketID = 'RTJVFCMFZZQQLLYVSXTWEN62P6AH6OCN'


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                traders=['wt_1', 'wt_2']):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(traderID=pubKey,
                                               amount=100000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert str(response).rstrip('\n') == "submitted: true"
        conftest.tradersTokenDict[trader] = pubKey
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(conftest.tradersTokenDict[trader])
        if exist_key.json()["key"].get('tainted'):
            meta = random_metadata()
            r = wcli.generatekey(conftest.good_pass, meta)
            conftest.tradersTokenDict[trader] = r.json()["key"].get('pub')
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


def test_Logout_SignTnx(grpc_stub_trd, PrepSub_Market_Order):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    wcli.logout()
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    with pytest.raises(Exception) as e_info:
        try:
            # Sign the tx
            wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                        conftest.tradersTokenDict['wt_1'])
        except Exception as e:
            raise e
    assert 'not logged in' in str(e_info.value)


def test_SignTnxSubmitDifferentTrader(grpc_stub_trd,
                                      PrepSub_Market_Order):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    wcli.login('wt_1', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_1')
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


def test_MetaUpdtFail_SignTnx(grpc_stub_trd, PrepSub_Market_Order):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    meta = random_metadata()
    r = wcli.updatekeymetadata(conftest.tradersTokenDict['wt_1'],
                               conftest.bad_pass, meta)
    assert r.status_code == 403
    # conftest.tradersTokenDict['wt_1'] = r.json()["key"].get('pub')
    r = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                    conftest.tradersTokenDict['wt_1'])
    assert r.status_code == 200


def test_SignTnxNotLoggedIn(grpc_stub_trd, PrepSub_Market_Order):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    wcli.login('wt_1', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    r = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                    conftest.tradersTokenDict['wt_2'])
    assert r.status_code == 403
    assert r.text == '{"error":"public key does not exist"}'


def test_TaintKey_SignTnx(grpc_stub_trd, PrepSub_Market_Order):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    wcli.taintkey(conftest.tradersTokenDict['wt_1'],
                  conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    r = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                    conftest.tradersTokenDict['wt_1'])
    assert r.status_code == 403
    assert r.text == '{"error":"public key is tainted"}'
    # wcli.generatekey(conftest.good_pass, "[]")


def test_MetaUpdtTaintKey_SignTnx(grpc_stub_trd,
                                  PrepSub_Market_Order):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    wcli.taintkey(conftest.tradersTokenDict['wt_1'],
                  conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    meta = random_metadata()
    r = wcli.updatekeymetadata(conftest.tradersTokenDict['wt_1'],
                               conftest.good_pass, meta)
    # conftest.tradersTokenDict['wt_1'] = r.json()["key"].get('pub')
    r = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                    conftest.tradersTokenDict['wt_1'])
    assert r.status_code == 403
    assert r.text == '{"error":"public key is tainted"}'


@pytest.mark.parametrize("param_req", [binascii.b2a_hex(os.urandom(88)),
                                       ''], indirect=True)
def test_SignTnxInvalidSig(grpc_stub_trd, PrepSub_Market_Order,
                           param_req):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    wcli.login('wt_2', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_2')
    resp = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                       conftest.tradersTokenDict['wt_2'])
    if 'signedTx' in resp.json():
        signed_tnx = resp.json()["signedTx"]
        req = trd.SubmitTransactionRequest(
            tx=vega_pb2.SignedBundle(
                data=base64.b64decode(signed_tnx.get("data")),
                sig=base64.b64decode(param_req),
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


@pytest.mark.parametrize("param_req", [binascii.b2a_hex(os.urandom(40)),
                                       ''], indirect=True)
def test_SignTnxInvalidData(grpc_stub_trd, PrepSub_Market_Order,
                            param_req):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    wcli.login('wt_2', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_2')
    resp = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                       conftest.tradersTokenDict['wt_2'])
    if 'signedTx' in resp.json():
        signed_tnx = resp.json()["signedTx"]
        req = trd.SubmitTransactionRequest(
            tx=vega_pb2.SignedBundle(
                data=base64.b64decode(param_req),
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


def test_SignTnxPubSigReverse(grpc_stub_trd, PrepSub_Market_Order):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    wcli.login('wt_2', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_2')
    resp = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                       conftest.tradersTokenDict['wt_2'])
    if 'signedTx' in resp.json():
        signed_tnx = resp.json()["signedTx"]
        req = trd.SubmitTransactionRequest(
            tx=vega_pb2.SignedBundle(
                data=base64.b64decode(signed_tnx.get("sig")),
                sig=base64.b64decode(signed_tnx.get("data")),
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


def test_SignTnxInvalidPass(wallet_sign_tx, PrepSub_Market_Order,
                            grpc_stub_trd):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    wcli.login('wt_1', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    r = wallet_sign_tx('wt_1', conftest.bad_pass,
                       base64.b64encode(response.blob).decode("ascii"),
                       conftest.tradersTokenDict['wt_1'])
    # assert r.status_code == 403
    assert r == '{"error":"wallet does not exist"}'


# @pytest.mark.parametrize("param_req", [binascii.b2a_hex(os.urandom(40)),
#                                        ''], indirect=True)
def test_SignNoTnx(wallet_sign_tx, PrepSub_Market_Order,
                   grpc_stub_trd):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    wcli.login('wt_1', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    print(response.blob)
    r = wallet_sign_tx('wt_1', conftest.good_pass,
                       '',  # base64.b64encode(response.blob).decode("ascii"),
                       conftest.tradersTokenDict['wt_1'])
    # assert r.status_code == 403
    assert r == '{"error":"missing tx field"}'


def test_SignTnxDifferentMarket(wallet_sign_tx, PrepSub_Market_Order,
                                grpc_stub_trd):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    wcli.login('wt_2', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_2')
    print(response.blob)
    dec_blob = bytes(response.blob.replace(
        b'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',
        b'RTJVFCMFZZQQLLYVSXTWEN62P6AH6OCN'))
    resp = wallet_sign_tx('wt_2', conftest.good_pass,
                          base64.b64encode(dec_blob).decode("ascii"),
                          # base64.b64encode(response.blob).decode("ascii"),
                          conftest.tradersTokenDict['wt_2'])
    req = trd.SubmitTransactionRequest(
        tx=vega_pb2.SignedBundle(
            data=base64.b64decode(resp["data"]),
            sig=base64.b64decode(resp["sig"]),
            pubKey=binascii.unhexlify(
                conftest.tradersTokenDict['wt_2'])
        ))
    resp = grpc_stub_trd.SubmitTransaction(req)
    js = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    assert js.get('success')


def test_SignTnxTaintKeySubmit(grpc_stub_trd, PrepSub_Market_Order):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    wcli.login('wt_1', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    new_key = wcli.getkey(conftest.tradersTokenDict['wt_1'])
    if new_key.json()["key"].get('tainted'):
        meta = random_metadata()
        r = wcli.generatekey(conftest.good_pass, meta)
        conftest.tradersTokenDict['wt_1'] = r.json()["key"].get('pub')
    resp = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                       conftest.tradersTokenDict['wt_1'])
    if 'signedTx' in resp.json():
        signed_tnx = resp.json()["signedTx"]
        wcli.taintkey(conftest.tradersTokenDict['wt_1'],
                      conftest.good_pass)
        req = trd.SubmitTransactionRequest(
            tx=vega_pb2.SignedBundle(
                data=base64.b64decode(signed_tnx.get("data")),
                sig=base64.b64decode(signed_tnx.get("sig")),
                pubKey=binascii.unhexlify(
                    conftest.tradersTokenDict['wt_1'])
            ))
        resp = grpc_stub_trd.SubmitTransaction(req)
        js = json.loads(
            MessageToJson(resp, including_default_value_fields=True))
        assert js.get('success')
        # with pytest.raises(Exception) as e_info:
        #     try:
        #         # Sign the tx
        #         grpc_stub_trd.SubmitTransaction(req)
        #     except Exception as e:
        #         raise e
        # assert 'error' in str(e_info.value)
    else:
        assert False, resp.json()

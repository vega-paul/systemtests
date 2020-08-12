import base64
import binascii
import json
import os
import pytest
import time
from grpcTesting.modules.walletMod import walletsMod as Wallet
from google.protobuf.json_format import MessageToJson

from grpcTesting import conftest
from proto import vega
from proto.api import trading as trd

vt_req = trd.VegaTimeResponse()

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'
alt_MarketID = 'RTJVFCMFZZQQLLYVSXTWEN62P6AH6OCN'


def pytest_namespace():
    return {'VUSD_ID': None}


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                DepositAsset,
                                GenNewWalletKey,
                                FindAssetId,
                                traders=['wt_1', 'wt_2']):
    pytest.VUSD_ID = FindAssetId('VUSD')
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        # req = trd.NotifyTraderAccountRequest(
        #     notif=vega.NotifyTraderAccount(traderID=pubKey, amount=100000000)
        # )
        # response = grpc_stub_trd.NotifyTraderAccount(req)
        # assert str(response).rstrip('\n') == "submitted: true"
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.VUSD_ID,
                     amount=100000000)
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(conftest.walletsPubKeys[trader])
        if exist_key.json()["key"].get('tainted'):
            newpubKey = GenNewWalletKey(trader)
            DepositAsset(partyId=trader,
                         pubKey=newpubKey,
                         assetId=pytest.VUSD_ID,
                         amount=100000000)
        print(trader, "-", pubKey)


def test_Login_Wrong_Pass(wallet_create_auth):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.bad_pass)
    assert r.status_code == 403


def test_Login_Fail(wallet_create_auth):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.stringRand(100000))
    assert r.status_code == 403
    r = wcli.login(conftest.stringRand(100000), conftest.good_pass)
    assert r.status_code == 403
    r = wcli.login('', conftest.good_pass)
    assert r.status_code == 400


def test_Logout_GetKey(wallet_create_auth):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    wcli.logout()
    with pytest.raises(Exception) as e_info:
        try:
            wcli.getkey(conftest.walletsPubKeys['wt_1'])
        except Exception as e:
            raise e
    assert 'not logged in' in str(e_info.value)


def test_Logout_ListKeys(wallet_create_auth):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    wcli.logout()
    with pytest.raises(Exception) as e_info:
        try:
            wcli.listkeys()
        except Exception as e:
            raise e
    assert 'not logged in' in str(e_info.value)


def test_Logout_UpdateMeta(wallet_create_auth):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    wcli.logout()
    with pytest.raises(Exception) as e_info:
        try:
            wcli.updatekeymetadata(conftest.walletsPubKeys['wt_1'],
                                   conftest.good_pass,
                                   Wallet.random_metadata())
        except Exception as e:
            raise e
    assert 'not logged in' in str(e_info.value)


def test_UpdateMetaNonOwner(wallet_create_auth):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    r = wcli.updatekeymetadata(conftest.walletsPubKeys['wt_2'],
                               conftest.good_pass,
                               Wallet.random_metadata())
    assert r.status_code == 403
    assert r.text == '{"error":"public key does not exist"}'


def test_UpdateMetaInvalidPubKey(wallet_create_auth):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    r = wcli.updatekeymetadata(
        binascii.b2a_hex(os.urandom(64)).decode('ascii'),
        conftest.good_pass,
        Wallet.random_metadata())
    assert r.status_code == 403
    assert r.text == '{"error":"public key does not exist"}'


def test_UpdateMetaNoPubKey(wallet_create_auth):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    r = wcli.updatekeymetadata('',
                               conftest.good_pass,
                               Wallet.random_metadata())
    assert r.status_code == 400
    assert r.text == '{"error":"missing keyID"}'


def test_UpdateMetaWrongPass(wallet_create_auth):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    r = wcli.updatekeymetadata(conftest.walletsPubKeys['wt_1'],
                               conftest.bad_pass,
                               Wallet.random_metadata())
    assert r.status_code == 403
    assert r.text == '{"error":"cipher: message authentication failed"}'


def test_UpdateMetaNoData(wallet_create_auth):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    r = wcli.updatekeymetadata(conftest.walletsPubKeys['wt_1'],
                               conftest.good_pass,
                               [])
    assert r.status_code == 200
    assert r.text == '{"success":true}'
    r = wcli.getkey(conftest.walletsPubKeys['wt_1'])
    j_key = json.loads(r.text)
    assert j_key['key'].get('meta') == []


def test_UpdateMeta(wallet_create_auth):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    r = wcli.updatekeymetadata(conftest.walletsPubKeys['wt_1'],
                               conftest.good_pass,
                               meta)
    assert r.status_code == 200
    assert r.text == '{"success":true}'
    r = wcli.getkey(conftest.walletsPubKeys['wt_1'])
    j_key = json.loads(r.text)
    assert j_key['key'].get('meta') == meta


def test_UpdateMetaEmptyVal(wallet_create_auth):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    meta[0]['value'] = ''
    r = wcli.updatekeymetadata(conftest.walletsPubKeys['wt_1'],
                               conftest.good_pass,
                               meta)
    assert r.status_code == 200
    assert r.text == '{"success":true}'
    r = wcli.getkey(conftest.walletsPubKeys['wt_1'])
    j_key = json.loads(r.text)
    assert j_key['key'].get('meta') == meta


def test_UpdateMetaEmptyKey(wallet_create_auth):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    meta[0]['key'] = ''
    r = wcli.updatekeymetadata(conftest.walletsPubKeys['wt_1'],
                               conftest.good_pass,
                               meta)
    assert r.status_code == 200
    assert r.text == '{"success":true}'
    r = wcli.getkey(conftest.walletsPubKeys['wt_1'])
    j_key = json.loads(r.text)
    assert j_key['key'].get('meta') == meta


def test_UpdateMetaLargeKey(wallet_create_auth):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    meta[0]['key'] = conftest.stringRand(10000)
    r = wcli.updatekeymetadata(conftest.walletsPubKeys['wt_1'],
                               conftest.good_pass,
                               meta)
    assert r.status_code == 200
    assert r.text == '{"success":true}'
    r = wcli.getkey(conftest.walletsPubKeys['wt_1'])
    j_key = json.loads(r.text)
    assert j_key['key'].get('meta') == meta


def test_UpdateMetaLargeVal(wallet_create_auth):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    meta[0]['value'] = conftest.stringRand(10000)
    r = wcli.updatekeymetadata(conftest.walletsPubKeys['wt_1'],
                               conftest.good_pass,
                               meta)
    assert r.status_code == 200
    assert r.text == '{"success":true}'
    r = wcli.getkey(conftest.walletsPubKeys['wt_1'])
    j_key = json.loads(r.text)
    assert j_key['key'].get('meta') == meta


def test_Logout_SignTnx(grpc_stub_trd, PrepSub_Market_Order):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    wcli.logout()
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    with pytest.raises(Exception) as e_info:
        try:
            # Sign the tx
            wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                        conftest.walletsPubKeys['wt_1'])
        except Exception as e:
            raise e
    assert 'not logged in' in str(e_info.value)


#
# def test_SignTnxSubmitDifferentTrader(grpc_stub_trd,
#                                       PrepSub_Market_Order):
#     wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
#     wcli.login('wt_1', conftest.good_pass)
#     response = PrepSub_Market_Order(MarketID, 'wt_1')
#     resp = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
#                        conftest.walletsPubKeys['wt_1'])
#     if 'signedTx' in resp.json():
#         signed_tnx = resp.json()["signedTx"]
#         req = trd.SubmitTransactionRequest(
#             tx=vega.SignedBundle(
#                 tx=base64.b64decode(signed_tnx["tx"]),
#                 sig=vega.Signature(
#                     sig=base64.b64decode(signed_tnx["sig"].get('sig')),
#                     algo=signed_tnx["sig"].get('algo'),
#                     version=signed_tnx["sig"].get('version'))
#                 # data=base64.b64decode(signed_tnx.get("data")),
#                 # sig=base64.b64decode(signed_tnx.get("sig")),
#                 # pubKey=binascii.unhexlify(
#                 #     conftest.walletsPubKeys['wt_2'])
#             ))
#
#         with pytest.raises(Exception) as e_info:
#             try:
#                 # Sign the tx
#                 grpc_stub_trd.SubmitTransaction(req)
#             except Exception as e:
#                 raise e
#         assert 'error' in str(e_info.value)
#     else:
#         assert False, resp.json()


def test_MetaUpdtFail_SignTnx(grpc_stub_trd, PrepSub_Market_Order):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    meta = Wallet.random_metadata()
    r = wcli.updatekeymetadata(conftest.walletsPubKeys['wt_1'],
                               conftest.bad_pass, meta)
    assert r.status_code == 403
    r = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                    conftest.walletsPubKeys['wt_1'])
    assert r.status_code == 200


def test_SignTnxNotLoggedIn(grpc_stub_trd, PrepSub_Market_Order):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    wcli.login('wt_1', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    r = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                    conftest.walletsPubKeys['wt_2'])
    assert r.status_code == 403
    assert r.text == '{"error":"public key does not exist"}'


def test_TaintKey_SignTnx(grpc_stub_trd, PrepSub_Market_Order):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    wcli.taintkey(conftest.walletsPubKeys['wt_1'],
                  conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    r = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                    conftest.walletsPubKeys['wt_1'])
    assert r.status_code == 403
    assert r.text == '{"error":"public key is tainted"}'
    # wcli.generatekey(conftest.good_pass, "[]")


def test_MetaUpdtTaintKey_SignTnx(grpc_stub_trd,
                                  PrepSub_Market_Order):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    wcli.taintkey(conftest.walletsPubKeys['wt_1'],
                  conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    meta = Wallet.random_metadata()
    wcli.updatekeymetadata(conftest.walletsPubKeys['wt_1'],
                           conftest.good_pass, meta)
    r = wcli.getkey(conftest.walletsPubKeys['wt_1'])
    j_key = json.loads(r.text)
    assert j_key['key'].get('meta') == meta
    # conftest.walletsPubKeys['wt_1'] = r.json()["key"].get('pub')
    r = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                    conftest.walletsPubKeys['wt_1'])
    assert r.status_code == 403
    assert r.text == '{"error":"public key is tainted"}'


@pytest.mark.parametrize("param_req", [binascii.b2a_hex(os.urandom(88)),
                                       '',
                                       binascii.b2a_hex(
                                           os.urandom(1000))], indirect=True)
def test_SignTnxInvalidSig(grpc_stub_trd, PrepSub_Market_Order,
                           param_req):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    wcli.login('wt_2', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_2')
    resp = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                       conftest.walletsPubKeys['wt_2'])
    if 'signedTx' in resp.json():
        signed_tnx = resp.json()["signedTx"]
        req = trd.SubmitTransactionRequest(
            tx=vega.SignedBundle(
                tx=base64.b64decode(signed_tnx["tx"]),
                sig=vega.Signature(
                    sig=base64.b64decode(param_req),
                    algo=signed_tnx["sig"].get('algo'),
                    version=signed_tnx["sig"].get('version'))
                # data=base64.b64decode(signed_tnx.get("data")),
                # sig=base64.b64decode(param_req),
                # pubKey=binascii.unhexlify(
                #     conftest.walletsPubKeys['wt_2'])
            ))
        with pytest.raises(Exception) as e_info:
            try:
                grpc_stub_trd.SubmitTransaction(req)
            except Exception as e:
                raise e
        assert 'error' in str(e_info.value)
    else:
        assert False, resp.json()


# @pytest.mark.parametrize("param_req", [5,
#                                        '',
#                                        12121212],
#                          indirect=True)
# def test_SignTnxInvalidVersion(grpc_stub_trd, PrepSub_Market_Order,
#                             param_req):
#     wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
#     wcli.login('wt_2', conftest.good_pass)
#     response = PrepSub_Market_Order(MarketID, 'wt_2')
#     resp = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
#                        conftest.walletsPubKeys['wt_2'])
#     if 'signedTx' in resp.json():
#         signed_tnx = resp.json()["signedTx"]
#         req = trd.SubmitTransactionRequest(
#             tx=vega.SignedBundle(
#                 tx=base64.b64decode(signed_tnx["tx"]),
#                 sig=vega.Signature(
#                     sig=base64.b64decode(signed_tnx["sig"].get('sig')),
#                     algo=signed_tnx["sig"].get('algo'),
#                     version=param_req)
#                 #  pubKey=binascii.unhexlify(resp["pubKey"])
#             ))
#             # tx=vega.SignedBundle(
#             #     data=base64.b64decode(param_req),
#             #     sig=base64.b64decode(signed_tnx.get("sig")),
#             #     pubKey=binascii.unhexlify(
#             #         conftest.walletsPubKeys['wt_2'])
#             # ))
#         with pytest.raises(Exception) as e_info:
#             try:
#                 # Sign the tx
#                 grpc_stub_trd.SubmitTransaction(req)
#             except Exception as e:
#                 raise e
#         assert 'error' in str(e_info.value)
#     else:
#         assert False, resp.json()


# @pytest.mark.parametrize("param_req", [binascii.b2a_hex(os.urandom(40)),
#                          '', binascii.b2a_hex(os.urandom(1000))],
#                          indirect=True)
# def test_SignTnxInvalidAlgo(grpc_stub_trd, PrepSub_Market_Order,
#                               param_req):
#     wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
#     wcli.login('wt_2', conftest.good_pass)
#     response = PrepSub_Market_Order(MarketID, 'wt_2')
#     resp = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
#                        conftest.walletsPubKeys['wt_2'])
#     if 'signedTx' in resp.json():
#         signed_tnx = resp.json()["signedTx"]
#         req = trd.SubmitTransactionRequest(
#             tx=vega.SignedBundle(
#                 data=base64.b64decode(signed_tnx.get("data")),
#                 sig=base64.b64decode(signed_tnx.get("sig")),
#                 pubKey=binascii.unhexlify(
#                     param_req)
#             ))
#         with pytest.raises(Exception) as e_info:
#             try:
#                 # Sign the tx
#                 grpc_stub_trd.SubmitTransaction(req)
#             except Exception as e:
#                 raise e
#         assert 'error' in str(e_info.value)
#     else:
#         assert False, resp.json()


def test_SignTnxNoData(grpc_stub_trd, PrepSub_Market_Order):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    wcli.login('wt_2', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_2')
    resp = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                       conftest.walletsPubKeys['wt_2'])
    if 'signedTx' in resp.json():
        print(resp.json()["signedTx"])
        req = trd.SubmitTransactionRequest(
            tx=vega.SignedBundle(
                tx=None,
                sig=vega.Signature(
                    sig=None,
                    algo=None,
                    version=None)
                #  pubKey=binascii.unhexlify(resp["pubKey"])
            ))
        # req = trd.SubmitTransactionRequest(
        #     tx=vega.SignedBundle(
        #         data=None,
        #         sig=None,
        #         pubKey=None))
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
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    wcli.login('wt_2', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_2')
    resp = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                       conftest.walletsPubKeys['wt_2'])
    if 'signedTx' in resp.json():
        signed_tnx = resp.json()["signedTx"]
        req = trd.SubmitTransactionRequest(
            tx=vega.SignedBundle(
                tx=base64.b64decode(signed_tnx["sig"].get('sig')),
                sig=vega.Signature(
                    sig=base64.b64decode(signed_tnx["tx"]),
                    algo=signed_tnx["sig"].get('algo'),
                    version=signed_tnx["sig"].get('version'))
                #  pubKey=binascii.unhexlify(resp["pubKey"])
            ))
        # req = trd.SubmitTransactionRequest(
        #     tx=vega.SignedBundle(
        #         data=base64.b64decode(signed_tnx.get("sig")),
        #         sig=base64.b64decode(signed_tnx.get("data")),
        #         pubKey=binascii.unhexlify(
        #             conftest.walletsPubKeys['wt_2'])
        #     ))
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
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    wcli.login('wt_1', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    r = wallet_sign_tx('wt_1', conftest.bad_pass,
                       base64.b64encode(response.blob).decode("ascii"),
                       conftest.walletsPubKeys['wt_1'])
    # assert r.status_code == 403
    assert r == '{"error":"wallet does not exist"}'


# @pytest.mark.parametrize("param_req", [binascii.b2a_hex(os.urandom(40)),
#                                        ''], indirect=True)
def test_SignNoTnx(wallet_sign_tx, PrepSub_Market_Order,
                   grpc_stub_trd):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    wcli.login('wt_1', conftest.good_pass)
    PrepSub_Market_Order(MarketID, 'wt_1')
    r = wallet_sign_tx('wt_1', conftest.good_pass,
                       '',
                       conftest.walletsPubKeys['wt_1'])
    # assert r.status_code == 403
    assert r == '{"error":"missing tx field"}'


def test_SignNoPubKey(wallet_sign_tx, PrepSub_Market_Order,
                      grpc_stub_trd):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    wcli.login('wt_1', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    r = wallet_sign_tx('wt_1', conftest.good_pass,
                       base64.b64encode(response.blob).decode("ascii"),
                       '')
    assert r == '{"error":"missing pubKey field"}'


def test_SignTnxDifferentMarket(wallet_sign_tx, PrepSub_Market_Order,
                                grpc_stub_trd):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    wcli.login('wt_2', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_2')
    print(response.blob)
    dec_blob = bytes(response.blob.replace(
        b'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',
        b'RTJVFCMFZZQQLLYVSXTWEN62P6AH6OCN'))
    resp = wallet_sign_tx('wt_2', conftest.good_pass,
                          base64.b64encode(dec_blob).decode("ascii"),
                          # base64.b64encode(response.blob).decode("ascii"),
                          conftest.walletsPubKeys['wt_2'])
    req = trd.SubmitTransactionRequest(
        tx=vega.SignedBundle(
            tx=base64.b64decode(resp["tx"]),
            sig=vega.Signature(
                sig=base64.b64decode(resp["sig"].get('sig')),
                algo=resp["sig"].get('algo'),
                version=resp["sig"].get('version'))
        )
    )
    # req = trd.SubmitTransactionRequest(
    #     tx=vega.SignedBundle(
    #         data=base64.b64decode(resp["data"]),
    #         sig=base64.b64decode(resp["sig"]),
    #         pubKey=binascii.unhexlify(
    #             conftest.walletsPubKeys['wt_2'])
    #     ))
    resp = grpc_stub_trd.SubmitTransaction(req)
    js = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    assert js.get('success')


def test_SignTnxTaintKeySubmit(grpc_stub_trd,
                               PrepSub_Market_Order,
                               DepositAsset,
                               GenNewWalletKey):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    wcli.login('wt_1', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    new_key = wcli.getkey(conftest.walletsPubKeys['wt_1'])
    if new_key.json()["key"].get('tainted'):
        newpubKey = GenNewWalletKey('wt_1')
        DepositAsset(partyId='wt_1',
                     pubKey=newpubKey,
                     assetId=pytest.VUSD_ID,
                     amount=1000000)
    resp = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                       conftest.walletsPubKeys['wt_1'])
    if 'signedTx' in resp.json():
        signed_tnx = resp.json()["signedTx"]
        wcli.taintkey(conftest.walletsPubKeys['wt_1'],
                      conftest.good_pass)
        req = trd.SubmitTransactionRequest(
            tx=vega.SignedBundle(
                tx=base64.b64decode(signed_tnx["tx"]),
                sig=vega.Signature(
                    sig=base64.b64decode(signed_tnx["sig"].get('sig')),
                    algo=signed_tnx["sig"].get('algo'),
                    version=signed_tnx["sig"].get('version'))
                #  pubKey=binascii.unhexlify(resp["pubKey"])
            )
        )
        # req = trd.SubmitTransactionRequest(
        #     tx=vega.SignedBundle(
        #         data=base64.b64decode(signed_tnx.get("data")),
        #         sig=base64.b64decode(signed_tnx.get("sig")),
        #         pubKey=binascii.unhexlify(
        #             conftest.walletsPubKeys['wt_1'])
        #     ))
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


def test_CancelOrderTaintedKey(grpc_stub_trd,
                               Limit_Order_Submit,
                               CheckOrderOnStream,
                               Cancel_Order,
                               Get_Order_ById,
                               DepositAsset,
                               GetPartyAccountBal,
                               GenNewWalletKey):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    wcli.login('wt_1', conftest.good_pass)
    new_key = wcli.getkey(conftest.walletsPubKeys['wt_1'])
    if new_key.json()["key"].get('tainted'):
        newpubKey = GenNewWalletKey('wt_1')
        print("New pubKey: ", newpubKey)
        DepositAsset(partyId='wt_1',
                     pubKey=newpubKey,
                     assetId=pytest.VUSD_ID,
                     amount=10000000)
    assert GetPartyAccountBal('wt_1', 'General', pytest.VUSD_ID) is not None
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='wt_1',
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader='wt_1',
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    wcli.taintkey(conftest.walletsPubKeys['wt_1'],
                  conftest.good_pass)
    request = trd.CancelOrderRequest(
        cancellation=vega.OrderCancellation(
            partyID=conftest.walletsPubKeys['wt_1'],
            marketID=MarketID,
            orderID=ordId))
    response = grpc_stub_trd.PrepareCancelOrder(request)
    json_resp = json.loads(
        MessageToJson(response,
                      including_default_value_fields=True))
    print(json_resp)
    # assert (json_resp['pendingOrder']['status'] == 'Cancelled')
    r = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                    conftest.walletsPubKeys['wt_1'])
    assert r.status_code == 403
    assert r.text == '{"error":"public key is tainted"}'


def test_SignTnxTrimTnxLength(wallet_sign_tx, PrepSub_Market_Order,
                              grpc_stub_trd):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    wcli.login('wt_1', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    blob_str = base64.b64encode(response.blob).decode("ascii")
    blob_str = blob_str[5:]
    r = wallet_sign_tx('wt_1', conftest.good_pass,
                       blob_str,
                       conftest.walletsPubKeys['wt_1'])
    assert '"illegal base64 data at input byte' in r


def test_SignTnxTAddTnxLength(wallet_sign_tx, PrepSub_Market_Order,
                              grpc_stub_trd):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    wcli.login('wt_1', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    blob_str = base64.b64encode(response.blob).decode("ascii")
    blob_str = blob_str + conftest.stringRand(10)
    r = wallet_sign_tx('wt_1', conftest.good_pass,
                       blob_str,
                       conftest.walletsPubKeys['wt_1'])
    assert '"illegal base64 data at input byte' in r


@pytest.mark.skip(reason="Not applicable after changes to wallet in Core 0.23")
def test_SignTnxBuffOverflow(wallet_sign_tx, PrepSub_Market_Order,
                             grpc_stub_trd):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    wcli.login('wt_1', conftest.good_pass)
    response = PrepSub_Market_Order(MarketID, 'wt_1')
    blob_str = base64.b64encode(response.blob).decode("ascii")
    blob_str = conftest.stringRand(1000) + blob_str
    r = wallet_sign_tx('wt_1', conftest.good_pass,
                       blob_str,
                       conftest.walletsPubKeys['wt_1'])
    assert '"illegal base64 data at input byte' in r
    # assert '"public key is tainted"' in r


def test_ListKeys(wallet_create_auth):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('wt_1', conftest.good_pass)
    assert r.status_code == 200
    keys = wcli.listkeys()
    assert keys.status_code == 200
    j_keys = json.loads(keys.text)
    check = False
    for i in range(0, len(j_keys['keys'])):
        if conftest.walletsPubKeys['wt_1'] == j_keys['keys'][i].get('pub'):
            check = True
            break
    assert check

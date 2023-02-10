import binascii
import json
import logging

import uuid
import pytest

from modules.apiMod.apiMod import get_api
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.walletMod import walletsMod as Wallet
from modules.walletMod.clientv2 import WalletClientV2 as wc2
from modules.govMod import governMod
from modules.utils import utils, tendermint
from settings import *

from vega.api.v1 import core_pb2_grpc as trading_grpc
import vega.api.v1.core_pb2 as core_proto
import vega.commands.v1.transaction_pb2 as transaction_proto
import vega.commands.v1.signature_pb2 as signature_proto
import vega.commands.v1.commands_pb2 as commands_protos
import hashlib
import random
import base64
from modules.utils import tendermint

api = get_api()

# pytestmark = pytest.mark.wallet_v1


@pytest.fixture(autouse=True, scope="module")
def setup(context):
    marketsTrading.traders(context, count=5, deposit=False, trader_type="traders")
    networkMod.stakeholders(context, deposit=True)


@pytest.mark.smoke
@pytest.mark.full
def test_create_new_wallet(context):
    """
    0022-AUTH-001
    As a user, I can create a new account on the Wallet service
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])

    user = utils.stringRand(10)
    pubKey = Wallet.wallet_create_auth(user, good_wallet_pass())

    # New wallet has been created , now log on to wallet and retrieve keys
    r = wcli.login(user, good_wallet_pass())
    assert r.status_code == 200

    # Get the keys for the user and check if it's the same as the one generated
    r = wcli.getkey(pubKey=pubKey)
    assert pubKey == r.json()["key"]["pub"]


@pytest.mark.smoke
@pytest.mark.full
def test_create_new_wallet_v2(context):
    """
    0022-AUTH-001
    As a user, I can create a new account on the Wallet service
    """
    wcli = wc2(
        get_base_url()["walletserver"],
        os.path.normpath(str(API_TOKEN_PASSPHRASE_FILE)),
        os.path.normpath(str(WALLET_SERVICE_HOME)),
    )

    wallet_name = utils.stringRand(10)
    # pubKey = Wallet.wallet_create_auth(user, good_wallet_pass())

    # New wallet has been created , now log on to wallet and retrieve keys
    wallet = wcli.create(wallet_name, "")
    assert wallet.status_code == 200


@pytest.mark.smoke
@pytest.mark.full
def test_wallet_login(context):
    """
    0022-AUTH-002
    As a user, I can login to the Wallet service with my wallet name and password
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])

    user = utils.stringRand(10)
    pubKey = Wallet.wallet_create_auth(user, good_wallet_pass())

    # New wallet has been created , now log on to wallet and retrieve keys
    r = wcli.login(user, good_wallet_pass())
    assert r.status_code == 200, f"Expected wallet login status code 200 , received {r.status_code}"
    assert "token" in r.text, f"Expected token in login response but received , {r.text}"
    assert r.json()["token"] != "", f"Expected valid token in login but received none , {r.text}"


@pytest.mark.smoke
@pytest.mark.full
def test_login_wrong_pass(context):
    """
    0022-AUTH-002
    Test login to wallet using wrong password
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], bad_pass)
    assert r.status_code == 403


@pytest.mark.smoke
@pytest.mark.full
def test_login_fail(context):
    """
    0022-AUTH-002
    Test login to wallet using wrong password
    Test login to invalid wallet
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], utils.stringRand(100000))
    assert r.status_code == 403
    r = wcli.login(utils.stringRand(100000), good_wallet_pass())
    assert r.status_code == 403
    r = wcli.login("", good_wallet_pass())
    assert r.status_code == 400


@pytest.mark.smoke
@pytest.mark.full
def test_logout(context):
    """
    0022-AUTH-003
    Test get wallet keys after logout
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    r = wcli.logout()
    assert r.status_code == 200


@pytest.mark.smoke
@pytest.mark.full
def test_logout_getkey(context):
    """
    0022-AUTH-003
    Test get wallet keys after logout
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    wcli.logout()
    with pytest.raises(Exception) as e_info:
        try:
            wcli.getkey(context["pubkeys"][context["traders"][0]])
        except Exception as e:
            raise e
    assert "not logged in" in str(e_info.value)


@pytest.mark.smoke
@pytest.mark.full
def test_generate_keys(context):
    """
    0022-AUTH-004, 0022-AUTH-005
    As a user, if I'm logged in, I can create a new party (with a key pair) for for my account on the Wallet service.
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200

    # List the keys and asset number of keys
    r = wcli.listkeys()
    assert len(r.json()["keys"]) > 0
    count_of_keys = len(r.json()["keys"])

    # Generate new set of keys for the user
    pubkey = wcli.generatekey(passphrase=good_wallet_pass(), metadata=[])
    assert pubkey
    logging.info(f"Gen Keys result {pubkey}")

    # List the keys and asset number of keys
    r = wcli.listkeys()
    assert len(r.json()["keys"]) == count_of_keys + 1
    logging.info(f"Keys retrieved {r.json()}")


@pytest.mark.smoke
@pytest.mark.full
def test_logout_listkeys(context):
    """
    0022-AUTH-005
    Test list wallet keys after logout
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    wcli.logout()
    with pytest.raises(Exception) as e_info:
        try:
            wcli.listkeys()
        except Exception as e:
            raise e
    assert "not logged in" in str(e_info.value)


@pytest.mark.smoke
@pytest.mark.full
def test_sign_data(context):
    """
    0022-AUTH-007
    Test sign data
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    wcli.login(context["traders"][0], good_wallet_pass())

    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"

    r = Wallet.wallet_sign_tx(context["traders"][0], good_wallet_pass(), txn, context["pubkeys"][context["traders"][0]])
    assert r["hexSignature"] != ""
    assert r["base64Signature"] != ""


@pytest.mark.smoke
@pytest.mark.full
def test_verify_signed_data_valid_signature(context):
    """
    0022-AUTH-007
    Test sign data
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    wcli.login(context["traders"][0], good_wallet_pass())

    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"

    r = Wallet.wallet_sign_tx(context["traders"][0], good_wallet_pass(), txn, context["pubkeys"][context["traders"][0]])
    assert r["hexSignature"] != "", f"Expected a hexSignature value , received {r['hexSignature']}"
    assert r["base64Signature"] != "", f"Expected a base64Signature value , received {r['base64Signature']}"
    txn_signature = r["base64Signature"]

    r = wcli.verify_data(input_data=txn, pubkey=context["pubkeys"][context["traders"][0]], signature=txn_signature)
    logging.info(f"Response for verify data is {r.json()}")
    assert r.status_code == 200, f"Expected Response code 200, received {r.status_code}"
    assert r.json()["success"] is True, f"Expected success : True , received {r.json()}"


@pytest.mark.smoke
@pytest.mark.full
def test_verify_signed_data_invalid_signature(context):
    """
    0022-AUTH-007
    Test sign data
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    wcli.login(context["traders"][0], good_wallet_pass())

    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"

    # Some random base64 encoded string as signature
    txn_signature = "c29tZV9pbnZhbGlkX3NpZ25hdHVyZQ=="

    r = wcli.verify_data(input_data=txn, pubkey=context["pubkeys"][context["traders"][0]], signature=txn_signature)
    logging.info(f"Response for verify data is {r.json()}")
    assert r.status_code == 200, f"Expected Response code 200, received {r.status_code}"
    assert r.json()["success"] is False, f"Expected success : False , received {r.json()}"


def test_send_transaction(context):
    """
    0022-AUTH-008
    As a user, I can send a transaction to the vega networkMod with a signature for it.
    """
    # TODO: This test needs to be expanded

    proposer = context["valid_proposer"][0][0]
    market = governMod.Market(context, proposer=proposer)
    wallet_response = market.propose(proposer)
    logging.info(f"Wallet Response is {wallet_response}")
    assert "STATE_ENACTED" in wallet_response, f"Expected the market to be enacted , received {wallet_response}"


@pytest.mark.smoke
@pytest.mark.full
def test_Logout_UpdateMeta(context):
    """
    Test update wallet keys metadata after logout
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    wcli.logout()
    with pytest.raises(Exception) as e_info:
        try:
            wcli.updatekeymetadata(
                context["pubkeys"][context["traders"][0]],
                good_wallet_pass(),
                Wallet.random_metadata(),
            )
        except Exception as e:
            raise e
    assert "not logged in" in str(e_info.value)


@pytest.mark.smoke
@pytest.mark.full
def test_UpdateMetaNonOwner(context):
    """
    Test update wallet keys metadata using wrong wallet
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    r = wcli.updatekeymetadata(context["pubkeys"][context["traders"][1]], good_wallet_pass(), Wallet.random_metadata())
    logging.info(f"Resp  is {r.status_code} and Response message {r.text}")
    assert r.status_code == 500
    assert r.text == '{"error":"the public key does not exist"}'


@pytest.mark.smoke
@pytest.mark.full
def test_UpdateMetaInvalidPubKey(context):
    """
    Test update wallet keys metadata using random wallet keys
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    r = wcli.updatekeymetadata(
        binascii.b2a_hex(os.urandom(64)).decode("ascii"),
        good_wallet_pass(),
        Wallet.random_metadata(),
    )
    logging.info(f"Resp  is {r.status_code} and Response message {r.text}")
    assert r.status_code == 500
    assert r.text == '{"error":"the public key does not exist"}'


@pytest.mark.smoke
@pytest.mark.full
def test_UpdateMetaNoPubKey(context):
    """
    Test update wallet keys metadata using blank wallet keys
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    r = wcli.updatekeymetadata("", good_wallet_pass(), Wallet.random_metadata())
    logging.info(f"Resp  is {r.status_code} and Response message {r.text}")
    assert r.status_code == 400
    assert r.text == '{"errors":{"keyid":["is required"]}}'


@pytest.mark.smoke
@pytest.mark.full
def test_UpdateMetaWrongPass(context):
    """
    Test update wallet keys metadata using wrong wallet password
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    r = wcli.updatekeymetadata(context["pubkeys"][context["traders"][0]], bad_pass, Wallet.random_metadata())
    logging.info(f"Resp  is {r.status_code} and Response message {r.text}")
    assert r.status_code == 403
    assert r.text == '{"error":"wrong passphrase"}'


@pytest.mark.smoke
@pytest.mark.full
def test_UpdateMetaNoData(context):
    """
    Test update wallet keys metadata with blank values
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    r = wcli.updatekeymetadata(context["pubkeys"][context["traders"][0]], good_wallet_pass(), [])
    assert r.status_code == 200
    # assert r.text == '{"success":true}'
    r = wcli.getkey(context["pubkeys"][context["traders"][0]])
    j_key = json.loads(r.text)
    assert j_key["key"].get("meta") == [{"key": "name", "value": "Key 1"}]


@pytest.mark.smoke
@pytest.mark.full
def test_UpdateMeta(context):
    """
    Test update wallet keys metadata
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    r = wcli.updatekeymetadata(context["pubkeys"][context["traders"][0]], good_wallet_pass(), meta)
    assert r.status_code == 200
    # assert r.text == '{"success":true}'
    r = wcli.getkey(context["pubkeys"][context["traders"][0]])
    j_key = json.loads(r.text)
    meta.append({"key": "name", "value": "Key 1"})
    assert j_key["key"].get("meta") == meta


@pytest.mark.smoke
@pytest.mark.full
def test_UpdateMetaEmptyVal(context):
    """
    Test update wallet keys metadata with blank values
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    meta[0]["value"] = ""
    r = wcli.updatekeymetadata(context["pubkeys"][context["traders"][0]], good_wallet_pass(), meta)
    assert r.status_code == 200
    # assert r.text == '{"success":true}'
    r = wcli.getkey(context["pubkeys"][context["traders"][0]])
    j_key = json.loads(r.text)
    meta.append({"key": "name", "value": "Key 1"})
    assert j_key["key"].get("meta") == meta


@pytest.mark.smoke
@pytest.mark.full
def test_UpdateMetaEmptyKey(context):
    """
    Test update wallet keys metadata with blank key
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    meta[0]["key"] = ""
    r = wcli.updatekeymetadata(context["pubkeys"][context["traders"][0]], good_wallet_pass(), meta)
    assert r.status_code == 200
    # assert r.text == '{"success":true}'
    r = wcli.getkey(context["pubkeys"][context["traders"][0]])
    j_key = json.loads(r.text)
    meta.append({"key": "name", "value": "Key 1"})
    assert j_key["key"].get("meta") == meta


@pytest.mark.smoke
@pytest.mark.full
def test_UpdateMetaLargeKey(context):
    """
    Test update wallet keys metadata with large values for key
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    meta[0]["key"] = utils.stringRand(10000)
    r = wcli.updatekeymetadata(context["pubkeys"][context["traders"][0]], good_wallet_pass(), meta)
    assert r.status_code == 200
    # assert r.text == '{"success":true}'
    r = wcli.getkey(context["pubkeys"][context["traders"][0]])
    j_key = json.loads(r.text)
    meta.append({"key": "name", "value": "Key 1"})
    assert j_key["key"].get("meta") == meta


@pytest.mark.smoke
@pytest.mark.full
def test_UpdateMetaLargeVal(context):
    """
    Test update wallet keys metadata with large values
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    meta[0]["value"] = utils.stringRand(10000)
    r = wcli.updatekeymetadata(context["pubkeys"][context["traders"][0]], good_wallet_pass(), meta)
    assert r.status_code == 200
    # assert r.text == '{"success":true}'
    r = wcli.getkey(context["pubkeys"][context["traders"][0]])
    j_key = json.loads(r.text)
    meta.append({"key": "name", "value": "Key 1"})
    assert j_key["key"].get("meta") == meta


@pytest.mark.smoke
@pytest.mark.full
def test_Logout_SignTnx(context):
    """
    Test sign transaction after logout
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    wcli.logout()
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    with pytest.raises(Exception) as e_info:
        try:
            wcli.signtx(txn, context["pubkeys"][context["traders"][0]])
        except Exception as e:
            raise e
    assert "not logged in" in str(e_info.value)


@pytest.mark.smoke
@pytest.mark.full
def test_MetaUpdtFail_SignTnx(context):
    """
    Test update wallet keys metadata using wrong password and then sign transaction
    using correct values
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][2], good_wallet_pass())
    assert r.status_code == 200
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    meta = Wallet.random_metadata()
    r = wcli.updatekeymetadata(context["pubkeys"][context["traders"][2]], bad_pass, meta)
    assert r.status_code == 403
    r = wcli.signtx(txn, context["pubkeys"][context["traders"][2]])
    logging.info(f"Response msg = {r.text}")
    assert r.status_code == 200


@pytest.mark.smoke
@pytest.mark.full
def test_SignTnxNotLoggedIn(context):
    """
    Test sign transaction without logging on to the wallet
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    wcli.login(context["traders"][0], good_wallet_pass())
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    r = wcli.signtx(txn, context["pubkeys"][context["traders"][1]])
    logging.info(f"Response msg = {r.text}")
    assert r.status_code == 500
    assert r.text == '{"error":"the public key does not exist"}'


@pytest.mark.smoke
@pytest.mark.full
def test_TaintKey_SignTnx(context):
    """
    Test sign transaction using a tainted wallet key
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    wcli.taintkey(context["pubkeys"][context["traders"][0]], good_wallet_pass())
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    r = wcli.signtx(txn, context["pubkeys"][context["traders"][0]])
    logging.info(f"Response msg = {r.text}")
    assert r.status_code == 500
    assert r.text == '{"error":"the public key is tainted"}'


@pytest.mark.smoke
@pytest.mark.full
def test_MetaUpdtTaintKey_SignTnx(context):
    """
    Test update wallet keys metadata for tainted key
    and sin transaction using the tainted key
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    wcli.taintkey(context["pubkeys"][context["traders"][0]], good_wallet_pass())
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    meta = Wallet.random_metadata()
    wcli.updatekeymetadata(context["pubkeys"][context["traders"][0]], good_wallet_pass(), meta)
    r = wcli.getkey(context["pubkeys"][context["traders"][0]])
    j_key = json.loads(r.text)
    meta.append({"key": "name", "value": "Key 1"})
    assert j_key["key"].get("meta") == meta
    r = wcli.signtx(txn, context["pubkeys"][context["traders"][0]])
    assert r.status_code == 500
    assert r.text == '{"error":"the public key is tainted"}'


@pytest.mark.smoke
@pytest.mark.full
def test_SignTnxNoData(context):
    """
    Test sign blank transaction data
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    wcli.login(context["traders"][1], good_wallet_pass())
    # Some test base64 encoded string
    txn = ""
    resp = wcli.signtx(txn, context["pubkeys"][context["traders"][1]])
    logging.info(f"Response msg = {resp.text}")
    assert resp.text == '{"errors":{"inputData":["is required"]}}'


@pytest.mark.smoke
@pytest.mark.full
def test_SignTnxInvalidPass(context):
    """
    Test sign transaction with wrong wallet password
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    wcli.login(context["traders"][0], good_wallet_pass())
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    r = Wallet.wallet_sign_tx(
        context["traders"][0],
        bad_pass,
        txn,
        context["pubkeys"][context["traders"][0]],
    )
    assert r == '{"error":"wrong passphrase"}'


@pytest.mark.smoke
@pytest.mark.full
def test_SignNoTnx(context):
    """
    Test sign blank transaction data
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    wcli.login(context["traders"][0], good_wallet_pass())
    r = Wallet.wallet_sign_tx(context["traders"][0], good_wallet_pass(), "", context["pubkeys"][context["traders"][0]])
    assert r == '{"errors":{"inputData":["is required"]}}'


@pytest.mark.smoke
@pytest.mark.full
def test_SignNoPubKey(context):
    """
    Test sign transaction without a wallet key
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    wcli.login(context["traders"][0], good_wallet_pass())
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    r = Wallet.wallet_sign_tx(context["traders"][0], good_wallet_pass(), txn, "")
    assert r == '{"errors":{"pubKey":["is required"]}}'


@pytest.mark.smoke
@pytest.mark.full
def test_SignTnxTaintKeySubmit(context):
    """
    Test sign transaction using a tainted wallet key
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    wcli.login(context["traders"][0], good_wallet_pass())
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    new_key = wcli.getkey(context["pubkeys"][context["traders"][0]])
    if new_key.json()["key"].get("tainted"):
        newpubKey = Wallet.GenNewWalletKey(context, context["traders"][0])
    resp = wcli.signtx(txn, newpubKey)
    assert '"base64Signature"' in resp.text


@pytest.mark.smoke
@pytest.mark.full
def test_SignTnxTrimTnxLength(context):
    """
    Test sign transaction with invalid transaction data
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    wcli.login(context["traders"][1], good_wallet_pass())
    # Some test base64 encoded string
    txn = "U29tZVR-"
    r = Wallet.wallet_sign_tx(context["traders"][1], good_wallet_pass(), txn, context["pubkeys"][context["traders"][1]])
    assert '{"errors":{"inputData":["should be base64 encoded"]}}' in r


@pytest.mark.smoke
@pytest.mark.full
def test_SignTnxTAddTnxLength(context):
    """
    Test sign transaction with invalid transaction data
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    wcli.login(context["traders"][0], good_wallet_pass())
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx-ABC"
    r = Wallet.wallet_sign_tx(context["traders"][0], good_wallet_pass(), txn, context["pubkeys"][context["traders"][0]])
    assert '{"errors":{"inputData":["should be base64 encoded"]}}' in r


@pytest.mark.skip(reason="Not applicable after changes to wallet in Core 0.23")
def test_SignTnxBuffOverflow(context):
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    wcli.login(context["traders"][2], good_wallet_pass())
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    txn = utils.stringRand(1000) + txn
    r = Wallet.wallet_sign_tx(context["traders"][2], good_wallet_pass(), txn, context["pubkeys"][context["traders"][2]])
    assert "base64Signature" in r


@pytest.mark.smoke
@pytest.mark.full
def test_listkeys(context):
    """
    0022-AUTH-005
    Test list wallet keys
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    keys = wcli.listkeys()
    assert keys.status_code == 200
    j_keys = json.loads(keys.text)
    check = False
    for i in range(0, len(j_keys["keys"])):
        if context["pubkeys"][context["traders"][0]] == j_keys["keys"][i].get("pub"):
            check = True
            break
    assert check


@pytest.mark.smoke
@pytest.mark.full
def test_serviceStatus(context):
    """
    Test wallet service status
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    r = wcli.serviceStatus()
    assert r.status_code == 200


@pytest.mark.smoke
@pytest.mark.full
def test_walletVersion(context):
    """
    Test wallet version
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    r = wcli.walletVersion()
    assert r.status_code == 200
    logging.info(f"Response msg = {r.text}")
    assert '"version"' in r.text


@pytest.mark.smoke
@pytest.mark.full
def test_networkDetails(context):
    """
    Test wallet networkMod config
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    r = wcli.networkDetails()
    assert r.status_code == 200
    logging.info(f"Response msg = {r.text}")
    assert '"network"' in r.text


@pytest.mark.smoke
@pytest.mark.full
def test_importWalletValidRecoverPhrase(context):
    """
    Test import wallet and generate keys. Same keys are generated as the wallet is deterministic

    0063-VALK-001
    There is a function (not necessarily inside core) that takes the master key and an index and computes the corresponding hot key
    """
    recovery_phrase = "ozone access unlock valid olympic save include omit supply green clown session"

    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    imported_wallet_name = utils.stringRand(15)
    r = wcli.importMnemonic(imported_wallet_name, good_wallet_pass(), recovery_phrase)
    assert r.status_code == 200
    r = wcli.login(imported_wallet_name, good_wallet_pass())
    assert r.status_code == 200

    # generate 20 more keys and check that all child keys match
    pubkeys = []
    for i in range(0, 10):
        newpubKey = Wallet.GenNewWalletKey(context, imported_wallet_name)
        logging.info(f"Public key index {i} is {newpubKey}")
        pubkeys.append(newpubKey)

    # KAT the first key
    assert pubkeys[0] == "02eceaba4df2bef76ea10caf728d8a099a2aa846cced25737cccaa9812342f65"

    # import the same mnemonic as a different wallet and check the same pubkeys are generated
    imported_wallet_name = utils.stringRand(15)
    r = wcli.importMnemonic(imported_wallet_name, good_wallet_pass(), recovery_phrase)
    assert r.status_code == 200
    r = wcli.login(imported_wallet_name, good_wallet_pass())
    assert r.status_code == 200

    for i in range(0, 10):
        newpubKey = Wallet.GenNewWalletKey(context, imported_wallet_name)
        logging.info(f"Public key index {i} is {newpubKey}")
        assert (
            pubkeys[i] == newpubKey
        ), f"generated key index {i} was not determinisitc, want {pubkeys[i]} got {newpubKey}"


@pytest.mark.smoke
@pytest.mark.full
def test_importWalletInValidRecoverPhrase(context):
    """
    Test import wallet and generate keys
    Same key is generated as the wallet is deterministic
    """

    recovery_phrase = "testing ozone access unlock valid olympic save include omit supply green clown"
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(context["traders"][0], good_wallet_pass())
    assert r.status_code == 200
    imported_wallet_name = utils.stringRand(15)
    r = wcli.importMnemonic(imported_wallet_name, good_wallet_pass(), recovery_phrase)
    logging.info(f"Wallet import response message is {r.text}")
    assert r.status_code == 400
    assert r.text == '{"errors":{"*":["the recovery phrase is not valid"]}}'


@pytest.mark.full
def test_submit_transaction_to_node(context):
    """
    This is a test to submit a transaction directly to a vega node without using wallet
    This test isn't working fully - the SubmitTransaction doesn't return any result
    Checked the logs and looks like the txn isn't reaching core - not sure why
    """
    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    # Create a simple transaction to be submitted to core
    # Creating a vote submission transaction for testing purposes
    # Providing a dummy / arbitrary value for the proposal ID
    transaction_type = "vote_submission"
    transaction = commands_protos.VoteSubmission(
        value=proposalVoteDict.get("Yes")["Val"],
        proposal_id="b87b72b13c426cabb4fe929586dfd5eb3dd3b30ed0461269afc10679e2254d24",
    )

    transaction_info = {transaction_type: transaction}

    # Create a random transaction ID
    tx_id = utils.get_new_transaction_identifier()
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    # Perform proof of work calculations to get the nonce value
    nonce, hash_data = Wallet.proof_of_work(
        blockHash=block_hash, txID=tx_id, difficulty=pow_difficulty, hashFunction="sha3_24_rounds"
    )
    logging.info(f"pow input tid {tx_id}, {block_hash} {block_height} ")
    logging.info(f"PoW Data is nonce {nonce} and hash data is {hash_data.hex()}")

    # Create the input data
    input_data = transaction_proto.InputData(
        nonce=int(networkMod.make_nonce()) + 1,  # this is different from the pow nonce and must not be zero
        block_height=block_height,
        **transaction_info,
    )

    chain_id_bytes = bytes(chain_id, "utf-8") + b"\0"
    input_data_serialised = chain_id_bytes + input_data.SerializeToString()

    # Create the transaction to be submitted
    # Have provided an arbitrary value for the signature - ideally we should get back a rejection message from core
    # Also, have provided an arbitrary public key for the transaction

    # notes on signature generation: when we come to needing to submit a transaction like this with a valid signature
    # the steps to do this will be to:
    # - take the marshalled byte-string of input data input_data.SerializeToString()
    # - encode it into base64 base64_input_data=base64.b64encode(input_data_serialised).decode('ASCII')
    # - call `vegawallet message sign --message=base64_input_data --wallet=[wallet name] --pubkey=[pubkey for pair to sign with] --passphrase-file=[path to file with wallet pin] --output=json`
    # - parse the json result and decode from base64 signature = base64.b64decode(output_signature.encode())
    # - set value to the hex of the signature value=signature.hex()
    #
    # Alternatively you could generate keys outside of the wallet too using some ed25519 python crypto package, and copy what the wallet does into python
    # When a standard party must be uniquely identified, it must be identified by the public key of an ed25519 keypair (0017-PART-001)

    # Generate a valid Signature from one of the wallets available
    wallet_name = context["valid_proposer"][0][0]
    pub_key = context["valid_proposer"][0][1]

    # Generate the signature for the input data
    base64_input_data = base64.b64encode(input_data_serialised).decode("ASCII")
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(wallet_name, good_wallet_pass())
    assert r.status_code == 200
    r = wcli.signtx(base64_input_data, pub_key)
    logging.info(f"Signature is {r.text}")
    base64_signature = json.loads(r.text)["base64Signature"]
    signature = base64.b64decode(json.loads(r.text)["base64Signature"].encode())
    signature = signature.hex()
    hex_signature = json.loads(r.text)["hexSignature"]

    # Use the hex signature
    trans = transaction_proto.Transaction(
        input_data=input_data.SerializeToString(),
        signature=signature_proto.Signature(
            value=hex_signature,
            algo="vega/ed25519",
            version=1,
        ),
        pub_key=pub_key,
        version=3,
        pow=transaction_proto.ProofOfWork(tid=tx_id.decode(), nonce=nonce),
    )

    # Create the SubmitTransaction request
    request = core_proto.SubmitTransactionRequest(tx=trans, type=core_proto.SubmitTransactionRequest.Type.TYPE_SYNC)

    # Then submit the request - currently causes an INTERNAL-ERROR which I suspect is because
    # the junk signature won't verify. This is a bug, it should return a valid SubmitTransactionReponse
    # with a reasonable error code and an error string saying what user input was wrong
    resp = api.grpc_stub_trd_core.SubmitTransaction(request)
    logging.info(f"Resp is {resp}")
    assert int(resp.code) == 0

    # find transaction error event (the proposal doesn't exist after all)
    utils.find_tx_error_event_by_hash(resp.tx_hash, timeout=5)


@pytest.mark.smoke
@pytest.mark.full
def test_submit_transaction_to_node_invalid_signature(context):
    """
    This is a test to submit a transaction directly to a vega node without using wallet
    with an invalid signature
    If a signature is invalid, the transaction is not sent to the chain, an error is returned (0022-AUTH-011)
    """
    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    # Create a new valid proposal
    proposal_id = create_valid_proposal(context)

    # Create a simple transaction to be submitted to core
    # Creating a vote submission transaction for testing purposes
    transaction_type, transaction = Wallet.create_vote_submission_transaction(proposal_id=proposal_id)

    transaction_info = {transaction_type: transaction}

    # Create a random transaction ID
    tx_id = utils.get_new_transaction_identifier()
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    # Perform proof of work calculations to get the nonce value
    nonce, hash_data = Wallet.proof_of_work(
        blockHash=block_hash, txID=tx_id, difficulty=pow_difficulty, hashFunction="sha3_24_rounds"
    )
    logging.info(f"pow input tid {tx_id}, {block_hash} {block_height} ")
    logging.info(f"PoW Data is nonce {nonce} and hash data is {hash_data.hex()}")

    # Create the input data
    input_data = transaction_proto.InputData(
        nonce=int(networkMod.make_nonce()) + 1,  # this is different from the pow nonce and must not be zero
        block_height=block_height,
        **transaction_info,
    )

    chain_id_bytes = bytes(chain_id, "utf-8") + b"\0"
    input_data_serialised = chain_id_bytes + input_data.SerializeToString()

    # A valid public key to send through in the transaction
    pub_key = context["valid_proposer"][0][1]
    logging.info(f"Public Key is {pub_key}")

    # Generate an invalid signature
    hex_signature = ("ABCD1234RTGH".encode("utf-8")).hex()

    # Use the invalid hex signature from above to submit transaction
    trans = transaction_proto.Transaction(
        input_data=input_data.SerializeToString(),
        signature=signature_proto.Signature(
            value=hex_signature,
            algo="vega/ed25519",
            version=1,
        ),
        pub_key=pub_key,
        version=3,
        pow=transaction_proto.ProofOfWork(tid=tx_id.decode(), nonce=nonce),
    )

    # Create the SubmitTransaction request
    request = core_proto.SubmitTransactionRequest(tx=trans, type=core_proto.SubmitTransactionRequest.Type.TYPE_SYNC)

    # Submit the transaction with the invalid signature
    resp = api.grpc_stub_trd_core.SubmitTransaction(request)
    logging.info(f"Resp is {resp}")
    # Expect the transaction to fail stating invalid signature
    assert int(resp.code) == 60
    assert resp.data == "tx.signature.value (invalid signature)"
    utils.pause_until_new_epoch(no_epochs=5)

    # Get the Proposal Status - the vote with invalid signature is not accepted and the proposal is declined
    proposal_details = governMod.GetProposalByID(propID=proposal_id)
    logging.info(f"Proposal Deails are {proposal_details}")
    assert proposal_details["data"]["proposal"]["state"] == "STATE_DECLINED"
    assert proposal_details["data"]["proposal"]["reason"] == "PROPOSAL_ERROR_PARTICIPATION_THRESHOLD_NOT_REACHED"


@pytest.mark.smoke
@pytest.mark.full
def test_submit_transaction_to_node_with_blank_signature(context):
    """
    As a vega node, I ensure that all transaction are paired with a signature. (0022-AUTH-009)
    A transaction with no signature is rejected (0022-AUTH-014)
    """
    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    # Create a new valid proposal
    proposal_id = create_valid_proposal(context)

    # Create a simple transaction to be submitted to core
    # Creating a vote submission transaction for testing purposes
    transaction_type, transaction = Wallet.create_vote_submission_transaction(proposal_id=proposal_id)

    transaction_info = {transaction_type: transaction}

    # Create a random transaction ID
    tx_id = utils.get_new_transaction_identifier()
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    # Perform proof of work calculations to get the nonce value
    nonce, hash_data = Wallet.proof_of_work(
        blockHash=block_hash, txID=tx_id, difficulty=pow_difficulty, hashFunction="sha3_24_rounds"
    )
    logging.info(f"pow input tid {tx_id}, {block_hash} {block_height} ")
    logging.info(f"PoW Data is nonce {nonce} and hash data is {hash_data.hex()}")

    # Create the input data
    input_data = transaction_proto.InputData(
        nonce=int(networkMod.make_nonce()) + 1,  # this is different from the pow nonce and must not be zero
        block_height=block_height,
        **transaction_info,
    )

    chain_id_bytes = bytes(chain_id, "utf-8") + b"\0"
    input_data_serialised = chain_id_bytes + input_data.SerializeToString()

    # A valid public key to send through in the transaction
    pub_key = context["valid_proposer"][0][1]
    logging.info(f"Public Key is {pub_key}")

    # Set the signature to an empty string
    hex_signature = ""

    # Use the invalid hex signature from above to submit transaction
    trans = transaction_proto.Transaction(
        input_data=input_data.SerializeToString(),
        signature=signature_proto.Signature(
            value=hex_signature,
            algo="vega/ed25519",
            version=1,
        ),
        pub_key=pub_key,
        version=3,
        pow=transaction_proto.ProofOfWork(tid=tx_id.decode(), nonce=nonce),
    )

    # Create the SubmitTransaction request
    request = core_proto.SubmitTransactionRequest(tx=trans, type=core_proto.SubmitTransactionRequest.Type.TYPE_SYNC)

    # Submit the transaction with the invalid signature
    resp = api.grpc_stub_trd_core.SubmitTransaction(request)
    logging.info(f"Resp is {resp}")
    # Expect the transaction to fail stating invalid signature
    assert int(resp.code) == 60
    assert resp.data == "tx.signature.value (is required)"
    utils.pause_until_new_epoch(no_epochs=5)

    # Get the Proposal Status - the vote with invalid signature is not accepted and the proposal is declined
    proposal_details = governMod.GetProposalByID(propID=proposal_id)
    logging.info(f"Proposal Deails are {proposal_details}")
    assert proposal_details["data"]["proposal"]["state"] == "STATE_DECLINED"
    assert proposal_details["data"]["proposal"]["reason"] == "PROPOSAL_ERROR_PARTICIPATION_THRESHOLD_NOT_REACHED"


@pytest.mark.smoke
@pytest.mark.full
def test_submit_transaction_to_node_with_no_signature(context):
    """
    As a vega node, I ensure that all transaction are paired with a signature. (0022-AUTH-009)
    A transaction with no signature is rejected (0022-AUTH-014)
    """
    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    # Create a new valid proposal
    proposal_id = create_valid_proposal(context)

    # Create a simple transaction to be submitted to core
    # Creating a vote submission transaction for testing purposes
    transaction_type, transaction = Wallet.create_vote_submission_transaction(proposal_id=proposal_id)
    transaction_info = {transaction_type: transaction}

    # Create a random transaction ID
    tx_id = utils.get_new_transaction_identifier()
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    # Perform proof of work calculations to get the nonce value
    nonce, hash_data = Wallet.proof_of_work(
        blockHash=block_hash, txID=tx_id, difficulty=pow_difficulty, hashFunction="sha3_24_rounds"
    )
    logging.info(f"pow input tid {tx_id}, {block_hash} {block_height} ")
    logging.info(f"PoW Data is nonce {nonce} and hash data is {hash_data.hex()}")

    # Create the input data
    input_data = transaction_proto.InputData(
        nonce=int(networkMod.make_nonce()) + 1,  # this is different from the pow nonce and must not be zero
        block_height=block_height,
        **transaction_info,
    )

    chain_id_bytes = bytes(chain_id, "utf-8") + b"\0"
    input_data_serialised = chain_id_bytes + input_data.SerializeToString()

    # A valid public key to send through in the transaction
    pub_key = context["valid_proposer"][0][1]
    logging.info(f"Public Key is {pub_key}")

    # Submit transaction with NO signature at all
    trans = transaction_proto.Transaction(
        input_data=input_data.SerializeToString(),
        pub_key=pub_key,
        version=3,
        pow=transaction_proto.ProofOfWork(tid=tx_id.decode(), nonce=nonce),
    )

    # Create the SubmitTransaction request
    request = core_proto.SubmitTransactionRequest(tx=trans, type=core_proto.SubmitTransactionRequest.Type.TYPE_SYNC)

    # Submit the transaction with the invalid signature
    resp = api.grpc_stub_trd_core.SubmitTransaction(request)
    logging.info(f"Resp is {resp}")
    # Expect the transaction to fail stating invalid signature
    assert int(resp.code) == 60
    assert resp.data == "tx.signature (is required)"
    utils.pause_until_new_epoch(no_epochs=5)

    # Get the Proposal Status - the vote with invalid signature is not accepted and the proposal is declined
    proposal_details = governMod.GetProposalByID(propID=proposal_id)
    logging.info(f"Proposal Deails are {proposal_details}")
    assert proposal_details["data"]["proposal"]["state"] == "STATE_DECLINED"
    assert proposal_details["data"]["proposal"]["reason"] == "PROPOSAL_ERROR_PARTICIPATION_THRESHOLD_NOT_REACHED"


@pytest.mark.smoke
@pytest.mark.full
def test_submit_transaction_to_node_invalid_party_id(context):
    """
    A partyId that is not a valid public key is inherently invalid, and should be rejected (0022-AUTH-015)

    Transaction is with wrong / missing key is rejected (0049-TVAL-002)
    """
    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    # Create a new valid proposal
    proposal_id = create_valid_proposal(context)

    # Create a simple transaction to be submitted to core
    # Creating a vote submission transaction for testing purposes
    transaction_type, transaction = Wallet.create_vote_submission_transaction(proposal_id=proposal_id)

    transaction_info = {transaction_type: transaction}

    # Create a random transaction ID
    tx_id = utils.get_new_transaction_identifier()
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    # Perform proof of work calculations to get the nonce value
    nonce, hash_data = Wallet.proof_of_work(
        blockHash=block_hash, txID=tx_id, difficulty=pow_difficulty, hashFunction="sha3_24_rounds"
    )
    logging.info(f"pow input tid {tx_id}, {block_hash} {block_height} ")
    logging.info(f"PoW Data is nonce {nonce} and hash data is {hash_data.hex()}")

    # Create the input data
    input_data = transaction_proto.InputData(
        nonce=int(networkMod.make_nonce()) + 1,  # this is different from the pow nonce and must not be zero
        block_height=block_height,
        **transaction_info,
    )

    chain_id_bytes = bytes(chain_id, "utf-8") + b"\0"
    input_data_serialised = chain_id_bytes + input_data.SerializeToString()

    wallet_name = context["valid_proposer"][0][0]
    pub_key = context["valid_proposer"][0][1]

    # Generate the signature for the input data
    base64_input_data = base64.b64encode(input_data_serialised).decode("ASCII")
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(wallet_name, good_wallet_pass())
    assert r.status_code == 200
    r = wcli.signtx(base64_input_data, pub_key)
    logging.info(f"Signature is {r.text}")
    hex_signature = json.loads(r.text)["hexSignature"]

    # Now that the signature has been generated,set the public key to an invalid value to send across in the transaction
    pub_key = "test_party"

    # Use the invalid pub_key from above to submit transaction
    trans = transaction_proto.Transaction(
        input_data=input_data.SerializeToString(),
        signature=signature_proto.Signature(
            value=hex_signature,
            algo="vega/ed25519",
            version=1,
        ),
        pub_key=pub_key,
        version=3,
        pow=transaction_proto.ProofOfWork(tid=tx_id.decode(), nonce=nonce),
    )

    # Create the SubmitTransaction request
    request = core_proto.SubmitTransactionRequest(tx=trans, type=core_proto.SubmitTransactionRequest.Type.TYPE_SYNC)

    # Submit the transaction with the invalid partyID
    resp = api.grpc_stub_trd_core.SubmitTransaction(request)
    logging.info(f"Resp is {resp}")
    # Expect the transaction to fail stating invalid signature
    assert int(resp.code) == 60
    assert resp.data == "tx.from.pub_key (should be a valid vega public key)"

    # send it again with the key fully missing, expect the same error
    trans.pub_key = ""
    resp = api.grpc_stub_trd_core.SubmitTransaction(request)
    logging.info(f"Resp is {resp}")
    assert int(resp.code) == 60
    assert resp.data == "tx.from.pub_key (should be a valid vega public key)"

    utils.pause_until_new_epoch(no_epochs=5)

    # Get the Proposal Status - the vote with invalid signature is not accepted and the proposal is declined
    proposal_details = governMod.GetProposalByID(propID=proposal_id)
    logging.info(f"Proposal Deails are {proposal_details}")
    assert proposal_details["data"]["proposal"]["state"] == "STATE_DECLINED"
    assert proposal_details["data"]["proposal"]["reason"] == "PROPOSAL_ERROR_PARTICIPATION_THRESHOLD_NOT_REACHED"


@pytest.mark.spam
@pytest.mark.pow
@pytest.mark.full
def test_submit_transaction_to_node_invalid_proof_of_work(context):
    """
    A message with a missing/wrong PoW is rejected (0072-SPPW-001)
    """
    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    # Create a new valid proposal
    proposal_id = create_valid_proposal(context)

    # Create a simple transaction to be submitted to core
    # Creating a vote submission transaction for testing purposes
    transaction_type, transaction = Wallet.create_vote_submission_transaction(proposal_id=proposal_id)

    transaction_info = {transaction_type: transaction}

    # Create the input data
    input_data = Wallet.create_transaction_input_data(block_height=block_height, transaction_info=transaction_info)
    chain_id_bytes = bytes(chain_id, "utf-8") + b"\0"
    input_data_serialised = chain_id_bytes + input_data.SerializeToString()

    # Public key that will be used to sign the transaction
    pub_key = context["valid_proposer"][0][1]
    # Generate the signature for the transaction to be sent
    hex_signature = Wallet.get_transaction_signature(context=context, input_data_serialised=input_data_serialised)

    # Create transaction using invalid proof of work details
    # Create a random transaction ID
    tx_id = utils.get_new_transaction_identifier()
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    # Perform proof of work calculations to get the nonce value
    nonce, hash_data = Wallet.proof_of_work(
        blockHash=block_hash,
        txID=tx_id,
        difficulty=pow_difficulty,
        hashFunction="sha3_24_rounds",
        return_invalid_nonce=True,
    )

    trans = transaction_proto.Transaction(
        input_data=input_data.SerializeToString(),
        signature=signature_proto.Signature(
            value=hex_signature,
            algo="vega/ed25519",
            version=1,
        ),
        pub_key=pub_key,
        version=3,
        pow=transaction_proto.ProofOfWork(tid=tx_id.decode(), nonce=nonce),
    )

    # Submit the transaction with the invalid proof of work details
    resp = Wallet.submit_transaction_to_vega_direct(transaction=trans)
    # Expect the transaction to fail stating invalid proof of work
    assert int(resp.code) == 89, f"Expected response code is 89 but received {resp.code}"
    assert (
        resp.data == "failed to verify proof of work"
    ), f"Expected response data doesn't match with received {resp.data}"
    txn_hash = resp.tx_hash
    # Check and assert that the transaction has NOT been added to the block
    utils.pause_for_n_blocks(n_blocks=2)
    txn_block = tendermint.transaction_in_block(txHash=txn_hash)
    # Since the txn has got invalid proof of work details , the transaction is NOT added to the block
    assert txn_block is False, f"Expected NOT to find transaction , but found transaction with hash {txn_hash}"

    # Next try and send the transaction without the proof of work details
    trans = transaction_proto.Transaction(
        input_data=input_data.SerializeToString(),
        signature=signature_proto.Signature(
            value=hex_signature,
            algo="vega/ed25519",
            version=1,
        ),
        pub_key=pub_key,
        version=3,
    )

    # Submit the transaction with NO proof of work details
    resp = Wallet.submit_transaction_to_vega_direct(transaction=trans)
    # Expect the transaction to fail stating invalid proof of work
    assert int(resp.code) == 89, f"Expected response code is 89 but received {resp.code}"
    assert (
        resp.data == "failed to verify proof of work"
    ), f"Expected response data doesn't match with received {resp.data}"
    txn_hash = resp.tx_hash
    # Check and assert that the transaction has NOT been added to the block
    utils.pause_for_n_blocks(n_blocks=2)
    txn_block = tendermint.transaction_in_block(txHash=txn_hash)
    # Since the txn has got NO proof of work details , the transaction is NOT added to the block
    assert txn_block is False, f"Expected NOT to find transaction , but found transaction with hash {txn_hash}"


@pytest.mark.full
def test_submit_transaction_to_tendermint_invalid_signature(context):
    """
    This is a test to submit a transaction directly to a tendermint node without using wallet
    with an invalid signature
    If a signature is invalid the transaction is discarded. (0022-AUTH-013)
    """
    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    # Create a new valid proposal
    proposal_id = create_valid_proposal(context)

    # Create a simple transaction to be submitted to core
    # Creating a vote submission transaction for testing purposes
    transaction_type, transaction = Wallet.create_vote_submission_transaction(proposal_id=proposal_id)

    transaction_info = {transaction_type: transaction}

    # Create a random transaction ID
    tx_id = utils.get_new_transaction_identifier()
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    # Perform proof of work calculations to get the nonce value
    nonce, hash_data = Wallet.proof_of_work(
        blockHash=block_hash, txID=tx_id, difficulty=pow_difficulty, hashFunction="sha3_24_rounds"
    )

    # Create the input data
    input_data = transaction_proto.InputData(
        nonce=int(networkMod.make_nonce()) + 1,  # this is different from the pow nonce and must not be zero
        block_height=block_height,
        **transaction_info,
    )

    # A valid public key to send through in the transaction
    pub_key = context["valid_proposer"][0][1]
    logging.info(f"Public Key is {pub_key}")

    # Generate an invalid signature
    hex_signature = ("ABCD1234RTGH".encode("utf-8")).hex()

    # Use the invalid hex signature from above to submit transaction
    trans = transaction_proto.Transaction(
        input_data=input_data.SerializeToString(),
        signature=signature_proto.Signature(
            value=hex_signature,
            algo="vega/ed25519",
            version=1,
        ),
        pub_key=pub_key,
        version=3,
        pow=transaction_proto.ProofOfWork(tid=tx_id.decode(), nonce=nonce),
    )

    # Create the transaction to send to tendermint node
    trans_to_send = "0x" + trans.SerializeToString().hex()

    # Now send the transaction to the tendermint node
    txn_hash = tendermint.submit_transaction_to_tendermint(trans_to_send=trans_to_send)
    logging.info(f"Transaction Hash is: {txn_hash}")

    # Find the transaction in the block
    utils.pause_for_n_blocks(n_blocks=2)
    txn_block = tendermint.transaction_in_block(txHash=txn_hash)
    # Since the txn has got an invalid signature , the transaction is NOT added to the block
    assert txn_block is False, f"Expected NOT to find transaction , but found transaction with hash {txn_hash}"


@pytest.mark.full
def test_preconsensus_allows_any_party_for_non_governance_tx(context, market):
    """
    0049-TVAL-001 Transaction is included in the block if signed with a non-validator key, includes correct PoW data and is not a governance transaction.

    Essentially we want to check that there is no preconsensus check (e.g spam) other than the need for PoW when a brand new party that the network has not
    seen before sends in a transaction that isn't a proposal/vote e.g an order.
    """

    block_height, block_hash, chain_id = networkMod.get_key_node_details()
    input_data, input_data_serialised = Wallet.prepare_transaction_to_submit(
        context=context,
        block_height=block_height,
        chain_id=chain_id,
        txn_type_to_prepare="ORDER",
        order_ref=str(uuid.uuid4()),
    )

    # create a fresh new party that we *know* will have 0 of all assets, including vega
    user = utils.stringRand(10)
    pub_key = Wallet.wallet_create_auth(user, good_wallet_pass())
    logging.info(f"created fresh asset-less user with pubkey {pub_key}")

    # sign the transaction with the new user
    base64_input_data = base64.b64encode(input_data_serialised).decode("ASCII")
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    assert wcli.login(user, good_wallet_pass()).status_code == 200
    r = wcli.signtx(base64_input_data, pub_key)
    hex_signature = json.loads(r.text)["hexSignature"]
    logging.info(f"transaction signed: {hex_signature}")

    # attach pow
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    tx_id = utils.get_new_transaction_identifier()
    # Perform proof of work calculations to get the nonce value
    nonce, _ = Wallet.proof_of_work(
        blockHash=block_hash, txID=tx_id, difficulty=pow_difficulty, hashFunction="sha3_24_rounds", exact_nonce=True
    )

    # godspeed
    resp = Wallet.submit_transaction(
        input_data=input_data, signature=hex_signature, pub_key=pub_key, tx_id=tx_id, nonce=nonce
    )
    logging.info(f"transaction submission response: {resp}")
    assert resp.code == 0

    # we have no funds so our order shold be rejected, check for it
    tx_hash = resp.tx_hash
    logging.info(f"transaction success, checking for a tx-error event....")
    evt = utils.find_tx_error_event_by_hash(tx_hash)
    assert len(evt) > 0, f"expected a transactions error for {tx_hash} but found nothing"
    assert "Submit Order - party has insufficient balance in asset" in evt, f"could not find expected error in {evt}"

    logging.info(f"now checking it made it into a tendermint block, txHash: {tx_hash}")
    assert tendermint.transaction_in_block(
        str(resp.tx_hash)
    ), f"expected to find tx_hash {tx_hash} in tendermint blocks, but didn't"


def create_valid_proposal(context):
    # Create a new valid proposal
    proposer = context["valid_proposer"][0][0]
    proposal = governMod.NetworkParam(
        context, keyChange="spam.protection.max.votes", valChange="100", closeTimeOffset=20, enactTimeOffset=22
    )
    proposal.propose(proposer, state="Open", no_vote=True)
    # Retrieve and save the proposal ID
    logging.info(f"Test Proposal ID is {proposal.id}")
    return proposal.id

import binascii
import json

import pytest

from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.walletMod import walletsMod as Wallet
from modules.govMod import governMod
from modules.utils import utils
from settings import *


@pytest.fixture(autouse=True, scope='module')
def setup(context):
    marketsTrading.traders(context, count=5, deposit=False, trader_type='traders')
    networkMod.stakeholders(context, deposit=True)



@pytest.mark.smoke
@pytest.mark.full
def test_create_new_wallet(context):
    """
    0022-AUTH-001
    As a user, I can create a new account on the Wallet service
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])

    user = utils.stringRand(10)
    pubKey = Wallet.wallet_create_auth(user, good_pass)

    # New wallet has been created , now log on to wallet and retrieve keys
    r = wcli.login(user, good_pass)
    assert r.status_code == 200

    # Get the keys for the user and check if it's the same as the one generated
    r = wcli.getkey(pubKey=pubKey)
    assert pubKey == r.json()["key"]["pub"]


@pytest.mark.smoke
@pytest.mark.full
def test_wallet_login(context):
    """
    0022-AUTH-002
    As a user, I can login to the Wallet service with my wallet name and password
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])

    user = utils.stringRand(10)
    pubKey = Wallet.wallet_create_auth(user, good_pass)

    # New wallet has been created , now log on to wallet and retrieve keys
    r = wcli.login(user, good_pass)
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], utils.stringRand(100000))
    assert r.status_code == 403
    r = wcli.login(utils.stringRand(100000), good_pass)
    assert r.status_code == 403
    r = wcli.login("", good_pass)
    assert r.status_code == 400


@pytest.mark.smoke
@pytest.mark.full
def test_logout(context):
    """
    0022-AUTH-003
    Test get wallet keys after logout
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200

    # List the keys and asset number of keys
    r = wcli.listkeys()
    assert len(r.json()["keys"]) > 0
    count_of_keys = len(r.json()["keys"])

    # Generate new set of keys for the user
    r = wcli.generatekey(passphrase=good_pass, metadata=[])
    assert r.status_code == 200
    assert r.json()['key']['pub'] != ""
    logging.info(f"Gen Keys result {r.json()}")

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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    wcli.login(context["traders"][0], good_pass)

    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"

    r = Wallet.wallet_sign_tx(context["traders"][0], good_pass, txn, context["pubkeys"][context["traders"][0]])
    assert r["hexSignature"] != ""
    assert r["base64Signature"] != ""


@pytest.mark.smoke
@pytest.mark.full
def test_verify_signed_data_valid_signature(context):
    """
    0022-AUTH-007
    Test sign data
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    wcli.login(context["traders"][0], good_pass)

    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"

    r = Wallet.wallet_sign_tx(context["traders"][0], good_pass, txn, context["pubkeys"][context["traders"][0]])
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    wcli.login(context["traders"][0], good_pass)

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

    proposer = context['valid_proposer'][0][0]
    market = governMod.Market(context, proposer=proposer)
    wallet_response = market.propose(proposer)
    logging.info(f"Wallet Response is {wallet_response}")
    assert 'STATE_ENACTED' in wallet_response, f"Expected the market to be enacted , received {wallet_response}"


@pytest.mark.smoke
@pytest.mark.full
def test_Logout_UpdateMeta(context):
    """
    Test update wallet keys metadata after logout
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    wcli.logout()
    with pytest.raises(Exception) as e_info:
        try:
            wcli.updatekeymetadata(
                context["pubkeys"][context["traders"][0]],
                good_pass,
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    r = wcli.updatekeymetadata(
        context["pubkeys"][context["traders"][1]], good_pass, Wallet.random_metadata()
    )
    logging.info(f"Resp  is {r.status_code} and Response message {r.text}")
    assert r.status_code == 500
    assert r.text == '{"error":"the public key does not exist"}'


@pytest.mark.smoke
@pytest.mark.full
def test_UpdateMetaInvalidPubKey(context):
    """
    Test update wallet keys metadata using random wallet keys
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    r = wcli.updatekeymetadata(
        binascii.b2a_hex(os.urandom(64)).decode("ascii"),
        good_pass,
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    r = wcli.updatekeymetadata("", good_pass, Wallet.random_metadata())
    logging.info(f"Resp  is {r.status_code} and Response message {r.text}")
    assert r.status_code == 400
    assert r.text == '{"errors":{"keyid":["is required"]}}'


@pytest.mark.smoke
@pytest.mark.full
def test_UpdateMetaWrongPass(context):
    """
    Test update wallet keys metadata using wrong wallet password
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    r = wcli.updatekeymetadata(
        context["pubkeys"][context["traders"][0]], bad_pass, Wallet.random_metadata()
    )
    logging.info(f"Resp  is {r.status_code} and Response message {r.text}")
    assert r.status_code == 403
    assert r.text == '{"error":"wrong passphrase"}'


@pytest.mark.smoke
@pytest.mark.full
def test_UpdateMetaNoData(context):
    """
    Test update wallet keys metadata with blank values
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    r = wcli.updatekeymetadata(context["pubkeys"][context["traders"][0]], good_pass, [])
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    r = wcli.updatekeymetadata(
        context["pubkeys"][context["traders"][0]], good_pass, meta
    )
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    meta[0]["value"] = ""
    r = wcli.updatekeymetadata(
        context["pubkeys"][context["traders"][0]], good_pass, meta
    )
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    meta[0]["key"] = ""
    r = wcli.updatekeymetadata(
        context["pubkeys"][context["traders"][0]], good_pass, meta
    )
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    meta[0]["key"] = utils.stringRand(10000)
    r = wcli.updatekeymetadata(
        context["pubkeys"][context["traders"][0]], good_pass, meta
    )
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    meta[0]["value"] = utils.stringRand(10000)
    r = wcli.updatekeymetadata(
        context["pubkeys"][context["traders"][0]], good_pass, meta
    )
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    wcli.logout()
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    with pytest.raises(Exception) as e_info:
        try:
            wcli.signtx(
                txn,
                context["pubkeys"][context["traders"][0]]
            )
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][2], good_pass)
    assert r.status_code == 200
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    meta = Wallet.random_metadata()
    r = wcli.updatekeymetadata(context["pubkeys"][context["traders"][2]], bad_pass, meta)
    assert r.status_code == 403
    r = wcli.signtx(
        txn, context["pubkeys"][context["traders"][2]]
    )
    logging.info(f"Response msg = {r.text}")
    assert r.status_code == 200


@pytest.mark.smoke
@pytest.mark.full
def test_SignTnxNotLoggedIn(context):
    """
    Test sign transaction without logging on to the wallet
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    wcli.login(context["traders"][0], good_pass)
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    r = wcli.signtx(
        txn, context["pubkeys"][context["traders"][1]]
    )
    logging.info(f"Response msg = {r.text}")
    assert r.status_code == 500
    assert r.text == '{"error":"the public key does not exist"}'


@pytest.mark.smoke
@pytest.mark.full
def test_TaintKey_SignTnx(context):
    """
    Test sign transaction using a tainted wallet key
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    wcli.taintkey(context["pubkeys"][context["traders"][0]], good_pass)
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    r = wcli.signtx(
        txn, context["pubkeys"][context["traders"][0]]
    )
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    wcli.taintkey(context["pubkeys"][context["traders"][0]], good_pass)
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    meta = Wallet.random_metadata()
    wcli.updatekeymetadata(context["pubkeys"][context["traders"][0]], good_pass, meta)
    r = wcli.getkey(context["pubkeys"][context["traders"][0]])
    j_key = json.loads(r.text)
    meta.append({"key": "name", "value": "Key 1"})
    assert j_key["key"].get("meta") == meta
    r = wcli.signtx(
        txn, context["pubkeys"][context["traders"][0]]
    )
    assert r.status_code == 500
    assert r.text == '{"error":"the public key is tainted"}'


@pytest.mark.smoke
@pytest.mark.full
def test_SignTnxNoData(context):
    """
    Test sign blank transaction data
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    wcli.login(context["traders"][1], good_pass)
    # Some test base64 encoded string
    txn = ""
    resp = wcli.signtx(
        txn, context["pubkeys"][context["traders"][1]]
    )
    logging.info(f"Response msg = {resp.text}")
    assert resp.text == '{"errors":{"inputData":["is required"]}}'


@pytest.mark.smoke
@pytest.mark.full
def test_SignTnxInvalidPass(context):
    """
    Test sign transaction with wrong wallet password
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    wcli.login(context["traders"][0], good_pass)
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    wcli.login(context["traders"][0], good_pass)
    r = Wallet.wallet_sign_tx(context["traders"][0], good_pass, "", context["pubkeys"][context["traders"][0]])
    assert r == '{"errors":{"inputData":["is required"]}}'


@pytest.mark.smoke
@pytest.mark.full
def test_SignNoPubKey(context):
    """
    Test sign transaction without a wallet key
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    wcli.login(context["traders"][0], good_pass)
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    r = Wallet.wallet_sign_tx(
        context["traders"][0], good_pass, txn, ""
    )
    assert r == '{"errors":{"pubKey":["is required"]}}'


@pytest.mark.smoke
@pytest.mark.full
def test_SignTnxTaintKeySubmit(context):
    """
    Test sign transaction using a tainted wallet key
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    wcli.login(context["traders"][0], good_pass)
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    new_key = wcli.getkey(context["pubkeys"][context["traders"][0]])
    if new_key.json()["key"].get("tainted"):
        newpubKey = Wallet.GenNewWalletKey(context, context["traders"][0])
    resp = wcli.signtx(
        txn, newpubKey
    )
    assert '"base64Signature"' in resp.text


@pytest.mark.smoke
@pytest.mark.full
def test_SignTnxTrimTnxLength(context):
    """
    Test sign transaction with invalid transaction data
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    wcli.login(context["traders"][1], good_pass)
    # Some test base64 encoded string
    txn = "U29tZVR-"
    r = Wallet.wallet_sign_tx(
        context["traders"][1], good_pass, txn, context["pubkeys"][context["traders"][1]]
    )
    assert '{"errors":{"inputData":["should be base64 encoded"]}}' in r


@pytest.mark.smoke
@pytest.mark.full
def test_SignTnxTAddTnxLength(context):
    """
    Test sign transaction with invalid transaction data
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    wcli.login(context["traders"][0], good_pass)
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx-ABC"
    r = Wallet.wallet_sign_tx(
        context["traders"][0], good_pass, txn, context["pubkeys"][context["traders"][0]]
    )
    assert '{"errors":{"inputData":["should be base64 encoded"]}}' in r


@pytest.mark.skip(reason="Not applicable after changes to wallet in Core 0.23")
def test_SignTnxBuffOverflow(context):
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    wcli.login(context["traders"][2], good_pass)
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    txn = utils.stringRand(1000) + txn
    r = Wallet.wallet_sign_tx(
        context["traders"][2], good_pass, txn, context["pubkeys"][context["traders"][2]]
    )
    assert 'base64Signature' in r


@pytest.mark.smoke
@pytest.mark.full
def test_listkeys(context):
    """
    0022-AUTH-005
    Test list wallet keys
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    r = wcli.serviceStatus()
    assert r.status_code == 200


@pytest.mark.smoke
@pytest.mark.full
def test_walletVersion(context):
    """
    Test wallet version
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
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
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    r = wcli.networkDetails()
    assert r.status_code == 200
    logging.info(f"Response msg = {r.text}")
    assert '"network"' in r.text


@pytest.mark.smoke
@pytest.mark.full
def test_importWalletValidRecoverPhrase(context):
    """
    Test import wallet and generate keys
    Same key is generated as the wallet is deterministic
    """
    recovery_phrase = "cherry manage trip absorb logic half number test shed logic purpose rifle"
    if USE_VEGACAPSULE:
        recovery_phrase = "ozone access unlock valid olympic save include omit supply green clown session"

    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    imported_wallet_name = utils.stringRand(15)
    r = wcli.importMnemonic(imported_wallet_name, good_pass, recovery_phrase)
    assert r.status_code == 200
    r = wcli.login(imported_wallet_name, good_pass)
    assert r.status_code == 200
    newpubKey = Wallet.GenNewWalletKey(context, imported_wallet_name)
    logging.info(f"Public key generated is {newpubKey}")
    
    if USE_VEGACAPSULE:
        assert newpubKey == "02eceaba4df2bef76ea10caf728d8a099a2aa846cced25737cccaa9812342f65"
    else:
        assert newpubKey == "1b9e974cfc215913c0e294d4a8845fd4905c69f4121659bcb108892849466329"
    


@pytest.mark.smoke
@pytest.mark.full
def test_importWalletInValidRecoverPhrase(context):
    """
    Test import wallet and generate keys
    Same key is generated as the wallet is deterministic
    """
    
    recovery_phrase = "testing cherry manage trip absorb logic half number test shed logic purpose"
    if USE_VEGACAPSULE:
        recovery_phrase = "testing ozone access unlock valid olympic save include omit supply green clown"
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    imported_wallet_name = utils.stringRand(15)
    r = wcli.importMnemonic(imported_wallet_name, good_pass, recovery_phrase)
    logging.info(f"Wallet import response message is {r.text}")
    assert r.status_code == 400
    assert r.text == '{"errors":{"*":["the recovery phrase is not valid"]}}'

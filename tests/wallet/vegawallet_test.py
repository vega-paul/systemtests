import binascii
import json
import pytest
from modules.walletMod import walletsMod as Wallet
from modules.utils import utils
from settings import *
from managers import layer

prep_data = layer.Prep_data()


@pytest.fixture(autouse=True, scope='module')
def setup(context):
    prep_data.traders(context, count=5, deposit=False, trader_type='traders')
    return


@pytest.mark.smoke
@pytest.mark.full
def test_Login_Wrong_Pass(context):
    """
    Test login to wallet using wrong password
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], bad_pass)
    assert r.status_code == 403


@pytest.mark.smoke
@pytest.mark.full
def test_Login_Fail(context):
    """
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
def test_Logout_GetKey(context):
    """
    Test get wallet keys after logout
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    wcli.logout()
    with pytest.raises(Exception) as e_info:
        try:
            wcli.getkey(context["walletsPubKeys"][context["traders"][0]])
        except Exception as e:
            raise e
    assert "not logged in" in str(e_info.value)


@pytest.mark.smoke
@pytest.mark.full
def test_Logout_ListKeys(context):
    """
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
                context["walletsPubKeys"][context["traders"][0]],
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
        context["walletsPubKeys"][context["traders"][1]], good_pass, Wallet.random_metadata()
    )
    logging.info(f"Resp  is {r.status_code} and Response message {r.text}")
    assert r.status_code == 500
    assert r.text == '{"error":"public key does not exist"}'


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
    assert r.text == '{"error":"public key does not exist"}'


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
        context["walletsPubKeys"][context["traders"][0]], bad_pass, Wallet.random_metadata()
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
    r = wcli.updatekeymetadata(context["walletsPubKeys"][context["traders"][0]], good_pass, [])
    assert r.status_code == 200
    # assert r.text == '{"success":true}'
    r = wcli.getkey(context["walletsPubKeys"][context["traders"][0]])
    j_key = json.loads(r.text)
    assert j_key["key"].get("meta") == []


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
        context["walletsPubKeys"][context["traders"][0]], good_pass, meta
    )
    assert r.status_code == 200
    # assert r.text == '{"success":true}'
    r = wcli.getkey(context["walletsPubKeys"][context["traders"][0]])
    j_key = json.loads(r.text)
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
        context["walletsPubKeys"][context["traders"][0]], good_pass, meta
    )
    assert r.status_code == 200
    # assert r.text == '{"success":true}'
    r = wcli.getkey(context["walletsPubKeys"][context["traders"][0]])
    j_key = json.loads(r.text)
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
        context["walletsPubKeys"][context["traders"][0]], good_pass, meta
    )
    assert r.status_code == 200
    # assert r.text == '{"success":true}'
    r = wcli.getkey(context["walletsPubKeys"][context["traders"][0]])
    j_key = json.loads(r.text)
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
        context["walletsPubKeys"][context["traders"][0]], good_pass, meta
    )
    assert r.status_code == 200
    # assert r.text == '{"success":true}'
    r = wcli.getkey(context["walletsPubKeys"][context["traders"][0]])
    j_key = json.loads(r.text)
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
        context["walletsPubKeys"][context["traders"][0]], good_pass, meta
    )
    assert r.status_code == 200
    # assert r.text == '{"success":true}'
    r = wcli.getkey(context["walletsPubKeys"][context["traders"][0]])
    j_key = json.loads(r.text)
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
                context["walletsPubKeys"][context["traders"][0]]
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
    r = wcli.updatekeymetadata(context["walletsPubKeys"][context["traders"][2]], bad_pass, meta)
    assert r.status_code == 403
    r = wcli.signtx(
        txn, context["walletsPubKeys"][context["traders"][2]]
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
        txn, context["walletsPubKeys"][context["traders"][1]]
    )
    logging.info(f"Response msg = {r.text}")
    assert r.status_code == 500
    assert r.text == '{"error":"public key does not exist"}'


@pytest.mark.smoke
@pytest.mark.full
def test_TaintKey_SignTnx(context):
    """
    Test sign transaction using a tainted wallet key
    """
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    wcli.taintkey(context["walletsPubKeys"][context["traders"][0]], good_pass)
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    r = wcli.signtx(
        txn, context["walletsPubKeys"][context["traders"][0]]
    )
    logging.info(f"Response msg = {r.text}")
    assert r.status_code == 500
    assert r.text == '{"error":"public key is tainted"}'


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
    wcli.taintkey(context["walletsPubKeys"][context["traders"][0]], good_pass)
    # Some test base64 encoded string
    txn = "U29tZVRlc3Qx"
    meta = Wallet.random_metadata()
    wcli.updatekeymetadata(context["walletsPubKeys"][context["traders"][0]], good_pass, meta)
    r = wcli.getkey(context["walletsPubKeys"][context["traders"][0]])
    j_key = json.loads(r.text)
    assert j_key["key"].get("meta") == meta
    r = wcli.signtx(
        txn, context["walletsPubKeys"][context["traders"][0]]
    )
    assert r.status_code == 500
    assert r.text == '{"error":"public key is tainted"}'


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
        txn, context["walletsPubKeys"][context["traders"][1]]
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
        context["walletsPubKeys"][context["traders"][0]],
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
    r = Wallet.wallet_sign_tx(context["traders"][0], good_pass, "", context["walletsPubKeys"][context["traders"][0]])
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
    new_key = wcli.getkey(context["walletsPubKeys"][context["traders"][0]])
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
        context["traders"][1], good_pass, txn, context["walletsPubKeys"][context["traders"][1]]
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
        context["traders"][0], good_pass, txn, context["walletsPubKeys"][context["traders"][0]]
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
        context["traders"][2], good_pass, txn, context["walletsPubKeys"][context["traders"][2]]
    )
    assert 'base64Signature' in r


@pytest.mark.smoke
@pytest.mark.full
def test_ListKeys(context):
    """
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
        if context["walletsPubKeys"][context["traders"][0]] == j_keys["keys"][i].get("pub"):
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
    Test wallet network config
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
    assert newpubKey == "1b9e974cfc215913c0e294d4a8845fd4905c69f4121659bcb108892849466329"


@pytest.mark.smoke
@pytest.mark.full
def test_importWalletInValidRecoverPhrase(context):
    """
    Test import wallet and generate keys
    Same key is generated as the wallet is deterministic
    """
    recovery_phrase = "testing cherry manage trip absorb logic half number test shed logic purpose"
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(context["traders"][0], good_pass)
    assert r.status_code == 200
    imported_wallet_name = utils.stringRand(15)
    r = wcli.importMnemonic(imported_wallet_name, good_pass, recovery_phrase)
    logging.info(f"Wallet import response message is {r.text}")
    assert r.status_code == 400
    assert r.text == '{"errors":{"*":["recovery phrase is not valid"]}}'
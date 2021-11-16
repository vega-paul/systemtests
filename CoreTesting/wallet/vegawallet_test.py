import asyncio
import base64
import binascii
import json
import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from google.protobuf.json_format import MessageToJson

from CoreTesting import conftest
from CoreTesting.modules.walletMod import walletsMod as Wallet
from vegaapiclient.generated.vega import vega
from vegaapiclient.generated.vega.api.v1 import core as trd
from vegaapiclient.generated.vega.commands.v1 import commands as cmd

_executor = ThreadPoolExecutor(20)


def pytest_namespace():
    return {
        "AssetID_Enacted": None,
        "MrktID_Enacted": None,
        "MrktID_1_Enacted": None,
        "ProposalID_Enacted": None,
        "Mfee": None,
        "Lfee": None,
        "Ifee": None,
    }


@pytest.fixture(scope="module")
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd.ObservePartyProposalsRequest(partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyProposals(pprop_sub_req, timeout=50)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyVotes(votes_sub_req, timeout=10)


@pytest.fixture(scope="module", autouse=True)
@pytest.mark.asyncio
async def createWallets_topUpAccounts(

    grpc_stub_trd,
    NewAsset,
    grpc_stub_trd_data,
    NewMarket,
    wallet_create_auth,
    SubmitVoteForProposal,
    DepositAsset,
    GenNewWalletKey,
    NewBuiltInAsset_Proposal_Chain_Submission,
    CheckFinalProposalState,
    traders=["wt_1", "wt_2", "wt_3"],
):
    liqProvDict = {}
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5]]
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader, pubKey=pubKey, assetId="VOTE", amount=1000)
        print(trader, "- ", pubKey)
    context["AssetID_Enacted"] = await NewAsset(traders[0], traders[1])
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        context["walletsPubKeys"][trader] = pubKey
        DepositAsset(
            partyId=trader,
            pubKey=pubKey,
            assetId=context["AssetID_Enacted"],
            amount=100000000,
        )
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(context["walletsPubKeys"][trader])
        if exist_key.json()["key"].get("tainted"):
            newpubKey = GenNewWalletKey(trader)
            DepositAsset(
                partyId=trader,
                pubKey=newpubKey,
                assetId=context["AssetID_Enacted"],
                amount=100000000,
            )
    context["MrktID_Enacted"] = await NewMarket(
        proposer=traders[0],
        voter=traders[1],
        assetId=context["AssetID_Enacted"],
        liqProv=liqProvDict,
    )

    pytest.MrktID_1_Enacted = await NewMarket(
        proposer=traders[0],
        voter=traders[1],
        assetId=context["AssetID_Enacted"],
        liqProv=liqProvDict,
    )


def test_Login_Wrong_Pass():
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.bad_pass)
    assert r.status_code == 403


async def test_Login_Fail():
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    rn = await conftest.stringRand(100000)
    r = wcli.login("wt_1", rn)
    assert r.status_code == 403
    r = wcli.login(rn, conftest.good_pass)
    assert r.status_code == 403
    r = wcli.login("", conftest.good_pass)
    assert r.status_code == 400


def test_Logout_GetKey():
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    wcli.logout()
    with pytest.raises(Exception) as e_info:
        try:
            wcli.getkey(context["walletsPubKeys"]["wt_1"])
        except Exception as e:
            raise e
    assert "not logged in" in str(e_info.value)


def test_Logout_ListKeys():
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    wcli.logout()
    with pytest.raises(Exception) as e_info:
        try:
            wcli.listkeys()
        except Exception as e:
            raise e
    assert "not logged in" in str(e_info.value)


def test_Logout_UpdateMeta():
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    wcli.logout()
    with pytest.raises(Exception) as e_info:
        try:
            wcli.updatekeymetadata(
                context["walletsPubKeys"]["wt_1"],
                conftest.good_pass,
                Wallet.random_metadata(),
            )
        except Exception as e:
            raise e
    assert "not logged in" in str(e_info.value)


def test_UpdateMetaNonOwner():
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    r = wcli.updatekeymetadata(
        context["walletsPubKeys"]["wt_2"], conftest.good_pass, Wallet.random_metadata()
    )
    assert r.status_code == 403
    assert r.text == '{"error":"public key does not exist","details":null}'


def test_UpdateMetaInvalidPubKey():
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    r = wcli.updatekeymetadata(
        binascii.b2a_hex(os.urandom(64)).decode("ascii"),
        conftest.good_pass,
        Wallet.random_metadata(),
    )
    assert r.status_code == 403
    assert r.text == '{"error":"public key does not exist","details":null}'


def test_UpdateMetaNoPubKey():
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    r = wcli.updatekeymetadata("", conftest.good_pass, Wallet.random_metadata())
    assert r.status_code == 400
    assert r.text == '{"error":"missing keyID","details":null}'


def test_UpdateMetaWrongPass():
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    r = wcli.updatekeymetadata(
        context["walletsPubKeys"]["wt_1"], conftest.bad_pass, Wallet.random_metadata()
    )
    assert r.status_code == 403
    err = '{"error":"cipher: message authentication failed","details":null}'
    assert r.text == err


def test_UpdateMetaNoData():
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    r = wcli.updatekeymetadata(context["walletsPubKeys"]["wt_1"], conftest.good_pass, [])
    assert r.status_code == 200
    assert r.text == '{"success":true}'
    r = wcli.getkey(context["walletsPubKeys"]["wt_1"])
    j_key = json.loads(r.text)
    assert j_key["key"].get("meta") == []


def test_UpdateMeta():
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    r = wcli.updatekeymetadata(
        context["walletsPubKeys"]["wt_1"], conftest.good_pass, meta
    )
    assert r.status_code == 200
    assert r.text == '{"success":true}'
    r = wcli.getkey(context["walletsPubKeys"]["wt_1"])
    j_key = json.loads(r.text)
    assert j_key["key"].get("meta") == meta


def test_UpdateMetaEmptyVal():
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    meta[0]["value"] = ""
    r = wcli.updatekeymetadata(
        context["walletsPubKeys"]["wt_1"], conftest.good_pass, meta
    )
    assert r.status_code == 200
    assert r.text == '{"success":true}'
    r = wcli.getkey(context["walletsPubKeys"]["wt_1"])
    j_key = json.loads(r.text)
    assert j_key["key"].get("meta") == meta


def test_UpdateMetaEmptyKey():
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    meta[0]["key"] = ""
    r = wcli.updatekeymetadata(
        context["walletsPubKeys"]["wt_1"], conftest.good_pass, meta
    )
    assert r.status_code == 200
    assert r.text == '{"success":true}'
    r = wcli.getkey(context["walletsPubKeys"]["wt_1"])
    j_key = json.loads(r.text)
    assert j_key["key"].get("meta") == meta


def test_UpdateMetaLargeKey():
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    meta[0]["key"] = await conftest.stringRand(10000)
    r = wcli.updatekeymetadata(
        context["walletsPubKeys"]["wt_1"], conftest.good_pass, meta
    )
    assert r.status_code == 200
    assert r.text == '{"success":true}'
    r = wcli.getkey(context["walletsPubKeys"]["wt_1"])
    j_key = json.loads(r.text)
    assert j_key["key"].get("meta") == meta


def test_UpdateMetaLargeVal():
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    meta = Wallet.random_metadata()
    meta[0]["value"] = await conftest.stringRand(10000)
    r = wcli.updatekeymetadata(
        context["walletsPubKeys"]["wt_1"], conftest.good_pass, meta
    )
    assert r.status_code == 200
    assert r.text == '{"success":true}'
    r = wcli.getkey(context["walletsPubKeys"]["wt_1"])
    j_key = json.loads(r.text)
    assert j_key["key"].get("meta") == meta


def test_Logout_SignTnx(PrepSub_Market_Order):
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    wcli.logout()
    response = PrepSub_Market_Order(context["MrktID_Enacted"])
    with pytest.raises(Exception) as e_info:
        try:

            wcli.signtx(
                base64.b64encode(response.blob).decode("ascii"),
                context["walletsPubKeys"]["wt_1"],
            )
        except Exception as e:
            raise e
    assert "not logged in" in str(e_info.value)


def test_MetaUpdtFail_SignTnx(PrepSub_Market_Order):
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    response = PrepSub_Market_Order(context["MrktID_Enacted"])
    meta = Wallet.random_metadata()
    r = wcli.updatekeymetadata(context["walletsPubKeys"]["wt_1"], conftest.bad_pass, meta)
    assert r.status_code == 403
    r = wcli.signtx(
        base64.b64encode(response.blob).decode("ascii"), context["walletsPubKeys"]["wt_1"]
    )
    assert r.status_code == 200


def test_SignTnxNotLoggedIn(PrepSub_Market_Order):
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    wcli.login("wt_1", conftest.good_pass)
    response = PrepSub_Market_Order(context["MrktID_Enacted"])
    r = wcli.signtx(
        base64.b64encode(response.blob).decode("ascii"), context["walletsPubKeys"]["wt_2"]
    )
    assert r.status_code == 403
    assert r.text == '{"error":"public key does not exist","details":null}'


def test_TaintKey_SignTnx(PrepSub_Market_Order):
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    wcli.taintkey(context["walletsPubKeys"]["wt_1"], conftest.good_pass)
    response = PrepSub_Market_Order(context["MrktID_Enacted"])
    r = wcli.signtx(
        base64.b64encode(response.blob).decode("ascii"), context["walletsPubKeys"]["wt_1"]
    )
    assert r.status_code == 403
    assert r.text == '{"error":"public key is tainted","details":null}'


def test_MetaUpdtTaintKey_SignTnx(grpc_stub_trd, PrepSub_Market_Order):
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    wcli.taintkey(context["walletsPubKeys"]["wt_1"], conftest.good_pass)
    response = PrepSub_Market_Order(context["MrktID_Enacted"])
    meta = Wallet.random_metadata()
    wcli.updatekeymetadata(context["walletsPubKeys"]["wt_1"], conftest.good_pass, meta)
    r = wcli.getkey(context["walletsPubKeys"]["wt_1"])
    j_key = json.loads(r.text)
    assert j_key["key"].get("meta") == meta
    r = wcli.signtx(
        base64.b64encode(response.blob).decode("ascii"), context["walletsPubKeys"]["wt_1"]
    )
    assert r.status_code == 403
    assert r.text == '{"error":"public key is tainted","details":null}'


def test_SignTnxNoData(grpc_stub_trd, PrepSub_Market_Order):
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    wcli.login("wt_2", conftest.good_pass)
    response = PrepSub_Market_Order(context["MrktID_Enacted"])
    resp = wcli.signtx(
        base64.b64encode(response.blob).decode("ascii"), context["walletsPubKeys"]["wt_2"]
    )
    if "signedTx" in resp.json():
        print(resp.json()["signedTx"])
        req = trd.SubmitTransactionRequest(
            tx=vega.SignedBundle(
                tx=None, sig=vega.Signature(sig=None, algo=None, version=None)
            )
        )
        with pytest.raises(Exception) as e_info:
            try:

                grpc_stub_trd.SubmitTransaction(req)
            except Exception as e:
                raise e
        assert "error" in str(e_info.value)
    else:
        assert False, resp.json()


def test_SignTnxPubSigReverse(grpc_stub_trd, PrepSub_Market_Order):
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    wcli.login("wt_2", conftest.good_pass)
    response = PrepSub_Market_Order(context["MrktID_Enacted"])
    resp = wcli.signtx(
        base64.b64encode(response.blob).decode("ascii"), context["walletsPubKeys"]["wt_2"]
    )
    if "signedTx" in resp.json():
        signed_tnx = resp.json()["signedTx"]
        req = trd.SubmitTransactionRequest(
            tx=vega.SignedBundle(
                tx=base64.b64decode(signed_tnx["sig"].get("sig")),
                sig=vega.Signature(
                    sig=base64.b64decode(signed_tnx["tx"]),
                    algo=signed_tnx["sig"].get("algo"),
                    version=signed_tnx["sig"].get("version"),
                ),
            )
        )
        with pytest.raises(Exception) as e_info:
            try:

                grpc_stub_trd.SubmitTransaction(req)
            except Exception as e:
                raise e
        assert "error" in str(e_info.value)
    else:
        assert False, resp.json()


def test_SignTnxInvalidPass(wallet_sign_tx, PrepSub_Market_Order, grpc_stub_trd):
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    wcli.login("wt_1", conftest.good_pass)
    response = PrepSub_Market_Order(context["MrktID_Enacted"])
    r = wallet_sign_tx(
        "wt_1",
        conftest.bad_pass,
        base64.b64encode(response.blob).decode("ascii"),
        context["walletsPubKeys"]["wt_1"],
    )

    assert r == '{"error":"wallet does not exist","details":null}'


def test_SignNoTnx(wallet_sign_tx, PrepSub_Market_Order, grpc_stub_trd):
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    wcli.login("wt_1", conftest.good_pass)
    PrepSub_Market_Order(context["MrktID_Enacted"])
    r = wallet_sign_tx("wt_1", conftest.good_pass, "", context["walletsPubKeys"]["wt_1"])
    assert r == '{"error":"missing tx field","details":null}'


def test_SignNoPubKey(wallet_sign_tx, PrepSub_Market_Order, grpc_stub_trd):
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    wcli.login("wt_1", conftest.good_pass)
    response = PrepSub_Market_Order(context["MrktID_Enacted"])
    r = wallet_sign_tx(
        "wt_1", conftest.good_pass, base64.b64encode(response.blob).decode("ascii"), ""
    )
    assert r == '{"error":"missing pubKey field","details":null}'


def test_SignTnxDifferentMarket(wallet_sign_tx, PrepSub_Market_Order, grpc_stub_trd):
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    wcli.login("wt_2", conftest.good_pass)
    response = PrepSub_Market_Order(context["MrktID_Enacted"])

    dec_blob = bytes(
        response.blob.replace(
            b"VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67", b"RTJVFCMFZZQQLLYVSXTWEN62P6AH6OCN"
        )
    )
    resp = wallet_sign_tx(
        "wt_2",
        conftest.good_pass,
        base64.b64encode(dec_blob).decode("ascii"),
        context["walletsPubKeys"]["wt_2"],
    )
    req = trd.SubmitTransactionRequest(
        tx=vega.SignedBundle(
            tx=base64.b64decode(resp["tx"]),
            sig=vega.Signature(
                sig=base64.b64decode(resp["sig"].get("sig")),
                algo=resp["sig"].get("algo"),
                version=resp["sig"].get("version"),
            ),
        )
    )

    resp = grpc_stub_trd.SubmitTransaction(req)
    js = json.loads(MessageToJson(resp, including_default_value_fields=True))
    assert js.get("success")


def test_SignTnxTaintKeySubmit(
    grpc_stub_trd, PrepSub_Market_Order, DepositAsset, GenNewWalletKey
):
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    wcli.login("wt_1", conftest.good_pass)
    response = PrepSub_Market_Order(context["MrktID_Enacted"])
    new_key = wcli.getkey(context["walletsPubKeys"]["wt_1"])
    if new_key.json()["key"].get("tainted"):
        newpubKey = GenNewWalletKey("wt_1")
        DepositAsset(
            partyId="wt_1",
            pubKey=newpubKey,
            assetId=context["AssetID_Enacted"],
            amount=1000000,
        )
    resp = wcli.signtx(
        base64.b64encode(response.blob).decode("ascii"), context["walletsPubKeys"]["wt_1"]
    )
    if "signedTx" in resp.json():
        signed_tnx = resp.json()["signedTx"]
        wcli.taintkey(context["walletsPubKeys"]["wt_1"], conftest.good_pass)
        req = trd.SubmitTransactionRequest(
            tx=vega.SignedBundle(
                tx=base64.b64decode(signed_tnx["tx"]),
                sig=vega.Signature(
                    sig=base64.b64decode(signed_tnx["sig"].get("sig")),
                    algo=signed_tnx["sig"].get("algo"),
                    version=signed_tnx["sig"].get("version"),
                ),
            )
        )
        resp = grpc_stub_trd.SubmitTransaction(req)
        js = json.loads(MessageToJson(resp, including_default_value_fields=True))
        assert js.get("success")
    else:
        assert False, resp.json()


def test_CancelOrderTaintedKey(
    grpc_stub_trd,
    Limit_Order_Submit,
    CheckOrderOnStream,
    DepositAsset,
    GetPartyAccountBal,
    GenNewWalletKey,
):
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    wcli.login("wt_1", conftest.good_pass)
    new_key = wcli.getkey(context["walletsPubKeys"]["wt_1"])
    if new_key.json()["key"].get("tainted"):
        newpubKey = GenNewWalletKey("wt_1")
        print("New pubKey: ", newpubKey)
        DepositAsset(
            partyId="wt_1",
            pubKey=newpubKey,
            assetId=context["AssetID_Enacted"],
            amount=10000000,
        )
    assert GetPartyAccountBal("wt_1", "General", context["AssetID_Enacted"]) is not None
    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader="wt_1",
        tforce="GTC",
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader="wt_1",
        size=19,
        price=25,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    wcli.taintkey(context["walletsPubKeys"]["wt_1"], conftest.good_pass)
    request = trd.PrepareCancelOrderRequest(
        cancellation=cmd.OrderCancellation(
            market_id=context["MrktID_Enacted"], order_id=ordId
        )
    )
    response = grpc_stub_trd.PrepareCancelOrder(request)
    r = wcli.signtx(
        base64.b64encode(response.blob).decode("ascii"), context["walletsPubKeys"]["wt_1"]
    )
    assert r.status_code == 403
    assert r.text == '{"error":"public key is tainted","details":null}'


def test_SignTnxTrimTnxLength(wallet_sign_tx, PrepSub_Market_Order, grpc_stub_trd):
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    wcli.login("wt_1", conftest.good_pass)
    response = PrepSub_Market_Order(context["MrktID_Enacted"])
    blob_str = base64.b64encode(response.blob).decode("ascii")
    blob_str = blob_str[5:]
    r = wallet_sign_tx(
        "wt_1", conftest.good_pass, blob_str, context["walletsPubKeys"]["wt_1"]
    )
    assert '"illegal base64 data at input byte' in r


def test_SignTnxTAddTnxLength(wallet_sign_tx, PrepSub_Market_Order, grpc_stub_trd):
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    wcli.login("wt_1", conftest.good_pass)
    response = PrepSub_Market_Order(context["MrktID_Enacted"])
    blob_str = base64.b64encode(response.blob).decode("ascii")
    blob_str = blob_str + await conftest.stringRand(10)
    r = wallet_sign_tx(
        "wt_1", conftest.good_pass, blob_str, context["walletsPubKeys"]["wt_1"]
    )
    assert '"illegal base64 data at input byte' in r


@pytest.mark.skip(reason="Not applicable after changes to wallet in Core 0.23")
def test_SignTnxBuffOverflow(wallet_sign_tx, PrepSub_Market_Order):
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    wcli.login("wt_1", conftest.good_pass)
    response = PrepSub_Market_Order(context["MrktID_Enacted"])
    blob_str = base64.b64encode(response.blob).decode("ascii")
    blob_str = await conftest.stringRand(1000) + blob_str
    r = wallet_sign_tx(
        "wt_1", conftest.good_pass, blob_str, context["walletsPubKeys"]["wt_1"]
    )
    assert '"illegal base64 data at input byte' in r


def test_ListKeys():
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login("wt_1", conftest.good_pass)
    assert r.status_code == 200
    keys = wcli.listkeys()
    assert keys.status_code == 200
    j_keys = json.loads(keys.text)
    check = False
    for i in range(0, len(j_keys["keys"])):
        if context["walletsPubKeys"]["wt_1"] == j_keys["keys"][i].get("pub"):
            check = True
            break
    assert check

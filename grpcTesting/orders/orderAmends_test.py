import base64
import pytest
from grpcTesting import conftest
from grpcTesting.modules.walletMod import walletsMod as Wallet
import time
import asyncio
from proto import vega
from proto.api import trading as trd
from concurrent.futures import ThreadPoolExecutor
from google.protobuf.json_format import MessageToJson
import json

_executor = ThreadPoolExecutor(20)

traders = []
for n in range(6):
    traders.append(conftest.stringRand(10))


def pytest_namespace():
    return {'AssetID_Enacted': None,
            'MrktID_Enacted': None,
            'ProposalID_Enacted': None,
            'Mfee': None,
            'Lfee': None,
            'Ifee': None
            }


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd.ObservePartyProposalsRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyProposals(
        pprop_sub_req, timeout=50)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyVotes(
        votes_sub_req, timeout=10)


def marginlevs_sub(market, pubKey, grpc_stub_trd_data):
    margins_sub_req = trd.MarginLevelsSubscribeRequest(
        marketID=market, partyID=pubKey)

    return grpc_stub_trd_data.MarginLevelsSubscribe(
        margins_sub_req, timeout=15)


traders = [traders[0], traders[1], traders[2],
           traders[3], traders[4], traders[5]]


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def createWallets_topUpAccounts(
        rp_logger, grpc_stub_trd_data, grpc_stub_trd,
        NewMarket_Proposal_Chain_Submission,
        wallet_create_auth,
        Vote_Proposal_Chain_Submission,
        Vote_Registered_Proposal, GenNewWalletKey,
        GetIdAssertProposal, DepositAsset,
        NewBuiltInAsset_Proposal_Chain_Submission,
        CheckFinalProposalState
):
    #  pytest.AssetID_Enacted = FindAssetId('VUSD')
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=1000)
        print(trader, "- ", pubKey)
        # ENACTED Asset
    ref = conftest.stringRand(15)
    print(ref)
    sym = 'GTK'
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)
    rp_logger.info("Step1. Propose New Builtin Asset - GTK")
    NewBuiltInAsset_Proposal_Chain_Submission(
        trader=traders[0],
        ref=ref,
        closeTimeOffSec=30,
        enactTimeOffSec=35,
        validTimeOffSec=20,
        name='George Token',
        sym=sym,
        totalSupply='100000000000',
        decimals=5,
        maxDeposit=100000000
    )

    prop_id = GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId=traders[0])

    vstrm = await asyncio.get_event_loop() \
        .run_in_executor(_executor,
                         party_votes_sub,
                         conftest.walletsPubKeys[traders[1]],
                         grpc_stub_trd_data)
    rp_logger.info("Step2. Vote Y on proposed Asset - GTK")
    assert Vote_Proposal_Chain_Submission(None,
                                          trader=traders[1],
                                          propID=prop_id,
                                          voteYN='Y')
    rp_logger.info("Step3. Vote another Y on proposed Asset - GTK")
    assert Vote_Registered_Proposal(vstrm,
                                    trader=traders[1],
                                    propID=prop_id,
                                    voteYN='Y')
    rp_logger.info("Step4. Check Asset Enacted after voting closed")
    asset_id = GetIdAssertProposal(stream=pprops,
                                   ref=ref,
                                   state='Enacted',
                                   partyId=traders[0])
    print(asset_id)
    pytest.AssetID_Enacted = asset_id

    # Enacted Market
    ref = conftest.stringRand(15)
    print(ref)
    NewMarket_Proposal_Chain_Submission(
        trader=traders[0],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=6,
        enactTimeOffSec=6,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.001,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=1.5,
        rmodp_mu=0, dec=5
    )
    prop_id = GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId=traders[0])

    vstrm = await asyncio.get_event_loop() \
        .run_in_executor(_executor,
                         party_votes_sub,
                         conftest.walletsPubKeys[traders[1]],
                         grpc_stub_trd_data)

    assert Vote_Proposal_Chain_Submission(None,
                                          trader=traders[2],
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader=traders[2],
                                    propID=prop_id,
                                    voteYN='Y')
    assert CheckFinalProposalState(ref=ref,
                                   state='Enacted',
                                   partyId=traders[0]) is not None
    pytest.MrktID_Enacted = prop_id
    pytest.ProposalID_Enacted = prop_id
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=10000000)
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(conftest.walletsPubKeys[trader])
        if exist_key.json()["key"].get('tainted'):
            newpubKey = GenNewWalletKey(trader)
            DepositAsset(partyId=trader,
                         pubKey=newpubKey,
                         assetId=pytest.AssetID_Enacted,
                         amount=100000000)
        print(trader, " - ", conftest.walletsPubKeys[trader])
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    traders.append(ruser)
    print(ruser, ' - ', pubKey)

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=200000)
    traders.append(ruser)


def test_AmendMarketOrderFail(CheckOrderOnStream,
                              Market_Order_Submit,
                              Amend_Order,
                              Get_Order_ById,
                              Verify_Order):
    """
    Trader has submitted Market Order.
    Trader attempts to Amend the order and it fails.
    Order remains the same.
    """
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=15,
                                  side='Buy',
                                  trader=traders[1],
                                  tforce='IOC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                ordRef=ord_ref, size=15,
                                status='Stopped',
                                tforce='IOC',
                                ordtype='Market'
                                )
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[6],
                orderId=ord_id,
                sizeDelta=10,
                price=5)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='15',
                 price='0',
                 remaining='15',
                 tif='IOC',
                 status='Stopped',
                 side='Buy',
                 kind='Market')


@pytest.mark.parametrize("param_req", [60,
                                       90])
def test_AmendSubExpireTimeGTTOrder(CheckOrderOnStream,
                                    Limit_Order_Submit,
                                    Amend_Order,
                                    Get_Order_ById,
                                    AddSubVegaTime,
                                    Verify_Order,
                                    param_req):
    """
    Submit Limit GTT order.
    Amend expiresAt field.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=30, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    newExpireTime = AddSubVegaTime(param_req)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce='GTT',
                expireInSecs=newExpireTime)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=30,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              expiresAt=newExpireTime,
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='10',
                 price='30',
                 remaining='10',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='Limit')


def test_AmendPastExpireNoTIFGTTOrder(CheckOrderOnStream,
                                      Limit_Order_Submit,
                                      Amend_Order, AddSubVegaTime,
                                      Get_Order_ById,
                                      Verify_Order
                                      ):
    """
    Amends a GTT order setting the expiresAt to current
    time - 3 seconds:
    Result: Order Status will be set to Expired
    """

    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=600)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=30, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    time.sleep(8)
    expireAt = AddSubVegaTime(-5)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=30,
                              status='Expired',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='2',
                              ) is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='10',
                 price='30',
                 remaining='10',
                 tif='GTT',
                 status='Expired',
                 side='Sell',
                 kind='Limit')


def test_AmendPriceGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                            Amend_Order,
                            Get_Order_ById,
                            Verify_Order):
    """
    Trader submits Buy GTC order.
    The order's price is being amended.
    Result: Order has a new Price
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=21,
                                price=22, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=20
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=21,
                              price=20, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='21',
                 price='20',
                 remaining='21',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')


def test_AmendSizeIncreaseGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                   Amend_Order,
                                   Get_Order_ById,
                                   Verify_Order):
    """
    Trader submits Buy GTC order.
    Trader amends order by increasing its size.
    Result: Order has a new bigger Size
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=21,
                                price=22, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                sizeDelta=5)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=26,
                              price=22, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='26',
                 price='22',
                 remaining='26',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')


def test_AmendSizeReduceGTCOrder(CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 Amend_Order,
                                 Get_Order_ById,
                                 Verify_Order):
    """
    Trader submits Buy GTC order.
    Trader amends order by decreasing its size.
    Result: Order has a new smaller Size
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=10,
                                price=30, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                timeInForce='GTC',
                sizeDelta=-5)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=5,
                              price=30, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='5',
                 price='30',
                 remaining='5',
                 tif='GTC',
                 status='Active',
                 side='Sell',
                 kind='Limit')


def test_AmendInvSizeGTCOrder(CheckOrderOnStream,
                              Limit_Order_Submit,
                              Amend_Order,
                              Get_Order_ById,
                              Verify_Order):
    """
    Trader submits Buy GTC order.
    Trader amends order by decreasing its size
    below the original size.
    Result: Order is Cancelled
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=10,
                                price=30, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                timeInForce='GTC',
                sizeDelta=-15)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=10,
                              price=30, status='Cancelled',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='1') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='10',
                 price='30',
                 remaining='10',
                 tif='GTC',
                 status='Cancelled',
                 side='Sell',
                 kind='Limit')


def test_AmendSizeToZeroGTCOrder(CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 Amend_Order,
                                 Get_Order_ById,
                                 Verify_Order):
    """
    Trader submits Buy GTC order.
    Trader amends order by decreasing its size to 0.
    Result: Order is Cancelled
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=10,
                                price=30, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=30,
                timeInForce='GTC',
                sizeDelta=-10)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=10,
                              price=30, status='Cancelled',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='1') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='10',
                 price='30',
                 remaining='10',
                 tif='GTC',
                 status='Cancelled',
                 side='Sell',
                 kind='Limit')


def test_AmendTraderGTCOrder(CheckOrderOnStream,
                             Limit_Order_Submit,
                             Amend_Order,
                             Get_Order_ById,
                             Verify_Order):
    """
    Trader submits Sell GTC order.
    Different Trader tries to amends order price.
    Result: Order is not amended
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=10,
                                price=30, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=31)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='10',
                 price='30',
                 remaining='10',
                 tif='GTC',
                 status='Active',
                 side='Sell',
                 kind='Limit')


def test_AmendGTCToGTTOrder(CheckOrderOnStream,
                            Limit_Order_Submit,
                            AddSubVegaTime, Amend_Order,
                            Get_Order_ById,
                            Verify_Order):
    """
    Trader submits Sell GTC order.
    Trader amends order to GTT.
    Result: Order becomes GTT order
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=10,
                                price=30, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    expireAt = AddSubVegaTime(60)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                timeInForce='GTT',
                expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=10,
                              price=30,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='10',
                 price='30',
                 remaining='10',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='Limit')


def test_AmendPriceDifferentPubKey(CheckOrderOnStream,
                                   Limit_Order_Submit,
                                   Amend_Order,
                                   GenNewWalletKey,
                                   Get_Order_ById,
                                   DepositAsset,
                                   Verify_Order):
    """
    Trader submits Limit GTC order.
    Trader generates new key and add funds.
    Attempt to amend GTC order fails.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=21,
                                price=22, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    pubkey = conftest.walletsPubKeys[traders[0]]
    newpubKey = GenNewWalletKey(traders[0], )
    DepositAsset(partyId=traders[0],
                 pubKey=newpubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=30)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=pubkey,
                 size='21',
                 price='22',
                 remaining='21',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')


def test_AmendPriceTaintedKey(CheckOrderOnStream,
                              Limit_Order_Submit,
                              grpc_stub_trd,
                              Get_Order_ById):
    """
    After submitting an order,
    the trader's public key is tainted.
    Trader attempts to amend the order
    and fails.
    """
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    wcli.login(traders[0], conftest.good_pass)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=21,
                                price=22,
                                status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    assert isinstance(ord_id, str)
    wcli.taintkey(conftest.walletsPubKeys[traders[0]],
                  conftest.good_pass)
    request = trd.AmendOrderRequest(
        amendment=vega.OrderAmendment(
            partyID=conftest.walletsPubKeys[traders[0]],
            marketID=pytest.MrktID_Enacted,
            orderID=ord_id))
    request.amendment.price.value = 15
    response = grpc_stub_trd.PrepareAmendOrder(request)
    r = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                    conftest.walletsPubKeys[traders[0]])
    assert r.status_code == 403
    assert r.text == '{"error":"public key is tainted"}'
    # response = Get_Order_ById(ord_id)
    # print(response)


def test_AmendGTCMarginCheckFail(CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 Amend_Order,
                                 Get_Order_ById,
                                 Verify_Order):
    """
    Limit GTC order is submitted.
    User amends order with new price and size that causes
    margin check to fail.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=5,
                                   price=10,
                                   side='Buy',
                                   trader=traders[6],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[6],
                                size=5,
                                price=10, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[6],
                orderId=ord_id,
                sizeDelta=800000,
                price=500000)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[6],
                 size='5',
                 price='10',
                 remaining='5',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')


# Can fail due to bug: https://github.com/vegaprotocol/vega/issues/1811

def test_AmendPastExpireTIFGTTOrder(CheckOrderOnStream,
                                    Limit_Order_Submit,
                                    AddSubVegaTime, Amend_Order,
                                    Get_Order_ById,
                                    Verify_Order):
    """
    Amends a GTT order setting the expiresAt to current
    time - 60 seconds and setting the TiF to GTT during
    the amend request:
    Result: Order Status will be set to Expired
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=40000,
                                   side='Sell',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=600)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=40000, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    time.sleep(10)
    expireAt = AddSubVegaTime(-7)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce='GTT',
                expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=40000,
                              status='Expired',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='2'
                              )
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='10',
                 price='40000',
                 remaining='10',
                 tif='GTT',
                 status='Expired',
                 side='Sell',
                 kind='Limit',
                 version='2')


def test_AmendOrderGTT_ToGTC(CheckOrderOnStream,
                             Limit_Order_Submit,
                             Amend_Order,
                             Get_Order_ById,
                             Verify_Order):
    """
    Amends a GTT order setting it TiF to GTC:
    Result: Order Status will be set to GTC
    """
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=10,
                                 price=40,
                                 side='Sell',
                                 trader=traders[1],
                                 expireInSecs=600,
                                 tforce='GTT')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=40,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
    time.sleep(5)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=40,
                              status='Active',
                              ordRef=ord_ref,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='10',
                 price='40',
                 remaining='10',
                 tif='GTC',
                 status='Active',
                 side='Sell',
                 kind='Limit',
                 version='2')


def test_AmendGTCToGTTExpireOrder(CheckOrderOnStream,
                                  Limit_Order_Submit,
                                  AddSubVegaTime, Amend_Order,
                                  Get_Order_ById,
                                  Verify_Order):
    """
    Trader submits a GTC order.
    Trader updates order to a GTT and expiresAt in the past.
    Order is Expired.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=45,
                                   side='Sell',
                                   trader=traders[1],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=45, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    time.sleep(5)
    expireAt = AddSubVegaTime(-3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce='GTT',
                expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=45,
                              status='Expired',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='10',
                 price='45',
                 remaining='10',
                 tif='GTT',
                 status='Expired',
                 side='Sell',
                 kind='Limit',
                 version='2')


def test_AmendSizeGTTOrder(CheckOrderOnStream,
                           Limit_Order_Submit,
                           Amend_Order,
                           Get_Order_ById,
                           Verify_Order):
    """
    Original GTT order has been submitted.
    sizeDelta has been modified.
    """
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=10,
                                 price=50,
                                 side='Sell',
                                 trader=traders[1],
                                 expireInSecs=600,
                                 tforce='GTT')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=50,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce='Unspecified',
                sizeDelta=-9)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=1,
                              price=50,
                              status='Active',
                              ordRef=ord_ref,
                              tforce='GTT',
                              remaining=1,
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='1',
                 price='50',
                 remaining='1',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='Limit',
                 version='2')


def test_AmendGTTOrderToZero(CheckOrderOnStream,
                             Limit_Order_Submit,
                             Amend_Order,
                             Get_Order_ById,
                             Verify_Order):
    """
    Amend GTT order size to 0.
    Order is Cancelled.
    """
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=10,
                                 price=55,
                                 side='Sell',
                                 trader=traders[1],
                                 expireInSecs=600,
                                 tforce='GTT')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=55,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce='Unspecified',
                sizeDelta=-10)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=55,
                              status='Cancelled',
                              ordRef=ord_ref,
                              tforce='GTT',
                              remaining=10,
                              ordtype='Limit',
                              amendVer='1') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='10',
                 price='55',
                 remaining='10',
                 tif='GTT',
                 status='Cancelled',
                 side='Sell',
                 kind='Limit',
                 version='1')


def test_AmendPriceThenSizeGTTOrder(CheckOrderOnStream,
                                    Limit_Order_Submit,
                                    Amend_Order,
                                    Get_Order_ById,
                                    Verify_Order):
    """
    Submit Limit GTT order.
    Amend order price as first amend.
    Amend order size as the second amend.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=60,
                                   side='Sell',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=60, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=61,
                timeInForce='Unspecified'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=61,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='2') is not None

    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                sizeDelta=10,
                timeInForce='Unspecified'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=20,
                              price=61,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='3') is not None
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='20',
                 price='61',
                 remaining='20',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='Limit',
                 version='3')


def test_AmendBothPriceSizeGTTOrder(CheckOrderOnStream,
                                    Limit_Order_Submit,
                                    Amend_Order,
                                    Get_Order_ById,
                                    Verify_Order):
    """
    Submit Limit GTT order.
    Amend order price and sizeDelta.
    Amend order size as the second amend.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=62,
                                   side='Sell',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=62, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=62,
                sizeDelta=-5,
                timeInForce='Unspecified'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=5,
                              price=62,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='5',
                 price='62',
                 remaining='5',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='Limit',
                 version='2')


def test_AmendFilledGTTOrder(CheckOrderOnStream,
                             Limit_Order_Submit,
                             Amend_Order,
                             Get_Order_ById,
                             Verify_Order):
    """
    Submit Limit GTT order.
    Order gets Filled immediately.
    Amend order price.
    Amend order fails.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=1,
                                   price=50,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTT',
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[3],
                                size=1,
                                price=50, status='Filled',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit',
                                amendVer='1')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[3],
                orderId=ord_id,
                sizeDelta=2,
                timeInForce='Unspecified'
                )
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[3],
                 size='1',
                 price='50',
                 remaining='0',
                 tif='GTT',
                 status='Filled',
                 side='Buy',
                 kind='Limit',
                 version='1')


def test_AmendFilledGTC(CheckOrderOnStream,
                        Limit_Order_Submit,
                        Market_Order_Submit,
                        Amend_Order,
                        Get_Order_ById,
                        Verify_Order):
    """
    Limit GTC order is submitted.
    Order is immediately Filled.
    User attempts to amend order
    and it fails.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=5,
                                   price=62,
                                   side='Buy',
                                   trader=traders[2],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[2],
                                size=5,
                                price=62, status='Filled',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit',
                                amendVer='1')
    Market_Order_Submit(market=pytest.MrktID_Enacted,
                        size=5,
                        side='Sell',
                        trader=traders[1],
                        tforce='IOC')

    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[2],
                orderId=ord_id,
                sizeDelta=2)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[2],
                 size='5',
                 price='62',
                 remaining='0',
                 tif='GTC',
                 status='Filled',
                 side='Buy',
                 kind='Limit')


def test_AmendCancelledGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                Amend_Order,
                                Get_Order_ById,
                                Verify_Order,
                                Cancel_Order):
    """
    Trader submits Buy GTC order.
    Trader Cancels the order.
    Trader tries to amend the size delta of the order.
    Result: Order is not amended and stays as is.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader=traders[2],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[2],
                                size=21,
                                price=22, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Cancel_Order(
        market=pytest.MrktID_Enacted, trader=traders[2], orderId=ord_id)
    time.sleep(4)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[2],
                orderId=ord_id,
                price=22,
                sizeDelta=5)
    time.sleep(5)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[2],
                 size='21',
                 price='22',
                 remaining='21',
                 tif='GTC',
                 status='Cancelled',
                 side='Buy',
                 kind='Limit')


def test_AmendCancelledGTTOrder(CheckOrderOnStream,
                                Limit_Order_Submit,
                                Amend_Order,
                                Get_Order_ById,
                                Verify_Order,
                                Cancel_Order,
                                GetMarkPrice):
    """
    User submits GTT order.
    User Cancels the order.
    User attempts to Amend the order and fails.
    """
    mprice = GetMarkPrice(pytest.MrktID_Enacted)
    print(mprice)
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=200,
                                 price=20,
                                 side='Buy',
                                 trader=traders[1],
                                 expireInSecs=600,
                                 tforce='GTT')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=200,
                                price=20,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[1], orderId=ord_id)
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce='Unspecified',
                sizeDelta=-9)
    time.sleep(5)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='200',
                 price='20',
                 remaining='200',
                 tif='GTT',
                 status='Cancelled',
                 side='Buy',
                 kind='Limit',
                 version='1')


def test_AmendGTT_GTC_PriceSize(CheckOrderOnStream,
                                Limit_Order_Submit,
                                Amend_Order,
                                Get_Order_ById,
                                AddSubVegaTime,
                                Verify_Order):
    """
    Submit Limit GTT order.
    Amend all available fields
    at once (sizeDelta,price,TiF).
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=10,
                                   side='Buy',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=10, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=11,
                sizeDelta=5,
                timeInForce='GTC'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=15,
                              price=11,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='15',
                 price='11',
                 remaining='15',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit',
                 version='2')


def test_AmendMultipleTimes(CheckOrderOnStream,
                            Limit_Order_Submit,
                            Amend_Order,
                            Get_Order_ById,
                            AddSubVegaTime,
                            GetMarkPrice,
                            OrderVersions_ById):
    """
    Submit Limit GTT order.
    Amend order price and sizeDelta.
    Amend order size as the second amend.
    """
    mprice = GetMarkPrice(pytest.MrktID_Enacted)
    print(mprice)
    newPrice = int(mprice) + int('1'.ljust(len(mprice), '0'))
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=newPrice,
                                   side='Sell',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=newPrice, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=newPrice,
                sizeDelta=-5,
                timeInForce='Unspecified'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=5,
                              price=newPrice,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='2') is not None

    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=newPrice,
                sizeDelta=5,
                timeInForce='Unspecified'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=newPrice,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='3') is not None
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=newPrice,
                sizeDelta=5,
                timeInForce='Unspecified'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=15,
                              price=newPrice,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='4') is not None
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce='GTC'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=15,
                              price=newPrice,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='5') is not None
    assert len(OrderVersions_ById(ord_id)['orders']) == 5


# @pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1869")

def test_AmendPricePartiallyFilledGTCOrder(CheckOrderOnStream,
                                           Limit_Order_Submit,
                                           Market_Order_Submit,
                                           Get_Order_ById,
                                           Amend_Order,
                                           Verify_Order,
                                           GetMarkPrice,
                                           grpc_stub_trd_data):
    """
    Limit GTC order has been submitted.
    Order is PartiallyFilled by a Limit Order.
    User amends the price of the PartiallyFilled
    order. Order is successfully amended.
    """
    request = trd.MarketDepthRequest(marketID=pytest.MrktID_Enacted,
                                     )
    response = grpc_stub_trd_data.MarketDepth(request)
    jsons = json.loads(
        MessageToJson(response, including_default_value_fields=True))
    print(jsons)
    mprice = GetMarkPrice(pytest.MrktID_Enacted)
    print(mprice)
    oprice = int(mprice) - 5
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=15,
                                 price=oprice,
                                 side='Buy',
                                 trader=traders[4],
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[4],
                                size=15,
                                price=oprice,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=95,
                       price=oprice,
                       side='Sell',
                       trader=traders[5],
                       tforce='GTC')
    # time.sleep(3)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[4],
                              size=15,
                              price=oprice,
                              status='Active',
                              remaining=4,
                              ordRef=ord_ref,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[4],
                orderId=ord_id,
                price=oprice + 2
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[4],
                              size=15,
                              price=oprice + 2,
                              status='Active',
                              remaining=4,
                              ordRef=ord_ref,
                              tforce='GTC',
                              ordtype='Limit')
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[4],
                 size='15',
                 price=str(oprice + 2),
                 remaining='4',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')


# @pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1766")

@pytest.mark.asyncio
async def test_AmendGTTMarginCheckFail(grpc_stub_trd_data,
                                       CheckOrderOnStream,
                                       Limit_Order_Submit,
                                       Amend_Order,
                                       Get_Order_ById,
                                       Verify_Order,
                                       CheckSubMarginLevels,
                                       GetMarkPrice):
    """
    Limit GTT order is submitted.
    User amends order with new price and size that causes
    margin check to fail.
    """
    mprice = GetMarkPrice(pytest.MrktID_Enacted)
    print(mprice)
    mlevs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        marginlevs_sub,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[7]],
                        grpc_stub_trd_data)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=2,
                                   price=10,
                                   side='Buy',
                                   trader=traders[7],
                                   tforce='GTT',
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[7],
                                size=2,
                                price=10, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    CheckSubMarginLevels(mlevs, asset=pytest.AssetID_Enacted, maintMargin=2,
                         initMargin=2, searchLev=2, collRelLev=2)

    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[7],
                orderId=ord_id,
                sizeDelta=1500000,
                price=5000)
    # CheckSubMarginLevels(mlevs, asset='VUSD', maintMargin=48951,
    #                     initMargin=58741, searchLev=53846, collRelLev=68531)
    time.sleep(5)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[7],
                 size='2',
                 price='10',
                 remaining='2',
                 tif='GTT',
                 status='Active',
                 side='Buy',
                 kind='Limit')


def test_AmendGTC_GTTAllFields(CheckOrderOnStream,
                               Limit_Order_Submit,
                               AddSubVegaTime, Amend_Order,
                               Get_Order_ById,
                               Verify_Order,
                               grpc_stub_trd_data):
    """
    Trader submits a GTC order.
    Trader updates order to a GTT with price,sizeDelta,
    expiresAt in the past.
    Order is Amended.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=25,
                                   side='Buy',
                                   trader=traders[1],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=25, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    time.sleep(5)
    expireAt = AddSubVegaTime(120)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=15,
                timeInForce='GTT',
                sizeDelta=-5,
                expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=5,
                              price=15,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='5',
                 price='15',
                 remaining='5',
                 tif='GTT',
                 status='Active',
                 side='Buy',
                 kind='Limit')


orders_batch_1 = [[2, 40, 'Sell', traders[3], 'GTC'],
                  [6, 2, 'Buy', traders[1], 'GTC'],
                  [2, 41, 'Sell', traders[2], 'GTC'],
                  [8, 4, 'Buy', traders[3], 'GTC'],
                  [6, 40, 'Sell', traders[5], 'GTC'],
                  [4, 2, 'Buy', traders[1], 'GTC'],
                  [3, 40, 'Sell', traders[5], 'GTC'],
                  [1, 3, 'Buy', traders[2], 'GTC']
                  ]


def test_AmendMultiGTCtoGTT(Limit_Order_Submit,
                            AddSubVegaTime, Amend_Order,
                            CheckOrderOnStream,
                            Get_Order_ById,
                            Verify_Order):
    """
    Amends multiple GTC orders to GTT
    """
    order_batch = orders_batch_1
    expireAt = AddSubVegaTime(120)
    for i in range(len(order_batch)):
        ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                       size=order_batch[i][0],
                                       price=order_batch[i][1],
                                       side=order_batch[i][2],
                                       trader=order_batch[i][3],
                                       tforce=order_batch[i][4])
        print(ord_ref_1)
        ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                    trader=order_batch[i][3],
                                    size=order_batch[i][0],
                                    price=order_batch[i][1],
                                    status='Active',
                                    ordRef=ord_ref_1,
                                    tforce=order_batch[i][4],
                                    ordtype='Limit')
        Amend_Order(market=pytest.MrktID_Enacted,
                    trader=order_batch[i][3],
                    orderId=ord_id,
                    sizeDelta=2,
                    timeInForce='GTT',
                    expireInSecs=expireAt
                    )
        time.sleep(5)
        order = Get_Order_ById(ord_id)
        Verify_Order(order, id=ord_id,
                     marketId=pytest.MrktID_Enacted,
                     partyId=order_batch[i][3],
                     size=str(order_batch[i][0] + 2),
                     price=str(order_batch[i][1]),
                     remaining=str(order_batch[i][0] + 2),
                     tif='GTT',
                     status='Active',
                     side=order_batch[i][2],
                     kind='Limit')


def test_AmendGTT_to_GFA(CheckOrderOnStream,
                         Limit_Order_Submit,
                         Amend_Order,
                         Get_Order_ById,
                         Verify_Order):
    """
    Original GTT order has been submitted.
    Order cannot be modified with invalid TiF - GFA
    as market trading period is not in Auction.
    """
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=10,
                                 price=50,
                                 side='Sell',
                                 trader=traders[1],
                                 expireInSecs=600,
                                 tforce='GTT')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=50,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
    time.sleep(2)
    # expireAt = AddSubVegaTime(60)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                sizeDelta=-5,
                timeInForce='GFA'
                # expireInSecs=expireAt
                )
    time.sleep(3)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='10',
                 price='50',
                 remaining='10',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='Limit',
                 version='1',
                 )


@pytest.mark.skip(reason="WIP")
def test_AmendGTT_to_GFN(CheckOrderOnStream,
                         Limit_Order_Submit,
                         AddSubVegaTime, Amend_Order,
                         Get_Order_ById,
                         Verify_Order):
    """
    Original GTT order cannot be amended to GFN.
    """
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=10,
                                 price=50,
                                 side='Sell',
                                 trader=traders[1],
                                 expireInSecs=600,
                                 tforce='GTT')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=50,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
    time.sleep(2)
    expireAt = AddSubVegaTime(60)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                sizeDelta=-5,
                timeInForce='GFN',
                expireInSecs=expireAt
                )
    # assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
    #                           trader=traders[1],
    #                           size=10,
    #                           price=50,
    #                           status='Active',
    #                           ordRef=ord_ref,
    #                           tforce='GFN',
    #                           ordtype='Limit',
    #                           expiresAt=expireAt,
    #                           amendVer='2') is not None
    time.sleep(3)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='10',
                 price='50',
                 remaining='10',
                 tif='GFN',
                 status='Active',
                 side='Sell',
                 kind='Limit',
                 version='2',
                 )


@pytest.mark.skip(reason="WIP")
def test_AmendPriceGTC_to_GFN(CheckOrderOnStream,
                              Limit_Order_Submit,
                              Amend_Order,
                              Get_Order_ById,
                              Verify_Order):
    """
    Trader submits a GTC order.
    The order is amended to a GFN order
    with a new price.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=21,
                                price=22, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=40,
                timeInForce='GFN'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=21,
                              price=40, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GFN',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='21',
                 price='40',
                 remaining='21',
                 tif='GFN',
                 status='Active',
                 side='Buy',
                 kind='Limit')

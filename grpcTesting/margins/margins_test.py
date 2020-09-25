import asyncio
import pytest
import time
from grpcTesting import conftest
from proto.api import trading as trd
from concurrent.futures import ThreadPoolExecutor
import json
from google.protobuf.json_format import MessageToJson

vt_req = trd.VegaTimeResponse()

_executor = ThreadPoolExecutor(20)


def pytest_namespace():
    return {'AssetID_Enacted': None,
            'MrktID_Enacted': None,
            'MrktID_1_Enacted': None,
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


def acct_sub(market, pubKey, asset, accttype, grpc_stub_trd_data):
    accounts_sub_req = trd.AccountsSubscribeRequest(
        marketID=market, partyID=pubKey, asset=asset)
    accounts_sub_req.type = conftest.accTypeDict.get(accttype)
    return grpc_stub_trd_data.AccountsSubscribe(
        accounts_sub_req, timeout=20)


def party_positions_sub(pubKey, grpc_stub_trd_data):
    ppos_req = trd.PositionsSubscribeRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.PositionsSubscribe(
        ppos_req, timeout=10)


def mdata_sub(marketId, grpc_stub_trd_data):
    mdata_sub_req = trd.MarketsDataSubscribeRequest(
        marketID=marketId)
    return grpc_stub_trd_data.MarketsDataSubscribe(
        mdata_sub_req, timeout=120)


traders = []
for n in range(9):
    traders.append(conftest.stringRand(10))

global mdstream


@pytest.mark.asyncio
@pytest.fixture(scope='module', autouse=True)
async def createWallets_topUpAccounts(
        rp_logger, grpc_stub_trd,
        GetIdAssertProposal, wallet_create_auth,
        NewBuiltInAsset_Proposal_Chain_Submission,
        grpc_stub_trd_data, DepositAsset,
        Vote_Proposal_Chain_Submission,
        CheckFinalProposalState,
        Vote_Registered_Proposal,
        NewMarket_Proposal_Chain_Submission):
    global mdstream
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

    # Enacted Market 1
    ref = conftest.stringRand(15)
    print(ref)
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys[traders[1]],
                        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        trader=traders[1],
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
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0, dec=5
    )
    prop_id = GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId=traders[1])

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
                                   partyId=traders[1]) is not None
    pytest.MrktID_1_Enacted = prop_id
    # pytest.ProposalID_Enacted = prop_id
    # pytest.AssetID_Enacted = FindAssetId('VUSD')
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        print(trader, ' - ', pubKey)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=10000000)
    mdstream = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        mdata_sub,
                        pytest.MrktID_Enacted,
                        grpc_stub_trd_data)


def test_NoMarginAcctsIfNoOrders(grpc_stub_trd_data):
    """
    Tests that the newly created accounts do not
    have Margin accounts if no orders.
    """
    for pubKey in conftest.walletsPubKeys:
        request = trd.PartyAccountsRequest(partyID=pubKey)
        response = grpc_stub_trd_data.PartyAccounts(request)
        if response:
            jsons = json.loads(
                MessageToJson(
                    response, including_default_value_fields=True))
            i = 0
            for i in range(0, len(jsons['accounts'])):
                print(jsons['accounts'])
                assert (jsons['accounts'][i]['owner'] == pubKey)
                assert ('asset' in jsons['accounts'][i])
                assert ('type' in jsons['accounts'][i])
                assert \
                    jsons['accounts'][i]['type'] != \
                    conftest.accTypeStrD.get('Margin'), \
                    "There should be no Margin account if no orders placed"
        else:
            assert False


def test_MarginLevels(grpc_stub_trd_data):
    """
    Tests that margin levels are empty for the
    newly created accounts if no orders.
    """
    for pubKey in conftest.walletsPubKeys:
        request = trd.MarginLevelsRequest(partyID=pubKey)
        response = grpc_stub_trd_data.MarginLevels(request)
        if response:
            jsons = json.loads(
                MessageToJson(
                    response, including_default_value_fields=True))
            assert (jsons['marginLevels'] == [])
        else:
            assert False


@pytest.mark.asyncio
async def test_ReleaseMarginOnZeroPosSubmit(
        wallet_create_auth, grpc_stub_trd_data,
        DepositAsset, CheckOrderOnStream,
        GetPartyPosition, Limit_Order_Submit,
        GetPartyAccountBal,
        GetSubStreamAcc):
    """
    Trader has position of +20.
    Trader Submits an order which trades and brings the
    position to 0.
    Margin acc balance should be 0.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    print(pubKey)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=1,
                                   price=1410000, side='Buy',
                                   trader=ruser,
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser, size=1,
                              price=1410000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit')
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=1,
                              price=1410000, side='Sell',
                              trader=traders[1],
                              tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=1,
                              price=1410000,
                              status='Filled',
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit')
    # time.sleep(2)
    # AssertMarkPrice(pytest.MrktID_Enacted, '25')
    # mlevs = await asyncio.get_event_loop(). \
    #     run_in_executor(_executor,
    #                     marginlevs_sub,
    #                     pytest.MrktID_Enacted,
    #                     conftest.walletsPubKeys[ruser],
    #                     grpc_stub_trd_data)
    #
    accs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        acct_sub,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[ruser],
                        pytest.AssetID_Enacted,
                        'Margin',
                        grpc_stub_trd_data)

    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=1,
                              side='Sell',
                              trader=ruser,
                              price=1410000,
                              tforce='GTC')
    CheckOrderOnStream(market=pytest.MrktID_Enacted,
                       trader=ruser,
                       ordRef=oref,
                       size=1,
                       status='Active',
                       tforce='GTC',
                       ordtype='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=1,
                       price=1410000, side='Buy',
                       trader=traders[1],
                       tforce='GTC')
    assert GetSubStreamAcc(accs, pytest.AssetID_Enacted, 'Margin', 0), \
        "Margin acc bal not set to 0"
    time.sleep(2)
    ov = GetPartyPosition(trader=ruser, posFld='openVolume')
    print(ov)
    # CheckSubMarginLevels(mlevs, asset=pytest.AssetID_Enacted,
    # maintMargin=65786,
    #                      initMargin=78943,
    #                      searchLev=72364,
    #                      collRelLev=92100)
    # Cancel_Order(market=pytest.MrktID_Enacted, trader=ruser, orderId=ordId)
    time.sleep(3)
    assert GetPartyAccountBal(ruser, 'Margin', pytest.AssetID_Enacted) == '0'


@pytest.mark.asyncio
async def test_ReleaseMarginOnZeroPosAmend(
        wallet_create_auth, grpc_stub_trd_data,
        DepositAsset, CheckOrderOnStream,
        GetPartyPosition, Limit_Order_Submit,
        GetPartyAccountBal,
        GetSubStreamAcc,
        Amend_Order):
    """
    Trader has position of +20.
    Trader Amends an order which trades and brings the
    position to 0.
    Margin acc balance should be 0.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    print(pubKey)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=19,
                                   price=25, side='Buy',
                                   trader=ruser,
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser, size=19,
                              price=25,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=19,
                              price=25, side='Sell',
                              trader=traders[1],
                              tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=19,
                              price=25,
                              status='Filled',
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit') is not None
    accs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        acct_sub,
                        pytest.MrktID_Enacted,
                        pubKey,
                        pytest.AssetID_Enacted,
                        'Margin',
                        grpc_stub_trd_data)

    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=19,
                              side='Sell',
                              trader=ruser,
                              price=300,
                              tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=ruser,
                               ordRef=oref,
                               size=19,
                               status='Active',
                               tforce='GTC',
                               ordtype='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=19,
                       price=200, side='Buy',
                       trader=traders[1],
                       tforce='GTC')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=ruser,
                orderId=ordId,
                price=200
                )
    assert GetSubStreamAcc(accs, pytest.AssetID_Enacted, 'Margin', 0), \
        "Margin acc bal not set to 0"
    time.sleep(2)
    ov = GetPartyPosition(trader=ruser, posFld='openVolume')
    print(ov)
    time.sleep(3)
    assert GetPartyAccountBal(ruser, 'Margin', pytest.AssetID_Enacted) == '0'


@pytest.mark.asyncio
async def test_MarginLev_PartFillGTC(grpc_stub_trd_data,
                                     CheckOrderOnStream,
                                     Limit_Order_Submit,
                                     CheckSubMarginLevels,
                                     AssertMarkPrice):
    """
    Tests that on PartiallyFilled(Active) order
    margin is being recalculated.
    """
    mlevs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        marginlevs_sub,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[3]],
                        grpc_stub_trd_data)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=4, price=100000,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[3],
                              size=4,
                              price=100000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=3,
                       price=100000,
                       side='Sell',
                       trader=traders[4],
                       tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[3],
                              size=4,
                              price=100000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              remaining=1,
                              ordtype='Limit') is not None
    time.sleep(2)
    AssertMarkPrice(pytest.MrktID_Enacted, '100000')
    CheckSubMarginLevels(mlevs, asset=pytest.AssetID_Enacted,
                         maintMargin=21052,
                         initMargin=25262,
                         searchLev=23157,
                         collRelLev=29472)


@pytest.mark.asyncio
async def test_RemainOne_PartFill_IOC(Market_Order_Submit,
                                      grpc_stub_trd_data,
                                      CheckOrderOnStream,
                                      GetPartyAccountBal,
                                      CheckSubMarginLevels):
    """
    Tests that on PartiallyFilled IOC order
    margin is being recalculated.
    """
    mlevs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        marginlevs_sub,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[6]],
                        grpc_stub_trd_data)

    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=501,
                                  side='Sell',
                                  trader=traders[6],
                                  tforce='IOC')

    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[6],
                              ordRef=ord_ref,
                              size=501,
                              status='PartiallyFilled',
                              remaining=500,
                              tforce='IOC',
                              ordtype='Market') is not None

    CheckSubMarginLevels(mlevs, asset=pytest.AssetID_Enacted,
                         maintMargin=5530,
                         initMargin=6636,
                         searchLev=6083,
                         collRelLev=7741)
    time.sleep(2)
    assert GetPartyAccountBal(traders[6], 'Margin',
                              pytest.AssetID_Enacted) == '6636'


@pytest.mark.asyncio
async def test_ReleaseMarginWashGTC(Limit_Order_Submit,
                                    CheckOrderOnStream,
                                    Get_Order_ByRef,
                                    grpc_stub_trd_data,
                                    CheckSubMarginLevels,
                                    GetPartyAccountBal,
                                    GetSubStreamAcc, Cancel_Order,
                                    Verify_Order):
    """
    Trader submits both Buy and Sell order
    trying to create a Wash Trade.
    Second Sell order is Stopped.
    Trader cancels Buy order and margin is released.
    """
    mlevs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        marginlevs_sub,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[7]],
                        grpc_stub_trd_data)
    accs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        acct_sub,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[7]],
                        pytest.AssetID_Enacted,
                        'Margin',
                        grpc_stub_trd_data)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=38,
                                   side='Buy',
                                   trader=traders[7],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[7],
                               size=10,
                               price=38,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    CheckSubMarginLevels(mlevs, asset=pytest.AssetID_Enacted,
                         maintMargin=52629,
                         initMargin=63154,
                         searchLev=57891,
                         collRelLev=73680)
    ord_ref_2 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=38, side='Sell',
                                   trader=traders[7],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[7],
                              size=10,
                              price=38,
                              status='Rejected',
                              ordRef=ord_ref_2,
                              tforce='GTT',
                              ordtype='Limit') is not None
    order = Get_Order_ByRef(ord_ref_2)
    print(order)
    Verify_Order(order,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[7],
                 size='10',
                 price='38',
                 remaining='10',
                 tif='GTT',
                 status='Rejected',
                 side='Sell',
                 reason='SelfTrading',
                 kind='Limit')
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[7],
                 orderId=ordId)
    time.sleep(3)
    assert GetSubStreamAcc(accs, pytest.AssetID_Enacted, 'Margin', 0), \
        "Margin acc bal not set to 0"
    assert GetPartyAccountBal(traders[7], 'Margin',
                              pytest.AssetID_Enacted) == '0'


@pytest.mark.asyncio
async def test_MultiMarketTradeMargin(grpc_stub_trd_data,
                                      CheckOrderOnStream,
                                      Limit_Order_Submit,
                                      CheckSubMarginLevels):
    """
    Tests that margin is correctly updated when
    trader is trading across different markets.
    """
    mlevs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        marginlevs_sub,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[8]],
                        grpc_stub_trd_data)
    mlevs_1 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        marginlevs_sub,
                        pytest.MrktID_1_Enacted,
                        conftest.walletsPubKeys[traders[8]],
                        grpc_stub_trd_data)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=4, price=1000,
                                   side='Buy',
                                   trader=traders[8],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[8],
                              size=4,
                              price=1000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    ord_ref_2 = Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                                   size=1, price=1300000,
                                   side='Sell',
                                   trader=traders[8],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_1_Enacted,
                              trader=traders[8],
                              size=1,
                              price=1300000,
                              status='Active',
                              ordRef=ord_ref_2,
                              tforce='GTC',
                              remaining=1,
                              ordtype='Limit') is not None
    time.sleep(2)
    # AssertMarkPrice(pytest.MrktID_Enacted, '100000')
    CheckSubMarginLevels(mlevs, asset=pytest.AssetID_Enacted,
                         maintMargin=21052,
                         initMargin=25262,
                         searchLev=23157,
                         collRelLev=29472)
    CheckSubMarginLevels(mlevs_1, asset=pytest.AssetID_Enacted,
                         maintMargin=1,
                         initMargin=1,
                         searchLev=1,
                         collRelLev=1)


def test_StoppedFOK_NonMatch(Market_Order_Submit, CheckOrderOnStream):
    """
    User submits FOK Market order which is not matched
    immediately. Order is Stopped.
    """
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=50,
                                  side='Buy',
                                  trader=traders[0],
                                  tforce='FOK')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              ordRef=ord_ref,
                              size=50,
                              status='Stopped',
                              tforce='FOK',
                              ordtype='Market')


def test_RejectedFOK_MarginCheckFail(Market_Order_Submit,
                                     CheckOrderOnStream):
    """
    User submits FOK Market order which is too big in size.
    Margin check fails and order is Rejected.
    """
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=2500000000,
                                  side='Buy',
                                  trader=traders[0],
                                  tforce='FOK')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              ordRef=ord_ref,
                              size=2500000000,
                              status='Rejected',
                              tforce='FOK',
                              ordtype='Market',
                              reason='MarginCheckFailed'
                              ) is not None


@pytest.mark.asyncio
async def test_FilledFOKOrder(Market_Order_Submit, Limit_Order_Submit,
                              grpc_stub_trd_data, CheckOrderOnStream,
                              AssertPositions, CheckSubMarginLevels,
                              CheckMrktDataStream):
    """
    User submits FOK Market order which is matched
    immediately. Order is Filled.
    Trader position is updated and markPrice.
    """
    global mdstream
    mlevs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        marginlevs_sub,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[5]],
                        grpc_stub_trd_data)
    pos_sub_1 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_positions_sub,
                        conftest.walletsPubKeys[traders[5]],
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=5,
                       price=100,
                       side='Buy',
                       trader=traders[5],
                       tforce='GTC')
    CheckSubMarginLevels(mlevs, asset=pytest.AssetID_Enacted,
                         initMargin=31578)
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted, size=5,
                                  side='Sell',
                                  trader=traders[0],
                                  tforce='FOK')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              ordRef=ord_ref,
                              size=5,
                              status='Filled',
                              tforce='FOK',
                              ordtype='Market') is not None
    AssertPositions(pos_sub_1,
                    partyId=traders[5],
                    openVol=1,
                    avgEntryPrc=100,
                    realisedPnL=0,
                    unrealisedPnL=0)
    CheckMrktDataStream(mdstream, markPrice=100, openInt=9)


def test_StoppedFOK_MatchPartially(Market_Order_Submit,
                                   Limit_Order_Submit,
                                   CheckOrderOnStream,
                                   AssertMarkPrice):
    """
    User submits FOK Market order which is matched
    partially by another order. Order is Stopped.
    """
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=15,
                       price=11,
                       side='Buy',
                       trader=traders[5],
                       tforce='GTC')
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=800,
                                  side='Sell',
                                  trader=traders[0],
                                  tforce='FOK')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              ordRef=ord_ref,
                              size=800,
                              status='Stopped',
                              tforce='FOK',
                              ordtype='Market') is not None
    AssertMarkPrice(pytest.MrktID_Enacted, '100')


def test_StoppedIOC_NonMatch(CheckOrderOnStream,
                             Market_Order_Submit,
                             AssertMarkPrice):
    """
    User submits IOC Market order which is not matched
    by another order. Order is Stopped.
    """
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=100,
                                  side='Buy',
                                  trader=traders[1],
                                  tforce='IOC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              ordRef=ord_ref,
                              size=100,
                              status='Stopped',
                              tforce='IOC',
                              ordtype='Market') is not None
    # conftest.orders[traders[1]].append(ord_ref)
    AssertMarkPrice(pytest.MrktID_Enacted, '100')


def test_StoppedIOC_PartialMatch(CheckOrderOnStream, Market_Order_Submit,
                                 AssertMarkPrice):
    """
    User submits IOC Market order which is partially matched
    by another order. Order is Partially matched.
    """
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=100,
                                  side='Buy',
                                  trader=traders[1],
                                  tforce='IOC')
    Market_Order_Submit(market=pytest.MrktID_Enacted, size=14,
                        side='Sell',
                        trader=traders[0],
                        tforce='FOK')

    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              ordRef=ord_ref,
                              size=100,
                              status='Stopped',
                              tforce='IOC',
                              ordtype='Market') is not None
    # conftest.orders[traders[1]].append(ord_ref)
    # AssertMarkPrice(pytest.MrktID_Enacted, '100')


def test_RejectedIOC_MarginCheckFail(CheckOrderOnStream,
                                     Market_Order_Submit,
                                     AssertMarkPrice):
    """
    User submits IOC Market order which is Rejected
    as it fails Margin check.
    """
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=100000000000,
                                  side='Buy',
                                  trader=traders[1],
                                  tforce='IOC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              ordRef=ord_ref, size=100000000000,
                              status='Rejected',
                              tforce='IOC',
                              ordtype='Market',
                              reason='MarginCheckFailed'
                              ) is not None
    # conftest.orders[traders[1]].append(ord_ref)
    AssertMarkPrice(pytest.MrktID_Enacted, '11')


def test_FilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                        Market_Order_Submit, AssertMarkPrice):
    """
    User submits IOC Market order which is matched
    immediately. Order is immediately Filled.
    """
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=5,
                       price=15,
                       side='Buy',
                       trader=traders[5],
                       tforce='GTC')

    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=5,
                                  side='Sell',
                                  trader=traders[0],
                                  tforce='IOC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              status='Filled',
                              tforce='IOC',
                              ordtype='Market',
                              ordRef=ord_ref, size=5) is not None
    time.sleep(2)
    AssertMarkPrice(pytest.MrktID_Enacted, '15')

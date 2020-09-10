import pytest
from grpcTesting import conftest
from proto.api import trading as trd
from google.protobuf.empty_pb2 import Empty
import json
from google.protobuf.json_format import MessageToJson
import asyncio
import time
import math
from concurrent.futures import ThreadPoolExecutor

vt_req = trd.VegaTimeResponse()
global MarketID
MarketID = None
_executor = ThreadPoolExecutor(2)


def pytest_namespace():
    return {'VUSD_ID': None,
            'Mfee': None,
            'Lfee': None,
            'Ifee': None}


global infraFeeAccBal
global liqFeeAccBal
global transferStrm

traders = ['tt_1', 'tt_2', 'tt_7',
           'tt_8', 'tt_9', 'tt_10',
           'tt_11', 'tt_12', 'tt_13',
           'tt_14', 'tt_16']


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope='module')
def party_prop_sub(grpc_stub_trd_data):
    def _party_prop(pKey):
        pprop_sub_req = trd.ObservePartyProposalsRequest(
            partyID=pKey)
        return grpc_stub_trd_data.ObservePartyProposals(
            pprop_sub_req, timeout=40)

    return _party_prop


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd.ObservePartyProposalsRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyProposals(
        pprop_sub_req, timeout=120)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyVotes(
        votes_sub_req, timeout=5)


def trades_subscribe_req(marketId, pubKey, grpc_stub_trd_data):
    trd_sub_req = trd.TradesSubscribeRequest(
        marketID=marketId, partyID=pubKey)
    return grpc_stub_trd_data.TradesSubscribe(
        trd_sub_req, timeout=5)


def transfers_subscribe_req(grpc_stub_trd_data):
    return grpc_stub_trd_data.TransferResponsesSubscribe(
        Empty(), timeout=90)


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def setup_Traders_Proposal(
        NewMarket_Proposal_Chain_Submission,
        wallet_create_auth,
        FindAssetId,
        DepositAsset,
        GetActiveNetworkOrder,
        Vote_Proposal_Chain_Submission,
        Vote_Registered_Proposal,
        GetIdAssertProposal,
        CheckFinalProposalState,
        GetFeeFactorForMarket, grpc_stub_trd_data
):
    global infraFeeAccBal
    global liqFeeAccBal
    global transferStrm
    global MarketID
    infraFeeAccBal = 0
    liqFeeAccBal = 0
    pytest.VUSD_ID = FindAssetId('VUSD')
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=1000)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.VUSD_ID,
                     amount=10000000)
        print(trader, "- ", pubKey)
    pubKey = wallet_create_auth('tt_3', conftest.good_pass)
    conftest.walletsPubKeys['tt_3'] = pubKey
    DepositAsset(partyId='tt_3',
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    DepositAsset(partyId='tt_3',
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=10000000)
    pubKey = wallet_create_auth('tt_4', conftest.good_pass)
    conftest.walletsPubKeys['tt_4'] = pubKey
    DepositAsset(partyId='tt_4',
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=500)
    DepositAsset(partyId='tt_4',
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=500000)

    pubKey = wallet_create_auth('tt_5', conftest.good_pass)
    conftest.walletsPubKeys['tt_5'] = pubKey
    DepositAsset(partyId='tt_5',
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=100)
    DepositAsset(partyId='tt_5',
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=100)

    pubKey = wallet_create_auth('tt_15', conftest.good_pass)
    conftest.walletsPubKeys['tt_15'] = pubKey
    DepositAsset(partyId='tt_15',
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=100)
    DepositAsset(partyId='tt_15',
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=100)
    pubKey = wallet_create_auth('tt_6', conftest.good_pass)
    conftest.walletsPubKeys['tt_6'] = pubKey
    DepositAsset(partyId='tt_6',
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    DepositAsset(partyId='tt_6',
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=100000000)
    for trder in conftest.walletsPubKeys:
        print(trder, "- ", conftest.walletsPubKeys[trder])
    transferStrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        transfers_subscribe_req,
                        grpc_stub_trd_data)
    # ENACTED
    ref = conftest.stringRand(15)
    print(ref)
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['tt_1'],
                        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        trader='tt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=7,
        enactTimeOffSec=7,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-12-31T23:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.001,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=1.5,
        rmodp_mu=0,
        dec=5
    )

    prop_id = GetIdAssertProposal(stream=pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='tt_1')
    vstrm = await asyncio.get_event_loop() \
        .run_in_executor(_executor,
                         party_votes_sub,
                         conftest.walletsPubKeys['tt_2'],
                         grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None, trader='tt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='tt_2',
                                    propID=prop_id,
                                    voteYN='Y')
    # assert GetIdAssertProposal(stream=pprops,
    #                            ref=ref,
    #                            state='Passed',
    #                            partyId='tt_1') is not None
    time.sleep(7)
    assert CheckFinalProposalState(ref=ref,
                                   state='Enacted',
                                   partyId='tt_1') is not None
    # conftest.trades.MarketID = prop_id
    MarketID = prop_id
    (pytest.Mfee, pytest.Lfee, pytest.Ifee) = GetFeeFactorForMarket(prop_id)
    yield
    assert GetActiveNetworkOrder() is None


@pytest.mark.asyncio
async def test_CheckFeesAggressiveSell(
        grpc_stub_trd_data,
        CheckOrderOnStream,
        Limit_Order_Submit,
        CheckTradeFees,
        CheckMarketAcctBal,
        GetInfraAccountBal,
        CheckBalTransfers,
        CheckTradeByOrderId):
    """
        Aggressive Sell order trade causes Seller to pay Fees.
        """
    global infraFeeAccBal
    global liqFeeAccBal
    global transferStrm
    smkrFee = float(pytest.Mfee * 100000 * 5)
    sinfraFee = float(pytest.Ifee * 100000 * 5)
    sliqFee = float(pytest.Lfee * 100000 * 5)
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        MarketID,
                        conftest.walletsPubKeys['tt_1'],
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=MarketID,
                       size=5,
                       price=100000,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTC')

    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=5,
                                 price=100000,
                                 side='Sell',
                                 trader='tt_2',
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='tt_2', size=5,
                                price=100000,
                                status='Filled',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    assert CheckBalTransfers(transferStrm, txfrRef='PayMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='Maker', bal=smkrFee)
    assert CheckBalTransfers(transferStrm, txfrRef='RecMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='General', bal=smkrFee)
    CheckTradeFees(tstrm, smkrFee=smkrFee,
                   sinfraFee=sinfraFee,
                   sliqFee=sliqFee)
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    assert ord_id is not None
    assert CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100000',
        size='5'
    )
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(int(infraFeeAccBal)), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Liquidity',
                       asset=pytest.VUSD_ID,
                       balance=liqFeeAccBal)


@pytest.mark.asyncio
async def test_CheckFeesAggressiveBuy(grpc_stub_trd_data,
                                      CheckOrderOnStream,
                                      Limit_Order_Submit,
                                      CheckTradeFees,
                                      GetInfraAccountBal,
                                      CheckMarketAcctBal, CheckMarketData,
                                      CheckTradeByOrderId):
    """
    Aggressive Buy order trade causes Buyer to pay Fees.
    """
    global infraFeeAccBal
    global liqFeeAccBal
    bmkrFee = float(pytest.Mfee * 100000 * 5)
    binfraFee = float(pytest.Ifee * 100000 * 5)
    bliqFee = float(pytest.Lfee * 100000 * 5)
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        MarketID,
                        conftest.walletsPubKeys['tt_1'],
                        grpc_stub_trd_data)
    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=5,
                                 price=100000,
                                 side='Sell',
                                 trader='tt_2',
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='tt_2', size=5,
                                price=100000,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    Limit_Order_Submit(market=MarketID,
                       size=5,
                       price=100000,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTC')

    CheckTradeFees(tstrm, bmkrFee=bmkrFee,
                   binfraFee=binfraFee,
                   bliqFee=bliqFee)
    infraFeeAccBal += binfraFee
    liqFeeAccBal += bliqFee
    assert ord_id is not None
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100000',
        size='5'
    )
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(int(infraFeeAccBal)), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Liquidity',
                       asset=pytest.VUSD_ID,
                       balance=liqFeeAccBal)
    CheckMarketData(marketId=MarketID,
                    markPrice=100000,
                    openInterest=10)


@pytest.mark.asyncio
async def test_TradeGTC_ToGTC(grpc_stub_trd_data, CheckOrderOnStream,
                              CheckMarketAcctBal, CheckMarketData,
                              GetInfraAccountBal, CheckTradeFees,
                              Limit_Order_Submit,
                              CheckTradeByOrderId):
    """
    New Market Proposal - GTC order is matched with another GTC order.
    """
    global infraFeeAccBal
    global liqFeeAccBal
    global transferStrm
    smkrFee = math.ceil(float(pytest.Mfee * 100 * 19))
    sinfraFee = math.ceil(float(pytest.Ifee * 100 * 19))
    sliqFee = math.ceil(float(pytest.Lfee * 100 * 19))
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        MarketID,
                        conftest.walletsPubKeys['tt_1'],
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=MarketID,
                       size=19,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTC')

    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=19,
                                 price=100,
                                 side='Sell',
                                 trader='tt_2',
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='tt_2', size=19,
                                price=100,
                                status='Filled',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    assert ord_id is not None

    CheckTradeFees(tstrm, smkrFee=smkrFee,
                   sinfraFee=sinfraFee,
                   sliqFee=sliqFee)
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(int(infraFeeAccBal)), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='19'
    )
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Liquidity',
                       asset=pytest.VUSD_ID,
                       balance=liqFeeAccBal)
    CheckMarketData(marketId=MarketID,
                    markPrice=100,
                    openInterest=29)


@pytest.mark.asyncio
async def test_TradeGTT_ToGTT(
        CheckTradeFees, grpc_stub_trd_data,
        CheckMarketAcctBal, Limit_Order_Submit,
        GetInfraAccountBal, CheckOrderOnStream,
        CheckMarketData, CheckTradeByOrderId):
    """
    GTT order is matched with another GTT order
    """
    global infraFeeAccBal
    global liqFeeAccBal
    global transferStrm
    smkrFee = math.ceil(float(pytest.Mfee * 100 * 50))
    sinfraFee = math.ceil(float(pytest.Ifee * 100 * 50))
    sliqFee = math.ceil(float(pytest.Lfee * 100 * 50))
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        MarketID,
                        conftest.walletsPubKeys['tt_1'],
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTT',
                       expireInSecs=120)
    ord_ref = Limit_Order_Submit(
        market=MarketID,
        size=50,
        price=100,
        side='Sell',
        trader='tt_2',
        tforce='GTT',
        expireInSecs=120)
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status='Filled',
        tforce='GTT',
        ordtype='Limit')
    assert ord_id is not None
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='50'
    )
    time.sleep(3)
    CheckTradeFees(tstrm, smkrFee=smkrFee,
                   sinfraFee=sinfraFee,
                   sliqFee=sliqFee)
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(int(infraFeeAccBal)), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    CheckMarketData(marketId=MarketID,
                    markPrice=100,
                    openInterest=79)
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Liquidity',
                       asset=pytest.VUSD_ID,
                       balance=liqFeeAccBal)


@pytest.mark.asyncio
async def test_TradeGTC_ToIOC(grpc_stub_trd_data,
                              Limit_Order_Submit,
                              Market_Order_Submit,
                              CheckTradeFees, CheckMarketData,
                              GetInfraAccountBal, CheckOrderOnStream,
                              CheckTradeByOrderId):
    """
    GTC order is matched with another IOC order
    """
    global infraFeeAccBal
    global liqFeeAccBal
    smkrFee = math.ceil(float(pytest.Mfee * 100 * 50))
    sinfraFee = math.ceil(float(pytest.Ifee * 100 * 50))
    sliqFee = math.ceil(float(pytest.Lfee * 100 * 50))
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        MarketID,
                        conftest.walletsPubKeys['tt_1'],
                        grpc_stub_trd_data)
    Limit_Order_Submit(
        market=MarketID,
        size=50,
        price=100,
        side='Buy',
        trader='tt_1',
        tforce='GTC')
    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=50,
                                  side='Sell',
                                  trader='tt_2',
                                  tforce='IOC')
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status='Filled',
        tforce='IOC',
        ordtype='Market')
    assert isinstance(ord_id, str)

    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='50'
    )
    time.sleep(3)
    CheckTradeFees(tstrm, smkrFee=smkrFee,
                   sinfraFee=sinfraFee,
                   sliqFee=sliqFee)
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(int(infraFeeAccBal)), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    CheckMarketData(marketId=MarketID,
                    markPrice=100,
                    openInterest=129)


@pytest.mark.asyncio
async def test_TradeGTC_ToFOK(grpc_stub_trd_data,
                              Market_Order_Submit,
                              CheckOrderOnStream, CheckTradeFees,
                              GetInfraAccountBal, Limit_Order_Submit,
                              CheckMarketData, CheckTradeByOrderId):
    """
    GTC order is matched with another FOK order
    """
    global infraFeeAccBal
    global liqFeeAccBal
    smkrFee = math.ceil(float(pytest.Mfee * 100 * 20))
    sinfraFee = math.ceil(float(pytest.Ifee * 100 * 20))
    sliqFee = math.ceil(float(pytest.Lfee * 100 * 20))
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        MarketID,
                        conftest.walletsPubKeys['tt_1'],
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=MarketID,
                       size=20,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTC')
    ord_ref = Market_Order_Submit(
        market=MarketID, size=20, side='Sell',
        trader='tt_2',
        tforce='FOK')
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref, size=20,
        status='Filled',
        tforce='FOK',
        ordtype='Market')
    time.sleep(2)
    assert CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='20'
    )
    time.sleep(3)
    CheckTradeFees(tstrm, smkrFee=smkrFee,
                   sinfraFee=sinfraFee,
                   sliqFee=sliqFee)
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(int(infraFeeAccBal)), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    CheckMarketData(marketId=MarketID,
                    markPrice=100,
                    openInterest=149)


def test_TradesByParty(grpc_stub_trd_data):
    """
    Check trades from the parties that traded in previous
    tests.
    """
    conftest.trades.test_TradesByParty(grpc_stub_trd_data)


def test_PositionsByParty(grpc_stub_trd_data):
    """
    Check positions of the parties that
    traded in previous tests.
    """
    conftest.trades.test_PositionsByParty(grpc_stub_trd_data)


@pytest.mark.asyncio
async def test_CloseOutTraderBuyOrders(Limit_Order_Submit,
                                       grpc_stub_trd_data, Market_Order_Submit,
                                       CheckBalTransfers,
                                       CheckTradesForParty,
                                       CheckPositionsForParty,
                                       CheckTraderAcctBal,
                                       AssertMarkPrice,
                                       AssertLastTrade,
                                       CheckMarketAcctBal,
                                       CheckMarketData, CheckNetworkOrder):
    """
    Generate trades that will close out trader tt_5
    """
    global infraFeeAccBal
    global liqFeeAccBal
    # smkrFee = math.ceil(float(pytest.Mfee * 100 * 20))
    # sinfraFee = math.ceil(float(pytest.Ifee * 100 * 20))
    # sliqFee = math.ceil(float(pytest.Lfee * 100 * 20))
    # tstrm = await asyncio.get_event_loop(). \
    #     run_in_executor(_executor,
    #                     transfers_subscribe_req,
    #                     grpc_stub_trd_data)
    global transferStrm
    Limit_Order_Submit(market=MarketID,
                       size=5,
                       price=100,
                       side='Buy',
                       trader='tt_10',
                       tforce='GTT',
                       expireInSecs=120)
    # assert CheckBalTransfers(transferStrm, txfrRef='MarginLow',
    #                          asset=pytest.VUSD_ID,
    #                          accType='Margin', bal=33180)
    Limit_Order_Submit(
        market=MarketID,
        size=5,
        price=100,
        side='Sell',
        trader='tt_11',
        tforce='GTT',
        expireInSecs=120)
    time.sleep(3)
    CheckMarketData(marketId=MarketID,
                    markPrice=100,
                    openInterest=154)
    for i in range(0, 2):
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Buy',
                           trader='tt_4',
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Buy',
                           trader='tt_5',
                           tforce='GTC')
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Sell',
                           trader='tt_6',
                           tforce='GTC')
    # assert CheckBalTransfers(transferStrm, txfrRef='MarginLow',
    #                          asset=pytest.VUSD_ID,
    #                          accType='Margin', bal=31576)
    time.sleep(3)
    CheckMarketData(marketId=MarketID,
                    markPrice=150,
                    openInterest=158)
    Limit_Order_Submit(market=MarketID,
                       size=25,
                       price=100,
                       side='Buy',
                       trader='tt_10',
                       tforce='GTC')
    Market_Order_Submit(market=MarketID,
                        size=25,
                        side='Sell',
                        trader='tt_11',
                        tforce='FOK')
    # assert CheckBalTransfers(transferStrm, txfrRef='MarginLow',
    #                          asset=pytest.VUSD_ID,
    #                          accType='Margin', bal=31576)
    time.sleep(3)
    CheckMarketData(marketId=MarketID,
                    markPrice=100,
                    openInterest=183)
    assert CheckTradesForParty(partyId='tt_10',
                               direction='seller',
                               nettradeType='CloseOutGood'
                               ) == 1
    assert CheckTradesForParty(partyId='tt_5',
                               direction='buyer',
                               nettradeType='CloseOutBad'
                               ) == 1
    CheckNetworkOrder(partyId='tt_5', side='Sell')
    CheckPositionsForParty('tt_5', openVolume=0, unrealisedPNL=0,
                           realisedPNL=-102, averageEntryPrice=0)
    CheckTraderAcctBal('tt_5', pytest.VUSD_ID,
                       'General', 0)
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Insurance',
                       asset=pytest.VUSD_ID,
                       balance='0')
    AssertMarkPrice(MarketID, '100')
    AssertLastTrade(marketId=MarketID,
                    price='100',
                    buyer='network',
                    seller='tt_5',
                    size='4')


@pytest.mark.asyncio
async def test_CloseOutTraderSellOrders(Limit_Order_Submit,
                                        Market_Order_Submit,
                                        CheckTradesForParty,
                                        CheckPositionsForParty,
                                        CheckTraderAcctBal,
                                        AssertMarkPrice,
                                        CheckBalTransfers, AssertLastTrade,
                                        CheckMarketData, CheckMarketAcctBal,
                                        CheckNetworkOrder):
    global transferStrm
    Limit_Order_Submit(market=MarketID,
                       size=5,
                       price=20,
                       side='Buy',
                       trader='tt_12',
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(
        market=MarketID,
        size=5,
        price=20,
        side='Sell',
        trader='tt_13',
        tforce='GTT',
        expireInSecs=120)
    time.sleep(5)
    CheckMarketData(marketId=MarketID,
                    markPrice=20,
                    openInterest=188)
    for i in range(0, 2):
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=50,
                           side='Sell',
                           trader='tt_14',
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=20,
                           side='Sell',
                           trader='tt_15',
                           tforce='GTC')
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=20,
                           side='Buy',
                           trader='tt_16',
                           tforce='GTC')
    time.sleep(5)
    CheckMarketData(marketId=MarketID,
                    markPrice=20,
                    openInterest=192)
    assert CheckTradesForParty(partyId='tt_14',
                               direction='buyer',
                               nettradeType='CloseOutGood'
                               ) == 2
    assert CheckTradesForParty(partyId='tt_15',
                               direction='seller',
                               nettradeType='CloseOutBad'
                               ) == 1
    CheckNetworkOrder(partyId='tt_15', side='Buy')
    CheckPositionsForParty('tt_15', openVolume=0, unrealisedPNL=0,
                           realisedPNL=-104, averageEntryPrice=0)
    CheckTraderAcctBal('tt_15', pytest.VUSD_ID,
                       'General', 0)
    # balance should be 96 - changed for v .024.0
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Insurance',
                       asset=pytest.VUSD_ID,
                       balance='38')

    # assert CheckBalTransfers(transferStrm, txfrRef='MtmWin',
    #                          asset=pytest.VUSD_ID,
    #                          accType='General', bal=31576)
    # AssertMarkPrice(MarketID, '20')
    AssertLastTrade(marketId=MarketID,
                    price='50',
                    buyer='tt_15',
                    seller='network',
                    size='4')


def test_TradesByMarket(grpc_stub_trd_data):
    """
    Check trades for the market.
    """
    # conftest.trades.test_TradesByMarket(grpc_stub_trd_data)
    request = trd.TradesByMarketRequest(marketID=MarketID)
    response = grpc_stub_trd_data.TradesByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (len(jsons['trades']) > 0)


def test_TradeGTT_ToIOC(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId,
                        CheckMarketData, AssertMarkPrice):
    """
    GTT trade is matched with an IOC trade
    """
    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTT',
                       expireInSecs=120)
    ord_ref = Limit_Order_Submit(
        market=MarketID,
        size=50,
        price=100,
        side='Sell',
        trader='tt_2',
        tforce='GTT',
        expireInSecs=120)
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status='Filled',
        tforce='GTT',
        ordtype='Limit')
    assert ord_id is not None
    time.sleep(3)
    assert CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='50'
    )
    time.sleep(3)
    CheckMarketData(marketId=MarketID,
                    markPrice=100,
                    openInterest=242)


def test_TradeGTT_ToFOK(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId,
                        Market_Order_Submit,
                        CheckMarketData):
    """
    GTT trade is matched with an FOK trade
    """
    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTT',
                       expireInSecs=120)
    ord_ref = Market_Order_Submit(
        market=MarketID,
        size=50,
        side='Sell',
        trader='tt_2',
        tforce='FOK')
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status='Filled',
        tforce='FOK',
        ordtype='Market')
    assert ord_id is not None
    time.sleep(2)
    assert CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='50'
    )
    time.sleep(3)
    CheckMarketData(marketId=MarketID,
                    markPrice=100,
                    openInterest=292)


def test_NoTradeGTC_ToStopped(grpc_stub_trd_data,
                              Market_Order_Submit,
                              CheckOrderOnStream,
                              Limit_Order_Submit,
                              GetMarkPrice,
                              CheckMarketData,
                              CheckTradeByOrderId):
    """
    GTC order is not matched with Rejected order
    """
    mprice = GetMarkPrice(marketId=MarketID)
    print(mprice)
    Limit_Order_Submit(market=MarketID,
                       size=20,
                       price=120,
                       side='Buy',
                       trader='tt_8',
                       tforce='GTC')
    ord_ref = Market_Order_Submit(
        market=MarketID, size=200000, side='Sell',
        trader='tt_9',
        tforce='FOK')
    assert CheckOrderOnStream(
        market=MarketID,
        trader='tt_9',
        ordRef=ord_ref,
        size=200000,
        side='Sell',
        status='Stopped',
        # reason='MarginCheckFailed',
        tforce='FOK',
        ordtype='Market')

    assert CheckTradeByOrderId() is None
    CheckMarketData(marketId=MarketID,
                    markPrice=100,
                    openInterest=292)


@pytest.mark.asyncio
async def test_MultiCloseOutTradersBuy(
        Limit_Order_Submit,
        grpc_stub_trd_data,
        Market_Order_Submit,
        DepositAsset, CheckBalTransfers,
        CheckTradesForParty,
        CheckPositionsForParty,
        CheckTraderAcctBal,
        AssertMarkPrice,
        AssertLastTrade,
        wallet_create_auth,
        CheckMarketAcctBal,
        CheckMarketData, CheckNetworkOrder):
    """
        Two traders has a Long orders position.
        Other traders trade and the mark price goes below
        traders orders price. Traders must be closed out.
        """
    global infraFeeAccBal
    global liqFeeAccBal
    global transferStrm

    ruser_4 = conftest.stringRand(10)
    print(ruser_4)
    pubKey = wallet_create_auth(ruser_4, conftest.good_pass)
    conftest.walletsPubKeys[ruser_4] = pubKey
    DepositAsset(partyId=ruser_4,
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=500000)
    ruser_5 = conftest.stringRand(10)
    print(ruser_5)
    pubKey = wallet_create_auth(ruser_5, conftest.good_pass)
    conftest.walletsPubKeys[ruser_5] = pubKey
    DepositAsset(partyId=ruser_5,
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=100)
    ruser_x = conftest.stringRand(10)
    print("x: ", ruser_x)
    pubKey = wallet_create_auth(ruser_x, conftest.good_pass)
    conftest.walletsPubKeys[ruser_x] = pubKey
    DepositAsset(partyId=ruser_x,
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=100)
    ruser_6 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_6, conftest.good_pass)
    conftest.walletsPubKeys[ruser_6] = pubKey
    DepositAsset(partyId=ruser_6,
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=100000000)
    ruser_y = conftest.stringRand(10)
    print("y: ", ruser_y)
    pubKey = wallet_create_auth(ruser_y, conftest.good_pass)
    conftest.walletsPubKeys[ruser_y] = pubKey
    DepositAsset(partyId=ruser_y,
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=100000000)
    ruser_10 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_10, conftest.good_pass)
    conftest.walletsPubKeys[ruser_10] = pubKey
    DepositAsset(partyId=ruser_10,
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=10000000)
    ruser_11 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_11, conftest.good_pass)
    conftest.walletsPubKeys[ruser_11] = pubKey
    DepositAsset(partyId=ruser_11,
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=10000000)

    Limit_Order_Submit(market=MarketID,
                       size=5,
                       price=100,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(
        market=MarketID,
        size=5,
        price=100,
        side='Sell',
        trader=ruser_11,
        tforce='GTT',
        expireInSecs=120)
    time.sleep(3)
    # CheckMarketData(marketId=MarketID,
    #                 markPrice=100,
    #                 openInterest=154)
    for i in range(0, 2):
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=ruser_4,
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=ruser_5,
                           tforce='GTC')
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Sell',
                           trader=ruser_6,
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=ruser_x,
                           tforce='GTC')
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Sell',
                           trader=ruser_y,
                           tforce='GTC')
    time.sleep(3)
    # CheckMarketData(marketId=MarketID,
    #                 markPrice=150,
    #                 openInterest=158)
    Limit_Order_Submit(market=MarketID,
                       size=25,
                       price=100,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTC')
    Market_Order_Submit(market=MarketID,
                        size=25,
                        side='Sell',
                        trader=ruser_11,
                        tforce='FOK')
    time.sleep(3)

    assert CheckTradesForParty(partyId=ruser_10,
                               direction='seller',
                               nettradeType='CloseOutGood'
                               ) == 1
    assert CheckTradesForParty(partyId=ruser_5,
                               direction='buyer',
                               nettradeType='CloseOutBad'
                               ) == 1
    CheckNetworkOrder(partyId=ruser_5, side='Sell')
    assert CheckTradesForParty(partyId=ruser_x,
                               direction='buyer',
                               nettradeType='CloseOutBad'
                               ) == 1
    CheckNetworkOrder(partyId=ruser_x, side='Sell')
    CheckPositionsForParty(ruser_5, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-104, averageEntryPrice=0)
    CheckTraderAcctBal(ruser_5, pytest.VUSD_ID,
                       'General', 0)
    CheckPositionsForParty(ruser_x, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-104, averageEntryPrice=0)
    CheckTraderAcctBal(ruser_x, pytest.VUSD_ID,
                       'General', 0)
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Insurance',
                       asset=pytest.VUSD_ID,
                       balance='0')
    AssertMarkPrice(MarketID, '100')
    AssertLastTrade(marketId=MarketID,
                    price='100',
                    buyer='network',
                    seller=ruser_x,
                    size='4')

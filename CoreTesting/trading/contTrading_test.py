import json
import pytest
import time
from google.protobuf.json_format import MessageToJson
from google.protobuf.empty_pb2 import Empty
from CoreTesting import conftest
from proto.api import trading as trd
import asyncio
import random
import string
from concurrent.futures import ThreadPoolExecutor
import math

_executor = ThreadPoolExecutor(200)

traders = []
for n in range(11):
    traders.append(conftest.stringRand(10))

users = []
for n in range(5):
    users.append(conftest.stringRand(10))


def pytest_configure():
    pytest.AssetID_Enacted = None,
    pytest.MrktID_Enacted = None,
    pytest.MrktID_1_Enacted = None,
    pytest.ProposalID_Enacted = None,
    pytest.Mfee = None,
    pytest.Lfee = None,
    pytest.Ifee = None


# global infraFeeAccBal
# global liqFeeAccBal
global transferStrm

for n in range(12):
    traders.append(''.join(random.SystemRandom().choice(
        string.ascii_uppercase + string.digits)
                           for _ in range(10)))


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


def trades_subscribe_req(marketId, pubKey, grpc_stub_trd_data):
    trd_sub_req = trd.TradesSubscribeRequest(
        market_id=marketId, party_id=pubKey)
    return grpc_stub_trd_data.TradesSubscribe(
        trd_sub_req, timeout=15)


def transfers_subscribe_req(grpc_stub_trd_data):
    return grpc_stub_trd_data.TransferResponsesSubscribe(
        Empty(), timeout=90)


def party_positions_sub(pubKey, grpc_stub_trd_data):
    ppos_req = trd.PositionsSubscribeRequest(
        party_id=pubKey)
    return grpc_stub_trd_data.PositionsSubscribe(
        ppos_req, timeout=25)


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def setup_AccountsMarketAsset(
        rp_logger, grpc_stub_trd_data, Limit_Order_Submit,
        wallet_create_auth, CheckMarketData,
        NewBuiltInAsset_Proposal_Chain_Submission,
        NewMarket, GetActiveNetworkOrder,
        GetFeeFactorForMarket, DepositAsset,
        EndOpenAuction, EndAuction,
        NewAsset, Vote_Registered_Proposal,
        CheckFinalProposalState, EBusCheckAuctionEnd):
    global transferStrm
    tradersDict = {}
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId='VOTE',
                 amount=1000)
    # ENACTED Asset
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
    for trader in traders:
        if trader not in tradersDict:
            pubKey = wallet_create_auth(trader, conftest.good_pass)
            tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 20000000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -10],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 10],
                            ]

    # Enacted Market
    pytest.MrktID_Enacted = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, liqProv=liqProvDict)
    EndOpenAuction(pytest.MrktID_Enacted, traders)
    EndAuction(pytest.MrktID_Enacted, traders)
    # Enacted Market 1
    pytest.MrktID_1_Enacted = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, liqProv=liqProvDict)
    (pytest.Mfee, pytest.Lfee, pytest.Ifee) = \
        GetFeeFactorForMarket(pytest.MrktID_Enacted)
    EndOpenAuction(pytest.MrktID_1_Enacted, traders)
    EndAuction(pytest.MrktID_1_Enacted, traders)
    pubKey = wallet_create_auth(users[0], conftest.good_pass)
    conftest.walletsPubKeys[users[0]] = pubKey
    DepositAsset(partyId=users[0],
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)

    pubKey = wallet_create_auth(users[1], conftest.good_pass)
    conftest.walletsPubKeys[users[1]] = pubKey
    DepositAsset(partyId=users[1],
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    pubKey = wallet_create_auth(users[2], conftest.good_pass)
    conftest.walletsPubKeys[users[2]] = pubKey
    DepositAsset(partyId=users[2],
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100)

    pubKey = wallet_create_auth(users[4], conftest.good_pass)
    conftest.walletsPubKeys[users[4]] = pubKey
    DepositAsset(partyId=users[4],
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100)

    pubKey = wallet_create_auth(users[3], conftest.good_pass)
    conftest.walletsPubKeys[users[3]] = pubKey
    DepositAsset(partyId=users[3],
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    transferStrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        transfers_subscribe_req,
                        grpc_stub_trd_data)
    yield
    assert GetActiveNetworkOrder() is None


@pytest.mark.asyncio
async def test_CheckFeesAggressiveSell(
        grpc_stub_trd_data,
        rp_logger, GetMarketAcctBal,
        CheckOrderOnStream,
        Limit_Order_Submit,
        CheckTrade, GetMarketData,
        CheckMarketAcctBal,
        GetInfraAccountBal, FindTradeInEventBus,
        CheckBalTransfers, GetTxfrBalListFromEBus,
        EndAuction, EBusGetAllEvents):
    """
    Aggressive Sell order trade causes Seller to pay Fees.
    """
    global transferStrm
    infraFeeAccBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    liqFeeAccBal = GetMarketAcctBal(marketId=pytest.MrktID_Enacted,
                                    acctype='Liquidity',
                                    asset=pytest.AssetID_Enacted)
    oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    smkrFee = float(pytest.Mfee * 110000 * 6)
    sinfraFee = float(pytest.Ifee * 110000 * 6)
    sliqFee = float(pytest.Lfee * 110000 * 6)
    rp_logger.info("Step0. Calculate expected fees for the market/order")
    evtBusTypeList = [conftest.busEventTypeDict.get('Txfer')['Val'],
                      conftest.busEventTypeDict.get('Trade')['Val'],
                      conftest.busEventTypeDict.get('MarketData')['Val'],
                      conftest.busEventTypeDict.get('Account')['Val']]
    EndAuction(pytest.MrktID_Enacted, traders)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=15)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=6,
                       price=110000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get('Order')['Val']],
        tmout=5)
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=6,
                                 price=110000,
                                 side='Sell',
                                 trader=traders[1],
                                 tforce='GTC')
    ordEvts = EBusGetAllEvents(ebus_ord)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1], size=6,
                                price=110000,
                                status='Filled',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit',
                                ebusOrdList=ordEvts)
    assert ord_id is not None
    allEvents = EBusGetAllEvents(ebus)
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[traders[1]])
    assert ((conftest.txferTypeDict.get('PayMakerFee')['Name'],
             smkrFee) in txfrList)
    rp_logger.info("Step5. Check MakerFee amt received into "
                   "account via stream")
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[traders[0]],
        toAcct=conftest.walletsPubKeys[traders[0]])
    assert ((conftest.txferTypeDict.get('RecMakerFee')['Name'],
             smkrFee) in txfrList)
    assert FindTradeInEventBus(
        allEvents, sOrdId=ord_id, buyer=traders[0],
        seller=traders[1],
        price=110000, size=6, smkrFee=smkrFee,
        sinfraFee=sinfraFee,
        sliqFee=sliqFee)
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    assert infrBal == infraFeeAccBal, \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    currliqbal = GetMarketAcctBal(marketId=pytest.MrktID_Enacted,
                                  acctype='Liquidity',
                                  asset=pytest.AssetID_Enacted)
    assert currliqbal == liqFeeAccBal, \
        "LiqfeeAcc Bal. expected: {} Got: {}".format(liqFeeAccBal, currliqbal)
    # CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
    #                    acctype='Liquidity',
    #                    asset=pytest.AssetID_Enacted,
    #                    balance=liqFeeAccBal)
    new_oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    assert new_oi == oi + 6, 'OpenInterest mismatch'
    assert 110000 == GetMarketData(pytest.MrktID_Enacted, 'markPrice')


@pytest.mark.asyncio
async def test_CheckFeesAggressiveBuy(
        grpc_stub_trd_data, FindTradeInEventBus,
        CheckOrderOnStream, rp_logger,
        Limit_Order_Submit, EndLiqMonAuct,
        CheckBalTransfers, CheckTrade,
        GetInfraAccountBal, GetMarketAcctBal,
        CheckMarketAcctBal, GetMarketData,
        GetTxfrBalListFromEBus, EBusGetAllEvents
):
    """
    Aggressive Buy order trade causes Buyer to pay Fees.
    """
    infraFeeAccBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    liqFeeAccBal = GetMarketAcctBal(marketId=pytest.MrktID_Enacted,
                                    acctype='Liquidity',
                                    asset=pytest.AssetID_Enacted)
    oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    bmkrFee = math.ceil(float(pytest.Mfee * 120000 * 4))
    binfraFee = math.ceil(float(pytest.Ifee * 120000 * 4))
    bliqFee = math.ceil(float(pytest.Lfee * 120000 * 4))
    evtBusTypeList = [conftest.busEventTypeDict.get('Txfer')['Val'],
                      conftest.busEventTypeDict.get('Trade')['Val'],
                      conftest.busEventTypeDict.get('MarketData')['Val'],
                      conftest.busEventTypeDict.get('Account')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=15)
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=4,
                                 price=120000,
                                 side='Sell',
                                 trader=traders[1],
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1], size=4,
                                price=120000,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    assert ord_id is not None
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=4,
                       price=120000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[traders[0]])
    assert ((conftest.txferTypeDict.get('PayMakerFee')['Name'],
             bmkrFee) in txfrList)
    rp_logger.info("Step5. Check MakerFee amt received into "
                   "account via stream")
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        toAcct=conftest.walletsPubKeys[traders[1]])
    assert ((conftest.txferTypeDict.get('RecMakerFee')['Name'],
             bmkrFee) in txfrList)
    assert FindTradeInEventBus(
        allEvents, sOrdId=ord_id, buyer=traders[0],
        seller=traders[1],
        price=120000, size=4, bmkrFee=bmkrFee,
        binfraFee=binfraFee,
        bliqFee=bliqFee)
    # assert CheckBalTransfers(transferStrm, txfrRef='PayMakerFee',
    #                          asset=pytest.AssetID_Enacted,
    #                          accType='Maker', bal=bmkrFee)
    # assert CheckBalTransfers(transferStrm, txfrRef='RecMakerFee',
    #                          asset=pytest.AssetID_Enacted,
    #                          accType='General', bal=bmkrFee)
    # assert CheckTrade(
    #     tstrm, sOrdId=ord_id, buyer=traders[0],
    #     seller=traders[1], price=120000, size=4, bmkrFee=bmkrFee,
    #     binfraFee=binfraFee,
    #     bliqFee=bliqFee) is True
    infraFeeAccBal += binfraFee
    liqFeeAccBal += bliqFee
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    assert infrBal == infraFeeAccBal, \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    currliqbal = GetMarketAcctBal(marketId=pytest.MrktID_Enacted,
                                  acctype='Liquidity',
                                  asset=pytest.AssetID_Enacted)
    assert currliqbal == liqFeeAccBal, \
        "LiqfeeAcc Bal. expected: {} Got: {}".format(liqFeeAccBal, currliqbal)
    # CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
    #                    acctype='Liquidity',
    #                    asset=pytest.AssetID_Enacted,
    #                    balance=liqFeeAccBal)
    new_oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    assert new_oi == oi + 4, 'OpenInterest mismatch'
    assert 120000 == GetMarketData(pytest.MrktID_Enacted, 'markPrice')
    # CheckMarketData(marketId=pytest.MrktID_Enacted,
    #                 markPrice=100000,
    #                 openInterest=15)


@pytest.mark.asyncio
async def test_FillGTC_ToGTC(grpc_stub_trd_data, CheckOrderOnStream,
                             GetMarketAcctBal, Limit_Order_Submit,
                             CheckMarketAcctBal, GetMarketData,
                             GetInfraAccountBal, CheckTrade,
                             EndAuction, EBusGetAllEvents
                             ):
    """
    GTC order is matched with another GTC order.
    """
    global transferStrm
    infraFeeAccBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    liqFeeAccBal = GetMarketAcctBal(marketId=pytest.MrktID_Enacted,
                                    acctype='Liquidity',
                                    asset=pytest.AssetID_Enacted)
    oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    smkrFee = math.ceil(float(pytest.Mfee * 1000 * 9))
    sinfraFee = math.ceil(float(pytest.Ifee * 1000 * 9))
    sliqFee = math.ceil(float(pytest.Lfee * 1000 * 9))
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)
    EndAuction(pytest.MrktID_Enacted, traders)
    evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val']]
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList,
        tmout=5)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=9,
                       price=1000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')

    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=9,
                                 price=1000,
                                 side='Sell',
                                 trader=traders[1],
                                 tforce='GTC')
    ordEvts = EBusGetAllEvents(ebus_ord)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1], size=9,
                                price=1000,
                                status='Filled',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit',
                                ebusOrdList=ordEvts)
    assert ord_id is not None
    assert CheckTrade(
        tstrm, sOrdId=ord_id, buyer=traders[0],
        seller=traders[1],
        price=1000, size=9, smkrFee=smkrFee,
        sinfraFee=sinfraFee,
        sliqFee=sliqFee) is True
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    assert infrBal == infraFeeAccBal, \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    currliqbal = GetMarketAcctBal(marketId=pytest.MrktID_Enacted,
                                  acctype='Liquidity',
                                  asset=pytest.AssetID_Enacted)
    assert currliqbal == liqFeeAccBal, \
        "LiqfeeAcc Bal. expected: {} Got: {}".format(liqFeeAccBal, currliqbal)
    new_oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    assert new_oi == oi + 9, 'OpenInterest mismatch'
    assert 1000 == GetMarketData(pytest.MrktID_Enacted, 'markPrice')
    # CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
    #                    acctype='Liquidity',
    #                    asset=pytest.AssetID_Enacted,
    #                    balance='0')
    # CheckMarketData(marketId=pytest.MrktID_Enacted,
    #                 markPrice=100,
    #                 openInterest=34)


@pytest.mark.asyncio
async def test_FillGTT_ToGTT(CheckTrade, grpc_stub_trd_data,
                             CheckMarketAcctBal, Limit_Order_Submit,
                             GetInfraAccountBal, CheckOrderOnStream,
                             GetMarketAcctBal, GetMarketData,
                             EBusGetAllEvents):
    """
    GTT order is matched with another GTT order
    """
    global transferStrm
    infraFeeAccBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    liqFeeAccBal = GetMarketAcctBal(marketId=pytest.MrktID_Enacted,
                                    acctype='Liquidity',
                                    asset=pytest.AssetID_Enacted)
    oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    smkrFee = math.ceil(float(pytest.Mfee * 1200 * 30))
    sinfraFee = math.ceil(float(pytest.Ifee * 1200 * 30))
    sliqFee = math.ceil(float(pytest.Lfee * 1200 * 30))
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)
    evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val']]
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList,
        tmout=5)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=30,
                       price=1200,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTT',
                       expireInSecs=120)
    ord_ref = Limit_Order_Submit(
        market=pytest.MrktID_Enacted,
        size=30,
        price=1200,
        side='Sell',
        trader=traders[1],
        tforce='GTT',
        expireInSecs=120)
    ordEvts = EBusGetAllEvents(ebus_ord)
    ord_id = CheckOrderOnStream(
        market=pytest.MrktID_Enacted,
        trader=traders[1],
        ordRef=ord_ref,
        size=30,
        status='Filled',
        tforce='GTT',
        ordtype='Limit',
        ebusOrdList=ordEvts)
    assert ord_id is not None
    assert CheckTrade(
        tstrm, sOrdId=ord_id, buyer=traders[0],
        seller=traders[1], price=1200, size=30, smkrFee=smkrFee,
        sinfraFee=sinfraFee,
        sliqFee=sliqFee) is True
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    assert infrBal == infraFeeAccBal, \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    currliqbal = GetMarketAcctBal(marketId=pytest.MrktID_Enacted,
                                  acctype='Liquidity',
                                  asset=pytest.AssetID_Enacted)
    assert currliqbal == liqFeeAccBal, \
        "LiqfeeAcc Bal. expected: {} Got: {}".format(liqFeeAccBal, currliqbal)
    # CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
    #                    acctype='Liquidity',
    #                    asset=pytest.AssetID_Enacted,
    #                    balance='0')
    new_oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    assert new_oi == oi + 30, 'OpenInterest mismatch'
    assert 1200 == GetMarketData(pytest.MrktID_Enacted, 'markPrice')
    # CheckMarketData(marketId=pytest.MrktID_Enacted,
    #                 markPrice=100,
    #                 openInterest=84)


@pytest.mark.asyncio
async def test_TradeGTC_ToIOC(grpc_stub_trd_data,
                              GetMarketAcctBal, Limit_Order_Submit,
                              Market_Order_Submit, EndAuction,
                              CheckOrderOnStream, CheckMarketAcctBal,
                              CheckTrade, GetMarketData,
                              GetInfraAccountBal):
    """
    GTC order is matched with another IOC order
    """
    infraFeeAccBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    liqFeeAccBal = GetMarketAcctBal(marketId=pytest.MrktID_Enacted,
                                    acctype='Liquidity',
                                    asset=pytest.AssetID_Enacted)
    oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    smkrFee = math.floor(float(pytest.Mfee * 1400 * 20))
    sinfraFee = math.floor(float(pytest.Ifee * 1400 * 20))
    sliqFee = math.floor(float(pytest.Lfee * 1400 * 20))
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)
    EndAuction(pytest.MrktID_Enacted, traders)
    Limit_Order_Submit(
        market=pytest.MrktID_Enacted,
        size=20,
        price=1400,
        side='Buy',
        trader=traders[0],
        tforce='GTC')
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=20,
                                  side='Sell',
                                  trader=traders[1],
                                  tforce='IOC')
    ord_id = CheckOrderOnStream(
        market=pytest.MrktID_Enacted,
        trader=traders[1],
        ordRef=ord_ref,
        size=20,
        status='Filled',
        tforce='IOC',
        ordtype='Market')
    assert isinstance(ord_id, str)
    assert CheckTrade(
        tstrm, sOrdId=ord_id, buyer=traders[0],
        seller=traders[1], price=1400, size=20, smkrFee=smkrFee,
        sinfraFee=sinfraFee,
        sliqFee=sliqFee) is True
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    assert infrBal == infraFeeAccBal, \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    currliqbal = GetMarketAcctBal(marketId=pytest.MrktID_Enacted,
                                  acctype='Liquidity',
                                  asset=pytest.AssetID_Enacted)
    assert currliqbal == liqFeeAccBal, \
        "LiqfeeAcc Bal. expected: {} Got: {}".format(liqFeeAccBal, currliqbal)
    # CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
    #                    acctype='Liquidity',
    #                    asset=pytest.AssetID_Enacted,
    #                    balance='0')
    new_oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    assert new_oi == oi + 20, 'OpenInterest mismatch'
    assert 1400 == GetMarketData(pytest.MrktID_Enacted, 'markPrice')
    # CheckMarketData(marketId=pytest.MrktID_Enacted,
    #                 markPrice=100,
    #                 openInterest=134)


@pytest.mark.asyncio
async def test_TradeGTC_ToFOK(grpc_stub_trd_data,
                              Market_Order_Submit, CheckMarketAcctBal,
                              CheckOrderOnStream, CheckTrade,
                              GetInfraAccountBal, Limit_Order_Submit,
                              GetMarketData, GetMarketAcctBal):
    """
    GTC order is matched with another FOK order
    """
    infraFeeAccBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    liqFeeAccBal = GetMarketAcctBal(marketId=pytest.MrktID_Enacted,
                                    acctype='Liquidity',
                                    asset=pytest.AssetID_Enacted)
    oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    smkrFee = math.ceil(float(pytest.Mfee * 1500 * 25))
    sinfraFee = math.ceil(float(pytest.Ifee * 1500 * 25))
    sliqFee = math.ceil(float(pytest.Lfee * 1500 * 25))
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=25,
                       price=1500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    ord_ref = Market_Order_Submit(
        market=pytest.MrktID_Enacted, size=25, side='Sell',
        trader=traders[1],
        tforce='FOK')
    ord_id = CheckOrderOnStream(
        market=pytest.MrktID_Enacted,
        trader=traders[1],
        ordRef=ord_ref, size=25,
        status='Filled',
        tforce='FOK',
        ordtype='Market')
    assert CheckTrade(
        tstrm, sOrdId=ord_id, buyer=traders[0],
        seller=traders[1], price=1500, size=25, smkrFee=smkrFee,
        sinfraFee=sinfraFee,
        sliqFee=sliqFee) is True
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    assert infrBal == infraFeeAccBal, \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    currliqbal = GetMarketAcctBal(marketId=pytest.MrktID_Enacted,
                                  acctype='Liquidity',
                                  asset=pytest.AssetID_Enacted)
    assert currliqbal == liqFeeAccBal, \
        "LiqfeeAcc Bal. expected: {} Got: {}".format(liqFeeAccBal, currliqbal)
    # CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
    #                    acctype='Liquidity',
    #                    asset=pytest.AssetID_Enacted,
    #                    balance='0')
    new_oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    assert new_oi == oi + 25, 'OpenInterest mismatch'
    assert 1500 == GetMarketData(pytest.MrktID_Enacted, 'markPrice')
    # CheckMarketData(marketId=pytest.MrktID_Enacted,
    #                 markPrice=100,
    #                 openInterest=162)


# def test_TradesByParty(grpc_stub_trd_data):
#     """
#     Check trades from the parties that traded in previous
#     tests.
#     """
#     request = trd.TradesByPartyRequest(
#         party_id=conftest.walletsPubKeys[traders[0]])
#     response = grpc_stub_trd_data.TradesByParty(request)
#     tt_1_jsons = json.loads(MessageToJson(response,
#                                           including_default_value_fields=True))
#     request = trd.TradesByPartyRequest(
#         party_id=conftest.walletsPubKeys[traders[1]])
#     response = grpc_stub_trd_data.TradesByParty(request)
#     tt_2_jsons = json.loads(MessageToJson(response,
#                                           including_default_value_fields=True))
#     assert (len(tt_1_jsons['trades']) == len(tt_2_jsons['trades']))


# def test_PositionsByParty(grpc_stub_trd_data):
#     """
#     Check positions of the parties that
#     traded in previous tests.
#     """
#     request = trd.PositionsByPartyRequest(
#         party_id=conftest.walletsPubKeys[traders[0]])
#     response = grpc_stub_trd_data.PositionsByParty(request)
#     tt_1_jsons = json.loads(MessageToJson(response,
#                                           including_default_value_fields=True))
#     request = trd.PositionsByPartyRequest(
#         party_id=conftest.walletsPubKeys[traders[1]])
#     response = grpc_stub_trd_data.PositionsByParty(request)
#     tt_2_jsons = json.loads(MessageToJson(response,
#                                           including_default_value_fields=True))
#     # print(tt_2_jsons)
#     assert (abs(int(tt_1_jsons['positions'][0]['openVolume']))
#             == abs(int(tt_2_jsons['positions'][0]['openVolume'])))
#     assert (abs(int(tt_1_jsons['positions'][0]['unrealisedPnl']))
#             == abs(int(tt_2_jsons['positions'][0]['unrealisedPnl'])))
#     assert (abs(int(tt_1_jsons['positions'][0]['realisedPnl']))
#             == abs(int(tt_2_jsons['positions'][0]['realisedPnl'])))
#     assert (int(tt_1_jsons['positions'][0]['averageEntryPrice'])
#             == int(tt_2_jsons['positions'][0]['averageEntryPrice']))

@pytest.mark.asyncio
async def test_CloseOutTraderBuyOrders(Limit_Order_Submit,
                                       Market_Order_Submit,
                                       CheckTradesForParty,
                                       CheckPositionsForParty,
                                       CheckTraderAcctBal,
                                       AssertMarkPrice, EndAuction,
                                       AssertLastTrade, EBusGetAllEvents,
                                       CheckMarketAcctBal, grpc_stub_trd_data,
                                       CheckMarketData, CheckNetworkOrder):
    """
    Trader A has a Long orders position.
    Other traders trade and the mark price goes below
    traders position. Trader A must be closed out.
    """
    EndAuction(pytest.MrktID_Enacted, traders)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=100,
                       side='Buy',
                       trader=traders[5],
                       tforce='GTT',
                       expireInSecs=120)

    Limit_Order_Submit(
        market=pytest.MrktID_Enacted,
        size=5,
        price=100,
        side='Sell',
        trader=traders[6],
        tforce='GTT',
        expireInSecs=120)
    time.sleep(5)
    for i in range(0, 2):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=users[1],
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=users[2],
                           tforce='GTC')
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=150,
                           side='Sell',
                           trader=users[3],
                           tforce='GTC')
    time.sleep(5)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=25,
                       price=100,
                       side='Buy',
                       trader=traders[5],
                       tforce='GTC')
    Market_Order_Submit(market=pytest.MrktID_Enacted,
                        size=25,
                        side='Sell',
                        trader=traders[6],
                        tforce='FOK')
    time.sleep(5)
    # assert CheckTradesForParty(partyId=traders[5],
    #                            direction='seller',
    #                            nettradeType='CloseOutGood'
    #                            ) == 1
    assert CheckTradesForParty(partyId=users[2],
                               direction='buyer',
                               nettradeType='CloseOutBad'
                               ) == 1
    CheckNetworkOrder(partyId=users[2], side='Sell')
    CheckPositionsForParty(users[2], openVolume=0, unrealisedPNL=0,
                           realisedPNL=-104, averageEntryPrice=0)
    CheckTraderAcctBal(users[2], pytest.AssetID_Enacted,
                       'General', 0)
    CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='0')
    AssertMarkPrice(pytest.MrktID_Enacted, '100')
    AssertLastTrade(marketId=pytest.MrktID_Enacted,
                    price='100',
                    buyer='network',
                    seller=users[2],
                    size='4')
    # allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)


@pytest.mark.asyncio
async def test_CloseOutTraderSellOrders(
        Limit_Order_Submit,
        CheckTradesForParty,
        CheckPositionsForParty,
        grpc_stub_trd_data,
        CheckTraderAcctBal, EBusGetAllEvents,
        AssertLastTrade,
        GetTxfrBalListFromEBus,
        CheckMarketData, CheckMarketAcctBal,
        CheckNetworkOrder):
    """
    Trader has a Short orders position.
    Other traders trade and the mark price goes below
    traders orders price. Trader must be closed out.
    """
    evtBusTypeList = [conftest.busEventTypeDict.get('Txfer')['Val'],
                      conftest.busEventTypeDict.get('Distressed')['Val'],
                      conftest.busEventTypeDict.get('Trade')['Val'],
                      conftest.busEventTypeDict.get('PositionSettle')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=20,
                       side='Buy',
                       trader=traders[7],
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(
        market=pytest.MrktID_Enacted,
        size=5,
        price=20,
        side='Sell',
        trader=traders[8],
        tforce='GTT',
        expireInSecs=120)
    # time.sleep(5)
    # CheckMarketData(marketId=pytest.MrktID_Enacted,
    #                 markPrice=20,
    #                 openInterest=188)
    for i in range(0, 2):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=50,
                           side='Sell',
                           trader=traders[9],
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=20,
                           side='Sell',
                           trader=users[4],
                           tforce='GTC')
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=20,
                           side='Buy',
                           trader=traders[10],
                           tforce='GTC')
    time.sleep(5)
    # CheckMarketData(marketId=pytest.MrktID_Enacted,
    #                 markPrice=20,
    #                 openInterest=192)
    assert CheckTradesForParty(partyId=traders[9],
                               direction='buyer',
                               nettradeType='CloseOutGood'
                               ) == 2
    assert CheckTradesForParty(partyId=users[4],
                               direction='seller',
                               nettradeType='CloseOutBad'
                               ) == 1
    CheckNetworkOrder(partyId=users[4], side='Buy')
    CheckPositionsForParty(users[4], openVolume=0, unrealisedPNL=0,
                           realisedPNL=-102, averageEntryPrice=0)
    CheckTraderAcctBal(users[4], pytest.AssetID_Enacted,
                       'General', 0)
    CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='38')
    # AssertMarkPrice( pytest.MrktID_Enacted, '20')
    AssertLastTrade(marketId=pytest.MrktID_Enacted,
                    price='50',
                    buyer=users[4],
                    seller='network',
                    size='4')
    allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[users[4]],
        toAcct=conftest.walletsPubKeys[users[4]])
    assert (conftest.txferTypeDict.get('Confiscated')['Name'], 38) in txfrList
    # TO DO
    # assert FindTradeInEventBus(
    #     allEvents, sOrdId=ord_id, buyer='network',
    #     seller=traders[9],
    #     price=50, size=2, bmkrFee=smkrFee,
    #     binfraFee=sinfraFee,
    #     bliqFee=sliqFee)


def test_TradesByMarket(grpc_stub_trd_data):
    """
    Check trades for the market.
    """
    request = trd.TradesByMarketRequest(market_id=pytest.MrktID_Enacted)
    response = grpc_stub_trd_data.TradesByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (len(jsons['trades']) > 0)


def test_FillGTT_ToIOC(
        Limit_Order_Submit,
        CheckOrderOnStream,
        CheckTradeByOrderId,
        CheckMarketData, GetMarketData):
    """
    GTT trade is matched with an IOC trade
    """
    oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=1000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTT',
                       expireInSecs=120)
    ord_ref = Limit_Order_Submit(
        market=pytest.MrktID_Enacted,
        size=5,
        price=1000,
        side='Sell',
        trader=traders[1],
        tforce='GTT',
        expireInSecs=120)
    ord_id = CheckOrderOnStream(
        market=pytest.MrktID_Enacted,
        trader=traders[1],
        ordRef=ord_ref,
        size=5,
        status='Filled',
        tforce='GTT',
        ordtype='Limit')
    assert ord_id is not None
    time.sleep(3)
    assert CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer=traders[0],
        seller=traders[1],
        price='1000',
        size='5'
    )
    time.sleep(3)
    new_oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    assert new_oi == oi + 5, 'OpenInterest mismatch'
    assert 1000 == GetMarketData(pytest.MrktID_Enacted, 'markPrice')
    # CheckMarketData(marketId=pytest.MrktID_Enacted,
    #                 markPrice=100,
    #                 openInterest=242)


def test_FillGTT_ToFOK(
        Limit_Order_Submit,
        CheckOrderOnStream,
        CheckTradeByOrderId,
        Market_Order_Submit,
        GetMarketData):
    """
    GTT trade is matched with an FOK trade
    """
    oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=8,
                       price=1700,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTT',
                       expireInSecs=120)
    ord_ref = Market_Order_Submit(
        market=pytest.MrktID_Enacted,
        size=8,
        side='Sell',
        trader=traders[1],
        tforce='FOK')
    ord_id = CheckOrderOnStream(
        market=pytest.MrktID_Enacted,
        trader=traders[1],
        ordRef=ord_ref,
        size=8,
        status='Filled',
        tforce='FOK',
        ordtype='Market')
    assert ord_id is not None
    time.sleep(2)
    assert CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer=traders[0],
        seller=traders[1],
        price='1700',
        size='8'
    )
    time.sleep(3)
    new_oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    assert new_oi == oi + 8, 'OpenInterest mismatch'
    assert 1700 == GetMarketData(pytest.MrktID_Enacted, 'markPrice')


@pytest.mark.asyncio
async def test_MultiCloseOutTradersBuy(Limit_Order_Submit,
                                       Market_Order_Submit,
                                       DepositAsset,
                                       CheckTradesForParty,
                                       CheckPositionsForParty,
                                       CheckTraderAcctBal,
                                       AssertMarkPrice,
                                       AssertLastTrade,
                                       wallet_create_auth,
                                       CheckMarketAcctBal,
                                       CheckNetworkOrder):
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
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    ruser_5 = conftest.stringRand(10)
    print(ruser_5)
    pubKey = wallet_create_auth(ruser_5, conftest.good_pass)
    conftest.walletsPubKeys[ruser_5] = pubKey
    DepositAsset(partyId=ruser_5,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100)
    ruser_x = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_x, conftest.good_pass)
    conftest.walletsPubKeys[ruser_x] = pubKey
    DepositAsset(partyId=ruser_x,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100)
    ruser_6 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_6, conftest.good_pass)
    conftest.walletsPubKeys[ruser_6] = pubKey
    DepositAsset(partyId=ruser_6,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ruser_y = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_y, conftest.good_pass)
    conftest.walletsPubKeys[ruser_y] = pubKey
    DepositAsset(partyId=ruser_y,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ruser_10 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_10, conftest.good_pass)
    conftest.walletsPubKeys[ruser_10] = pubKey
    DepositAsset(partyId=ruser_10,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    ruser_11 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_11, conftest.good_pass)
    conftest.walletsPubKeys[ruser_11] = pubKey
    DepositAsset(partyId=ruser_11,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)

    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=100,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(
        market=pytest.MrktID_Enacted,
        size=5,
        price=100,
        side='Sell',
        trader=ruser_11,
        tforce='GTT',
        expireInSecs=120)
    time.sleep(3)
    # CheckMarketData(marketId= pytest.MrktID_Enacted,
    #                 markPrice=100,
    #                 openInterest=154)
    for i in range(0, 2):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=ruser_4,
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=ruser_5,
                           tforce='GTC')
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=150,
                           side='Sell',
                           trader=ruser_6,
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=ruser_x,
                           tforce='GTC')
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=150,
                           side='Sell',
                           trader=ruser_y,
                           tforce='GTC')
    time.sleep(3)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=8,
                       price=200,
                       side='Buy',
                       trader=traders[4],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=25,
                       price=100,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTC')
    Market_Order_Submit(market=pytest.MrktID_Enacted,
                        size=25,
                        side='Sell',
                        trader=ruser_11,
                        tforce='FOK')
    time.sleep(5)

    assert CheckTradesForParty(partyId=ruser_10,
                               direction='seller',
                               nettradeType='CloseOutGood'
                               ) == 1, "No network good closeout trade" \
                                       " for Seller: {}".format(
        conftest.walletsPubKeys[ruser_10]
    )
    assert CheckTradesForParty(partyId=ruser_5,
                               direction='buyer',
                               nettradeType='CloseOutBad'
                               ) == 1, "No network bad closeout trade" \
                                       " for Buyer: {}".format(
        conftest.walletsPubKeys[ruser_10]
    )
    assert CheckNetworkOrder(partyId=ruser_5, side='Sell') == 1
    assert CheckTradesForParty(partyId=ruser_x,
                               direction='buyer',
                               nettradeType='CloseOutBad'
                               ) == 1
    assert CheckNetworkOrder(partyId=ruser_x, side='Sell') == 1
    CheckPositionsForParty(ruser_5, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-104, averageEntryPrice=0)
    CheckTraderAcctBal(ruser_5, pytest.AssetID_Enacted,
                       'General', 0)
    CheckPositionsForParty(ruser_x, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-104, averageEntryPrice=0)
    CheckTraderAcctBal(ruser_x, pytest.AssetID_Enacted,
                       'General', 0)
    CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='0')
    AssertMarkPrice(pytest.MrktID_Enacted, '100')
    AssertLastTrade(marketId=pytest.MrktID_Enacted,
                    price='100',
                    buyer='network',
                    seller=ruser_x,
                    size='4')


def test_NoTradeGTC_ToStopped(
        Market_Order_Submit,
        Verify_Order, CheckOrderOnStream,
        Limit_Order_Submit,
        Get_Order_ById, GetMarkPrice,
):
    """
    GTC order is not matched with Rejected order
    """
    mprice = int(GetMarkPrice(marketId=pytest.MrktID_Enacted))
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=20,
                                 price=mprice * 5,
                                 side='Buy',
                                 trader=traders[3],
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(
        market=pytest.MrktID_Enacted,
        trader=traders[3],
        ordRef=ord_ref,
        size=20,
        status='Active',
        tforce='GTC',
        ordtype='Limit')
    assert ord_id is not None
    ord_ref = Market_Order_Submit(
        market=pytest.MrktID_Enacted, size=2000, side='Sell',
        trader=traders[4],
        tforce='FOK')
    assert CheckOrderOnStream(
        market=pytest.MrktID_Enacted,
        trader=traders[4],
        ordRef=ord_ref,
        size=2000,
        side='Sell',
        status='Stopped',
        tforce='FOK',
        ordtype='Market')
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[3],
                 size='20',
                 price=str(mprice * 5),
                 remaining='20',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')


def test_NoTradeGTC_ToExpiredGTT(
        CheckOrderOnStream,
        Verify_Order, Limit_Order_Submit,
        Get_Order_ById, GetMarkPrice,
        CheckMarketData):
    """
    GTC order is not matched with GTT
    order that has Expired.
    """
    mprice = int(GetMarkPrice(marketId=pytest.MrktID_Enacted))
    # print(mprice)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=20,
                       price=mprice * 10,
                       side='Buy',
                       trader=traders[3],
                       tforce='GTT',
                       expireInSecs=4)
    time.sleep(5)
    ord_ref = Limit_Order_Submit(
        market=pytest.MrktID_Enacted, size=20, side='Sell',
        price=mprice * 10,
        trader=traders[4],
        tforce='GTC')
    ord_id = CheckOrderOnStream(
        market=pytest.MrktID_Enacted,
        trader=traders[4],
        ordRef=ord_ref,
        size=20,
        side='Sell',
        status='Active',
        tforce='GTC',
        ordtype='Limit')

    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[4],
                 size='20',
                 price=str(mprice * 10),
                 tif='GTC',
                 status='Active',
                 side='Sell',
                 kind='Limit')
    CheckMarketData(marketId=pytest.MrktID_Enacted,
                    markPrice=100)


@pytest.mark.parametrize(
    'order_param',
    ([[19, 10, 'Buy', traders[11], 'GTC',
       19, 500, 'Sell', traders[12], 'GTC',
       19, 12, 'Buy', traders[13], 'GTC',
       19, 12, 'Sell', traders[14], 'GTC',
       38, 9272]]),
    indirect=True
)
@pytest.mark.asyncio
async def test_FullyFillPosFees(grpc_stub_trd_data,
                                Limit_Order_Submit,
                                order_param, CheckMarketAcctBal,
                                GetMarketData, GetMarketAcctBal,
                                AssertPositions, GetInfraAccountBal):
    """
    Check Positions, Infra, Liquidity, OpenInterest when orders are
    fully matched.
    """
    infraFeeAccBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    liqFeeAccBal = GetMarketAcctBal(marketId=pytest.MrktID_Enacted,
                                    acctype='Liquidity',
                                    asset=pytest.AssetID_Enacted)
    oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    # pos_sub_1 = await asyncio.get_event_loop(). \
    #     run_in_executor(_executor,
    #                     party_positions_sub,
    #                     conftest.walletsPubKeys[order_param[3]],
    #                     grpc_stub_trd_data)
    pos_sub_2 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.party_positions_sub,
                        conftest.walletsPubKeys[order_param[8]],
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])

    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[5],
                       price=order_param[6],
                       side=order_param[7],
                       trader=order_param[8],
                       tforce=order_param[9])
    # AssertPositions(pos_sub_1,
    #                 partyId=order_param[3],
    #                 openVol=order_param[0],
    #                 avgEntryPrc=order_param[1],
    #                 realisedPnL=0,
    #                 unrealisedPnL=0)
    AssertPositions(pos_sub_2,
                    partyId=order_param[8],
                    openVol=-int(order_param[5]),
                    avgEntryPrc=order_param[6],
                    realisedPnL=0,
                    unrealisedPnL=0)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[10],
                       price=order_param[11],
                       side=order_param[12],
                       trader=order_param[13],
                       tforce=order_param[14])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[15],
                       price=order_param[16],
                       side=order_param[17],
                       trader=order_param[18],
                       tforce=order_param[19])
    # AssertPositions(pos_sub_1,
    #                 partyId=order_param[3],
    #                 openVol=order_param[0],
    #                 avgEntryPrc=order_param[1],
    #                 realisedPnL=0,
    #                 unrealisedPnL=order_param[20])

    AssertPositions(pos_sub_2,
                    partyId=order_param[8],
                    openVol=-int(order_param[5]),
                    avgEntryPrc=order_param[6],
                    realisedPnL=0,
                    unrealisedPnL=order_param[21])
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    print(infrBal)
    infraFeeAccBal += 13
    assert infrBal == infraFeeAccBal, \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    liqFeeAccBal += 3171
    print(liqFeeAccBal)
    currliqbal = GetMarketAcctBal(marketId=pytest.MrktID_Enacted,
                                  acctype='Liquidity',
                                  asset=pytest.AssetID_Enacted)
    assert currliqbal == liqFeeAccBal, \
        "LiqfeeAcc Bal. expected: {} Got: {}".format(liqFeeAccBal, currliqbal)
    # CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
    #                    acctype='Liquidity',
    #                    asset=pytest.AssetID_Enacted,
    #                    balance='0')
    new_oi = GetMarketData(pytest.MrktID_Enacted, 'openInterest')
    print(new_oi)
    assert new_oi == oi + 38, 'OpenInterest mismatch'


@pytest.mark.parametrize(
    'order_param',
    ([[10, 15, 'Buy', traders[15], 'GTC',
       10, 'Sell', traders[16], 'IOC',
       15, 20, 'Buy', traders[17], 'GTC',
       20, 20, 'Sell', traders[18], 'GTC',
       10, 25, 'Buy', traders[17], 'GTC',
       10, 20, 'Sell', traders[15], 'GTC',
       5, 15, 50, 50, 25, 21, 0, 100,
       5, 'Buy', traders[16], 'IOC',
       ]]),
    indirect=True
)
@pytest.mark.asyncio
async def test_PartialFills(grpc_stub_trd_data,
                            Limit_Order_Submit, GetMDatalListFromEBus,
                            order_param, CheckMrktDataStream,
                            Market_Order_Submit, GetAccBalListFromEBus,
                            EBusMarketAccounts, CheckMarketAcctBal,
                            GetInfraAccountBal, EBusGetAllEvents):
    """
        Check Positions, Infra, Liquidity, OpenInterest when orders are
        partially matched.
        """
    evtBusTypeList = [conftest.busEventTypeDict.get('MarketData')['Val'],
                      conftest.busEventTypeDict.get('Account')['Val'],
                      conftest.busEventTypeDict.get('Trade')['Val'],
                      conftest.busEventTypeDict.get('PositionSettle')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    Market_Order_Submit(market=pytest.MrktID_Enacted,
                        size=order_param[5],
                        side=order_param[6],
                        trader=order_param[7],
                        tforce=order_param[8])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[9],
                       price=order_param[10],
                       side=order_param[11],
                       trader=order_param[12],
                       tforce=order_param[13])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[14],
                       price=order_param[15],
                       side=order_param[16],
                       trader=order_param[17],
                       tforce=order_param[18])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[19],
                       price=order_param[20],
                       side=order_param[21],
                       trader=order_param[22],
                       tforce=order_param[23])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[24],
                       price=order_param[25],
                       side=order_param[26],
                       trader=order_param[27],
                       tforce=order_param[28])
    # AssertPositions(pos_sub_1,
    #                 partyId=order_param[3],
    #                 openVol=order_param[29],
    #                 avgEntryPrc=order_param[30],
    #                 realisedPnL=order_param[31],
    #                 unrealisedPnL=order_param[32])
    # AssertPositions(pos_sub_2,
    #                 partyId=order_param[12],
    #                 openVol=order_param[33],
    #                 avgEntryPrc=order_param[34],
    #                 realisedPnL=order_param[35],
    #                 unrealisedPnL=order_param[36])

    # assert CheckMrktDataStream(ebus, marketId=pytest.MrktID_Enacted,
    #                            markPrice=25,
    #                            openInt=398,
    #                            mrktStatus='Continuous') is True
    # EBusMarketAccounts(ebus, marketId='!',
    #                    asset=pytest.AssetID_Enacted,
    #                    accType='Infra',
    #                    balance=1065)
    # EBusMarketAccounts(ebus,
    #                    marketId=pytest.MrktID_Enacted,
    #                    accType='Liquidity',
    #                    asset=pytest.AssetID_Enacted,
    #                    balance='313358')
    Market_Order_Submit(market=pytest.MrktID_Enacted,
                        size=order_param[37],
                        side=order_param[38],
                        trader=order_param[39],
                        tforce=order_param[40])
    allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    liqaccbalList = GetAccBalListFromEBus(
        allEvents, asset=pytest.AssetID_Enacted,
        marketId=pytest.MrktID_Enacted,
        accType='Liquidity',
        owner='*')
    print(liqaccbalList)
    infraaccbalList = GetAccBalListFromEBus(
        allEvents, asset=pytest.AssetID_Enacted,
        accType='Infra',
        owner='*')
    print(infraaccbalList)
    # mdList = ['markPrice', 'openInterest', 'marketTradingMode']
    # GetMDatalListFromEBus(eventsList=allEvents, mdList=mdList,
    #                       marketId=pytest.MrktID_Enacted,
    #                       )
    # assert CheckMrktDataStream(ebus, marketId=pytest.MrktID_Enacted,
    #                            markPrice=20,
    #                            openInt=393,
    #                            mrktStatus='Continuous') is True


@pytest.mark.parametrize(
    'order_param',
    ([[10, 15, 'Buy', traders[19], 'GTC',
       10, 'Sell', traders[19], 'IOC',
       15, 20, 'Buy', traders[19], 'GTC',
       20, 20, 'Sell', traders[19], 'GTC',
       10, 25, 'Buy', traders[19], 'GTC',
       10, 20, 'Sell', traders[19], 'GTC'
       ]]),
    indirect=True
)
@pytest.mark.asyncio
async def test_MultiWashTrades(
        Limit_Order_Submit,
        order_param, grpc_stub_trd_data,
        CheckPositionsForParty, Market_Order_Submit,
        CheckMrktDataStream, EBusMarketAccounts):
    # evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_MARKET_DATA,
    #                   events.BusEventType.BUS_EVENT_TYPE_ACCOUNT]
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    Market_Order_Submit(market=pytest.MrktID_Enacted,
                        size=order_param[5],
                        side=order_param[6],
                        trader=order_param[7],
                        tforce=order_param[8])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[9],
                       price=order_param[10],
                       side=order_param[11],
                       trader=order_param[12],
                       tforce=order_param[13])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[14],
                       price=order_param[15],
                       side=order_param[16],
                       trader=order_param[17],
                       tforce=order_param[18])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[19],
                       price=order_param[20],
                       side=order_param[21],
                       trader=order_param[22],
                       tforce=order_param[23])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[24],
                       price=order_param[25],
                       side=order_param[26],
                       trader=order_param[27],
                       tforce=order_param[28])
    # assert CheckMrktDataStream(ebus, marketId=pytest.MrktID_Enacted,
    #                            markPrice=20,
    #                            openInt=393,
    #                            mrktStatus='Continuous') is True
    CheckPositionsForParty(
        order_param[3], openVolume=0, unrealisedPNL=0,
        realisedPNL=0, averageEntryPrice=0)
    # EBusMarketAccounts(ebus, marketId='!',
    #                    asset=pytest.AssetID_Enacted,
    #                    accType='Infra',
    #                    balance=1066)
    # EBusMarketAccounts(ebus,
    #                    marketId=pytest.MrktID_Enacted,
    #                    accType='Liquidity',
    #                    asset=pytest.AssetID_Enacted,
    #                    balance='313388')


@pytest.mark.parametrize(
    'order_param',
    ([[10, 10000, 'Buy', traders[20], 'GTC',
       10, 'Sell', traders[21], 'IOC',
       15, 11000, 'Buy', traders[20], 'GTC',
       20, 11000, 'Sell', traders[21], 'GTC',
       10, 12000, 'Buy', traders[22], 'GTC',
       10, 12000, 'Sell', traders[21], 'GTC',
       15, 12000, 'Sell', traders[21], 'GTC',
       10, 12000, 'Buy', traders[22], 'GTC'
       ]]),
    indirect=True
)
@pytest.mark.asyncio
async def test_CheckMakeRecFees(grpc_stub_trd_data,
                                Limit_Order_Submit,
                                Market_Order_Submit,
                                order_param, EBusMarketAccounts,
                                CheckBalTransfers):
    """
    Check transfer fees for the Recv and Maker.
    Check fees credited/debited to
    General and Margin accounts.
    """
    global transferStrm
    transferStrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.transfers_subscribe_req,
                        grpc_stub_trd_data)
    # evtBusTypeList = [
    #     conftest.busEventTypeDict.get('Account')['Val']]
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList)
    smkrFee = math.ceil(float(pytest.Mfee * 1000 * order_param[0]))
    # sinfraFee = \
    # math.ceil(float(pytest.Ifee * order_param[1] * order_param[0]))
    # sliqFee = float(pytest.Lfee * order_param[1] * order_param[0])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    Market_Order_Submit(market=pytest.MrktID_Enacted,
                        size=order_param[5],
                        side=order_param[6],
                        trader=order_param[7],
                        tforce=order_param[8])
    assert CheckBalTransfers(transferStrm, txfrRef='PayMakerFee',
                             asset=pytest.AssetID_Enacted,
                             accType='Maker', bal=smkrFee)
    assert CheckBalTransfers(transferStrm, txfrRef='RecMakerFee',
                             asset=pytest.AssetID_Enacted,
                             accType='General', bal=smkrFee), True
    # EBusMarketAccounts(ebus, marketId='!',
    #                    asset=pytest.AssetID_Enacted,
    #                    accType='Infra',
    #                    balance=1077)
    smkrFee = math.ceil(float(pytest.Mfee * order_param[0] * 25))
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[9],
                       price=order_param[10],
                       side=order_param[11],
                       trader=order_param[12],
                       tforce=order_param[13])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[14],
                       price=order_param[15],
                       side=order_param[16],
                       trader=order_param[17],
                       tforce=order_param[18])
    assert CheckBalTransfers(transferStrm, txfrRef='PayMakerFee',
                             asset=pytest.AssetID_Enacted,
                             accType='Maker', bal=smkrFee)
    assert CheckBalTransfers(transferStrm, txfrRef='RecMakerFee',
                             asset=pytest.AssetID_Enacted,
                             accType='General', bal=smkrFee)
    # EBusMarketAccounts(ebus, marketId='!',
    #                    asset=pytest.AssetID_Enacted,
    #                    accType='Infra',
    #                    balance=1142)
    bmkrFee = math.ceil(
        float(pytest.Mfee * order_param[19] * 1000))
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[19],
                       price=order_param[20],
                       side=order_param[21],
                       trader=order_param[22],
                       tforce=order_param[23])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[24],
                       price=order_param[25],
                       side=order_param[26],
                       trader=order_param[27],
                       tforce=order_param[28])
    assert CheckBalTransfers(transferStrm, txfrRef='PayMakerFee',
                             asset=pytest.AssetID_Enacted,
                             accType='Maker', bal=bmkrFee)
    assert CheckBalTransfers(transferStrm, txfrRef='RecMakerFee',
                             asset=pytest.AssetID_Enacted,
                             accType='General', bal=bmkrFee)
    # EBusMarketAccounts(ebus, marketId='!',
    #                    asset=pytest.AssetID_Enacted,
    #                    accType='Infra',
    #                    balance=1252)
    smkrFee = math.ceil(
        float(pytest.Mfee * order_param[19] * 11000) / 2)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[29],
                       price=order_param[30],
                       side=order_param[31],
                       trader=order_param[32],
                       tforce=order_param[33])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[34],
                       price=order_param[35],
                       side=order_param[36],
                       trader=order_param[37],
                       tforce=order_param[38])
    assert CheckBalTransfers(transferStrm, txfrRef='PayMakerFee',
                             asset=pytest.AssetID_Enacted,
                             accType='Maker', bal=smkrFee)
    assert CheckBalTransfers(transferStrm, txfrRef='RecMakerFee',
                             asset=pytest.AssetID_Enacted,
                             accType='General', bal=smkrFee)
    # EBusMarketAccounts(ebus, marketId='!',
    #                    asset=pytest.AssetID_Enacted,
    #                    accType='Infra',
    #                    balance=1307)


@pytest.mark.asyncio
async def test_MultiMarketTrades(wallet_create_auth, grpc_stub_trd_data,
                                 DepositAsset, CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 GetMarketAcctBal, CheckTrade,
                                 GetFeeFactorForMarket, GetInfraAccountBal,
                                 CheckMarketAcctBal, CheckMarketData,
                                 ):
    """
    Trading is occuring across different Markets.
    Fees account balances are correctly updated.
    """
    (builtinMfee, builtinLfee, builtinIfee) = GetFeeFactorForMarket(
        pytest.MrktID_1_Enacted)

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    ruser_1 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_1, conftest.good_pass)
    conftest.walletsPubKeys[ruser_1] = pubKey
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    ruser_2 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_2, conftest.good_pass)
    conftest.walletsPubKeys[ruser_2] = pubKey
    DepositAsset(partyId=ruser_2,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    smkrFee = math.ceil(float(pytest.Mfee * 10000 * 5))
    sinfraFee = math.ceil(float(pytest.Ifee * 10000 * 5))
    sliqFee = math.ceil(float(pytest.Lfee * 10000 * 5))
    bmkrFee_1 = math.ceil(float(builtinMfee * 5000 * 10))
    binfraFee_1 = math.ceil(float(builtinIfee * 5000 * 10))
    bliqFee_1 = math.ceil(float(builtinLfee * 5000 * 10))
    infraFeeAccBal = int(GetInfraAccountBal(pytest.AssetID_Enacted))
    liqFeeAccBal = GetMarketAcctBal(marketId=pytest.MrktID_Enacted,
                                    acctype='Liquidity',
                                    asset=pytest.AssetID_Enacted)
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[ruser],
                        grpc_stub_trd_data)
    tstrm_1 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        pytest.MrktID_1_Enacted,
                        conftest.walletsPubKeys[ruser],
                        grpc_stub_trd_data)
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=5,
                                 price=10000,
                                 side='Buy',
                                 trader=ruser,
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=ruser, size=5,
                                price=10000,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    assert ord_id is not None
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                                 size=10,
                                 price=5000,
                                 side='Sell',
                                 trader=ruser,
                                 tforce='GTC')
    ord_id_1 = CheckOrderOnStream(market=pytest.MrktID_1_Enacted,
                                  trader=ruser, size=10,
                                  price=5000,
                                  status='Active',
                                  ordRef=ord_ref,
                                  tforce='GTC',
                                  ordtype='Limit')
    assert ord_id_1 is not None
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=10000,
                       side='Sell',
                       trader=traders[0],
                       tforce='GTC')
    infraFeeAccBal += sinfraFee
    Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                       size=10,
                       price=5000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    infraFeeAccBal += binfraFee_1
    assert CheckTrade(tstrm, bOrdId=ord_id, smkrFee=smkrFee,
                      sinfraFee=sinfraFee,
                      sliqFee=sliqFee) is True
    liqFeeAccBal += sliqFee
    assert CheckTrade(tstrm_1, sOrdId=ord_id_1, bmkrFee=bmkrFee_1,
                      binfraFee=binfraFee_1,
                      bliqFee=bliqFee_1) is True
    time.sleep(2)
    infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    assert infrBal == infraFeeAccBal, \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
                       acctype='Liquidity',
                       asset=pytest.AssetID_Enacted,
                       balance=liqFeeAccBal)
    # CheckMarketData(marketId=pytest.MrktID_Enacted,
    #                 markPrice=10000,
    #                 openInterest=445)
    # CheckMarketData(marketId=pytest.MrktID_1_Enacted,
    #                 markPrice=5000,
    #                 openInterest=15)


def test_SubmitInvalidTiFs(
        CheckOrderOnStream,
        PrepSub_Args_Order,
        Limit_Order_Submit
):
    """
    Submits both Limit and Market
    GFA orders during Continuous trading.
    Orders are Rejected as the trading mode
    is Continuous.
    """

    ord_ref = Limit_Order_Submit(
        market=pytest.MrktID_Enacted, size=5, side='Sell',
        price=10000,
        trader=traders[1],
        tforce='GFA')
    assert CheckOrderOnStream(
        market=pytest.MrktID_Enacted,
        trader=traders[1],
        ordRef=ord_ref,
        size=5,
        side='Sell',
        status='Rejected',
        reason='GFADuringContinuous',
        tforce='GFA',
        ordtype='Limit') is not None

    PrepSub_Args_Order(marketId=pytest.MrktID_Enacted,
                       size=10,
                       side='Buy',
                       trader=traders[0],
                       ordType='Market',
                       tif='GFA',
                       errMsg="invalid time in force for market order")


@pytest.mark.asyncio
async def test_Fill_GFN_To_GFN(
        grpc_stub_trd_data,
        CheckTrade, CheckOrderOnStream,
        Limit_Order_Submit,
        GetMarkPrice
):
    """
    GFN order is submitted and it trades
    with another GFN order.
    Correct Fees are generated on the trade.
    """
    mprice = int(GetMarkPrice(marketId=pytest.MrktID_Enacted))
    smkrFee = math.ceil(float(pytest.Mfee * mprice * 10))
    sinfraFee = math.ceil(float(pytest.Ifee * mprice * 10))
    sliqFee = math.ceil(float(pytest.Lfee * mprice * 10))
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=10,
                       price=mprice,
                       side='Buy',
                       trader=traders[1],
                       tforce='GFN')
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=mprice,
                                   side='Sell',
                                   trader=traders[0],
                                   tforce='GFN')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=10,
                                price=mprice, status='Filled',
                                ordRef=ord_ref_1,
                                tforce='GFN',
                                ordtype='Limit')
    assert CheckTrade(tstrm, sOrdId=ord_id, buyer=traders[1],
                      seller=traders[0],
                      price=mprice, size=10, smkrFee=smkrFee,
                      sinfraFee=sinfraFee,
                      sliqFee=sliqFee) is True


@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'
                                       ],
                         indirect=True)
@pytest.mark.asyncio
async def test_Fill_GFN_To_IOC_FOK(
        grpc_stub_trd_data,
        EBusTrades, CheckOrderOnStream,
        Limit_Order_Submit,
        GetMarkPrice, param_req
):
    """
    GFN order is submitted and it trades
    with another IOC/FOK order.
    Correct Fees are generated on the trade.
    """
    mprice = int(GetMarkPrice(marketId=pytest.MrktID_Enacted))
    smkrFee = math.ceil(float(pytest.Mfee * mprice * 10))
    sinfraFee = math.ceil(float(pytest.Ifee * mprice * 10))
    sliqFee = math.ceil(float(pytest.Lfee * mprice * 10))
    evtBusTypeList = [conftest.busEventTypeDict.get('Trade')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=10)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=10,
                       side='Buy',
                       price=mprice,
                       trader=traders[1],
                       tforce='GFN')
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   side='Sell',
                                   price=mprice,
                                   trader=traders[0],
                                   tforce=param_req)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=10,
                                price=int(mprice), status='Filled',
                                ordRef=ord_ref_1,
                                tforce=param_req,
                                ordtype='Limit')
    assert EBusTrades(ebus, sOrdId=ord_id, buyer=traders[1],
                      seller=traders[0],
                      price=mprice, size=10, smkrFee=smkrFee,
                      sinfraFee=sinfraFee,
                      sliqFee=sliqFee) is True


# @pytest.mark.trd
# def test_Fill_GFN_To_GFN(
#         grpc_stub_trd_data,
#         CheckTrade, CheckOrderOnStream,
#         Limit_Order_Submit,
#         GetMarkPrice
# ):
#     """
#     GFN order is submitted and it trades
#     with another GFN order.
#     Correct Fees are generated on the trade.
#     """
#     Limit_Order_Submit(market=pytest.MrktID_Enacted,
#                        size=15,
#                        price=20,
#                        side='Buy',
#                        trader=traders[1],
#                        tforce='GFN')
#     Limit_Order_Submit(market=pytest.MrktID_Enacted,
#                        size=15,
#                        price=12000,
#                        side='Sell',
#                        trader=traders[2],
#                        tforce='GFN')
#     time.sleep(3)

@pytest.mark.parametrize(
    'order_param',
    (
            [[59, 10, 'Sell', traders[2], 'GFN',
              10, 'Buy', traders[6], 'GTC', 'bestBidPrice', -10,
              'bestStaticBidPrice']]
    ),
    indirect=True
)
@pytest.mark.asyncio
async def test_PeggedPassiveBuy(
        grpc_stub_trd_data, Pegged_Order_Submit,
        EBusTrades, CheckOrderOnStream, order_param,
        Limit_Order_Submit, EBusGetAllEvents, MarketDepthStream,
        GetPartyPosition, GetMarketData, FindTradeInEventBus
):
    """
    Pegged orders are automatically Filled
    as Passive Buys.
    Correct Fees are generated on the trade.
    """
    ref = int(GetMarketData(pytest.MrktID_Enacted,
                            marketData=order_param[11]))
    expectedPrice = ref + order_param[10]
    smkrFee = math.ceil(float(pytest.Mfee * expectedPrice * 10))
    sinfraFee = math.ceil(float(pytest.Ifee * expectedPrice * 10))
    sliqFee = math.ceil(float(pytest.Lfee * expectedPrice * 10))
    evtBusTypeList = [conftest.busEventTypeDict.get('Trade')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=15)
    expireAt = None
    if order_param[8] == 'GTT':
        expireAt = 60
    ovbef = GetPartyPosition(trader=order_param[7], posFld='openVolume')
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[5],
                               side=order_param[6],
                               trader=order_param[7],
                               tforce=order_param[8],
                               pegRef=order_param[9],
                               pegOffset=order_param[10],
                               expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[7],
                              size=order_param[5],
                              ordRef=oref,
                              tforce=order_param[8],
                              ordtype='Limit',
                              pegOrdRef=order_param[9],
                              pegOrdOff=order_param[10]) is not None
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=order_param[0],
                              price=order_param[1],
                              side=order_param[2],
                              trader=order_param[3],
                              tforce=order_param[4])
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=order_param[3],
                                size=order_param[0],
                                price=expectedPrice,
                                status='Filled',
                                ordRef=oref,
                                tforce=order_param[4],
                                ordtype='Limit'
                                )
    trades = EBusGetAllEvents(ebus)
    assert FindTradeInEventBus(
        trades, sOrdId=ord_id, buyer=order_param[7],
        seller=order_param[3],
        price=expectedPrice, size=order_param[5], smkrFee=smkrFee,
        sinfraFee=sinfraFee,
        sliqFee=sliqFee)
    ovaft = GetPartyPosition(trader=order_param[7], posFld='openVolume')
    assert (int(ovbef) + order_param[5]) == int(ovaft), "OpenVolume mismatch"
    # print(trades)


@pytest.mark.parametrize(
    'order_param',
    (
            [[5, 'Sell', traders[6], 'GTC', 'bestOfferPrice', 1000,
              'bestStaticOfferPrice',
              5, 13000, 'Sell', traders[2], 'GFN',
              30, 14000, 'Buy', traders[3], 'GTC',
              ]]
    ),
    indirect=True)
@pytest.mark.asyncio
async def test_PeggedPassiveSell(
        grpc_stub_trd_data, Pegged_Order_Submit, Market_Order_Submit,
        EBusTrades, CheckOrderOnStream, order_param,
        Limit_Order_Submit, EBusGetAllEvents, MarketDepthStream,
        GetMarkPrice, GetMarketData, FindTradeInEventBus
):
    """
    Pegged orders are automatically Filled
    as Passive Sells.
    Correct Fees are generated on the trade.
    """
    ref = int(GetMarketData(pytest.MrktID_Enacted,
                            marketData=order_param[6]))
    print(ref)
    expectedPrice = ref + order_param[5]
    bmkrFee = math.ceil(float(pytest.Mfee * expectedPrice * order_param[0]))
    binfraFee = math.ceil(float(pytest.Ifee * expectedPrice * order_param[0]))
    bliqFee = math.ceil(float(pytest.Lfee * expectedPrice * order_param[0]))
    evtBusTypeList = [conftest.busEventTypeDict.get('Trade')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=15)
    Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                        size=order_param[0],
                        side=order_param[1],
                        trader=order_param[2],
                        tforce=order_param[3],
                        pegRef=order_param[4],
                        pegOffset=order_param[5])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[7],
                       price=order_param[8],
                       side=order_param[9],
                       trader=order_param[10],
                       tforce=order_param[11])
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=order_param[12],
                              price=order_param[13],
                              side=order_param[14],
                              trader=order_param[15],
                              tforce=order_param[16])
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=order_param[15],
                                size=order_param[12],
                                side=order_param[14],
                                price=order_param[13],
                                status='Filled',
                                ordRef=oref,
                                tforce=order_param[16],
                                ordtype='Limit'
                                )
    trades = EBusGetAllEvents(ebus)
    # print(trades)
    assert FindTradeInEventBus(
        trades, bOrdId=ord_id, buyer=order_param[15],
        seller=order_param[2],
        price=order_param[8], size=order_param[0], bmkrFee=bmkrFee,
        binfraFee=binfraFee,
        bliqFee=bliqFee)


@pytest.mark.parametrize(
    'order_param',
    (
            [[5, 'Sell', traders[6], 'GTC', 'bestOfferPrice', 1000,
              'bestStaticOfferPrice',
              5, 14000, 'Sell', traders[5], 'GFN',
              10, 15000, 'Buy', traders[6], 'GFN',
              6, 14000, 'Sell', traders[5], 'GFN',
              10, 15000, 'Buy', traders[6], 'GTC'
              ]]
    ),
    indirect=True)
@pytest.mark.asyncio
async def test_NoFillPeggedWashedTrade(
        grpc_stub_trd_data, Pegged_Order_Submit, Market_Order_Submit,
        EBusTrades, CheckOrderOnStream, order_param,
        Limit_Order_Submit, EBusGetAllEvents, MarketDepthStream,
        GetMarkPrice, GetMarketData, FindTradeInEventBus, Cancel_Order
):
    """
    Pegged order does not get Filled as Washed Trade would be
    be generated.
    """
    for i in range(len(traders)):
        Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[i])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=1,
                       price=10000,
                       side='Buy',
                       trader=traders[1],
                       tforce='GTC',
                       )
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=14000,
                       side='Sell',
                       trader=traders[2],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[7],
                       price=order_param[8],
                       side=order_param[9],
                       trader=order_param[10],
                       tforce=order_param[11])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[12],
                       price=order_param[13],
                       side=order_param[14],
                       trader=order_param[15],
                       tforce=order_param[16])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[17],
                       price=order_param[18],
                       side=order_param[19],
                       trader=order_param[20],
                       tforce=order_param[21])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[22],
                       price=order_param[23],
                       side=order_param[24],
                       trader=order_param[25],
                       tforce=order_param[26])
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              side=order_param[1],
                              price=0,
                              ordRef=oref,
                              status='Parked',
                              tforce=order_param[3],
                              ordtype='Limit',
                              pegOrdRef=order_param[4],
                              pegOrdOff=order_param[5]) is not None


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3282")
@pytest.mark.asyncio
async def test_MultiMarketCloseOutTradersBuy(
        Limit_Order_Submit,
        Market_Order_Submit,
        DepositAsset,
        CheckTradesForParty,
        CheckPositionsForParty,
        CheckTraderAcctBal,
        AssertMarkPrice, GetPartyAccountBal,
        AssertLastTrade, GetTxfrBalListFromEBus,
        wallet_create_auth, EBusGetAllEvents,
        CheckMarketAcctBal, grpc_stub_trd_data,
        CheckNetworkOrder, NewMarket):
    """
    Traders has a Long position on one market.
    Trader has a Short position on another market.
    Other traders trade and the mark price goes below
    so that Trader must be closed out on one market.
    Trader still has positions on another market.
    """
    ruser_4 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_4, conftest.good_pass)
    conftest.walletsPubKeys[ruser_4] = pubKey
    DepositAsset(partyId=ruser_4,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=900000)
    print(ruser_4, pubKey)
    ruser_5 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_5, conftest.good_pass)
    conftest.walletsPubKeys[ruser_5] = pubKey
    DepositAsset(partyId=ruser_5,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=2000)
    print(ruser_5, pubKey)
    ruser_10 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_10, conftest.good_pass)
    conftest.walletsPubKeys[ruser_10] = pubKey
    DepositAsset(partyId=ruser_10,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    ruser_11 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_11, conftest.good_pass)
    conftest.walletsPubKeys[ruser_11] = pubKey
    DepositAsset(partyId=ruser_11,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    # evtBusTypeList = [conftest.busEventTypeDict.get('Txfer')['Val'],
    #                   conftest.busEventTypeDict.get('Trade')['Val'],
    #                   conftest.busEventTypeDict.get('Account')['Val']]
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=1000,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(
        market=pytest.MrktID_Enacted,
        size=5,
        price=1000,
        side='Sell',
        trader=ruser_11,
        tforce='GTT',
        expireInSecs=120)
    Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                       size=5,
                       price=1000,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(
        market=pytest.MrktID_1_Enacted,
        size=5,
        price=1000,
        side='Sell',
        trader=ruser_11,
        tforce='GTT',
        expireInSecs=120)
    time.sleep(3)

    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=4,
                       price=1500,
                       side='Buy',
                       trader=ruser_5,
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=4,
                       price=1500,
                       side='Sell',
                       trader=ruser_4,
                       tforce='GTC')
    # Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
    #                    size=4,
    #                    price=1500,
    #                    side='Sell',
    #                    trader=ruser_5,
    #                    tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                       size=4,
                       price=1500,
                       side='Buy',
                       trader=ruser_4,
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                       size=4,
                       price=300,
                       side='Sell',
                       trader=ruser_11,
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=4,
                       price=300,
                       side='Buy',
                       trader=ruser_4,
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=4,
                       price=500,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                       size=4,
                       price=2500,
                       side='Sell',
                       trader=ruser_10,
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=4,
                       price=500,
                       side='Sell',
                       trader=ruser_11,
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                       size=4,
                       price=2500,
                       side='Buy',
                       trader=ruser_4,
                       tforce='GTC')
    # allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    # txfrList = GetTxfrBalListFromEBus(
    #     allEvents,
    #     fromAcct=conftest.walletsPubKeys[ruser_5],
    #     toAcct=conftest.walletsPubKeys[ruser_5])
    # assert (conftest.txferTypeDict.get('MtMLoss')['Name'],
    #         2024) in txfrList
    time.sleep(3)

    assert CheckNetworkOrder(partyId=ruser_5, side='Sell') == 1

    CheckPositionsForParty(ruser_5, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-2024, averageEntryPrice=0)
    CheckTraderAcctBal(ruser_5, pytest.AssetID_Enacted,
                       'General', 0)

    CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='0')
    assert GetPartyAccountBal(ruser_5, 'Margin',
                              pytest.AssetID_Enacted) == '0'
    # AssertMarkPrice(pytest.MrktID_Enacted, '100')
    # AssertLastTrade(marketId=pytest.MrktID_Enacted,
    #                 price='100',
    #                 buyer='network',
    #                 seller=ruser_x,
    #                 size='4')

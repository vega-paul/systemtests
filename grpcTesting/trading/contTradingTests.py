import json
import pytest
import time
from google.protobuf.json_format import MessageToJson
from google.protobuf.empty_pb2 import Empty
from grpcTesting import conftest
from proto.api import trading as trd
import asyncio
import string
import random
from concurrent.futures import ThreadPoolExecutor
import math

vt_req = trd.VegaTimeResponse()
MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'
_executor = ThreadPoolExecutor(200)


def silent_assert(func, *args, **kwargs):
    try:
        func(*args, **kwargs)
    except Exception as exc:
        print(exc.message)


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
        marketID=marketId, partyID=pubKey)
    return grpc_stub_trd_data.TradesSubscribe(
        trd_sub_req, timeout=5)


def transfers_subscribe_req(grpc_stub_trd_data):
    return grpc_stub_trd_data.TransferResponsesSubscribe(
        Empty(), timeout=90)


def party_positions_sub(pubKey, grpc_stub_trd_data):
    ppos_req = trd.PositionsSubscribeRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.PositionsSubscribe(
        ppos_req, timeout=10)


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def createWallets_topUpAccounts(grpc_stub_trd_data,
                                      wallet_create_auth,
                                      GetActiveNetworkOrder,
                                      FindAssetId,
                                      GetFeeFactorForMarket, DepositAsset):
    global infraFeeAccBal
    global liqFeeAccBal
    global transferStrm
    infraFeeAccBal = 0
    liqFeeAccBal = 0
    pytest.VUSD_ID = FindAssetId('VUSD')
    (pytest.Mfee, pytest.Lfee, pytest.Ifee) = GetFeeFactorForMarket(MarketID)
    print(pytest.Mfee, pytest.Lfee, pytest.Ifee)
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.VUSD_ID,
                     amount=10000000)
        print(trader, "- ", pubKey)
    pubKey = wallet_create_auth('tt_3', conftest.good_pass)
    conftest.walletsPubKeys['tt_3'] = pubKey
    DepositAsset(partyId='tt_3',
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=10000000)

    pubKey = wallet_create_auth('tt_4', conftest.good_pass)
    conftest.walletsPubKeys['tt_4'] = pubKey
    DepositAsset(partyId='tt_4',
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=500000)
    pubKey = wallet_create_auth('tt_5', conftest.good_pass)
    conftest.walletsPubKeys['tt_5'] = pubKey
    DepositAsset(partyId='tt_5',
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=100)

    pubKey = wallet_create_auth('tt_15', conftest.good_pass)
    conftest.walletsPubKeys['tt_15'] = pubKey
    DepositAsset(partyId='tt_15',
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=100)

    pubKey = wallet_create_auth('tt_6', conftest.good_pass)
    conftest.walletsPubKeys['tt_6'] = pubKey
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
    yield
    assert GetActiveNetworkOrder() is None


@pytest.mark.asyncio
async def test_CheckFeesAggressiveSell(grpc_stub_trd_data,
                                       CheckOrderOnStream,
                                       Limit_Order_Submit,
                                       CheckTrade,
                                       CheckMarketAcctBal,
                                       GetInfraAccountBal,
                                       CheckBalTransfers, CheckTradeByOrderId):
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
    assert ord_id is not None
    assert CheckBalTransfers(transferStrm, txfrRef='PayMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='Maker', bal=smkrFee)
    assert CheckBalTransfers(transferStrm, txfrRef='RecMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='General', bal=smkrFee)
    assert CheckTrade(
        tstrm, sOrdId=ord_id, buyer='tt_1',
        seller='tt_2',
        price=100000, size=5, smkrFee=smkrFee,
        sinfraFee=sinfraFee,
        sliqFee=sliqFee)
    # assert CheckTrade(tstrm, sOrdId=ord_id, smkrFee=smkrFee,
    #                   sinfraFee=sinfraFee,
    #                   sliqFee=sliqFee)
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    # assert CheckTradeByOrderId(
    #     direction='sell',
    #     orderId=ord_id,
    #     buyer='tt_1',
    #     seller='tt_2',
    #     price='100000',
    #     size='5'
    # ) is not None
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
                                      CheckTrade,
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
    assert ord_id is not None
    Limit_Order_Submit(market=MarketID,
                       size=5,
                       price=100000,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTC')
    assert CheckTrade(
        tstrm, sOrdId=ord_id, buyer='tt_1',
        seller='tt_2', price=100000, size=5, bmkrFee=bmkrFee,
        binfraFee=binfraFee,
        bliqFee=bliqFee)
    infraFeeAccBal += binfraFee
    liqFeeAccBal += bliqFee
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
                              Limit_Order_Submit,
                              CheckMarketAcctBal, CheckMarketData,
                              GetInfraAccountBal, CheckTrade,
                              CheckTradeByOrderId):
    """
    GTC order is matched with another GTC order.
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
    assert CheckTrade(
        tstrm, sOrdId=ord_id, buyer='tt_1',
        seller='tt_2',
        price=100, size=19, smkrFee=smkrFee,
        sinfraFee=sinfraFee,
        sliqFee=sliqFee)
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(int(infraFeeAccBal)), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Liquidity',
                       asset=pytest.VUSD_ID,
                       balance=liqFeeAccBal)
    CheckMarketData(marketId=MarketID,
                    markPrice=100,
                    openInterest=29)


@pytest.mark.asyncio
async def test_TradeGTT_ToGTT(CheckTrade, grpc_stub_trd_data,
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
    assert CheckTrade(
        tstrm, sOrdId=ord_id, buyer='tt_1',
        seller='tt_2', price=100, size=50, smkrFee=smkrFee,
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
                              CheckOrderOnStream,
                              CheckTrade, CheckMarketData,
                              GetInfraAccountBal, CheckTradeByOrderId):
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
    assert CheckTrade(
        tstrm, sOrdId=ord_id, buyer='tt_1',
        seller='tt_2', price=100, size=50, smkrFee=smkrFee,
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


@pytest.mark.trd
@pytest.mark.asyncio
async def test_TradeGTC_ToFOK(grpc_stub_trd_data,
                              Market_Order_Submit,
                              CheckOrderOnStream, CheckTrade,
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
    assert CheckTrade(
        tstrm, sOrdId=ord_id, buyer='tt_1',
        seller='tt_2', price=100, size=20, smkrFee=smkrFee,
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
    request = trd.TradesByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_1'])
    response = grpc_stub_trd_data.TradesByParty(request)
    tt_1_jsons = json.loads(MessageToJson(response,
                                          including_default_value_fields=True))
    request = trd.TradesByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_2'])
    response = grpc_stub_trd_data.TradesByParty(request)
    tt_2_jsons = json.loads(MessageToJson(response,
                                          including_default_value_fields=True))
    assert (len(tt_1_jsons['trades']) == len(tt_2_jsons['trades']))


def test_PositionsByParty(grpc_stub_trd_data):
    """
    Check positions of the parties that
    traded in previous tests.
    """
    request = trd.PositionsByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_1'])
    response = grpc_stub_trd_data.PositionsByParty(request)
    tt_1_jsons = json.loads(MessageToJson(response,
                                          including_default_value_fields=True))
    request = trd.PositionsByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_2'])
    response = grpc_stub_trd_data.PositionsByParty(request)
    tt_2_jsons = json.loads(MessageToJson(response,
                                          including_default_value_fields=True))
    assert (abs(int(tt_1_jsons['positions'][0]['openVolume']))
            == abs(int(tt_2_jsons['positions'][0]['openVolume'])))
    assert (abs(int(tt_1_jsons['positions'][0]['unrealisedPNL']))
            == abs(int(tt_2_jsons['positions'][0]['unrealisedPNL'])))
    assert (abs(int(tt_1_jsons['positions'][0]['realisedPNL']))
            == abs(int(tt_2_jsons['positions'][0]['realisedPNL'])))
    assert (int(tt_1_jsons['positions'][0]['averageEntryPrice'])
            == int(tt_2_jsons['positions'][0]['averageEntryPrice']))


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
    Trader has a Long orders position.
    Other traders trade and the mark price goes below
    traders orders price. Trader must be closed out.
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
    assert CheckBalTransfers(transferStrm, txfrRef='MarginLow',
                             asset=pytest.VUSD_ID,
                             accType='Margin', bal=33180)
    Limit_Order_Submit(
        market=MarketID,
        size=5,
        price=100,
        side='Sell',
        trader='tt_11',
        tforce='GTT',
        expireInSecs=120)
    time.sleep(5)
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
    time.sleep(5)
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
    assert CheckBalTransfers(transferStrm, txfrRef='MarginLow',
                             asset=pytest.VUSD_ID,
                             accType='Margin', bal=31576)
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


def test_CloseOutTraderSellOrders(Limit_Order_Submit,
                                  Market_Order_Submit,
                                  CheckTradesForParty,
                                  CheckPositionsForParty,
                                  CheckTraderAcctBal,
                                  AssertMarkPrice,
                                  AssertLastTrade,
                                  CheckMarketData, CheckMarketAcctBal,
                                  CheckNetworkOrder):
    """
    Trader has a Short orders position.
    Other traders trade and the mark price goes below
    traders orders price. Trader must be closed out.
    """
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
                           realisedPNL=-102, averageEntryPrice=0)
    CheckTraderAcctBal('tt_15', pytest.VUSD_ID,
                       'General', 0)
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Insurance',
                       asset=pytest.VUSD_ID,
                       balance='96')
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
    request = trd.TradesByMarketRequest(marketID=MarketID)
    response = grpc_stub_trd_data.TradesByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (len(jsons['trades']) > 0)


# @pytest.mark.closeout
# def test_CheckClosedOutTraderPositionsBalance(grpc_stub_trd_data,
#                                               CheckMarketAcctBal,
#                                               AssertMarkPrice,
#                                               AssertLastTrade,
#                                               CheckTraderAcctBal):
#     request = trd.TradesByPartyRequest(
#         partyID=conftest.walletsPubKeys['tt_10'])
#     response = grpc_stub_trd_data.TradesByParty(request)
#     jsons = json.loads(MessageToJson(response,
#                                      including_default_value_fields=True))
#     print(jsons)
#     # assert (len(jsons['trades']) == 6)
#     # assert (len(jsons['trades']) == 4)
#     net_ords_cnt = 0
#     for i in range(0, len(jsons['trades'])):
#         if jsons['trades'][i]['seller'] == 'network':
#             net_ords_cnt += 1
#             assert \
#                 jsons['trades'][i]['type'] \
#                 == conftest.tradeTypeStrD.get('CloseOutGood')
#     # assert net_ords_cnt == 2, "Network Close Out Good trades mismatch"
#     assert net_ords_cnt == 1, "Network Close Out Good trades mismatch"
#
#     request = trd.PositionsByPartyRequest(
#         partyID=conftest.walletsPubKeys['tt_5'])
#     response = grpc_stub_trd_data.PositionsByParty(request)
#     jsons = json.loads(MessageToJson(response,
#                                      including_default_value_fields=True))
#     assert (abs(int(jsons['positions'][0]['openVolume'])) == 0)
#     assert (abs(int(jsons['positions'][0]['unrealisedPNL'])) == 0)
#     # rem com
#     # assert int(jsons['positions'][0]['realisedPNL']) == -1000
#     assert int(jsons['positions'][0]['realisedPNL']) == -100
#     assert (int(jsons['positions'][0]['averageEntryPrice']) == 0)
#
#     request = trd.OrdersByPartyRequest(
#         partyID=conftest.walletsPubKeys['tt_5'])
#     response = grpc_stub_trd_data.OrdersByParty(request)
#     jsons = json.loads(
#         MessageToJson(
#             response, including_default_value_fields=True))
#     net_ords_cnt = 0
#     print(jsons)
#     for i in range(0, len(jsons['orders'])):
#         if jsons['orders'][i]['type'] == \
#                 conftest.orderTypeStrD.get('Network'):
#             net_ords_cnt += 1
#             assert \
#                 jsons['orders'][i]['side'] \
#                 == conftest.sideStrD.get('Sell')
#             assert \
#                 jsons['orders'][i]['status'] \
#                 == conftest.statusStrD.get('Filled')
#             assert jsons['orders'][i]['reference'] \
#                 .startswith('distressed')
#             assert \
#                 jsons['orders'][i]['timeInForce'] \
#                 == conftest.tifStrD.get('FOK')
#             assert jsons['orders'][i]['remaining'] == '0'
#     assert net_ords_cnt == 1, "Network Close Out Bad Orders mismatch"
#
#     request = trd.TradesByPartyRequest(
#         partyID=conftest.walletsPubKeys['tt_5'])
#     response = grpc_stub_trd_data.TradesByParty(request)
#     jsons = json.loads(MessageToJson(response,
#                                      including_default_value_fields=True))
#     net_ords_cnt = 0
#     for i in range(0, len(jsons['trades'])):
#         if jsons['trades'][i]['buyer'] == 'network':
#             net_ords_cnt += 1
#             assert \
#                 jsons['trades'][i]['type'] \
#                 == conftest.tradeTypeStrD.get('CloseOutBad')
#     assert net_ords_cnt == 1, "Network Close Out Bad trades mismatch"
#     CheckTraderAcctBal('tt_5', 'VUSD',
#                        'General', 0)
#     # CheckMarketAcctBal(marketId=MarketID,
#     #                    acctype='Insurance',
#     #                    asset='VUSD',
#     #                    balance='1000')
#     CheckMarketAcctBal(marketId=MarketID,
#                        acctype='Insurance',
#                        asset='VUSD',
#                        balance='0')
#     # AssertMarkPrice(MarketID, '150')
#     AssertMarkPrice(MarketID, '100')
#     AssertLastTrade(marketId=MarketID,
#                     price='100',
#                     buyer='network',
#                     seller='tt_5',
#                     # size='75',
#                     size='4')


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


@pytest.mark.asyncio
async def test_MultiCloseOutTradersBuy(Limit_Order_Submit,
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
                       size=8,
                       price=200,
                       side='Buy',
                       trader='tt_9',
                       tforce='GTC')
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
                           realisedPNL=-102, averageEntryPrice=0)
    CheckTraderAcctBal(ruser_5, pytest.VUSD_ID,
                       'General', 0)
    CheckPositionsForParty(ruser_x, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-102, averageEntryPrice=0)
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


def test_NoTradeGTC_ToStopped(grpc_stub_trd_data,
                              Market_Order_Submit,
                              Verify_Order, CheckOrderOnStream,
                              Limit_Order_Submit,
                              Get_Order_ById, GetMarkPrice,
                              CheckMarketData, CheckTradeByOrderId):
    """
    GTC order is not matched with Rejected order
    """
    mprice = int(GetMarkPrice(marketId=MarketID))
    print(mprice)
    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=20,
                                 price=mprice * 5,
                                 side='Buy',
                                 trader='tt_8',
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_8',
        ordRef=ord_ref,
        size=20,
        status='Active',
        tforce='GTC',
        ordtype='Limit')
    assert ord_id is not None
    ord_ref = Market_Order_Submit(
        market=MarketID, size=2000, side='Sell',
        trader='tt_9',
        tforce='FOK')
    assert CheckOrderOnStream(
        market=MarketID,
        trader='tt_9',
        ordRef=ord_ref,
        size=2000,
        side='Sell',
        status='Stopped',
        tforce='FOK',
        ordtype='Market')
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='tt_8',
                 size='20',
                 price=str(mprice * 5),
                 remaining='20',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')


def test_NoTradeGTC_ToExpiredGTT(grpc_stub_trd_data,
                                 Market_Order_Submit,
                                 CheckOrderOnStream,
                                 Verify_Order, Limit_Order_Submit,
                                 Get_Order_ById, GetMarkPrice,
                                 CheckMarketData, CheckTradeByOrderId):
    """
    GTC order is not matched with GTT
    order that has Expired.
    """
    mprice = int(GetMarkPrice(marketId=MarketID))
    print(mprice)
    Limit_Order_Submit(market=MarketID,
                       size=20,
                       price=mprice * 10,
                       side='Buy',
                       trader='tt_8',
                       tforce='GTT',
                       expireInSecs=4)
    time.sleep(5)
    ord_ref = Limit_Order_Submit(
        market=MarketID, size=20, side='Sell',
        price=mprice * 10,
        trader='tt_9',
        tforce='GTC')
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_9',
        ordRef=ord_ref,
        size=20,
        side='Sell',
        status='Active',
        tforce='GTC',
        ordtype='Limit')

    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='tt_9',
                 size='20',
                 price=str(mprice * 10),
                 tif='GTC',
                 status='Active',
                 side='Sell',
                 kind='Limit')
    CheckMarketData(marketId=MarketID,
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
async def test_FullyFilled(grpc_stub_trd_data,
                           Limit_Order_Submit,
                           order_param,
                           CheckMarketData, CheckMarketAcctBal,
                           AssertPositions, GetInfraAccountBal):
    # pos_sub_1 = await asyncio.get_event_loop(). \
    #     run_in_executor(_executor,
    #                     party_positions_sub,
    #                     conftest.walletsPubKeys[order_param[3]],
    #                     grpc_stub_trd_data)
    pos_sub_2 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_positions_sub,
                        conftest.walletsPubKeys[order_param[8]],
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=MarketID,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])

    Limit_Order_Submit(market=MarketID,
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
    Limit_Order_Submit(market=MarketID,
                       size=order_param[10],
                       price=order_param[11],
                       side=order_param[12],
                       trader=order_param[13],
                       tforce=order_param[14])
    Limit_Order_Submit(market=MarketID,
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
    CheckMarketData(marketId=MarketID,
                    markPrice=12,
                    openInterest=368)
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(543), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(543, infrBal)
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Liquidity',
                       asset=pytest.VUSD_ID,
                       balance='1061')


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
                            Limit_Order_Submit,
                            order_param,
                            Market_Order_Submit,
                            CheckMarketData, CheckMarketAcctBal,
                            GetInfraAccountBal, AssertPositions):
    pos_sub_1 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_positions_sub,
                        conftest.walletsPubKeys[order_param[3]],
                        grpc_stub_trd_data)
    pos_sub_2 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_positions_sub,
                        conftest.walletsPubKeys[order_param[12]],
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=MarketID,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    Market_Order_Submit(market=MarketID,
                        size=order_param[5],
                        side=order_param[6],
                        trader=order_param[7],
                        tforce=order_param[8])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[9],
                       price=order_param[10],
                       side=order_param[11],
                       trader=order_param[12],
                       tforce=order_param[13])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[14],
                       price=order_param[15],
                       side=order_param[16],
                       trader=order_param[17],
                       tforce=order_param[18])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[19],
                       price=order_param[20],
                       side=order_param[21],
                       trader=order_param[22],
                       tforce=order_param[23])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[24],
                       price=order_param[25],
                       side=order_param[26],
                       trader=order_param[27],
                       tforce=order_param[28])
    AssertPositions(pos_sub_1,
                    partyId=order_param[3],
                    openVol=order_param[29],
                    avgEntryPrc=order_param[30],
                    realisedPnL=order_param[31],
                    unrealisedPnL=order_param[32])
    AssertPositions(pos_sub_2,
                    partyId=order_param[12],
                    openVol=order_param[33],
                    avgEntryPrc=order_param[34],
                    realisedPnL=order_param[35],
                    unrealisedPnL=order_param[36])
    CheckMarketData(marketId=MarketID,
                    markPrice=25,
                    openInterest=398)
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(547), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(547, infrBal)
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Liquidity',
                       asset=pytest.VUSD_ID,
                       balance='1065')
    Market_Order_Submit(market=MarketID,
                        size=order_param[37],
                        side=order_param[38],
                        trader=order_param[39],
                        tforce=order_param[40])
    CheckMarketData(marketId=MarketID,
                    markPrice=20,
                    openInterest=393)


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
async def test_MultiWashTrades(grpc_stub_trd_data,
                               Limit_Order_Submit,
                               order_param,
                               CheckPositionsForParty, Market_Order_Submit,
                               CheckMarketData, CheckMarketAcctBal,
                               GetInfraAccountBal, AssertPositions):
    Limit_Order_Submit(market=MarketID,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    Market_Order_Submit(market=MarketID,
                        size=order_param[5],
                        side=order_param[6],
                        trader=order_param[7],
                        tforce=order_param[8])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[9],
                       price=order_param[10],
                       side=order_param[11],
                       trader=order_param[12],
                       tforce=order_param[13])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[14],
                       price=order_param[15],
                       side=order_param[16],
                       trader=order_param[17],
                       tforce=order_param[18])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[19],
                       price=order_param[20],
                       side=order_param[21],
                       trader=order_param[22],
                       tforce=order_param[23])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[24],
                       price=order_param[25],
                       side=order_param[26],
                       trader=order_param[27],
                       tforce=order_param[28])
    CheckMarketData(marketId=MarketID,
                    markPrice=20,
                    openInterest=393)
    CheckPositionsForParty(
        order_param[3], openVolume=0, unrealisedPNL=0,
        realisedPNL=0, averageEntryPrice=0)
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(548), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(548, infrBal)
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Liquidity',
                       asset=pytest.VUSD_ID,
                       balance='1066')


@pytest.mark.parametrize(
    'order_param',
    ([[10, 10000, 'Buy', traders[20], 'GTC',
       10, 'Sell', traders[21], 'IOC',
       15, 11000, 'Buy', traders[21], 'GTC',
       20, 11000, 'Sell', traders[20], 'GTC',
       10, 12000, 'Buy', traders[22], 'GTC',
       10, 12000, 'Sell', traders[21], 'GTC',
       15, 12000, 'Sell', traders[20], 'GTC',
       10, 12000, 'Buy', traders[21], 'GTC'
       ]]),
    indirect=True
)
@pytest.mark.asyncio
async def test_CheckMakeRecFees(grpc_stub_trd_data,
                                CheckOrderOnStream,
                                Limit_Order_Submit,
                                CheckTrade,
                                Market_Order_Submit, CheckMarketAcctBal,
                                order_param, GetInfraAccountBal,
                                CheckBalTransfers, CheckTradeByOrderId):
    """
    Check transfer fees for the Recv and Maker.
    Check fees credited/debited to
    General and Margin accounts.
    """
    global infraFeeAccBal
    global liqFeeAccBal
    global transferStrm
    transferStrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        transfers_subscribe_req,
                        grpc_stub_trd_data)
    smkrFee = math.ceil(float(pytest.Mfee * 1000 * order_param[0]))
    # sinfraFee = \
    # math.ceil(float(pytest.Ifee * order_param[1] * order_param[0]))
    # sliqFee = float(pytest.Lfee * order_param[1] * order_param[0])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    Market_Order_Submit(market=MarketID,
                        size=order_param[5],
                        side=order_param[6],
                        trader=order_param[7],
                        tforce=order_param[8])
    assert CheckBalTransfers(transferStrm, txfrRef='PayMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='Maker', bal=smkrFee)
    assert CheckBalTransfers(transferStrm, txfrRef='RecMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='General', bal=smkrFee), True
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(554), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(554, infrBal)
    smkrFee = math.ceil(float(pytest.Mfee * order_param[0] * 25))
    Limit_Order_Submit(market=MarketID,
                       size=order_param[9],
                       price=order_param[10],
                       side=order_param[11],
                       trader=order_param[12],
                       tforce=order_param[13])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[14],
                       price=order_param[15],
                       side=order_param[16],
                       trader=order_param[17],
                       tforce=order_param[18])
    assert CheckBalTransfers(transferStrm, txfrRef='PayMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='Maker', bal=smkrFee)
    assert CheckBalTransfers(transferStrm, txfrRef='RecMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='General', bal=smkrFee)
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(587), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(587, infrBal)
    bmkrFee = math.ceil(
        float(pytest.Mfee * order_param[19] * 1000))
    Limit_Order_Submit(market=MarketID,
                       size=order_param[19],
                       price=order_param[20],
                       side=order_param[21],
                       trader=order_param[22],
                       tforce=order_param[23])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[24],
                       price=order_param[25],
                       side=order_param[26],
                       trader=order_param[27],
                       tforce=order_param[28])
    assert CheckBalTransfers(transferStrm, txfrRef='PayMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='Maker', bal=bmkrFee)
    assert CheckBalTransfers(transferStrm, txfrRef='RecMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='General', bal=bmkrFee)
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(642), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(642, infrBal)
    smkrFee = math.ceil(
        float(pytest.Mfee * order_param[19] * 11000) / 2)
    Limit_Order_Submit(market=MarketID,
                       size=order_param[29],
                       price=order_param[30],
                       side=order_param[31],
                       trader=order_param[32],
                       tforce=order_param[33])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[34],
                       price=order_param[35],
                       side=order_param[36],
                       trader=order_param[37],
                       tforce=order_param[38])
    assert CheckBalTransfers(transferStrm, txfrRef='PayMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='Maker', bal=smkrFee)
    assert CheckBalTransfers(transferStrm, txfrRef='RecMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='General', bal=smkrFee)
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(670), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(670, infrBal)

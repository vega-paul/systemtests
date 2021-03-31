import json
import pytest
import time
import grpc
import asyncio
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from CoreTesting import conftest, exceptionHandler
from proto.api import trading as trd
from concurrent.futures import ThreadPoolExecutor

_executor = ThreadPoolExecutor(2)


def pytest_configure():
    pytest.AssetID_Enacted = None,
    pytest.MrktID_Enacted = None,
    pytest.MrktID_1_Enacted = None


global mdstrm
traders = []
for n in range(8):
    traders.append(conftest.stringRand(10))


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def createWallets_topUpAccounts(
        rp_logger, grpc_stub_trd, Limit_Order_Submit,
        wallet_create_auth, NewAsset,
        NewMarket, EndOpenAuction, Cancel_Order,
        grpc_stub_trd_data, DepositAsset,
):
    global mdstrm
    tradersDict = {}
    for trader in traders[:3]:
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
                 amount=10000000)
    # Enacted Market
    pytest.MrktID_Enacted = await NewMarket(
        proposer=traders[0], voter=traders[1],
        assetId=pytest.AssetID_Enacted, state='Passed')
    EndOpenAuction(pytest.MrktID_Enacted, traders)
    for i in range(len(traders)):
        Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[i])
    # evtBusTypeList = [
    #     conftest.busEventTypeDict.get('Auction')['Val']]
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=6)
    # Limit_Order_Submit(market=pytest.MrktID_Enacted,
    #                    size=5,
    #                    price=1000,
    #                    side='Buy',
    #                    trader=traders[0],
    #                    tforce='GTC')
    # Limit_Order_Submit(market=pytest.MrktID_Enacted,
    #                    size=5,
    #                    price=1000,
    #                    side='Sell',
    #                    trader=traders[1],
    #                    tforce='GTC')
    # Limit_Order_Submit(market=pytest.MrktID_Enacted,
    #                    size=1,
    #                    price=900,
    #                    side='Buy',
    #                    trader=traders[0],
    #                    tforce='GTC')
    # Limit_Order_Submit(market=pytest.MrktID_Enacted,
    #                    size=1,
    #                    price=2500,
    #                    side='Sell',
    #                    trader=traders[1],
    #                    tforce='GTC')
    # assert EBusCheckAuctionEnd(ebus, marketId=pytest.MrktID_Enacted) is True
    # CheckMarketData(marketId=pytest.MrktID_Enacted, state='Continuous')
    #
    # Limit_Order_Submit(market=pytest.MrktID_Enacted,
    #                    size=1,
    #                    price=800,
    #                    side='Sell',
    #                    trader=traders[1],
    #                    tforce='GTC')
    # Limit_Order_Submit(market=pytest.MrktID_Enacted,
    #                    size=1,
    #                    price=2600,
    #                    side='Buy',
    #                    trader=traders[0],
    #                    tforce='GTC')


# @pytest.mark.stat
# def test_Statistics(GetStatistics, grpc_stub_trd_data):
#     """
#     Checks Core statistics.
#     """
#     try:
#         response = GetStatistics()
#     except grpc.RpcError as e:
#         if e.code() == grpc.StatusCode.INTERNAL:
#             exceptionHandler.get_status_metadata(e)
#         else:
#             raise e
#     except Exception as e:
#         raise e
#     if response:
#         jsons = json.loads(
#             MessageToJson(response, including_default_value_fields=True))


def test_Markets(grpc_stub_trd_data):
    """
    Gets all the markets and checks that
    data structure is as expected.
    """
    try:
        response = grpc_stub_trd_data.Markets(Empty())
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        for i in range(0, len(jsons['markets'])):
            print(jsons['markets'][i])
            assert ('id' in jsons['markets'][i])
            assert ('tradableInstrument' in
                    jsons['markets'][i])
            assert ('instrument' in
                    jsons['markets'][i]['tradableInstrument'])
            assert ('id' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('code' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('name' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            # assert ('baseName' in
            #        jsons['markets'][i]['tradableInstrument']['instrument'])
            # assert ('quoteName' in
            #         jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('metadata' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            # assert (int(jsons['markets'][i]['tradableInstrument']
            #             ['instrument']['initialMarkPrice']) > 0)
            assert ('future' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('maturity' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future'])
            assert ('settlementAsset' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future'])
            assert ('oracleSpec' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future'])
            assert ('id' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['oracleSpec'])
            assert ('pubKeys' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['oracleSpec'])
            assert ('filters' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['oracleSpec'])
            assert ('conditions' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['oracleSpec']['filters'][0])
            assert ('key' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['oracleSpec']['filters'][0])
            assert ('oracleSpecBinding' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future'])
            assert ('settlementPriceProperty' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['oracleSpecBinding'])
            # assert ('ethereumEvent'
            #         in jsons['markets'][i]['tradableInstrument']
            #         ['instrument']['future'])
            # assert ('contractId' in
            #         jsons['markets'][i]['tradableInstrument']
            #         ['instrument']['future']['ethereumEvent'])
            # assert ('event' in
            #         jsons['markets'][i]['tradableInstrument']
            #         ['instrument']['future']['ethereumEvent'])
            # assert ('value' in
            #         jsons['markets'][i]['tradableInstrument']
            #         ['instrument']['future']['ethereumEvent'])
            assert ('marginCalculator' in
                    jsons['markets'][i]['tradableInstrument'])
            assert ('scalingFactors' in
                    jsons['markets'][i]['tradableInstrument']
                    ['marginCalculator'])
            assert ('searchLevel' in
                    jsons['markets'][i]['tradableInstrument']
                    ['marginCalculator']
                    ['scalingFactors'])
            assert (int(
                jsons['markets'][i]['tradableInstrument']
                ['marginCalculator']['scalingFactors']
                ['initialMargin']) > 0)
            assert (int(jsons['markets'][i]['tradableInstrument']
                        ['marginCalculator']['scalingFactors']
                        ['collateralRelease']) > 0)
            assert ('logNormalRiskModel' in
                    jsons['markets'][i]['tradableInstrument'])
            assert ('riskAversionParameter' in
                    jsons['markets'][i]['tradableInstrument']
                    ['logNormalRiskModel'])
            assert ('tau' in
                    jsons['markets'][i]['tradableInstrument']
                    ['logNormalRiskModel'])
            assert ('params' in
                    jsons['markets'][i]['tradableInstrument']
                    ['logNormalRiskModel'])
            assert ('decimalPlaces' in
                    jsons['markets'][i])
            assert ('fees' in
                    jsons['markets'][i])
            assert ('factors' in
                    jsons['markets'][i]['fees'])
            assert ('makerFee' in
                    jsons['markets'][i]['fees']['factors'])
            assert ('infrastructureFee' in
                    jsons['markets'][i]['fees']['factors'])
            assert ('liquidityFee' in
                    jsons['markets'][i]['fees']['factors'])
            assert ('tickSize' in
                    jsons['markets'][i]['continuous'])

    else:
        assert False


def test_MarketsData(grpc_stub_trd_data):
    """
        Gets all the markets data and checks that
        data structure is as expected.
        """
    response = grpc_stub_trd_data.MarketsData(Empty())
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        for i in range(0, len(jsons['marketsData'])):
            # print(jsons['marketsData'][i])
            assert ('markPrice' in
                    jsons['marketsData'][i])
            assert ('market' in
                    jsons['marketsData'][i])
            assert ('marketTradingMode' in
                    jsons['marketsData'][i])
            assert ('timestamp' in
                    jsons['marketsData'][i])
            assert ('bestBidPrice' in
                    jsons['marketsData'][i])
            assert ('bestBidVolume' in
                    jsons['marketsData'][i])
            assert ('bestOfferPrice' in
                    jsons['marketsData'][i])
            assert ('bestOfferVolume' in
                    jsons['marketsData'][i])
            assert ('midPrice' in
                    jsons['marketsData'][i])
            assert ('openInterest' in
                    jsons['marketsData'][i])
            assert ('auctionStart' in
                    jsons['marketsData'][i])
            assert ('auctionEnd' in
                    jsons['marketsData'][i])
            assert ('indicativePrice' in
                    jsons['marketsData'][i])
            assert ('indicativeVolume' in
                    jsons['marketsData'][i])
    else:
        assert False


def test_MarketDataByID(grpc_stub_trd_data):
    """
        Gets MarketDataByID and checks
        that all fields are present.
        """
    marketList = []
    try:
        response = grpc_stub_trd_data.Markets(Empty())
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        for i in range(0, len(jsons['markets'])):
            marketList.append(jsons['markets'][i]['id'])
    for market in marketList:
        request = trd.MarketDataByIDRequest(market_id=market)
        try:
            response = grpc_stub_trd_data.MarketDataByID(request)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True))
            assert ('markPrice' in
                    jsons['marketData'])
            assert ('market' in
                    jsons['marketData'])
            assert ('timestamp' in
                    jsons['marketData'])
            assert ('bestBidPrice' in
                    jsons['marketData'])
            assert ('bestBidVolume' in
                    jsons['marketData'])
            assert ('bestOfferPrice' in
                    jsons['marketData'])
            assert ('bestOfferVolume' in
                    jsons['marketData'])
            assert ('midPrice' in
                    jsons['marketData'])
            assert ('openInterest' in
                    jsons['marketData'])
            assert ('auctionStart' in
                    jsons['marketData'])
            assert ('auctionEnd' in
                    jsons['marketData'])
            assert ('indicativePrice' in
                    jsons['marketData'])
            assert ('indicativeVolume' in
                    jsons['marketData'])
        else:
            assert False


def test_GetMarketsByID(grpc_stub_trd_data):
    """
    Gets all markets with MarketByID and checks
    that all fields are present.
    """
    marketList = []
    try:
        response = grpc_stub_trd_data.Markets(Empty())
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        for i in range(0, len(jsons['markets'])):
            marketList.append(jsons['markets'][i]['id'])
    for market in marketList:
        request = trd.MarketByIDRequest(market_id=market)
        response = grpc_stub_trd_data.MarketByID(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True))
            assert ('id' in jsons['market'])
            assert ('tradableInstrument' in
                    jsons['market'])
            assert ('instrument' in
                    jsons['market']['tradableInstrument'])
            assert ('id' in
                    jsons['market']['tradableInstrument']
                    ['instrument'])
            assert ('code' in
                    jsons['market']['tradableInstrument']
                    ['instrument'])
            # assert ('quoteName' in
            #         jsons['market']['tradableInstrument']
            #         ['instrument']['future'])
            assert ('metadata' in
                    jsons['market']['tradableInstrument']['instrument'])
            # assert (int(jsons['market']['tradableInstrument']
            #             ['instrument']['initialMarkPrice']) > 0)
            assert ('future' in
                    jsons['market']['tradableInstrument']
                    ['instrument'])
            assert ('maturity' in
                    jsons['market']['tradableInstrument']
                    ['instrument']['future'])
            assert ('settlementAsset' in
                    jsons['market']['tradableInstrument']
                    ['instrument']['future'])
            assert ('oracleSpec' in
                    jsons['market']['tradableInstrument']
                    ['instrument']['future'])
            assert ('id' in
                    jsons['market']['tradableInstrument']
                    ['instrument']['future']['oracleSpec'])
            assert ('pubKeys' in
                    jsons['market']['tradableInstrument']
                    ['instrument']['future']['oracleSpec'])
            assert ('filters' in
                    jsons['market']['tradableInstrument']
                    ['instrument']['future']['oracleSpec'])
            assert ('conditions' in
                    jsons['market']['tradableInstrument']
                    ['instrument']['future']['oracleSpec']['filters'][0])
            assert ('key' in
                    jsons['market']['tradableInstrument']
                    ['instrument']['future']['oracleSpec']['filters'][0])
            assert ('oracleSpecBinding' in
                    jsons['market']['tradableInstrument']
                    ['instrument']['future'])
            assert ('settlementPriceProperty' in
                    jsons['market']['tradableInstrument']
                    ['instrument']['future']['oracleSpecBinding'])
            assert ('logNormalRiskModel' in
                    jsons['market']['tradableInstrument'])
            assert ('riskAversionParameter' in
                    jsons['market']['tradableInstrument']
                    ['logNormalRiskModel'])
            assert ('tau' in
                    jsons['market']['tradableInstrument']
                    ['logNormalRiskModel'])
            assert ('params' in
                    jsons['market']['tradableInstrument']
                    ['logNormalRiskModel'])
            assert ('decimalPlaces' in
                    jsons['market'])
            assert ('tickSize' in
                    jsons['market']['continuous'])
        else:
            assert False


@pytest.mark.asyncio
async def test_MarketDepthEmpty(
        CheckMarketDepth,
        CheckMarketData, MarketDepthStream,
        grpc_stub_trd_data):
    """
    Checks MarketDepth is empty when no orders.
    """
    mdstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.mdepth_sub,
                        pytest.MrktID_Enacted,
                        grpc_stub_trd_data)
    MarketDepthStream(mdstrm)
    CheckMarketDepth(marketId=pytest.MrktID_Enacted,
                     buydepth=[],
                     selldepth=[])


def test_MarketDepthRejectedOrder(
        Limit_Order_Submit,
        CheckMarketDepth):
    """
    MarketDepth is empty as all of the orders
    are Rejected.
    """
    for i in range(1, 3):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=20000000000,
                           price=1000000000 * i,
                           side='Buy',
                           trader=traders[0],
                           tforce='GTC')
    for i in range(1, 3):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=20000000000,
                           price=1000000000 * i,
                           side='Sell',
                           trader=traders[1],
                           tforce='GTC')
    time.sleep(4)
    CheckMarketDepth(marketId=pytest.MrktID_Enacted)


def test_MarketDepthExpiredOrder(
        Limit_Order_Submit,
        CheckMarketDepth):
    """
    MarketDepth is empty as all of the orders
    are Expired.
    """
    Limit_Order_Submit(
        market=pytest.MrktID_Enacted,
        size=15,
        price=33,
        side='Buy',
        trader=traders[0],
        tforce='GTT',
        expireInSecs=2)
    time.sleep(4)
    CheckMarketDepth(marketId=pytest.MrktID_Enacted)


@pytest.mark.skip("broken by liq mon")
def test_MarketDepthEmptyFilledOrder(
        Limit_Order_Submit,
        CheckMarketDepth, EndAuction):
    """
    MarketDepth is empty as all of the orders
    are Filled.
    """
    EndAuction(pytest.MrktID_Enacted, traders)
    Limit_Order_Submit(
        market=pytest.MrktID_Enacted, size=10,
        price=38,
        side='Buy',
        trader=traders[0],
        tforce='GTT',
        expireInSecs=120)
    Limit_Order_Submit(
        market=pytest.MrktID_Enacted, size=10,
        price=38,
        side='Sell',
        trader=traders[1],
        tforce='GTT',
        expireInSecs=120)
    time.sleep(4)
    buyDepth = [{'price': '1', 'numberOfOrders': '1',
                'volume': '1'}]
    CheckMarketDepth(marketId=pytest.MrktID_Enacted, buydepth=buyDepth)


@pytest.mark.skip("broken by liq mon")
def test_MarketDepthCancelOrder(Cancel_Order,
                                CheckOrderOnStream,
                                Limit_Order_Submit,
                                CheckMarketDepth):
    """
    MarketDepth is empty as all of the orders
    are Cancelled.
    """
    ord_ref = Limit_Order_Submit(
        market=pytest.MrktID_Enacted, size=10,
        price=38,
        side='Buy',
        trader=traders[0],
        tforce='GTT',
        expireInSecs=120)
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[0],
                               size=10,
                               price=38,
                               status='Active',
                               ordRef=ord_ref,
                               tforce='GTT',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[0],
                 orderId=ordId)
    CheckOrderOnStream(market=pytest.MrktID_Enacted,
                       trader=traders[0],
                       size=10,
                       price=38,
                       status='Cancelled',
                       ordRef=ord_ref,
                       tforce='GTT',
                       ordtype='Limit')
    buyDepth = [{'price': '1', 'numberOfOrders': '1',
                 'volume': '1'}]
    CheckMarketDepth(marketId=pytest.MrktID_Enacted, buydepth=buyDepth)


@pytest.mark.skip("broken by liq mon")
def test_MarketDepthSellOnly(
        Limit_Order_Submit,
        CheckMarketDepth, EndAuction):
    """
    Tests the marketdepth if there are only Sell
    orders in the book
    """
    Limit_Order_Submit(
        market=pytest.MrktID_Enacted,
        size=5,
        price=30,
        side='Sell',
        trader=traders[0],
        tforce='GTT',
        expireInSecs=120)
    time.sleep(4)
    sellDepth = [{'price': '30', 'numberOfOrders': '1',
                  'volume': '5'}]
    CheckMarketDepth(marketId=pytest.MrktID_Enacted,
                     selldepth=sellDepth)
    EndAuction(pytest.MrktID_Enacted, traders)
    Limit_Order_Submit(
        market=pytest.MrktID_Enacted,
        size=5,
        price=30,
        side='Buy',
        trader=traders[1],
        tforce='GTT',
        expireInSecs=120)


@pytest.mark.skip("broken by liq mon")
def test_MarketDepthBuyOnly(
        Limit_Order_Submit,
        CheckMarketDepth, EndAuction):
    """
    Tests the marketdepth if there are only Buy
    orders in the book
    """
    Limit_Order_Submit(
        market=pytest.MrktID_Enacted,
        size=7,
        price=29,
        side='Buy',
        trader=traders[0],
        tforce='GTT',
        expireInSecs=120)
    time.sleep(4)
    buyDepth = [{'price': '29', 'numberOfOrders': '1',
                 'volume': '7'}]
    CheckMarketDepth(marketId=pytest.MrktID_Enacted,
                     buydepth=buyDepth)
    EndAuction(pytest.MrktID_Enacted, traders)
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=7,
                       price=29,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTT',
                       expireInSecs=120)


@pytest.mark.skip("broken by liq mon")
def test_MarketDepthLevel1(
        Limit_Order_Submit,
        CheckMarketDepth):
    """
    Tests the marketdepth if there are both Buy
    and Sells orders in the book at the same price.
    """
    for i in range(0, 2):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=15,
                           side='Buy',
                           trader=traders[0],
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=20,
                           side='Sell',
                           trader=traders[1],
                           tforce='GTC')
    time.sleep(4)
    buyDepth = [{'price': '15', 'numberOfOrders': '2',
                 'volume': '4'}]
    sellDepth = [{'price': '20', 'numberOfOrders': '2',
                  'volume': '4'}]
    CheckMarketDepth(marketId=pytest.MrktID_Enacted,
                     buydepth=buyDepth,
                     selldepth=sellDepth)
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=4,
                       price=15,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=4,
                       price=20,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTT',
                       expireInSecs=120)


@pytest.mark.skip("broken by liq mon")
def test_MarketDepthLevel2(
        Limit_Order_Submit,
        CheckMarketDepth):
    """
    Tests the marketdepth if there are both Buy
    and Sells orders in the book in a different
    prices.
    """
    for i in range(1, 3):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=5 * i,
                           side='Buy',
                           trader=traders[0],
                           tforce='GTC')
    for i in range(1, 3):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=11 * i,
                           side='Sell',
                           trader=traders[1],
                           tforce='GTC')
    time.sleep(4)
    buyDepth = [{'price': '10', 'numberOfOrders': '1',
                 'volume': '2'},
                {'price': '5', 'numberOfOrders': '1',
                 'volume': '2'}
                ]
    sellDepth = [
        {'price': '11', 'numberOfOrders': '1',
         'volume': '2'},
        {'price': '22', 'numberOfOrders': '1',
         'volume': '2'}
    ]
    CheckMarketDepth(marketId=pytest.MrktID_Enacted,
                     buydepth=buyDepth,
                     selldepth=sellDepth)
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=4,
                       price=5,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=4,
                       price=22,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTT',
                       expireInSecs=120)


@pytest.mark.skip("broken by liq mon")
def test_MarketBestBid(grpc_stub_trd_data,
                       Limit_Order_Submit):
    """
       Checks for market BestBid Price and Volume.
       """
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=15,
                       price=11,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    time.sleep(7)
    request = trd.MarketDataByIDRequest(market_id=pytest.MrktID_Enacted)
    response = grpc_stub_trd_data.MarketDataByID(request)
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        # print(jsons)
        assert jsons['marketData']['bestBidPrice'] == '11'
        assert jsons['marketData']['bestBidVolume'] == '15'
        # assert jsons['marketData']['midPrice'] == \
        # str(math.floor((int(jsons['marketData']['bestBidPrice']) + int(
        # jsons['marketData']['bestOfferPrice'])) / 2))


@pytest.mark.skip("broken by liq mon")
def test_MarketBestAsk(grpc_stub_trd_data,
                       Limit_Order_Submit):
    """
          Checks for market BestOffer Price and Volume.
          """
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=25,
                       price=15,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    time.sleep(7)
    request = trd.MarketDataByIDRequest(market_id=pytest.MrktID_Enacted)
    response = grpc_stub_trd_data.MarketDataByID(request)
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        # print(jsons)
        assert jsons['marketData']['bestOfferPrice'] == '15'
        assert jsons['marketData']['bestOfferVolume'] == '25'


@pytest.mark.skip("WIP")
@pytest.mark.asyncio
async def test_MarketCrossedBook(grpc_stub_trd_data,
                                 Limit_Order_Submit,
                                 MarketDepthStream):
    """
    Checks the correctness of the MarketDepth
    as received on the stream.
    """
    global mdstrm
    for i in range(1, 20):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=10 * i,
                           side='Buy',
                           trader=traders[0],
                           tforce='GTC')
    for i in range(1, 20):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=10 * i,
                           side='Sell',
                           trader=traders[1],
                           tforce='GTC')
    for i in range(1, 10):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=12 * i,
                           side='Buy',
                           trader=traders[0],
                           tforce='GTC')
    for i in range(1, 10):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=10 * i,
                           side='Sell',
                           trader=traders[1],
                           tforce='GTC')
    # MarketDepthStream(mdstrm)


@pytest.mark.parametrize(
    'order_param',
    ([2, 15, 'Buy', traders[0], 'IOC'],
     [6, 17, 'Buy', traders[1], 'GTC'],
     [2, 15, 'Buy', traders[2], 'FOK']),
    indirect=True
)
def test_GetOrderByMarketAndId(rp_logger,
                               Limit_Order_Submit,
                               grpc_stub_trd_data,
                               CheckOrderOnStream,
                               order_param,
                               OrderHasAllFields):
    """
    Submit GTC order.
    Retrieve order using OrderBypytest.MrktID_Enacted
    and check fields and values.
    """
    rp_logger.info("Step1. Submit GTC Limit Order")
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=order_param[0],
                                 price=order_param[1],
                                 side=order_param[2],
                                 trader=order_param[3],
                                 tforce=order_param[4])
    rp_logger.info("Step2. Check Order received on stream")
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=order_param[3],
                                size=order_param[0],
                                price=order_param[1],
                                ordRef=ord_ref,
                                tforce=order_param[4],
                                ordtype='Limit')
    print(ord_ref)
    assert isinstance(ord_id, str), "No order id on the stream"
    rp_logger.info("Step3. Fetch Order by Market and ID Request")
    request = trd.OrderByMarketAndIDRequest(
        market_id=pytest.MrktID_Enacted,
        order_id=ord_id)
    response = grpc_stub_trd_data.OrderByMarketAndID(request)
    order = json.loads(
        MessageToJson(response,
                      including_default_value_fields=True))
    rp_logger.info("Step4. Check all order fields present in response")
    OrderHasAllFields(order)


def test_OrdersByMarket(rp_logger,
                        grpc_stub_trd_data,
                        OrderListHasAllFields):
    """
    Retrieves all the orders for the Market.
    Checks that all of the order fields are
    present.
    """
    rp_logger.info("Step1. Call OrdersByMarketRequest for single market")
    request = trd.OrdersByMarketRequest(market_id=pytest.MrktID_Enacted)
    response = grpc_stub_trd_data.OrdersByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    rp_logger.info(
        "Step2. Go through the list of all orders, check all fields present")
    for i in range(0, len(jsons['orders'])):
        OrderListHasAllFields(jsons['orders'][i])


@pytest.mark.parametrize(
    'order_param',
    ([2, 15, 'Buy', traders[0], 'IOC'],
     [6, 17, 'Buy', traders[1], 'GTC'],
     [2, 15, 'Buy', traders[2], 'FOK']),
    indirect=True
)
def test_OrdersByPartyId(Limit_Order_Submit,
                         GetOrdersByParty, order_param,
                         OrderListHasAllFields):
    """
    Check that orders belong to the given
    PartyId using OrdersByParty.
    """
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    jsons = GetOrdersByParty(order_param[3])
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        OrderListHasAllFields(jsons['orders'][i])


@pytest.mark.parametrize(
    'order_param',
    ([2, 15, 'Buy', traders[0], 'IOC'],
     [6, 17, 'Buy', traders[1], 'GTC'],
     [2, 15, 'Buy', traders[2], 'FOK']),
    indirect=True
)
def test_OrdersByOrderId(Limit_Order_Submit,
                         CheckOrderOnStream,
                         Get_Order_ById,
                         Verify_Order,
                         order_param):
    """
    Check that orders can be retrieved
    with OrdersByOrderId.
    """
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=order_param[0],
                                 price=order_param[1],
                                 side=order_param[2],
                                 trader=order_param[3],
                                 tforce=order_param[4])
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=order_param[3],
                                size=order_param[0],
                                price=order_param[1],
                                ordRef=ord_ref,
                                tforce=order_param[4],
                                ordtype='Limit')
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=order_param[3],
                 size=str(order_param[0]),
                 price=str(order_param[1]),
                 tif=order_param[4],
                 side=order_param[2],
                 kind='Limit')


@pytest.mark.parametrize(
    'order_param',
    ([2, 15, 'Sell', traders[0], 'IOC'],
     [6, 13, 'Buy', traders[1], 'GTC'],
     [2, 10, 'Buy', traders[2], 'FOK']),
    indirect=True
)
def test_OrderByReference(grpc_stub_trd_data,
                          Limit_Order_Submit,
                          order_param, OrderHasAllFields):
    """
    Check that orders can be retrieved
    with OrdersByReference.
    """
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=order_param[0],
                                 price=order_param[1],
                                 side=order_param[2],
                                 trader=order_param[3],
                                 tforce=order_param[4])
    time.sleep(5)
    request = trd.OrderByReferenceRequest(
        reference=str(ord_ref))
    response = grpc_stub_trd_data.OrderByReference(request)
    jsons = json.loads(
        MessageToJson(
            response, including_default_value_fields=True))
    OrderHasAllFields(jsons)


def test_PartyById(grpc_stub_trd_data):
    """
    Retrieves parties by PartyID
    """
    for trader in traders:
        request = trd.PartyByIDRequest(
            party_id=conftest.walletsPubKeys[trader])
        response = grpc_stub_trd_data.PartyByID(request)
        jsons = json.loads(
            MessageToJson(
                response, including_default_value_fields=True))
        assert jsons['party']['id'] == conftest.walletsPubKeys[trader]


def test_GetAllParties(grpc_stub_trd_data):
    """
    Retrieves parties by PartyID
    """
    response = grpc_stub_trd_data.Parties(Empty())
    jsons = json.loads(
        MessageToJson(
            response, including_default_value_fields=True))
    assert len(jsons['parties']) > 0, "Parties not returned"
    all_parties = [x['id'] for x in jsons['parties'] if x['id'] != 'network']
    for party in conftest.walletsPubKeys.values():
        assert party in all_parties

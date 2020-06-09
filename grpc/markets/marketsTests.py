import json
import pytest
import time

from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson

import conftest
from proto import vega
from proto.api import trading as trd
import math

vt_req = trd.VegaTimeResponse()
MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'
marketList = ['LBXRA65PN4FN5HBWRI2YBCOYDG2PBGYU',
              'RTJVFCMFZZQQLLYVSXTWEN62P6AH6OCN',
              'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67']


@pytest.fixture(scope='function', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth, traders=['md_1', 'md_2']):
    for trader in traders:
        token = wallet_create_auth(trader, conftest.good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega.NotifyTraderAccount(traderID=token, amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert str(response).rstrip('\n') == "submitted: true"
        conftest.walletsPubKeys[trader] = token


def test_Markets(grpc_stub_trd_data):
    gpe = Empty()
    response = grpc_stub_trd_data.Markets(gpe)
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        for i in range(0, len(jsons['markets'])):
            print(jsons['markets'][i])
            assert ('id' in jsons['markets'][i])
            assert ('name' in jsons['markets'][i])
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
            assert ('baseName' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('quoteName' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('metadata' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert (int(jsons['markets'][i]['tradableInstrument']
                        ['instrument']['initialMarkPrice']) > 0)
            assert ('future' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('maturity' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future'])
            assert ('asset' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future'])
            assert ('ethereumEvent'
                    in jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future'])
            assert ('contractID' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['ethereumEvent'])
            assert ('event' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['ethereumEvent'])
            assert ('value' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['ethereumEvent'])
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
            assert ('tickSize' in
                    jsons['markets'][i]['continuous'])

    else:
        assert False


def test_MarketsData(grpc_stub_trd_data):
    request = trd.MarketsDataResponse()
    response = grpc_stub_trd_data.MarketsData(request)
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        for i in range(0, len(jsons['marketsData'])):
            assert ('markPrice' in
                    jsons['marketsData'][i])
            assert ('market' in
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
    else:
        assert False


def test_MarketDataByID(grpc_stub_trd_data):
    for market in marketList:
        request = trd.MarketDataByIDRequest(marketID=market)
        response = grpc_stub_trd_data.MarketDataByID(request)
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
        else:
            assert False


def test_GetMarketsByID(grpc_stub_trd_data):
    for market in marketList:
        request = trd.MarketByIDRequest(marketID=market)
        response = grpc_stub_trd_data.MarketByID(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True))
            assert ('id' in jsons['market'])
            assert ('name' in jsons['market'])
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
            assert ('name' in
                    jsons['market']['tradableInstrument']
                    ['instrument'])
            assert ('baseName' in
                    jsons['market']['tradableInstrument']
                    ['instrument'])
            assert ('quoteName' in
                    jsons['market']['tradableInstrument']
                    ['instrument'])
            assert ('metadata' in
                    jsons['market']['tradableInstrument']['instrument'])
            assert (int(jsons['market']['tradableInstrument']
                        ['instrument']['initialMarkPrice']) > 0)
            assert ('future' in
                    jsons['market']['tradableInstrument']
                    ['instrument'])
            assert ('maturity' in
                    jsons['market']['tradableInstrument']
                    ['instrument']['future'])
            assert ('asset' in
                    jsons['market']['tradableInstrument']
                    ['instrument']['future'])
            assert ('ethereumEvent' in
                    jsons['market']['tradableInstrument']
                    ['instrument']['future'])
            assert ('contractID' in
                    jsons['market']['tradableInstrument']
                    ['instrument']['future']['ethereumEvent'])
            assert ('event' in
                    jsons['market']['tradableInstrument']
                    ['instrument']['future']['ethereumEvent'])
            assert ('value' in
                    jsons['market']['tradableInstrument']
                    ['instrument']['future']['ethereumEvent'])
            assert ('marginCalculator'
                    in jsons['market']['tradableInstrument'])
            assert ('scalingFactors'
                    in jsons['market']['tradableInstrument']
                    ['marginCalculator'])
            assert ('searchLevel'
                    in jsons['market']['tradableInstrument']
                    ['marginCalculator']['scalingFactors'])
            assert (int(jsons['market']['tradableInstrument']
                        ['marginCalculator']
                        ['scalingFactors']['initialMargin']) > 0)
            assert (int(jsons['market']['tradableInstrument']
                        ['marginCalculator']
                        ['scalingFactors']['collateralRelease']) > 0)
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


def test_MarketDepthEmpty(grpc_stub_trd_data):
    for market in marketList:
        request = trd.MarketDepthRequest(marketID=market)
        response = grpc_stub_trd_data.MarketDepth(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True))
            assert ('marketID' in jsons)
            assert (jsons['buy'] == [])
            assert (jsons['sell'] == [])
        else:
            assert False


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1667")
def test_MarketBestBid(grpc_stub_trd_data,
                       Limit_Order_Submit):
    Limit_Order_Submit(market=MarketID, size=15,
                       price=11,
                       side=vega.Side.SIDE_BUY,
                       trader='md_1',
                       tforce=vega.Order.TimeInForce.TIF_GTC)
    time.sleep(2)
    request = trd.MarketDataByIDRequest(marketID=MarketID)
    response = grpc_stub_trd_data.MarketDataByID(request)
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        print(jsons)
        assert jsons['marketData']['bestBidPrice'] == '11'
        assert jsons['marketData']['bestBidVolume'] == '15'
        # assert jsons['marketData']['midPrice'] == \
        # str(math.floor((int(jsons['marketData']['bestBidPrice']) + int(
        # jsons['marketData']['bestOfferPrice'])) / 2))


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1667")
def test_MarketBestAsk(grpc_stub_trd_data,
                       Limit_Order_Submit):
    Limit_Order_Submit(market=MarketID, size=25,
                       price=15,
                       side=vega.Side.SIDE_SELL,
                       trader='md_2',
                       tforce=vega.Order.TimeInForce.TIF_GTC)
    time.sleep(2)
    request = trd.MarketDataByIDRequest(marketID=MarketID)
    response = grpc_stub_trd_data.MarketDataByID(request)
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        print(jsons)
        assert jsons['marketData']['bestOfferPrice'] == '11'
        assert jsons['marketData']['bestOfferVolume'] == '15'
        assert jsons['marketData']['midPrice'] == \
               str(math.floor((int(jsons['marketData']['bestBidPrice']) + int(
                   jsons['marketData']['bestOfferPrice'])) / 2))


def test_MarketDepthExpiredOrder(wallet_create_auth,
                                 grpc_stub_trd,
                                 grpc_stub_trd_data,
                                 Limit_Order_Submit):
    Limit_Order_Submit(
        market=MarketID,
        size=15,
        price=33,
        side=vega.Side.SIDE_BUY,
        trader='md_1',
        tforce=vega.Order.TimeInForce.TIF_GTT,
        expireInSecs=2)
    time.sleep(4)
    request = trd.MarketDepthRequest(marketID=MarketID)
    response = grpc_stub_trd_data.MarketDepth(request)
    jsons = json.loads(
        MessageToJson(response, including_default_value_fields=True))
    if response:
        assert (jsons['marketID'] == MarketID)
        assert (jsons['buy'] == [])
        assert (jsons['sell'] == [])
    else:
        assert False


def test_MarketDepthEmptyFilledOrder(wallet_create_auth,
                                     grpc_stub_trd,
                                     grpc_stub_trd_data,
                                     Limit_Order_Submit):
    Limit_Order_Submit(
        market=MarketID, size=10,
        price=38,
        side=vega.Side.SIDE_BUY,
        trader='md_1',
        tforce=vega.Order.TimeInForce.TIF_GTT,
        expireInSecs=120)
    Limit_Order_Submit(
        market=MarketID, size=10,
        price=38,
        side=vega.Side.SIDE_SELL,
        trader='md_2',
        tforce=vega.Order.TimeInForce.TIF_GTT,
        expireInSecs=120)
    time.sleep(4)
    request = trd.MarketDepthRequest(marketID=MarketID)
    response = grpc_stub_trd_data.MarketDepth(request)
    jsons = json.loads(
        MessageToJson(response, including_default_value_fields=True))
    if response:
        assert (jsons['marketID'] == MarketID)
        assert (jsons['buy'] == [])
        assert (jsons['sell'] == [])
    else:
        assert False


def test_MarketDepthCancelOrder(Cancel_Order,
                                CheckOrderOnStream,
                                Get_Order_ById,
                                grpc_stub_trd_data,
                                Limit_Order_Submit):
    ord_ref = Limit_Order_Submit(
        market=MarketID, size=10,
        price=38,
        side=vega.Side.SIDE_BUY,
        trader='md_1',
        tforce=vega.Order.TimeInForce.TIF_GTT,
        expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID,
                               trader='md_1',
                               size=10,
                               price=38,
                               status=vega.Order.Status.STATUS_ACTIVE,
                               ordRef=ord_ref,
                               tforce=vega.Order.TimeInForce.TIF_GTT,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='md_1', orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'STATUS_CANCELLED'
    time.sleep(4)
    request = trd.MarketDepthRequest(marketID=MarketID)
    response = grpc_stub_trd_data.MarketDepth(request)
    jsons = json.loads(
        MessageToJson(response, including_default_value_fields=True))
    if response:
        assert (jsons['marketID'] == MarketID)
        assert (jsons['buy'] == [])
        assert (jsons['sell'] == [])
    else:
        assert False


def test_MarketDepthSellOnly(grpc_stub_trd_data,
                             Limit_Order_Submit):
    Limit_Order_Submit(
        market=MarketID,
        size=5,
        price=30,
        side=vega.Side.SIDE_SELL,
        trader='md_1',
        tforce=vega.Order.TimeInForce.TIF_GTT,
        expireInSecs=120)
    time.sleep(4)
    request = trd.MarketDepthRequest(marketID=MarketID)
    response = grpc_stub_trd_data.MarketDepth(request)
    jsons = json.loads(
        MessageToJson(response, including_default_value_fields=True))
    if response:
        assert (jsons['marketID'] == MarketID)
        assert (jsons['buy'] == [])
        assert (jsons['sell'][0]['price'] == '30')
        assert (jsons['sell'][0]['numberOfOrders'] == '1')
        assert (jsons['sell'][0]['volume'] == '5')
        assert (jsons['sell'][0]['cumulativeVolume'] == '5')
    else:
        assert False
    Limit_Order_Submit(
        market=MarketID,
        size=5,
        price=30,
        side=vega.Side.SIDE_BUY,
        trader='md_2',
        tforce=vega.Order.TimeInForce.TIF_GTT,
        expireInSecs=120)


def test_MarketDepthBuyOnly(grpc_stub_trd_data,
                            Limit_Order_Submit):
    Limit_Order_Submit(
        market=MarketID,
        size=7,
        price=29,
        side=vega.Side.SIDE_BUY,
        trader='md_1',
        tforce=vega.Order.TimeInForce.TIF_GTT,
        expireInSecs=120)
    time.sleep(4)
    request = trd.MarketDepthRequest(marketID=MarketID)
    response = grpc_stub_trd_data.MarketDepth(request)
    jsons = json.loads(
        MessageToJson(response, including_default_value_fields=True))
    if response:
        assert (jsons['marketID'] == MarketID)
        assert (jsons['sell'] == [])
        assert (jsons['buy'][0]['price'] == '29')
        assert (jsons['buy'][0]['numberOfOrders'] == '1')
        assert (jsons['buy'][0]['volume'] == '7')
        assert (jsons['buy'][0]['cumulativeVolume'] == '7')
    else:
        assert False
    Limit_Order_Submit(market=MarketID, size=5,
                       price=30,
                       side=vega.Side.SIDE_SELL,
                       trader='md_2',
                       tforce=vega.Order.TimeInForce.TIF_GTT,
                       expireInSecs=120)

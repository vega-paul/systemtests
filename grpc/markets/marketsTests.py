import json
import os
import sys
import time

import grpc
import pytest
import requests

sys.path.append(os.path.abspath('grpc'))
sys.path.append(os.path.abspath('grpc/generated'))
from google.protobuf.json_format import MessageToJson
from google.protobuf.empty_pb2 import Empty
import vega_pb2
import exceptionHandler

import conftest

from trading_pb2 import MarketByIDRequest
from trading_pb2 import MarketDataByIDRequest
from trading_pb2 import MarketsDataResponse
from trading_pb2 import MarketDepthRequest
from trading_pb2 import NotifyTraderAccountRequest
from trading_pb2 import SubmitOrderRequest
from trading_pb2 import VegaTimeResponse
vt_req = VegaTimeResponse()

marketList = ['LBXRA65PN4FN5HBWRI2YBCOYDG2PBGYU', 'RTJVFCMFZZQQLLYVSXTWEN62P6AH6OCN','VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67']

def test_Markets(grpc_stub_trd_data):
    gpe = Empty()
    response = grpc_stub_trd_data.Markets(gpe)
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        i = 0
        for i in range(0, len(jsons['markets'])):
            print(jsons['markets'][i])
            assert ('id' in jsons['markets'][i])
            assert ('name' in jsons['markets'][i])
            assert ('tradableInstrument' in jsons['markets'][i])
            assert ('instrument' in jsons['markets'][i]['tradableInstrument'])
            assert ('id' in jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('code' in jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('name' in jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('baseName' in jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('quoteName' in jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('metadata' in jsons['markets'][i]['tradableInstrument']['instrument'])
            assert (int(jsons['markets'][i]['tradableInstrument']['instrument']['initialMarkPrice']) > 0)
            assert ('future' in jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('maturity' in jsons['markets'][i]['tradableInstrument']['instrument']['future'])
            assert ('asset' in jsons['markets'][i]['tradableInstrument']['instrument']['future'])
            assert ('ethereumEvent' in jsons['markets'][i]['tradableInstrument']['instrument']['future'])
            assert ('contractID' in jsons['markets'][i]['tradableInstrument']['instrument']['future']['ethereumEvent'])
            assert ('event' in jsons['markets'][i]['tradableInstrument']['instrument']['future']['ethereumEvent'])
            assert ('value' in jsons['markets'][i]['tradableInstrument']['instrument']['future']['ethereumEvent'])
            assert ('marginCalculator' in jsons['markets'][i]['tradableInstrument'])
            assert ('scalingFactors' in jsons['markets'][i]['tradableInstrument']['marginCalculator'])
            assert ('searchLevel' in jsons['markets'][i]['tradableInstrument']['marginCalculator']['scalingFactors'])
            assert (int(jsons['markets'][i]['tradableInstrument']['marginCalculator']['scalingFactors']['initialMargin']) > 0)
            assert (int(jsons['markets'][i]['tradableInstrument']['marginCalculator']['scalingFactors']['collateralRelease']) > 0)
            assert ('logNormalRiskModel' in jsons['markets'][i]['tradableInstrument'])
            assert ('riskAversionParameter' in jsons['markets'][i]['tradableInstrument']['logNormalRiskModel'])
            assert ('tau' in jsons['markets'][i]['tradableInstrument']['logNormalRiskModel'])
            assert ('params' in jsons['markets'][i]['tradableInstrument']['logNormalRiskModel'])
            assert ('decimalPlaces' in jsons['markets'][i])
            assert ('tickSize' in jsons['markets'][i]['continuous'])

    else:
       assert False

def test_MarketsData(grpc_stub_trd_data):
    request = MarketsDataResponse()
    response = grpc_stub_trd_data.MarketsData(request)
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        i = 0
        for i in range(0, len(jsons['marketsData'])):
            assert ('markPrice' in jsons['marketsData'][i])
            assert ('market' in jsons['marketsData'][i])
            assert ('timestamp' in jsons['marketsData'][i])
            assert ('bestBidPrice' in jsons['marketsData'][i])
            assert ('bestBidVolume' in jsons['marketsData'][i])
            assert ('bestOfferPrice' in jsons['marketsData'][i])
            assert ('bestOfferVolume' in jsons['marketsData'][i])
            assert ('midPrice' in jsons['marketsData'][i])
    else:
        assert False

def test_MarketDataById(grpc_stub_trd_data):
    for market in marketList:
        request = MarketDataByIDRequest(marketID=market)
        response = grpc_stub_trd_data.MarketDataByID(request)
        if response:
            jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
            assert ('markPrice' in jsons['marketData'])
            assert ('market' in jsons['marketData'])
            assert ('timestamp' in jsons['marketData'])
            assert ('bestBidPrice' in jsons['marketData'])
            assert ('bestBidVolume' in jsons['marketData'])
            assert ('bestOfferPrice' in jsons['marketData'])
            assert ('bestOfferVolume' in jsons['marketData'])
            assert ('midPrice' in jsons['marketData'])
        else:
            assert False

def test_GetMarketsByID(grpc_stub_trd_data):
    for market in marketList:
        request = MarketByIDRequest(marketID=market)
        response = grpc_stub_trd_data.MarketByID(request)
        if response:
            jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
            assert ('id' in jsons['market'])
            assert ('name' in jsons['market'])
            assert ('tradableInstrument' in jsons['market'])
            assert ('instrument' in jsons['market']['tradableInstrument'])
            assert ('id' in jsons['market']['tradableInstrument']['instrument'])
            assert ('code' in jsons['market']['tradableInstrument']['instrument'])
            assert ('name' in jsons['market']['tradableInstrument']['instrument'])
            assert ('baseName' in jsons['market']['tradableInstrument']['instrument'])
            assert ('quoteName' in jsons['market']['tradableInstrument']['instrument'])
            assert ('metadata' in jsons['market']['tradableInstrument']['instrument'])
            assert (int(jsons['market']['tradableInstrument']['instrument']['initialMarkPrice'] )> 0)
            assert ('future' in jsons['market']['tradableInstrument']['instrument'])
            assert ('maturity' in jsons['market']['tradableInstrument']['instrument']['future'])
            assert ('asset' in jsons['market']['tradableInstrument']['instrument']['future'])
            assert ('ethereumEvent' in jsons['market']['tradableInstrument']['instrument']['future'])
            assert ('contractID' in jsons['market']['tradableInstrument']['instrument']['future']['ethereumEvent'])
            assert ('event' in jsons['market']['tradableInstrument']['instrument']['future']['ethereumEvent'])
            assert ('value' in jsons['market']['tradableInstrument']['instrument']['future']['ethereumEvent'])
            assert ('marginCalculator' in jsons['market']['tradableInstrument'])
            assert ('scalingFactors' in jsons['market']['tradableInstrument']['marginCalculator'])
            assert ('searchLevel' in jsons['market']['tradableInstrument']['marginCalculator']['scalingFactors'])
            assert (int(jsons['market']['tradableInstrument']['marginCalculator']['scalingFactors']['initialMargin']) > 0)
            assert (int(jsons['market']['tradableInstrument']['marginCalculator']['scalingFactors']['collateralRelease']) > 0)
            assert ('logNormalRiskModel' in jsons['market']['tradableInstrument'])
            assert ('riskAversionParameter' in jsons['market']['tradableInstrument']['logNormalRiskModel'])
            assert ('tau' in jsons['market']['tradableInstrument']['logNormalRiskModel'])
            assert ('params' in jsons['market']['tradableInstrument']['logNormalRiskModel'])
            assert ('decimalPlaces' in jsons['market'])
            assert ('tickSize' in jsons['market']['continuous'])
        else:
            assert False

def test_MarketDepthEmpty(grpc_stub_trd_data):
    for market in marketList:
        request = MarketDepthRequest(marketID=market)
        response = grpc_stub_trd_data.MarketDepth(request)
        if response:
            jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
            assert ('marketID' in jsons)
            assert (jsons['buy'] == [])
            assert (jsons['sell'] == [])
        else:
            assert False
def test_MarketDepthEmptyFilledOrder(grpc_stub_trd_data,grpc_stub_trd):

    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="md_1", amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="md_2", amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='md_1',
                                            size=19))
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Buy
    request.submission.price = 11
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 120000000000
    # AuthV2
    # grpc_stub_trd.PrepareSubmitOrder(request)
    grpc_stub_trd.SubmitOrder(request)
    # jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='md_2',
                                            size=19))
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Sell
    request.submission.price = 11
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 120000000000
    response = grpc_stub_trd.SubmitOrder(request)
    json.loads(MessageToJson(response, including_default_value_fields=True))
    time.sleep(4)
    request = MarketDepthRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
    response = grpc_stub_trd_data.MarketDepth(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    if response:
            assert (jsons['marketID'] == 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
            assert (jsons['buy'] == [])
            assert (jsons['sell'] == [])
    else:
            assert False

def test_MarketDepthSellOnly(grpc_stub_trd_data,grpc_stub_trd):

    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="md_1", amount=1000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='md_1', size=5))
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
    request.submission.side = vega_pb2.Side.Sell
    request.submission.price = 70
    # request.submission.type = vega_pb2.Order.Type.LIMIT
    # request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    # request.submission.side = vega_pb2.Side.Sell
    # request.submission.price = 11
    # request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 120000000000
    # for AuthV2
    # response = grpc_stub_trd.PrepareSubmitOrder(request)
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    print(jsons)
    time.sleep(4)
    request = MarketDepthRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
    response = grpc_stub_trd_data.MarketDepth(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    if response:
            print(jsons)
            assert (jsons['marketID'] == 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
            assert (jsons['buy'] == [])
            assert (jsons['sell'][0]['price'] == '70')
            assert (jsons['sell'][0]['numberOfOrders'] == '1')
            assert (jsons['sell'][0]['volume'] == '5')
            assert (jsons['sell'][0]['cumulativeVolume'] == '5')
    else:
            assert False
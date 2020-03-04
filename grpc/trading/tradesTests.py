import pytest
import grpc
import sys
import json
import time
import datetime
import os
import math
sys.path.append(os.path.abspath('generated'))
from google.protobuf.json_format import MessageToJson
import vega_pb2


@pytest.fixture(scope='module')
def grpc_channel():
        channel = grpc.insecure_channel('127.0.0.1:3002')
        try:
            grpc.channel_ready_future(channel).result(timeout=10)
        except grpc.FutureTimeoutError:
             sys.exit('Error connecting to server')
        yield channel

@pytest.fixture(scope='module')
def grpc_stub_trd_data(grpc_channel):
    from trading_pb2_grpc import trading_dataStub
    return trading_dataStub(grpc_channel)

@pytest.fixture(scope='module')
def grpc_stub_trd(grpc_channel):
    from trading_pb2_grpc import tradingStub
    from trading_pb2 import NotifyTraderAccountRequest
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="tt_1",amount=10000000))
    response = tradingStub(grpc_channel).NotifyTraderAccount(request)
    assert(str(response).rstrip('\n') == "submitted: true")
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="tt_2",amount=10000000))
    response = tradingStub(grpc_channel).NotifyTraderAccount(request)
    assert(str(response).rstrip('\n') == "submitted: true")
    return tradingStub(grpc_channel)

@pytest.fixture(scope='module')
def orders_subscribe_req_tt1(grpc_stub_trd_data):
    from trading_pb2 import OrdersSubscribeRequest
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='tt_1') 
    return orders_sub_req

@pytest.fixture(scope='module')
def orders_subscribe_req_tt2(grpc_stub_trd_data):
    from trading_pb2 import OrdersSubscribeRequest
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='tt_2') 
    return orders_sub_req

def GetOrdersFromSub(grpc_stub_trd_data,ord_sub):
       orderDict = {}
       response = grpc_stub_trd_data.OrdersSubscribe(ord_sub)
       for ordStream in response:
           for i in range(0,len(ordStream.orders)):
                print(ordStream.orders[i])
                assert (ordStream.orders[i].reference) != ''
                assert (ordStream.orders[i].status == vega_pb2.Order.Status.Active or ordStream.orders[i].status == vega_pb2.Order.Status.Filled)
                assert (ordStream.orders[i].type == vega_pb2.Order.Type.LIMIT)
                assert (ordStream.orders[i].timeInForce == vega_pb2.Order.TimeInForce.GTC or ordStream.orders[i].timeInForce == vega_pb2.Order.TimeInForce.GTT)
                if 'id' not in orderDict:
                   orderDict['id'] = ordStream.orders[i].id
           break
       return orderDict

@pytest.fixture(scope='module')
def FilledGTCOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req_tt1,orders_subscribe_req_tt2):
       orderIds = {}
       from trading_pb2 import SubmitOrderRequest    
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='tt_1',size=19))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 11
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = json.loads(MessageToJson(response))
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='tt_2',size=19))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
       request.submission.side = vega_pb2.Side.Sell
       request.submission.price = 11
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = MessageToJson(response,including_default_value_fields=True)
       ordIds = GetOrdersFromSub(grpc_stub_trd_data,orders_subscribe_req_tt1)       
       if ordIds:
              ordIds['price'] = '11'
              ordIds['buyer'] = 'tt_1'
              ordIds['seller'] = 'tt_2'
              ordIds['size'] = '19'
              return ordIds
       return {}

@pytest.fixture(scope='module')
def FilledGTTOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req_tt1,orders_subscribe_req_tt2):
       orderIds = {}
       from trading_pb2 import SubmitOrderRequest    
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='tt_1',size=22))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 50
       request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = json.loads(MessageToJson(response))
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='tt_2',size=22))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Sell
       request.submission.price = 50
       request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = MessageToJson(response,including_default_value_fields=True)
       ordIds = GetOrdersFromSub(grpc_stub_trd_data,orders_subscribe_req_tt1)       
       if ordIds:
              ordIds['price'] = '50'
              ordIds['buyer'] = 'tt_1'
              ordIds['seller'] = 'tt_2'
              ordIds['size'] = '22'
              return ordIds
       return {}

@pytest.fixture(scope='module')
def FilledIOCOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req_tt1,orders_subscribe_req_tt2):
       orderIds = {}
       from trading_pb2 import SubmitOrderRequest    
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='tt_1',size=25))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 100
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = json.loads(MessageToJson(response))
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='tt_2',size=25))
       request.submission.type = vega_pb2.Order.Type.MARKET
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.IOC
       request.submission.side = vega_pb2.Side.Sell
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = MessageToJson(response,including_default_value_fields=True)
       ordIds = GetOrdersFromSub(grpc_stub_trd_data,orders_subscribe_req_tt1)       
       if ordIds:
             ordIds['price'] = '100'
             ordIds['buyer'] = 'tt_1'
             ordIds['seller'] = 'tt_2'
             ordIds['size'] = '25'
             return ordIds
       return {}

@pytest.fixture(scope='module')
def FilledFOKOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req_tt1,orders_subscribe_req_tt2):
       orderIds = {}
       from trading_pb2 import SubmitOrderRequest    
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='tt_1',size=200))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 34
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = json.loads(MessageToJson(response))
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='tt_2',size=200))
       request.submission.type = vega_pb2.Order.Type.MARKET
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.FOK
       request.submission.side = vega_pb2.Side.Sell
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = MessageToJson(response,including_default_value_fields=True)
       ordIds = GetOrdersFromSub(grpc_stub_trd_data,orders_subscribe_req_tt1)       
       if ordIds:
             ordIds['price'] = '34'
             ordIds['buyer'] = 'tt_1'
             ordIds['seller'] = 'tt_2'
             ordIds['size'] = '200'
             return ordIds
       return {}

#def test_LastTrade(grpc_stub_trd_data):
#       from trading_pb2 import LastTradeRequest

#def test_LastTrade(grpc_stub_trd_data):
#       from trading_pb2 import LastTradeRequest
#       request = LastTradeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
#       response = grpc_stub_trd_data.LastTrade(request)
#       jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
#       print (jsons)
#       assert(jsons['trade']['marketID']  == 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
#       assert(jsons['trade']['price']  == '11')
#       assert(jsons['trade']['buyer']  == 'tt_1')
#       assert(jsons['trade']['seller']  == 'tt_2')
#       assert(jsons['trade']['size']  == '19')

def test_TradesByMarket(grpc_stub_trd_data):
       from trading_pb2 import TradesByMarketRequest
       request = TradesByMarketRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
       response = grpc_stub_trd_data.TradesByMarket(request)
       jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
       assert (len(jsons['trades']) > 0)

def test_TradesByGTCBuyOrder(grpc_stub_trd_data,FilledGTCOrder):
       from trading_pb2 import TradesByOrderRequest
       for ordId in FilledGTCOrder:
            request = TradesByOrderRequest(orderID=FilledGTCOrder['id'])
            response = grpc_stub_trd_data.TradesByOrder(request)
            jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
            print(jsons)
            assert(len(jsons['trades']) > 0)
            assert(jsons['trades'][0]['buyOrder']  == FilledGTCOrder['id'])
            assert(jsons['trades'][0]['buyer']  == FilledGTCOrder['buyer'])
            assert(jsons['trades'][0]['seller']  == FilledGTCOrder['seller'])
            assert(jsons['trades'][0]['price']  == FilledGTCOrder['price'])
            assert(jsons['trades'][0]['size']  == FilledGTCOrder['size'])

def test_TradesByGTTBuyOrder(grpc_stub_trd_data,FilledGTTOrder):
       from trading_pb2 import TradesByOrderRequest
       for ordId in FilledGTTOrder:
            request = TradesByOrderRequest(orderID=FilledGTTOrder['id'])
            response = grpc_stub_trd_data.TradesByOrder(request)
            jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
            assert(jsons['trades'][0]['buyOrder']  == FilledGTTOrder['id'])
            assert(jsons['trades'][0]['buyer']  == FilledGTTOrder['buyer'])
            assert(jsons['trades'][0]['seller']  == FilledGTTOrder['seller'])
            assert(jsons['trades'][0]['price']  == FilledGTTOrder['price'])
            assert(jsons['trades'][0]['size']  == FilledGTTOrder['size'])

def test_TradesByIOCBuyOrder(grpc_stub_trd_data,FilledIOCOrder):
       from trading_pb2 import TradesByOrderRequest
       for ordId in FilledIOCOrder:
            request = TradesByOrderRequest(orderID=FilledIOCOrder['id'])
            response = grpc_stub_trd_data.TradesByOrder(request)
            jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
            assert(jsons['trades'][0]['buyOrder']  == FilledIOCOrder['id'])
            assert(jsons['trades'][0]['buyer']  == FilledIOCOrder['buyer'])
            assert(jsons['trades'][0]['seller']  == FilledIOCOrder['seller'])
            assert(jsons['trades'][0]['price']  == FilledIOCOrder['price'])
            assert(jsons['trades'][0]['size']  == FilledIOCOrder['size'])

def test_TradesByFOKBuyOrder(grpc_stub_trd_data,FilledFOKOrder):
       from trading_pb2 import TradesByOrderRequest
       for ordId in FilledFOKOrder:
            request = TradesByOrderRequest(orderID=FilledFOKOrder['id'])
            response = grpc_stub_trd_data.TradesByOrder(request)
            jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
            assert(jsons['trades'][0]['buyOrder']  == FilledFOKOrder['id'])
            assert(jsons['trades'][0]['buyer']  == FilledFOKOrder['buyer'])
            assert(jsons['trades'][0]['seller']  == FilledFOKOrder['seller'])
            assert(jsons['trades'][0]['price']  == FilledFOKOrder['price'])
            assert(jsons['trades'][0]['size']  == FilledFOKOrder['size'])

def test_TradesByParty(grpc_stub_trd_data):
       from trading_pb2 import TradesByPartyRequest
       request = TradesByPartyRequest(partyID='tt_1')
       response = grpc_stub_trd_data.TradesByParty(request)
       tt_1_jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
       request = TradesByPartyRequest(partyID='tt_2')
       response = grpc_stub_trd_data.TradesByParty(request)
       tt_2_jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
       assert (len(tt_1_jsons['trades']) == len(tt_2_jsons['trades']))

def test_PositionsByParty(grpc_stub_trd_data):
       from trading_pb2 import PositionsByPartyRequest
       request = PositionsByPartyRequest(partyID='tt_1')
       response = grpc_stub_trd_data.PositionsByParty(request)
       tt_1_jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
       request = PositionsByPartyRequest(partyID='tt_2')
       response = grpc_stub_trd_data.PositionsByParty(request)
       tt_2_jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
       assert (abs(int(tt_1_jsons['positions'][0]['openVolume'])) == abs(int(tt_2_jsons['positions'][0]['openVolume'])))
       assert (abs(int(tt_1_jsons['positions'][0]['unrealisedPNL'])) == abs(int(tt_2_jsons['positions'][0]['unrealisedPNL'])))
       assert (abs(int(tt_1_jsons['positions'][0]['realisedPNL'])) == abs(int(tt_2_jsons['positions'][0]['realisedPNL'])))
       assert (int(tt_1_jsons['positions'][0]['averageEntryPrice']) == int(tt_2_jsons['positions'][0]['averageEntryPrice']))


















import pytest
import grpc
import sys
import json
import time
import datetime
import os
sys.path.append(os.path.abspath('generated'))
from google.protobuf.json_format import MessageToJson
import google.rpc as rpc
from google.rpc import status_pb2, error_details_pb2
import vega_pb2
import exceptionHandler
import re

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
    return tradingStub(grpc_channel)

@pytest.fixture(scope='module')
def orders_subscribe_req(grpc_stub_trd_data):
    from trading_pb2 import OrdersSubscribeRequest
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='george') 
    return grpc_stub_trd_data.OrdersSubscribe(orders_sub_req)
    #return orders_sub_req

@pytest.fixture(scope='module')
def orders_subscribe_req_tt1(grpc_stub_trd_data):
    from trading_pb2 import OrdersSubscribeRequest
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_1') 
    return grpc_stub_trd_data.OrdersSubscribe(orders_sub_req)

@pytest.fixture(scope='module')
def orders_subscribe_req_tt2(grpc_stub_trd_data):
    from trading_pb2 import OrdersSubscribeRequest
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_2') 
    return grpc_stub_trd_data.OrdersSubscribe(orders_sub_req)

@pytest.fixture(scope='module')
def orders_subscribe_req_tt3(grpc_stub_trd_data):
    from trading_pb2 import OrdersSubscribeRequest
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_3') 
    return grpc_stub_trd_data.OrdersSubscribe(orders_sub_req)

def test_MarketsData(grpc_stub_trd_data):
    marketList = ['LBXRA65PN4FN5HBWRI2YBCOYDG2PBGYU','RTJVFCMFZZQQLLYVSXTWEN62P6AH6OCN','VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67']
    from trading_pb2 import MarketsDataResponse
    request = MarketsDataResponse()
    response = grpc_stub_trd_data.MarketsData(request)
    if response:
        jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
        i = 0
        for i in range(0,len(jsons['marketsData'])):
           assert('markPrice' in jsons['marketsData'][i])
           assert('timestamp' in jsons['marketsData'][i])
           assert(jsons['marketsData'][i]['market'] in marketList)
    else:
        assert False
def test_notifyTraderAccount(grpc_stub_trd):
    from trading_pb2 import NotifyTraderAccountRequest
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="george",amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert(str(response).rstrip('\n') == "submitted: true")
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_1",amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert(str(response).rstrip('\n') == "submitted: true")
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_2",amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert(str(response).rstrip('\n') == "submitted: true")
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_3",amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert(str(response).rstrip('\n') == "submitted: true")
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_4",amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert(str(response).rstrip('\n') == "submitted: true")

def test_PartyAccountsRequest(grpc_stub_trd_data):
    from trading_pb2 import PartyAccountsRequest
    request = PartyAccountsRequest(partyID="george")
    response = grpc_stub_trd_data.PartyAccounts(request)
    if response:
        jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
        i = 0
        for i in range(0,len(jsons['accounts'])):
           assert(jsons['accounts'][i]['owner'] == 'george')
           assert('asset' in jsons['accounts'][i])
           assert('type' in jsons['accounts'][i])
           if 'type' in jsons['accounts'][i]:
               if jsons['accounts'][i] == 'MARGIN':
                  assert('balance' in jsons['accounts'][i])

    else:
        assert(Fail)
def test_SubmitMarketIOCOrder(grpc_stub_trd):
    from trading_pb2 import SubmitOrderRequest    
    request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='george',size=1))
    request.submission.type = vega_pb2.Order.Type.MARKET
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.IOC
    request.submission.side = vega_pb2.Side.Buy
    #request.submission.expiresAt = 0
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
    assert(jsons['partyID'] == 'george')
    assert(jsons['type'] == 'MARKET')
    assert(jsons['marketID'] == 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
    assert(jsons['size'] == '1')

def test_OrdersSubscribe(orders_subscribe_req):
       #response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req)
       #print(dir(response.result))
       #for ordStream in response:
       for ordStream in orders_subscribe_req:
           for i in range(0,len(ordStream.orders)):
                print(ordStream.orders[i])
                assert (ordStream.orders[i].reference) != ''
                assert (ordStream.orders[i].marketID) == 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'
                assert (ordStream.orders[i].partyID) == 'george'
                assert (ordStream.orders[i].status) == vega_pb2.Order.Status.Stopped
                assert (ordStream.orders[i].type) == vega_pb2.Order.Type.MARKET 
                assert (ordStream.orders[i].timeInForce == vega_pb2.Order.TimeInForce.IOC)
           break
        
def test_SubmitInvalidGTCOrder(grpc_stub_trd):
       from trading_pb2 import CancelOrderRequest
       from trading_pb2 import SubmitOrderRequest    
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='george',size=5))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 6
       request.submission.expiresAt = time.time_ns() + 120000000000
       with pytest.raises(ValueError) as e_info:
           try:
              response = grpc_stub_trd.SubmitOrder(request)
           except grpc.RpcError as e:
              if e.code() == grpc.StatusCode.INTERNAL:
                     st, metadata = exceptionHandler.get_status_metadata(e)
              else:
                 raise e
           except Exception as e:
                raise e
       assert "non GTT order with expiry" in str(e_info.value)

def test_SubmitZeroPriceGTCOrder(grpc_stub_trd):
       from trading_pb2 import CancelOrderRequest
       from trading_pb2 import SubmitOrderRequest    
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='george',size=5))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 0
       with pytest.raises(ValueError) as e_info:
           try:
              response = grpc_stub_trd.SubmitOrder(request)
           except grpc.RpcError as e:
              if e.code() == grpc.StatusCode.INTERNAL:
                 st, metadata = exceptionHandler.get_status_metadata(e)
              else:
                 raise e
           except Exception as e:
             raise e
       #jsons = json.loads(MessageToJson(response))
       #assert(response == "ValueError: Value out of range: 0")
       assert "invalid limit order (missing required price" in str(e_info.value)

def test_SubmitZeroSizeGTCOrder(grpc_stub_trd):
       from trading_pb2 import CancelOrderRequest
       from trading_pb2 import SubmitOrderRequest    
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='george',size=0))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 25
       with pytest.raises(ValueError) as e_info:
           try:
              response = grpc_stub_trd.SubmitOrder(request)
           except grpc.RpcError as e:
              if e.code() == grpc.StatusCode.INTERNAL:
                 st, metadata = exceptionHandler.get_status_metadata(e)
              else:
                 raise e
           except Exception as e:
             raise e
       #jsons = json.loads(MessageToJson(response))
       #assert(response == "ValueError: Value out of range: 0")
       assert "order validation failed" in str(e_info.value)

def test_SubmitNegativePriceLimitOrder(grpc_stub_trd):
       from trading_pb2 import CancelOrderRequest
       from trading_pb2 import SubmitOrderRequest    
       with pytest.raises(ValueError) as e_info:
           request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='george',size=5))
           request.submission.type = vega_pb2.Order.Type.LIMIT
           request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
           request.submission.side = vega_pb2.Side.Buy
           request.submission.price = -1
           response = grpc_stub_trd.SubmitOrder(request)
       assert(str(e_info.value) == "Value out of range: -1")

def test_SubmitNegativePriceMarketOrder(grpc_stub_trd,grpc_stub_trd_data):
       from trading_pb2 import CancelOrderRequest
       from trading_pb2 import SubmitOrderRequest    
       with pytest.raises(ValueError) as e_info:
           request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='george',size=5))
           request.submission.type = vega_pb2.Order.Type.MARKET
           request.submission.timeInForce = vega_pb2.Order.TimeInForce.IOC
           request.submission.side = vega_pb2.Side.Buy
           request.submission.price = -1
           response = grpc_stub_trd.SubmitOrder(request)
       assert(str(e_info.value) == "Value out of range: -1")

def test_CancelGTCOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req):
       from trading_pb2 import CancelOrderRequest
       from trading_pb2 import SubmitOrderRequest    
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='george',size=5))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 6
       #request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = json.loads(MessageToJson(response))
       #response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req)
       for ordStream in orders_subscribe_req:
           for i in range(0,len(ordStream.orders)):
                if ordStream.orders[i].reference == jsons['reference'][0]:
                     request = CancelOrderRequest(cancellation=vega_pb2.OrderCancellation(partyID="george",marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',orderID=ordStream.orders[i].id))
                     response = grpc_stub_trd.CancelOrder(request)
                     json_resp = json.loads(MessageToJson(response,including_default_value_fields=True))
                     assert(jsons_resp['status'] == 'Cancelled')
           break 

def test_CancelGTTOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req_tt1):
       from trading_pb2 import CancelOrderRequest
       from trading_pb2 import SubmitOrderRequest    
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_1',size=5))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 6
       request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = json.loads(MessageToJson(response))
       #response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req_tt1)
       for ordStream in orders_subscribe_req_tt1:
         for i in range(0,len(ordStream.orders)):
                if ordStream.orders[i].reference == jsons['reference']:
                  request = CancelOrderRequest(cancellation=vega_pb2.OrderCancellation(partyID="test_trader_1",marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',orderID=ordStream.orders[i].id))
                  response = grpc_stub_trd.CancelOrder(request)
                  jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
                  assert(jsons['status'] == 'Cancelled')
         break 

def test_FilledOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req_tt3):
       from trading_pb2 import NotifyTraderAccountRequest
       from trading_pb2 import SubmitOrderRequest    
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_3',size=19))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 11
       request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = json.loads(MessageToJson(response))
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_4',size=19))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Sell
       request.submission.price = 11
       request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
       #response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req_tt1)
       for ordStream in orders_subscribe_req_tt3:
           for i in range(0,len(ordStream.orders)):
              for j in range(0,len(jsons)):
                if ordStream.orders[i].reference == jsons['reference'][j]:
                    assert (ordStream.orders[i].status == vega_pb2.Order.Status.Active or ordStream.orders[i].status == vega_pb2.Order.Status.Filled)
                    assert (ordStream.orders[i].type) == vega_pb2.Order.Type.LIMIT
                    assert (ordStream.orders[i].timeInForce) == vega_pb2.Order.TimeInForce.GTT
           break
#def test_LastTrade(grpc_stub_trd_data):
#       from trading_pb2 import LastTradeRequest
#       request = LastTradeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
#       response = grpc_stub_trd_data.LastTrade(request)
#       jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
#       print (jsons)
#       assert(jsons['trade']['marketID']  == 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
#       assert(jsons['trade']['price']  == '6')
#       assert(jsons['trade']['buyer']  == 'test_trader_1')
#       assert(jsons['trade']['seller']  == 'test_trader_2')

#def test_CancelFilledOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req_tt1):
#       from trading_pb2 import NotifyTraderAccountRequest
#       from trading_pb2 import SubmitOrderRequest    
#       from trading_pb2 import CancelOrderRequest
#       request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_1",amount=10000000))
#       response = grpc_stub_trd.NotifyTraderAccount(request)
#       request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_2",amount=10000000))
#       response = grpc_stub_trd.NotifyTraderAccount(request)
#       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_1',size=2))
#       request.submission.type = vega_pb2.Order.Type.LIMIT
#       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
#       request.submission.side = vega_pb2.Side.Buy
#       request.submission.price = 6
#       request.submission.expiresAt = time.time_ns() + 120000000000
#       response = grpc_stub_trd.SubmitOrder(request)
#       jsons = MessageToJson(response,including_default_value_fields=True)
#       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_2',size=2))
#       request.submission.type = vega_pb2.Order.Type.LIMIT
#       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
#       request.submission.side = vega_pb2.Side.Sell
#       request.submission.price = 6
#       request.submission.expiresAt = time.time_ns() + 120000000000
#       response = grpc_stub_trd.SubmitOrder(request)
#       jsons = MessageToJson(response,including_default_value_fields=True)
#       response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req_tt1)
#       filled_orders_to_cancel = None
#       for ordStream in response:
#           filled_orders_to_cancel = ordStream.orders
#           for i in range(0,len(ordStream.orders)):
#                print(ordStream.orders[i])
#                assert (ordStream.orders[i].reference) != ''
#
#                assert (ordStream.orders[i].status == vega_pb2.Order.Status.Active or ordStream.orders[i].status == vega_pb2.Order.Status.Filled)
#                assert (ordStream.orders[i].type) == vega_pb2.Order.Type.LIMIT
#                assert (ordStream.orders[i].timeInForce) == vega_pb2.Order.TimeInForce.GTT
#           break
#       if filled_orders_to_cancel:
#        for i in range(0,len(filled_orders_to_cancel)):
#           print(filled_orders_to_cancel[i].partyID)
#           print(filled_orders_to_cancel[i].marketID)
#           print(filled_orders_to_cancel[i].id)
#
#           request = CancelOrderRequest(cancellation=vega_pb2.OrderCancellation(partyID=str(filled_orders_to_cancel[i].partyID),marketID=str(filled_orders_to_cancel[i].marketID),orderID=str(filled_orders_to_cancel[i].id)))
#           with pytest.raises(ValueError) as e_info:
#              try:
#                  response = grpc_stub_trd.CancelOrder(request)
#              except grpc.RpcError as e:
#                  if e.code() == grpc.StatusCode.INTERNAL:
#                     st, metadata = exceptionHandler.get_status_metadata(e)
#                  else:
#                     raise e
#              except Exception as e:
#                  raise e
#           #jsons = json.loads(MessageToJson(response))
#           #assert(response == "ValueError: Value out of range: 0")
#           assert "order has been fully filled" in str(e_info.value)
#
def test_PartiallyFilledGTTOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req_tt3):
       from trading_pb2 import NotifyTraderAccountRequest
       from trading_pb2 import SubmitOrderRequest    
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_3',size=3))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 6
       request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = json.loads(MessageToJson(response))
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_4',size=2))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Sell
       request.submission.price = 6
       request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons =json.loads( MessageToJson(response,including_default_value_fields=True))
       #response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req_tt1)
       for ordStream in orders_subscribe_req_tt3:
           for i in range(0,len(ordStream.orders)):
              for j in range(0,len(jsons)):
                if ordStream.orders[i].reference[i] == jsons['reference'][j]:
                    assert (ordStream.orders[i].status == vega_pb2.Order.Status.Active or ordStream.orders[i].status == vega_pb2.Order.Status.Filled)
                    assert (ordStream.orders[i].status == vega_pb2.Order.Status.PartiallyFilled or ordStream.orders[i].status == vega_pb2.Order.Status.Active)
                    assert (ordStream.orders[i].type) == vega_pb2.Order.Type.LIMIT
                    assert (ordStream.orders[i].timeInForce) == vega_pb2.Order.TimeInForce.GTT
           break
def test_SameTraderGTTOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req_tt1):
       from trading_pb2 import NotifyTraderAccountRequest
       from trading_pb2 import SubmitOrderRequest    
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_1',size=2))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 15
       request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = json.loads(MessageToJson(response))
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_1',size=2))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Sell
       request.submission.price = 15
       request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
       #response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req_tt1)
       for ordStream in orders_subscribe_req_tt1:
           for i in range(0,len(ordStream.orders)):
              for j in range(0,len(jsons)):
                if ordStream.orders[i].reference[i] == jsons['reference'][j]:
                   assert (ordStream.orders[i].status == vega_pb2.Order.Status.Active or ordStream.orders[i].status == vega_pb2.Order.Status.Filled)
                   assert (ordStream.orders[i].status == vega_pb2.Order.Status.Active)
                   assert (ordStream.orders[i].type) == vega_pb2.Order.Type.LIMIT
                   assert (ordStream.orders[i].timeInForce == vega_pb2.Order.TimeInForce.GTT)
#def test_CancelPartiallyFilledGTTOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req_tt2):
#       from trading_pb2 import NotifyTraderAccountRequest
#       from trading_pb2 import SubmitOrderRequest    
#       request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_1",amount=10000000))
#       response = grpc_stub_trd.NotifyTraderAccount(request)
#       request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_2",amount=10000000))
#       response = grpc_stub_trd.NotifyTraderAccount(request)
#       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_1',size=3))
#       request.submission.type = vega_pb2.Order.Type.LIMIT
#       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
#       request.submission.side = vega_pb2.Side.Buy
#       request.submission.price = 6
#       request.submission.expiresAt = time.time_ns() + 120000000000
#       response = grpc_stub_trd.SubmitOrder(request)
#       jsons = json.loads(MessageToJson(response))
#       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_2',size=2))
#       request.submission.type = vega_pb2.Order.Type.LIMIT
#       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
#       request.submission.side = vega_pb2.Side.Sell
#       request.submission.price = 6
#       request.submission.expiresAt = time.time_ns() + 120000000000
#       response = grpc_stub_trd.SubmitOrder(request)
#       jsons = MessageToJson(response,including_default_value_fields=True)
#       #response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req_tt2)
#       filled_orders_to_cancel = None
#       for ordStream in orders_subscribe_req_tt2:
#           filled_orders_to_cancel = ordStream.orders
#           for i in range(0,len(ordStream.orders)):
#                print(ordStream.orders[i])
#                assert (ordStream.orders[i].reference) != ''
#
#                assert (ordStream.orders[i].status == vega_pb2.Order.Status.Active or ordStream.orders[i].status == vega_pb2.Order.Status.PartiallyFilled)
#                assert (ordStream.orders[i].type) == vega_pb2.Order.Type.LIMIT
#                assert (ordStream.orders[i].timeInForce) == vega_pb2.Order.TimeInForce.GTT
#           break
#       if filled_orders_to_cancel:
#        for i in range(0,len(filled_orders_to_cancel)):
#           print(filled_orders_to_cancel[i].partyID)
#           print(filled_orders_to_cancel[i].marketID)
#           print(filled_orders_to_cancel[i].id)
#
#           request = CancelOrderRequest(cancellation=vega_pb2.OrderCancellation(partyID=str(filled_orders_to_cancel[i].partyID),marketID=str(filled_orders_to_cancel[i].marketID),orderID=str(filled_orders_to_cancel[i].id)))
#           with pytest.raises(ValueError) as e_info:
#              try:
#                  response = grpc_stub_trd.CancelOrder(request)
#              except grpc.RpcError as e:
#                  if e.code() == grpc.StatusCode.INTERNAL:
#                     st, metadata = exceptionHandler.get_status_metadata(e)
#                  else:
#                     raise e
#              except Exception as e:
#                  raise e
#           #jsons = json.loads(MessageToJson(response))
#           #assert(response == "ValueError: Value out of range: 0")
#           assert "order has been partially filled" in str(e_info.value)

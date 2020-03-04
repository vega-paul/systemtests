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
    return orders_sub_req

@pytest.fixture(scope='module')
def orders_subscribe_req_tt1(grpc_stub_trd_data):
    from trading_pb2 import OrdersSubscribeRequest
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_1') 
    return orders_sub_req
@pytest.fixture(scope='module')
def orders_subscribe_req_tt2(grpc_stub_trd_data):
    from trading_pb2 import OrdersSubscribeRequest
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_2') 
    return orders_sub_req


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
    request.submission.expiresAt = 0
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
    assert(jsons['partyID'] == 'george')
    assert(jsons['type'] == 'MARKET')
    assert(jsons['marketID'] == 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
    assert(jsons['size'] == '1')

def test_OrdersSubscribe(orders_subscribe_req,grpc_stub_trd_data):
       response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req)
       #print(dir(response.result))
       for ordStream in response:
           print(type(ordStream))
           print(len(ordStream.orders))
           for i in range(0,len(ordStream.orders)):
                print(ordStream.orders[i])
                assert (ordStream.orders[i].reference) != ''
                assert (ordStream.orders[i].marketID) == orders_subscribe_req.marketID
                assert (ordStream.orders[i].partyID) == orders_subscribe_req.partyID
                assert (ordStream.orders[i].status) == vega_pb2.Order.Status.Stopped
                assert (ordStream.orders[i].type) == vega_pb2.Order.Type.MARKET 
                assert (ordStream.orders[i].timeInForce) == vega_pb2.Order.TimeInForce.IOC
           break
        
def test_SubmitInvalidGTCOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req):
       from trading_pb2 import CancelOrderRequest
       from trading_pb2 import SubmitOrderRequest    
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='george',size=5))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 6
       request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = json.loads(MessageToJson(response))
       assert(jsons['partyID'] == 'george')
       assert(jsons['type'] == 'LIMIT')
       assert(jsons['marketID'] == 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
       assert(jsons['size'] == '5')
       assert(jsons['price'] == '6')

def test_SubmitZeroPriceLimitOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req):
       from trading_pb2 import CancelOrderRequest
       from trading_pb2 import SubmitOrderRequest    
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='george',size=5))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 0
       try:
           response = grpc_stub_trd.SubmitOrder(request)
       except grpc.RpcError as e:
           if e.code() == grpc.StatusCode.INTERNAL:
              st, metadata = get_status_metadata(e)
           else:
              raise e
       except Exception as e:
          raise e
       jsons = json.loads(MessageToJson(response))
       assert(response == "ValueError: Value out of range: 0")

def test_SubmitNegativePriceLimitOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req):
       from trading_pb2 import CancelOrderRequest
       from trading_pb2 import SubmitOrderRequest    
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='george',size=5))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = -1
       response = grpc_stub_trd.SubmitOrder(request)
       assert(response == "ValueError: Value out of range: -1")
       jsons = json.loads(MessageToJson(response))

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
       response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req)
       for ordStream in response:
           for i in range(0,len(ordStream.orders)):
                print(ordStream.orders[i])
                request = CancelOrderRequest(cancellation=vega_pb2.OrderCancellation(partyID="george",marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',orderID=ordStream.orders[i].id))
                response = grpc_stub_trd.CancelOrder(request)
                jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
                print(jsons)
                assert(jsons['status'] == 'Cancelled')
           break 
def test_FilledOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req_tt1):
       from trading_pb2 import NotifyTraderAccountRequest
       from trading_pb2 import SubmitOrderRequest    
       request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_1",amount=10000000))
       response = grpc_stub_trd.NotifyTraderAccount(request)
       request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_2",amount=10000000))
       response = grpc_stub_trd.NotifyTraderAccount(request)
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_1',size=19))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 11
       request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = json.loads(MessageToJson(response))
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_2',size=19))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Sell
       request.submission.price = 11
       request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = MessageToJson(response,including_default_value_fields=True)
       response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req_tt1)
       for ordStream in response:
           for i in range(0,len(ordStream.orders)):
                print(ordStream.orders[i])
                assert (ordStream.orders[i].reference) != ''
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

def test_CancelFilledOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req_tt1):
       from trading_pb2 import NotifyTraderAccountRequest
       from trading_pb2 import SubmitOrderRequest    
       from trading_pb2 import CancelOrderRequest
       request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_1",amount=10000000))
       response = grpc_stub_trd.NotifyTraderAccount(request)
       request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_2",amount=10000000))
       response = grpc_stub_trd.NotifyTraderAccount(request)
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_1',size=2))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 6
       request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = MessageToJson(response,including_default_value_fields=True)
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_2',size=2))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Sell
       request.submission.price = 6
       request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = MessageToJson(response,including_default_value_fields=True)
       response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req_tt1)
       filled_orders_to_cancel = None
       for ordStream in response:
           filled_orders_to_cancel = ordStream.orders
           for i in range(0,len(ordStream.orders)):
                print(ordStream.orders[i])
                assert (ordStream.orders[i].reference) != ''

                assert (ordStream.orders[i].status == vega_pb2.Order.Status.Active or ordStream.orders[i].status == vega_pb2.Order.Status.Filled)
                assert (ordStream.orders[i].type) == vega_pb2.Order.Type.LIMIT
                assert (ordStream.orders[i].timeInForce) == vega_pb2.Order.TimeInForce.GTT
           break
       if filled_orders_to_cancel:
        for i in range(0,len(filled_orders_to_cancel)):
           print(filled_orders_to_cancel[i].partyID)
           print(filled_orders_to_cancel[i].marketID)
           print(filled_orders_to_cancel[i].id)

           #request = CancelOrderRequest(cancellation=vega_pb2.OrderCancellation(partyID=str(filled_orders_to_cancel[i].partyID),marketID=str(filled_orders_to_cancel[i].marketID),orderID=str(filled_orders_to_cancel[i].id)))
           #response = grpc_stub_trd.CancelOrder(request)
           #jsons = json.loads(MessageToJson(response))
           #print(jsons)
           #assert(jsons['status'] == 'Cancelled')



def test_PartiallyFilledOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req_tt1):
       from trading_pb2 import NotifyTraderAccountRequest
       from trading_pb2 import SubmitOrderRequest    
       request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_1",amount=10000000))
       response = grpc_stub_trd.NotifyTraderAccount(request)
       request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_2",amount=10000000))
       response = grpc_stub_trd.NotifyTraderAccount(request)
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_1',size=3))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 6
       request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = json.loads(MessageToJson(response))
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_2',size=2))
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Sell
       request.submission.price = 6
       request.submission.expiresAt = time.time_ns() + 120000000000
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = MessageToJson(response,including_default_value_fields=True)
       response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req_tt1)
       for ordStream in response:
           for i in range(0,len(ordStream.orders)):
                print(ordStream.orders[i])
                assert (ordStream.orders[i].reference) != ''
                assert (ordStream.orders[i].status == vega_pb2.Order.Status.Active)
                assert (ordStream.orders[i].type) == vega_pb2.Order.Type.LIMIT
                assert (ordStream.orders[i].timeInForce) == vega_pb2.Order.TimeInForce.GTT
           break
def test_SameTraderGTTOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req_tt1):
       from trading_pb2 import NotifyTraderAccountRequest
       from trading_pb2 import SubmitOrderRequest    
       request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_1",amount=10000000))
       response = grpc_stub_trd.NotifyTraderAccount(request)
       request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_1",amount=10000000))
       response = grpc_stub_trd.NotifyTraderAccount(request)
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
       jsons = MessageToJson(response,including_default_value_fields=True)
       response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req_tt1)
       for ordStream in response:
           for i in range(0,len(ordStream.orders)):
                print(ordStream.orders[i])
                assert (ordStream.orders[i].reference) != ''
                assert (ordStream.orders[i].status == vega_pb2.Order.Status.Active)
                assert (ordStream.orders[i].type) == vega_pb2.Order.Type.LIMIT
                assert (ordStream.orders[i].timeInForce) == vega_pb2.Order.TimeInForce.GTT
def is_status_detail(x):
      """Return True if a metadata is a grpc-status-details
      """
      if (hasattr(x, 'key') and (hasattr(x, 'value')) and x.key.startswith('grpc-status-details')):
          return True
      return False

def get_status_metadata(err):
  """Extracts error details from a grpc.RpcError.
  Returns a status object and a list of details.
  """
  if not isinstance(err, grpc.RpcError):
        raise ValueError(type(err))
  metadata = err.trailing_metadata()

  # get only metadata relevant to status details
  status_md = [x for x in metadata if is_status_detail(x)]
  if status_md:
    for md in status_md:
      st = status_pb2.Status()
      # there should be exactly one status for every RpcError
      # so MergeFromString should at worst append more details
      # but never override st.message and st.code in every loop
      st.MergeFromString(md.value)

  # no details
  if len(st.details) == 0:
    return (st, None)

  # st.details contains a protobuf 'any' type so it is packed
  # In order to access it from Python we have to unpack it
  unpacked = []
  for det in st.details:
    val = unpack_details(det)
    unpacked.append(val)
  st.ClearField(str('details'))
  return (st, unpacked)

def unpack_details(grpc_detail):
    """Unpack a grpc status detail field (which is a protobuf 'any' type).
    """
    if grpc_detail.Is(error_details_pb2.BadRequest.DESCRIPTOR):
        val = error_details_pb2.BadRequest()
        grpc_detail.Unpack(val)
        return val
    elif grpc_detail.Is(error_details_pb2.PreconditionFailure.DESCRIPTOR):
        val = error_details_pb2.PreconditionFailure()
        grpc_detail.Unpack(val)
        return val
    elif grpc_detail.Is(error_details_pb2.RetryInfo.DESCRIPTOR):
        val = error_details_pb2.RetryInfo()
        grpc_detail.Unpack(val)
        return val
    elif grpc_detail.Is(error_details_pb2.DebugInfo.DESCRIPTOR):
        val = error_details_pb2.DebugInfo()
        grpc_detail.Unpack(val)
        return val
    elif grpc_detail.Is(error_details_pb2.QuotaFailure.DESCRIPTOR):
        val = error_details_pb2.QuotaFailure()
        grpc_detail.Unpack(val)
        return val
    elif grpc_detail.Is(error_details_pb2.RequestInfo.DESCRIPTOR):
        val = error_details_pb2.RequestInfo()
        grpc_detail.Unpack(val)
        return val
    elif grpc_detail.Is(error_details_pb2.ResourceInfo.DESCRIPTOR):
        val = error_details_pb2.ResourceInfo()
        grpc_detail.Unpack(val)
        return val
    elif grpc_detail.Is(error_details_pb2.Help.DESCRIPTOR):
        val = error_details_pb2.Help()
        grpc_detail.Unpack(val)
        return val
    elif grpc_detail.Is(error_details_pb2.LocalizedMessage.DESCRIPTOR):
        val = error_details_pb2.LocalizedMessage()
        grpc_detail.Unpack(val)
        return val
    else:
        raise ValueError(grpc_detail.type_url)

import pytest
import grpc
import sys
import json
sys.path.append('generated')
from google.protobuf.json_format import MessageToJson
import vega_pb2


@pytest.fixture(scope='module')
def grpc_channel():
        channel = grpc.insecure_channel('0.0.0.0:3002')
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


def test_MarketsData(grpc_stub_trd_data):
    marketList = ['LBXRA65PN4FN5HBWRI2YBCOYDG2PBGYU','RTJVFCMFZZQQLLYVSXTWEN62P6AH6OCN','VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67']
    from trading_pb2 import MarketsDataResponse
    request = MarketsDataResponse()
    response = grpc_stub_trd_data.MarketsData(request)
    if response:
        jsons = json.loads(MessageToJson(response))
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
        jsons = json.loads(MessageToJson(response))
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
def test_SubmitMarketOrder(grpc_stub_trd):
    from trading_pb2 import SubmitOrderRequest    
    request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='george',size=1))
    request.submission.type = vega_pb2.Order.Type.MARKET
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.IOC
    request.submission.side = vega_pb2.Side.Buy
    request.submission.expiresAt = 0
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response))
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
                assert (ordStream.orders[i].reference).encode('utf-8') != ''
                assert (ordStream.orders[i].marketID).encode('utf-8') == orders_subscribe_req.marketID
                assert (ordStream.orders[i].partyID).encode('utf-8') == orders_subscribe_req.partyID
                assert (ordStream.orders[i].status) == vega_pb2.Order.Status.Stopped
                assert (ordStream.orders[i].type) == vega_pb2.Order.Type.MARKET 
                assert (ordStream.orders[i].timeInForce) == vega_pb2.Order.TimeInForce.IOC
           break
        


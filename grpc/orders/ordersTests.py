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
import vega_pb2
import exceptionHandler

import conftest


from trading_pb2 import OrdersSubscribeRequest
from trading_pb2 import MarketsDataResponse
from trading_pb2 import PartyAccountsRequest
from trading_pb2 import SubmitOrderRequest
from trading_pb2 import OrderByReferenceRequest
from trading_pb2 import CancelOrderRequest
from trading_pb2 import VegaTimeResponse
vt_req = VegaTimeResponse()


@pytest.fixture(scope='module')
def orders_subscribe_req(grpc_stub_trd_data):
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='george')
    return grpc_stub_trd_data.OrdersSubscribe(orders_sub_req)
    # return orders_sub_req


@pytest.fixture(scope='module')
def orders_subscribe_req_tt1(grpc_stub_trd_data):
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_1')
    return grpc_stub_trd_data.OrdersSubscribe(orders_sub_req)


@pytest.fixture(scope='module')
def orders_subscribe_req_tt2(grpc_stub_trd_data):
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_2')
    return grpc_stub_trd_data.OrdersSubscribe(orders_sub_req)

@pytest.fixture(scope='module')
def orders_subscribe_req_tt3(grpc_stub_trd_data):
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_3')
    return grpc_stub_trd_data.OrdersSubscribe(orders_sub_req)

@pytest.fixture(scope='module')
def orders_subscribe_req_tt4(grpc_stub_trd_data):
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_4')
    return grpc_stub_trd_data.OrdersSubscribe(orders_sub_req)

@pytest.fixture(scope='module')
def orders_subscribe_req_tt5(grpc_stub_trd_data):
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_5')
    return grpc_stub_trd_data.OrdersSubscribe(orders_sub_req)

@pytest.fixture(scope='module')
def orders_subscribe_req_tt6(grpc_stub_trd_data):
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_6')
    return grpc_stub_trd_data.OrdersSubscribe(orders_sub_req)

@pytest.fixture(scope='module')
def orders_subscribe_req_tt7(grpc_stub_trd_data):
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_7')
    return grpc_stub_trd_data.OrdersSubscribe(orders_sub_req)

@pytest.fixture(scope='module')
def george_auth_token():
    #local
    try:
        response = requests.post(conftest.token_fetch_url, data='{ "wallet": "george","passphrase":"Password1$"}')
        json_resp = json.loads(response.text)
        return json_resp['Data']
    except:
        return None
@pytest.fixture(scope='module')
def george_pub_key(george_auth_token):
    try:
        hdrs = 'Authorization: Bearer ' + george_auth_token
        pub_key_resp = requests.post(conftest.pub_key_fetch_url, headers=hdrs, data='{"passphrase":"Password1$", "meta" : []}')
        return pub_key_resp['Data']
    except:
        return None
    #dev

@pytest.fixture(scope='module')
def tt1_auth_token():
    #local
    try:
        response = requests.post(conftest.token_fetch_url, data='{ "wallet": "tt1_wallet","passphrase":"Password1$"}')
        j = response.json()
        return j['Data']
    except:
        #if "error" in j:
        #    raise Exception(j["error"])
        return None

@pytest.fixture(scope='module')
def tt1_pub_key(tt1_auth_token):
    try:
        hdrs = 'Authorization: Bearer ' + tt1_auth_token
        pub_key_resp = requests.post(conftest.pub_key_fetch_url, headers=hdrs, data='{"passphrase":"Password1$", "meta" : []}')
        return pub_key_resp['Data']
    except:
        return None
    #dev

@pytest.fixture(scope='module')
def tt2_auth_token():
    #local
    try:
        response = requests.post(conftest.token_fetch_url, data='{ "wallet": "tt2_wallet","passphrase":"Password1$"}')
        json_resp = json.loads(response.text)
        return json_resp['Data']
    except:
        return None

@pytest.fixture(scope='module')
def tt2_pub_key(tt2_auth_token):
    try:
        hdrs = 'Authorization: Bearer ' + tt2_auth_token
        pub_key_resp = requests.post(conftest.pub_key_fetch_url, headers=hdrs, data='{"passphrase":"Password1$", "meta" : []}')
        return pub_key_resp['Data']
    except:
        return None
    #dev

@pytest.fixture(scope='module')
def tt3_auth_token():
    #local
    try:
        response = requests.post(conftest.token_fetch_url, data='{ "wallet": "tt2_wallet","passphrase":"Password1$"}')
        json_resp = json.loads(response.text)
        return json_resp['Data']
    except:
        return None
@pytest.fixture(scope='module')
def tt3_pub_key(tt3_auth_token):
    try:
        hdrs = 'Authorization: Bearer ' + tt3_auth_token
        pub_key_resp = requests.post(conftest.pub_key_fetch_url, headers=hdrs, data='{"passphrase":"Password1$", "meta" : []}')
        return pub_key_resp['Data']
    except:
        return None
    #dev

@pytest.fixture(scope='module')
def tt4_auth_token():
    #local
    try:
        response = requests.post(conftest.token_fetch_url, data='{ "wallet": "tt4_wallet","passphrase":"Password1$"}')
        json_resp = json.loads(response.text)
        return json_resp['Data']
    except:
        return None
@pytest.fixture(scope='module')
def tt4_pub_key(tt4_auth_token):
    try:
        hdrs = 'Authorization: Bearer ' + tt4_auth_token
        pub_key_resp = requests.post(conftest.pub_key_fetch_url, headers=hdrs, data='{"passphrase":"Password1$", "meta" : []}')
        return pub_key_resp['Data']
    except:
        return None
    #dev

@pytest.fixture(scope='module')
def tt5_auth_token():
    #local
    try:
        response = requests.post(conftest.token_fetch_url, data='{ "wallet": "tt5_wallet","passphrase":"Password1$"}')
        json_resp = json.loads(response.text)
        return json_resp['Data']
    except:
        return None
@pytest.fixture(scope='module')
def tt5_pub_key(tt5_auth_token):
    try:
        hdrs = 'Authorization: Bearer ' + tt5_auth_token
        pub_key_resp = requests.post(conftest.pub_key_fetch_url, headers=hdrs, data='{"passphrase":"Password1$", "meta" : []}')
        return pub_key_resp['Data']
    except:
        return None
    #dev

@pytest.fixture(scope='module',autouse=True)
def topUp_TraderAccount(grpc_stub_trd):
    from trading_pb2 import NotifyTraderAccountRequest
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="george", amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_1", amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_2", amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_3", amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_4", amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_5", amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_6", amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_7", amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")

def test_MarketsData(grpc_stub_trd_data):
    marketList = ['LBXRA65PN4FN5HBWRI2YBCOYDG2PBGYU', 'RTJVFCMFZZQQLLYVSXTWEN62P6AH6OCN',
                  'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67']
    request = MarketsDataResponse()
    response = grpc_stub_trd_data.MarketsData(request)
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        i = 0
        for i in range(0, len(jsons['marketsData'])):
            assert ('markPrice' in jsons['marketsData'][i])
            assert ('timestamp' in jsons['marketsData'][i])
            assert (jsons['marketsData'][i]['market'] in marketList)
    else:
        assert False

def test_PartyAccountsRequest(grpc_stub_trd_data):
    request = PartyAccountsRequest(partyID="george")
    response = grpc_stub_trd_data.PartyAccounts(request)
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        i = 0
        for i in range(0, len(jsons['accounts'])):
            assert (jsons['accounts'][i]['owner'] == 'george')
            assert ('asset' in jsons['accounts'][i])
            assert ('type' in jsons['accounts'][i])
            if 'type' in jsons['accounts'][i]:
                if jsons['accounts'][i] == 'MARGIN':
                    assert ('balance' in jsons['accounts'][i])

    else:
        assert (Fail)

def test_SubmitMarketFOKOrder(grpc_stub_trd,george_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='george', size=15),token=george_auth_token)
    request.submission.type = vega_pb2.Order.Type.MARKET
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.FOK
    request.submission.side = vega_pb2.Side.Buy
    #Auth v2
    #response = grpc_stub_trd.PrepareSubmitOrder(request)
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    #Auth v2
    # assert (jsons['pendingOrder']['partyID'] == 'george')
    # assert (jsons['pendingOrder']['type'] == 'MARKET')
    # assert (jsons['pendingOrder']['marketID'] == 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
    # assert (jsons['pendingOrder']['size'] == '15')
    # assert (jsons['pendingOrder']['price'] == '0')
    # assert (jsons['pendingOrder']['status'] == 'Active')
    # assert (jsons['pendingOrder']['side'] == 'Sell')
    # assert (jsons['pendingOrder']['timeInForce'] == 'FOK')
    # assert (jsons['pendingOrder']['partyID'] == 'george')
    assert (jsons['type'] == 'MARKET')
    assert (jsons['marketID'] == 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
    assert (jsons['size'] == '15')
    assert (jsons['price'] == '0')
    assert (jsons['status'] == 'Active')
    assert (jsons['side'] == 'Buy')
    assert (jsons['timeInForce'] == 'FOK')

def test_OrderByReference(grpc_stub_trd,grpc_stub_trd_data,george_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='george', size=15),token=george_auth_token)
    request.submission.type = vega_pb2.Order.Type.MARKET
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.FOK
    request.submission.side = vega_pb2.Side.Sell
    # for Authv2
    #response = grpc_stub_trd.PrepareSubmitOrder(request)
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    # for Authv2
    #assert (jsons['pendingOrder']['reference'] != '')
    #ord_ref = jsons['pendingOrder']['reference']

    ord_ref = jsons['reference']
    request = OrderByReferenceRequest()
    request.reference = str(ord_ref)
    time.sleep(5)
    response = grpc_stub_trd_data.OrderByReference(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert (jsons['order']['partyID'] == 'george')
    assert (jsons['order']['type'] == 'MARKET')
    assert (jsons['order']['marketID'] == 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
    assert (jsons['order']['size'] == '15')
    assert (jsons['order']['remaining'] == '15')
    assert (jsons['order']['timeInForce'] == 'FOK')
    assert (jsons['order']['reference'] == str(ord_ref))
    assert ('price' not in jsons['order'])

def test_SubmitMarketIOCOrder(grpc_stub_trd,george_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='george', size=1),token=george_auth_token)
    request.submission.type = vega_pb2.Order.Type.MARKET
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.IOC
    request.submission.side = vega_pb2.Side.Buy
    # for AuthV2
    #response = grpc_stub_trd.PrepareSubmitOrder(request)
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    # for AuthV2
    # assert (jsons['pendingOrder']['partyID'] == 'george')
    # assert (jsons['pendingOrder']['type'] == 'MARKET')
    # assert (jsons['pendingOrder']['marketID'] == 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
    # assert (jsons['pendingOrder']['size'] == '1')
    # assert (jsons['pendingOrder']['status'] == 'Active')
    # assert (jsons['pendingOrder']['side'] == 'Buy')
    # assert (jsons['pendingOrder']['timeInForce'] == 'IOC')

    assert (jsons['partyID'] == 'george')
    assert (jsons['type'] == 'MARKET')
    assert (jsons['marketID'] == 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
    assert (jsons['size'] == '1')
    assert (jsons['status'] == 'Active')
    assert (jsons['side'] == 'Buy')
    assert (jsons['timeInForce'] == 'IOC')
def test_OrdersSubscribe(orders_subscribe_req):
    # response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req)
    # print(dir(response.result))
    # for ordStream in response:

    for ordStream in orders_subscribe_req:
    #for ordStream in orders_subscribe_req:
        for i in range(0, len(ordStream.orders)):
            assert (ordStream.orders[i].reference) != ''
            assert (ordStream.orders[i].marketID) == 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'
            assert (ordStream.orders[i].partyID) == 'george'
            assert (ordStream.orders[i].status) == vega_pb2.Order.Status.Stopped
            assert (ordStream.orders[i].type) == vega_pb2.Order.Type.MARKET
            assert (ordStream.orders[i].timeInForce == vega_pb2.Order.TimeInForce.IOC or ordStream.orders[i].timeInForce == vega_pb2.Order.TimeInForce.FOK)
        break
@pytest.mark.InvalidParty
def test_CancelInvalidPartyGTCOrder(grpc_stub_trd,grpc_stub_trd_data,george_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='None', size=5),token=george_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
    request.submission.side = vega_pb2.Side.Buy
    request.submission.price = 25
    response = grpc_stub_trd.SubmitOrder(request)
    json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
    inv_party_id_ord_ref = json_resp['reference']
    assert (json_resp['id'] == '')
    request = OrderByReferenceRequest()
    request.reference = inv_party_id_ord_ref
    time.sleep(5)
    response = grpc_stub_trd_data.OrderByReference(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    ord_id =  jsons['order']['id']
    request = CancelOrderRequest(cancellation=vega_pb2.OrderCancellation(partyID="None",
                                                                         marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',
                                                                         orderID=ord_id),
                                 token=george_auth_token)
    # Auth V2
    # response = grpc_stub_trd.PrepareCancelOrder(request)
    response = grpc_stub_trd.CancelOrder(request)
    json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
    # Auth v2
    # assert (json_resp['pendingOrder']['status'] == 'Cancelled')
    print(json_resp)
    assert (json_resp['status'] == 'Cancelled')

@pytest.mark.canceliocorder
def test_CancelIOCOrder(grpc_stub_trd, grpc_stub_trd_data, orders_subscribe_req, george_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='george', size=5),
        token=george_auth_token)
    request.submission.type = vega_pb2.Order.Type.MARKET
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.IOC
    request.submission.side = vega_pb2.Side.Buy
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response))
    #      response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req)
    checked = False
    for ordStream in orders_subscribe_req:
        for i in range(0, len(ordStream.orders)):
            if ordStream.orders[i].reference == jsons['reference']:
                request = CancelOrderRequest(cancellation=vega_pb2.OrderCancellation(partyID="george",
                                                                                     marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',
                                                                                     orderID=ordStream.orders[i].id),
                                             token=george_auth_token)
                # Auth V2
                # response = grpc_stub_trd.PrepareCancelOrder(request)
                response = grpc_stub_trd.CancelOrder(request)
                json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
                # Auth v2
                # assert (json_resp['pendingOrder']['status'] == 'Cancelled')
                assert (json_resp['status'] == 'Cancelled')
                checked = True
        break
    assert (checked)

def test_CancelFOKOrder(grpc_stub_trd, grpc_stub_trd_data, orders_subscribe_req, george_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='george', size=5),
        token=george_auth_token)
    request.submission.type = vega_pb2.Order.Type.MARKET
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.FOK
    request.submission.side = vega_pb2.Side.Buy
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response))
    #      response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req)
    checked = False
    for ordStream in orders_subscribe_req:
        for i in range(0, len(ordStream.orders)):
            if ordStream.orders[i].reference == jsons['reference']:
                request = CancelOrderRequest(cancellation=vega_pb2.OrderCancellation(partyID="george",
                                                                                     marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',
                                                                                     orderID=ordStream.orders[i].id),
                                             token=george_auth_token)
                # Auth V2
                # response = grpc_stub_trd.PrepareCancelOrder(request)
                response = grpc_stub_trd.CancelOrder(request)
                json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
                # Auth v2
                # assert (json_resp['pendingOrder']['status'] == 'Cancelled')
                assert (json_resp['status'] == 'Cancelled')
                checked = True
        break
    assert (checked)

def test_CancelIOCOrder(grpc_stub_trd, grpc_stub_trd_data, orders_subscribe_req, george_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='george', size=5),
        token=george_auth_token)
    request.submission.type = vega_pb2.Order.Type.MARKET
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.IOC
    request.submission.side = vega_pb2.Side.Buy
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response))
    #      response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req)
    checked = False
    for ordStream in orders_subscribe_req:
        for i in range(0, len(ordStream.orders)):
            if ordStream.orders[i].reference == jsons['reference']:
                request = CancelOrderRequest(cancellation=vega_pb2.OrderCancellation(partyID="george",
                                                                                     marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',
                                                                                     orderID=ordStream.orders[i].id),
                                             token=george_auth_token)
                # Auth V2
                # response = grpc_stub_trd.PrepareCancelOrder(request)
                response = grpc_stub_trd.CancelOrder(request)
                json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
                # Auth v2
                # assert (json_resp['pendingOrder']['status'] == 'Cancelled')
                assert (json_resp['status'] == 'Cancelled')
                checked = True
        break
    assert (checked)



def test_CancelGTCOrder(grpc_stub_trd, grpc_stub_trd_data, orders_subscribe_req,george_auth_token):

     vt_req = VegaTimeResponse()
     request = SubmitOrderRequest(
         submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='george', size=5),token=george_auth_token)
     request.submission.type = vega_pb2.Order.Type.LIMIT
     request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
     request.submission.side = vega_pb2.Side.Buy
     request.submission.price = 6
     response = grpc_stub_trd.SubmitOrder(request)
     jsons = json.loads(MessageToJson(response))
#      response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req)
     checked = False
     for ordStream in orders_subscribe_req:
         for i in range(0, len(ordStream.orders)):
             if ordStream.orders[i].reference == jsons['reference']:
                 request = CancelOrderRequest(cancellation=vega_pb2.OrderCancellation(partyID="george",
                                                                                      marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',
                                                                                      orderID=ordStream.orders[i].id),token=george_auth_token)
                 #Auth V2
                 #response = grpc_stub_trd.PrepareCancelOrder(request)
                 response = grpc_stub_trd.CancelOrder(request)
                 json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
                 #Auth v2
                 #assert (json_resp['pendingOrder']['status'] == 'Cancelled')
                 assert (json_resp['status'] == 'Cancelled')
                 checked = True
         break
     assert (checked)

@pytest.mark.crashtendermint
def test_CancelGTTOrder(grpc_stub_trd, grpc_stub_trd_data, orders_subscribe_req_tt1,tt1_auth_token):

     request = SubmitOrderRequest(
         submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_1',
                                             size=5),token=tt1_auth_token)
     request.submission.type = vega_pb2.Order.Type.LIMIT
     request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
     request.submission.side = vega_pb2.Side.Buy
     request.submission.price = 6
     request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 120000000000
     #Auth v2
     #response = grpc_stub_trd.PrepareSubmitOrder(request)
     response = grpc_stub_trd.SubmitOrder(request)
     jsons = json.loads(MessageToJson(response))
     # response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req_tt1)
     checked = False
     for ordStream in orders_subscribe_req_tt1:
         for i in range(0, len(ordStream.orders)):
             if ordStream.orders[i].reference == jsons['reference']:
                 request = CancelOrderRequest(cancellation=vega_pb2.OrderCancellation(partyID="test_trader_1",
                                                                                      marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',
                                                                                      orderID=ordStream.orders[i].id),token=tt1_auth_token)
                 #Auth V2
                 #response = grpc_stub_trd.PrepareCancelOrder(request)
                 response = grpc_stub_trd.CancelOrder(request)
                 jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
                 # Auth V2
                 #assert (jsons['pendingOrder']['status'] == 'Cancelled')
                 assert (jsons['status'] == 'Cancelled')
                 checked = True
         break
     assert(checked)

def test_FilledGTTOrder(grpc_stub_trd, grpc_stub_trd_data, orders_subscribe_req_tt3,tt3_auth_token,tt4_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_3',
                                            size=19),token=tt3_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Buy
    request.submission.price = 11
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 120000000000
    #AuthV2
    #grpc_stub_trd.PrepareSubmitOrder(request)
    grpc_stub_trd.SubmitOrder(request)
    #jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_4',
                                            size=19),token=tt4_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Sell
    request.submission.price = 11
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 120000000000
    #Auth v2
    #response = grpc_stub_trd.PrepareSubmitOrder(request)
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    # response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req_tt1)
    checked = False
    #time.sleep(5)
    for ordStream in orders_subscribe_req_tt3:
        for i in range(0, len(ordStream.orders)):
            print(ordStream.orders[i])
            #for j in range(0, len(jsons)):
            if ordStream.orders[i].status == vega_pb2.Order.Status.Filled:
                       print(ordStream.orders[i])
                       assert (ordStream.orders[i].type) == vega_pb2.Order.Type.LIMIT
                       assert (ordStream.orders[i].timeInForce) == vega_pb2.Order.TimeInForce.GTT
                       assert (ordStream.orders[i].price) == 11
                       assert (ordStream.orders[i].size) == 19
                       checked = True
        break
    assert (checked)

# def test_LastTrade(grpc_stub_trd_data):
#       from trading_pb2 import LastTradeRequest
#       request = LastTradeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
#       response = grpc_stub_trd_data.LastTrade(request)
#       jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
#       print (jsons)
#       assert(jsons['trade']['marketID']  == 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
#       assert(jsons['trade']['price']  == '6')
#       assert(jsons['trade']['buyer']  == 'test_trader_1')
#       assert(jsons['trade']['seller']  == 'test_trader_2')

def test_CancelFilledGTTOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req_tt2,tt1_auth_token,tt2_auth_token):
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_1',size=2),token=tt1_auth_token)
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 6
       request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 120000000000
       #Auth v2
       #response = grpc_stub_trd.PrepareSubmitOrder(request)
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = MessageToJson(response,including_default_value_fields=True)
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67',partyID='test_trader_2',size=2),token=tt2_auth_token)
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Sell
       request.submission.price = 6
       request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 120000000000
       #Auth V2
       #response = grpc_stub_trd.PrepareSubmitOrder(request)
       response = grpc_stub_trd.SubmitOrder(request)
       #jsons = MessageToJson(response,including_default_value_fields=True)
       #response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req_tt1)
       filled_orders_to_cancel = None
       checked = False
       time.sleep(5)
       for ordStream in orders_subscribe_req_tt2:
           for i in range(0,len(ordStream.orders)):
                print(ordStream.orders[i])
                if ordStream.orders[i].status == vega_pb2.Order.Status.Filled:
                    filled_orders_to_cancel = ordStream.orders[i]
           break
       if filled_orders_to_cancel:
           #print(filled_orders_to_cancel.partyID)
           #print(filled_orders_to_cancel.marketID)
           #print(filled_orders_to_cancel.id)

           request = CancelOrderRequest(cancellation=vega_pb2.OrderCancellation(partyID=str(filled_orders_to_cancel.partyID),marketID=str(filled_orders_to_cancel.marketID),orderID=str(filled_orders_to_cancel.id)),token=tt2_auth_token)
           with pytest.raises(ValueError) as e_info:
              try:
                  #Auth V2
                  #response = grpc_stub_trd.PrepareCancelOrder(request)
                  checked = True
                  grpc_stub_trd.CancelOrder(request)
              except grpc.RpcError as e:
                  if e.code() == grpc.StatusCode.INTERNAL:
                     st, metadata = exceptionHandler.get_status_metadata(e)
                  else:
                     raise e
              except Exception as e:
                  raise e
           assert "order has been fully filled" in str(e_info.value)
       assert (checked)


def test_CancelFilledMarketOrder(grpc_stub_trd, grpc_stub_trd_data, orders_subscribe_req_tt2, tt1_auth_token,
                              tt2_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_1',
                                            size=2), token=tt1_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Buy
    request.submission.price = 6
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 120000000000
    # Auth v2
    # response = grpc_stub_trd.PrepareSubmitOrder(request)
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = MessageToJson(response, including_default_value_fields=True)
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_2',
                                            size=2), token=tt2_auth_token)
    request.submission.type = vega_pb2.Order.Type.MARKET
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.IOC
    request.submission.side = vega_pb2.Side.Sell
    # Auth V2
    # response = grpc_stub_trd.PrepareSubmitOrder(request)
    response = grpc_stub_trd.SubmitOrder(request)
    # jsons = MessageToJson(response,including_default_value_fields=True)
    # response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req_tt1)
    filled_orders_to_cancel = None
    checked = False
    time.sleep(5)
    for ordStream in orders_subscribe_req_tt2:
        for i in range(0, len(ordStream.orders)):
            print(ordStream.orders[i])
            if ordStream.orders[i].status == vega_pb2.Order.Status.Filled:
                filled_orders_to_cancel = ordStream.orders[i]
        break
    if filled_orders_to_cancel:
        # print(filled_orders_to_cancel.partyID)
        # print(filled_orders_to_cancel.marketID)
        # print(filled_orders_to_cancel.id)

        request = CancelOrderRequest(
            cancellation=vega_pb2.OrderCancellation(partyID=str(filled_orders_to_cancel.partyID),
                                                    marketID=str(filled_orders_to_cancel.marketID),
                                                    orderID=str(filled_orders_to_cancel.id)), token=tt2_auth_token)
        with pytest.raises(ValueError) as e_info:
            try:
                # Auth V2
                # response = grpc_stub_trd.PrepareCancelOrder(request)
                checked = True
                grpc_stub_trd.CancelOrder(request)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL:
                    st, metadata = exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
        assert "order has been fully filled" in str(e_info.value)
    assert (checked)

def test_PartiallyFilledGTTOrder(grpc_stub_trd, grpc_stub_trd_data, orders_subscribe_req_tt6,tt3_auth_token,tt4_auth_token):
    vt_req = VegaTimeResponse()
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_6',
                                            size=7))#,token=tt3_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Buy
    request.submission.price = 6
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 4000000
    #Auth v2
    #response = grpc_stub_trd.PrepareSubmitOrder(request)
    response = grpc_stub_trd.SubmitOrder(request)
    #json.loads(MessageToJson(response, including_default_value_fields=True))
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_7',
                                            size=4))#,token=tt4_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Sell
    request.submission.price = 6
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 4000000
    #Auth V2
    #response = grpc_stub_trd.PrepareSubmitOrder(request)
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    #time.sleep(10)
    orderChecked = False
    for ordStream in orders_subscribe_req_tt6:
        # assert(2 == len(ordStream.orders))
        for i in range(0, len(ordStream.orders)):
                if ordStream.orders[i].status == vega_pb2.Order.Status.PartiallyFilled and ordStream.orders[i].remaining == 3:
                   orderChecked = True
                   assert (ordStream.orders[i].type) == vega_pb2.Order.Type.LIMIT
                   assert (ordStream.orders[i].timeInForce) == vega_pb2.Order.TimeInForce.GTT
                   break
        if orderChecked:
           break
    assert (orderChecked)



def test_CancelPartiallyFilledGTTOrder(grpc_stub_trd,grpc_stub_trd_data,orders_subscribe_req_tt2,tt1_auth_token,tt2_auth_token):
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', \
                                                                        partyID='test_trader_1',size=3),token=tt1_auth_token)
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Buy
       request.submission.price = 6
       request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp)  + 40000000
       #Auth V2
       #response = grpc_stub_trd.PrepareSubmitOrder(request)
       response = grpc_stub_trd.SubmitOrder(request)
       #jsons = json.loads(MessageToJson(response))
       request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', \
                                                                        partyID='test_trader_2',size=8),token=tt2_auth_token)
       request.submission.type = vega_pb2.Order.Type.LIMIT
       request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
       request.submission.side = vega_pb2.Side.Sell
       request.submission.price = 6
       request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp)  + 40000000
       #Auth V2
       #response = grpc_stub_trd.PrepareSubmitOrder(request)
       response = grpc_stub_trd.SubmitOrder(request)
       jsons = MessageToJson(response,including_default_value_fields=True)
       #response = grpc_stub_trd_data.OrdersSubscribe(orders_subscribe_req_tt2)
       filled_orders_to_cancel = None
       orderChecked = False
       time.sleep(5)
       for ordStream in orders_subscribe_req_tt2:
           for i in range(0,len(ordStream.orders)):
                #print(ordStream.orders[i])
                if ordStream.orders[i].status == vega_pb2.Order.Status.PartiallyFilled:
                    filled_orders_to_cancel = ordStream.orders[i]
                    break
           if filled_orders_to_cancel:
               break
       if filled_orders_to_cancel:
           request = CancelOrderRequest(cancellation=vega_pb2.OrderCancellation(partyID=str(filled_orders_to_cancel.partyID),\
                                                                                marketID=str(filled_orders_to_cancel.marketID),\
                                                                                orderID=str(filled_orders_to_cancel.id)),token=tt2_auth_token)
           # Auth V2
           #response = grpc_stub_trd.PrepareCancelOrder(request)
           response = grpc_stub_trd.CancelOrder(request)
           json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
           #Auth v2
           #assert (json_resp['pendingOrder']['status'] == 'Cancelled')
           print(json_resp)
           assert (json_resp['status'] == 'Cancelled')
           request = OrderByReferenceRequest()
           request.reference = filled_orders_to_cancel.reference
           time.sleep(5)
           response = grpc_stub_trd_data.OrderByReference(request)
           jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
           assert (jsons['order']['status'] == 'Cancelled')
           orderChecked = True
       assert (orderChecked)

def test_ExpiredGTTOrder(grpc_stub_trd, grpc_stub_trd_data,tt5_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_5',
                                            size=19),token=tt5_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Sell
    request.submission.price = 11
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 4000000000
    #Auth V2
    #response = grpc_stub_trd.PrepareSubmitOrder(request)
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response))
    time.sleep(3)
    orderChecked = False
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_5')
    sub_req = grpc_stub_trd_data.OrdersSubscribe(orders_sub_req)

    for ordStream in sub_req:
        assert(len(ordStream.orders) > 0)
        for i in range(0, len(ordStream.orders)):
                if ordStream.orders[i].reference == jsons['reference']:
                    assert (ordStream.orders[i].status == vega_pb2.Order.Status.Expired)
                    assert (ordStream.orders[i].type) == vega_pb2.Order.Type.LIMIT
                    assert (ordStream.orders[i].timeInForce) == vega_pb2.Order.TimeInForce.GTT
                    orderChecked = True
        break
    assert (orderChecked)


def test_DifferentMarketsGTTOrder(grpc_stub_trd, grpc_stub_trd_data, orders_subscribe_req_tt2, tt1_auth_token,
                                       tt2_auth_token):
    request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', \
                                                                     partyID='test_trader_1', size=3),
                                 token=tt1_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Buy
    request.submission.price = 6
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 40000000
    # Auth V2
    # response = grpc_stub_trd.PrepareSubmitOrder(request)
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response))
    ord_ref_id_1 = jsons['reference']
    request = SubmitOrderRequest(submission=vega_pb2.OrderSubmission(marketID='LBXRA65PN4FN5HBWRI2YBCOYDG2PBGYU', \
                                                                     partyID='test_trader_2', size=3),
                                 token=tt2_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Sell
    request.submission.price = 6
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 40000000
    # Auth V2
    # response = grpc_stub_trd.PrepareSubmitOrder(request)
    response = grpc_stub_trd.SubmitOrder(request)
    json_ord_2 = json.loads(MessageToJson(response, including_default_value_fields=True))
    time.sleep(5)
    request = OrderByReferenceRequest()
    request.reference = ord_ref_id_1
    response = grpc_stub_trd_data.OrderByReference(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert jsons['order']['status'] == 'Expired', 'Different Markets - Order should be Expired'
    ord_ref_id_2 = json_ord_2['reference']
    request = OrderByReferenceRequest()
    request.reference = ord_ref_id_2
    response = grpc_stub_trd_data.OrderByReference(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert jsons['order']['status'] == 'Expired', 'Different Markets - Order should be Expired'


def test_WrongMarketCancelGTCOrder(grpc_stub_trd, grpc_stub_trd_data, george_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='george', size=5),
        token=george_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
    request.submission.side = vega_pb2.Side.Sell
    request.submission.price = 70
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response))
    checked = False
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='george')
    for ordStream in grpc_stub_trd_data.OrdersSubscribe(orders_sub_req):
        for i in range(0, len(ordStream.orders)):
            if ordStream.orders[i].reference == jsons['reference']:
                request = CancelOrderRequest(cancellation=vega_pb2.OrderCancellation(partyID="george",
                                                                                     marketID='LBXRA65PN4FN5HBWRI2YBCOYDG2PBGYU',
                                                                                     orderID=ordStream.orders[i].id),
                                             token=george_auth_token)
                # Auth V2
                # response = grpc_stub_trd.PrepareCancelOrder(request)
                with pytest.raises(ValueError) as e_info:
                    try:
                        # AuthV2
                        # response = grpc_stub_trd.PrepareSubmitOrder(request)
                        grpc_stub_trd.CancelOrder(request)
                    except grpc.RpcError as e:
                        if e.code() == grpc.StatusCode.INTERNAL:
                            st, metadata = exceptionHandler.get_status_metadata(e)
                        else:
                            raise e
                    except Exception as e:
                        raise e
                assert "order not found for market and id" in str(e_info.value)

                # Auth v2
                # assert (json_resp['pendingOrder']['status'] == 'Cancelled')
                request = OrderByReferenceRequest()
                request.reference = jsons['reference']
                response = grpc_stub_trd_data.OrderByReference(request)
                jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
                assert jsons['order']['status'] == 'Active', 'Different Markets Cancellation - Order should be Active'
                checked = True
        break
    assert (checked)
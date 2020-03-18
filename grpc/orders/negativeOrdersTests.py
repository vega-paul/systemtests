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

from trading_pb2 import NotifyTraderAccountRequest
from trading_pb2 import OrdersSubscribeRequest
from trading_pb2 import MarketsDataResponse
from trading_pb2 import PartyAccountsRequest
from trading_pb2 import SubmitOrderRequest
from trading_pb2 import OrderByReferenceRequest
from trading_pb2 import CancelOrderRequest
from trading_pb2 import VegaTimeResponse
vt_req = VegaTimeResponse()

@pytest.fixture(scope='module')
def orders_subscribe_req_tt8(grpc_stub_trd_data):
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_8')
    return grpc_stub_trd_data.OrdersSubscribe(orders_sub_req)

@pytest.fixture(scope='module')
def tt8_auth_token():
    #local
    try:
        response = requests.post(conftest.token_fetch_url, data='{ "wallet": "tt8_wallet","passphrase":"Password1$"}')
        json_resp = json.loads(response.text)
        return json_resp['Data']
    except:
        return None

@pytest.fixture(scope='module')
def tt8_pub_key(tt8_auth_token):
    try:
        hdrs = 'Authorization: Bearer ' + tt8_auth_token
        pub_key_resp = requests.post(conftest.pub_key_fetch_url, headers=hdrs, data='{"passphrase":"Password1$", "meta" : []}')
        return pub_key_resp['Data']
    except:
        return None
    #dev
@pytest.fixture(scope='module')
def nf1_auth_token():
    #local
    try:
        response = requests.post(conftest.token_fetch_url, data='{ "wallet": "nf1_wallet","passphrase":"Password1$"}')
        json_resp = json.loads(response.text)
        return json_resp['Data']
    except:
        return None

@pytest.fixture(scope='module')
def nf1_pub_key(nf1_auth_token):
    try:
        hdrs = 'Authorization: Bearer ' + nf1_auth_token
        pub_key_resp = requests.post(conftest.pub_key_fetch_url, headers=hdrs, data='{"passphrase":"Password1$", "meta" : []}')
        return pub_key_resp['Data']
    except:
        return None

@pytest.fixture(scope='module',autouse=True)
def topUp_TraderAccount(grpc_stub_trd):
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_trader_8", amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")

    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="nf_1_trader", amount=1))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")
    
def test_SubmitInvalidGTCOrder(grpc_stub_trd,grpc_stub_trd_data,tt8_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_8', size=5),token=tt8_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
    request.submission.side = vega_pb2.Side.Buy
    request.submission.price = 6
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 120000000000
    with pytest.raises(ValueError) as e_info:
        try:
            # AuthV2
            #grpc_stub_trd.PrepareSubmitOrder(request)
           grpc_stub_trd.SubmitOrder(request)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                st, metadata = exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
    assert "non GTT order with expiry" in str(e_info.value)


def test_SubmitZeroPriceGTCOrder(grpc_stub_trd,tt8_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_8', size=5),token=tt8_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
    request.submission.side = vega_pb2.Side.Buy
    request.submission.price = 0
    with pytest.raises(ValueError) as e_info:
        try:
            #Authv2
            #response = grpc_stub_trd.PrepareSubmitOrder(request)
            response = grpc_stub_trd.SubmitOrder(request)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                st, metadata = exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
    assert "invalid limit order (missing required price" in str(e_info.value)


def test_SubmitZeroSizeGTCOrder(grpc_stub_trd,tt8_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_8', size=0),token=tt8_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
    request.submission.side = vega_pb2.Side.Buy
    request.submission.price = 25
    with pytest.raises(ValueError) as e_info:
        try:
            #AuthV2
            #response = grpc_stub_trd.PrepareSubmitOrder(request)
            grpc_stub_trd.SubmitOrder(request)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                st, metadata = exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
    assert "order validation failed" in str(e_info.value)

def test_InvalidPartyGTCOrder(grpc_stub_trd,grpc_stub_trd_data,tt8_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='None', size=5),token=tt8_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
    request.submission.side = vega_pb2.Side.Buy
    request.submission.price = 25
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response))
    json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
    inv_party_id_ord_ref = json_resp['reference']
    assert (json_resp['id'] == '')
    request = PartyAccountsRequest(partyID="None")
    response = grpc_stub_trd_data.PartyAccounts(request)
    json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert (json_resp['accounts'] == [])
    request = OrderByReferenceRequest()
    request.reference = inv_party_id_ord_ref
    time.sleep(5)
    response = grpc_stub_trd_data.OrderByReference(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert jsons['order']['status'] == 'Rejected', 'Invalid PartyId order not Rejected'
    assert jsons['order']['reason'] == 'INVALID_PARTY_ID'

def test_InvalidPartyIdNotFilledGTTOrder(grpc_stub_trd, grpc_stub_trd_data, orders_subscribe_req_tt8,tt8_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='None',
                                            size=19),token=None)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Buy
    request.submission.price = 11
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 4000000000
    #AuthV2
    #grpc_stub_trd.PrepareSubmitOrder(request)
    grpc_stub_trd.SubmitOrder(request)
    #jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_8',
                                            size=19),token=tt8_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Sell
    request.submission.price = 11
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 4000000000
    #Auth v2
    #response = grpc_stub_trd.PrepareSubmitOrder(request)
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    checked = False
    time.sleep(3)
    from trading_pb2 import OrdersSubscribeRequest
    orders_sub_req = OrdersSubscribeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_8')
    sub_req = grpc_stub_trd_data.OrdersSubscribe(orders_sub_req)
    for ordStream in sub_req:
        for i in range(0, len(ordStream.orders)):
            if ordStream.orders[i].reference == jsons['reference']:
                       assert ordStream.orders[i].status == vega_pb2.Order.Status.Expired
                       assert (ordStream.orders[i].type) == vega_pb2.Order.Type.LIMIT
                       assert (ordStream.orders[i].timeInForce) == vega_pb2.Order.TimeInForce.GTT
                       assert (ordStream.orders[i].price) == 11
                       assert (ordStream.orders[i].size) == 19
                       checked = True
        break
    assert (checked)

def test_NoFundsSubmitGTCOrder(grpc_stub_trd,grpc_stub_trd_data,nf1_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='nf_1_trader', size=5),token=nf1_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
    request.submission.side = vega_pb2.Side.Buy
    request.submission.price = 25
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response))
    json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
    inv_party_id_ord_ref = json_resp['reference']
    assert (json_resp['id'] == '')
    request = PartyAccountsRequest(partyID="None")
    response = grpc_stub_trd_data.PartyAccounts(request)
    json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert (json_resp['accounts'] == [])
    request = OrderByReferenceRequest()
    request.reference = inv_party_id_ord_ref
    time.sleep(5)
    response = grpc_stub_trd_data.OrderByReference(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert jsons['order']['status'] == 'Rejected', 'Invalid PartyId order not Rejected'
    assert jsons['order']['reason'] == 'MARGIN_CHECK_FAILED'


def test_NoFundsSubmitGTTOrder(grpc_stub_trd,grpc_stub_trd_data,nf1_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='nf_1_trader', size=5),token=nf1_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Buy
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 40000000
    request.submission.price = 25
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response))
    json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
    inv_party_id_ord_ref = json_resp['reference']
    assert (json_resp['id'] == '')
    request = PartyAccountsRequest(partyID="None")
    response = grpc_stub_trd_data.PartyAccounts(request)
    json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert (json_resp['accounts'] == [])
    request = OrderByReferenceRequest()
    request.reference = inv_party_id_ord_ref
    time.sleep(5)
    response = grpc_stub_trd_data.OrderByReference(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert jsons['order']['status'] == 'Rejected', 'Invalid PartyId order not Rejected'
    assert jsons['order']['reason'] == 'MARGIN_CHECK_FAILED'

def test_NoFundsSubmitGTTOrderAddFunds(grpc_stub_trd,grpc_stub_trd_data,nf1_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='nf_1_trader', size=5),token=nf1_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Buy
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 120000000000
    request.submission.price = 25
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response))
    json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
    inv_party_id_ord_ref = json_resp['reference']
    assert (json_resp['id'] == '')
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="nf_1_trader", amount=10000000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")
    request = PartyAccountsRequest(partyID="None")
    response = grpc_stub_trd_data.PartyAccounts(request)
    json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
    #assert (json_resp['accounts'] == [])
    request = OrderByReferenceRequest()
    request.reference = inv_party_id_ord_ref
    time.sleep(5)
    response = grpc_stub_trd_data.OrderByReference(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert jsons['order']['status'] == 'Rejected', 'Insufficient Funds order not Rejected'
    assert jsons['order']['reason'] == 'MARGIN_CHECK_FAILED'
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='nf_1_trader', size=5),
        token=nf1_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Buy
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 120000000000
    request.submission.price = 25
    response = grpc_stub_trd.SubmitOrder(request)
    json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
    ord_ref_id = json_resp['reference']
    request = OrderByReferenceRequest()
    request.reference = ord_ref_id
    time.sleep(5)
    response = grpc_stub_trd_data.OrderByReference(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert jsons['order']['status'] == 'Active', 'Funds Add - Order should be Active'

def test_SubmitNegativePriceLimitOrder(grpc_stub_trd,tt8_auth_token):
    from trading_pb2 import SubmitOrderRequest
    with pytest.raises(ValueError) as e_info:
        request = SubmitOrderRequest(
            submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_8', size=5),token=tt8_auth_token)
        request.submission.type = vega_pb2.Order.Type.LIMIT
        request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTC
        request.submission.side = vega_pb2.Side.Buy
        request.submission.price = -1
        #AuthV2
        #grpc_stub_trd.PrepareSubmitOrder(request)
        grpc_stub_trd.SubmitOrder(request)
    assert (str(e_info.value) == "Value out of range: -1")


def test_SubmitNegativePriceMarketOrder(grpc_stub_trd, grpc_stub_trd_data,tt8_auth_token):
    from trading_pb2 import SubmitOrderRequest
    with pytest.raises(ValueError) as e_info:
        request = SubmitOrderRequest(
            submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_8', size=5),token=tt8_auth_token)
        request.submission.type = vega_pb2.Order.Type.MARKET
        request.submission.timeInForce = vega_pb2.Order.TimeInForce.IOC
        request.submission.side = vega_pb2.Side.Buy
        request.submission.price = -1
        #auth V2
        #grpc_stub_trd.PrepareSubmitOrder(request)
        grpc_stub_trd.SubmitOrder(request)
    assert (str(e_info.value) == "Value out of range: -1")

def test_SameTraderGTTOrder(grpc_stub_trd, grpc_stub_trd_data, orders_subscribe_req_tt8,tt8_auth_token):
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_8',
                                            size=2),token=tt8_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Buy
    request.submission.price = 15
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 120000000000
    #Auth v2
    #response = grpc_stub_trd.PrepareSubmitOrder(request)
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response))
    request = SubmitOrderRequest(
        submission=vega_pb2.OrderSubmission(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67', partyID='test_trader_8',
                                            size=2),token=tt8_auth_token)
    request.submission.type = vega_pb2.Order.Type.LIMIT
    request.submission.timeInForce = vega_pb2.Order.TimeInForce.GTT
    request.submission.side = vega_pb2.Side.Sell
    request.submission.price = 15
    request.submission.expiresAt = int(grpc_stub_trd_data.GetVegaTime(vt_req).timestamp) + 120000000000
    # Auth v2
    # response = grpc_stub_trd.PrepareSubmitOrder(request)
    response = grpc_stub_trd.SubmitOrder(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    checked = False
    time.sleep(3)
    for ordStream in orders_subscribe_req_tt8:
        for i in range(0, len(ordStream.orders)):
                print(ordStream.orders[i])
                if ordStream.orders[i].reference == jsons['reference'] and ordStream.orders[i].status == vega_pb2.Order.Status.Filled:
                    checked = True
                    assert False, "Trader should not be allowed to trade with himself"
                    # assert (ordStream.orders[i].status == vega_pb2.Order.Status.Active or ordStream.orders[
                    #     i].status == vega_pb2.Order.Status.Filled)
                    # assert (ordStream.orders[i].status == vega_pb2.Order.Status.Active)
                    # assert (ordStream.orders[i].type) == vega_pb2.Order.Type.LIMIT
                    # assert (ordStream.orders[i].timeInForce == vega_pb2.Order.TimeInForce.GTT)
        break
    assert checked



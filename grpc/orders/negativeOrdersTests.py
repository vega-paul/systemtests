import os
import sys
import pytest
import time
import json
import grpc
sys.path.append(os.path.abspath('grpc'))
sys.path.append(os.path.abspath('grpc/generated'))
from google.protobuf.json_format import MessageToJson
import vega_pb2
import conftest
import exceptionHandler

from trading_pb2 import NotifyTraderAccountRequest
from trading_pb2 import OrderByReferenceRequest
MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'
MarketID_1 = 'LBXRA65PN4FN5HBWRI2YBCOYDG2PBGYU'

@pytest.fixture(scope='function',autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,wallet_create_auth,traders=['test_trader_8','test_trader_9','nf_1_trader']):
    for trader in traders:
        token = wallet_create_auth(trader,conftest.good_pass)
        req = NotifyTraderAccountRequest(
        notif=vega_pb2.NotifyTraderAccount(traderID=token, amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert (str(response).rstrip('\n') == "submitted: true")
        conftest.tradersTokenDict[trader] = token

    
def test_SubmitInvalidGTCOrder(Limit_Order_Submit_Exception):
    Limit_Order_Submit_Exception(market=MarketID, size=21, price=22, side='Buy',
                                   trader='test_trader_8', tforce=vega_pb2.Order.TimeInForce.GTC,expireInSecs=120,
                                 errMsg = "non GTT order with expiry")

def test_SubmitZeroPriceGTCOrder(Limit_Order_Submit_Exception):
    Limit_Order_Submit_Exception(market=MarketID, size=21, price=0, side='Buy',
                                 trader='test_trader_8', tforce=vega_pb2.Order.TimeInForce.GTC,
                                 errMsg="invalid limit order (missing required price")

def test_SubmitZeroSizeGTCOrder(Limit_Order_Submit_Exception):
    Limit_Order_Submit_Exception(market=MarketID, size=0, price=100, side='Buy',
                                 trader='test_trader_8', tforce=vega_pb2.Order.TimeInForce.GTC,
                                 errMsg="order validation failed")

def test_InvalidPartyGTCOrder(grpc_stub_trd,grpc_stub_trd_data,Limit_Order_Submit_Exception,CheckOrderOnStream):
    ord_ref = Limit_Order_Submit_Exception(market=MarketID, size=10, price=10, side='Buy',
                                 trader='anon', tforce=vega_pb2.Order.TimeInForce.GTC)
    request = OrderByReferenceRequest()
    request.reference = str(ord_ref)
    #time.sleep(5)
    # with pytest.raises(ValueError) as e_info:
    #     try:
    #         grpc_stub_trd_data.OrderByReference(request)
    #     except grpc.RpcError as e:
    #         if e.code() == grpc.StatusCode.INTERNAL:
    #             st, metadata = exceptionHandler.get_status_metadata(e)
    #         else:
    #             raise e
    #     except Exception as e:
    #         raise e
    # assert "abc" in str(e_info.value)
    print(request.reference)
    response = grpc_stub_trd_data.OrderByReference(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert jsons['order']['status'] == 'Rejected', 'Invalid PartyId order not Rejected'
    assert jsons['order']['reason'] == 'INVALID_PARTY_ID'

def test_MultiOrdsSameBuySellTraderGTTOrder(Limit_Order_Submit,CheckOrderOnStream):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=15, price=47, side='Sell',
                                   trader='test_trader_8', tforce=vega_pb2.Order.TimeInForce.GTT, expireInSecs=120)
    # assert CheckOrderOnStream(market=MarketID, trader='test_trader_8', size=5,
    #                           price=40, status=vega_pb2.Order.Status.Active, ordRef=ord_ref_1,
    #                           tforce=vega_pb2.Order.TimeInForce.GTT,
    #                           ordtype=vega_pb2.Order.Type.LIMIT) is not None
    ord_ref_2 = Limit_Order_Submit(market=MarketID, size=15, price=45, side='Sell',
                                   trader='test_trader_9', tforce=vega_pb2.Order.TimeInForce.GTT, expireInSecs=120)
    ord_ref_3 = Limit_Order_Submit(market=MarketID, size=30, price=50, side='Buy',
                                   trader='test_trader_8', tforce=vega_pb2.Order.TimeInForce.GTT, expireInSecs=120)
    time.sleep(1)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_8', size=15,
                              price=50, status=vega_pb2.Order.Status.PartiallyFilled, ordRef=ord_ref_3,
                              tforce=vega_pb2.Order.TimeInForce.GTT,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None

    assert CheckOrderOnStream(market=MarketID, trader='test_trader_9', size=15,
                              price=38, status=vega_pb2.Order.Status.Filled, ordRef=ord_ref_2,
                              tforce=vega_pb2.Order.TimeInForce.GTT,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None



def test_SameBuySellTraderGTTOrder(Limit_Order_Submit,CheckOrderOnStream):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10, price=38, side='Buy',
                                   trader='test_trader_8', tforce=vega_pb2.Order.TimeInForce.GTT, expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_8', size=10,
                              price=38, status=vega_pb2.Order.Status.Active, ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTT,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None
    ord_ref_2 = Limit_Order_Submit(market=MarketID, size=10, price=38, side='Sell',
                                   trader='test_trader_8', tforce=vega_pb2.Order.TimeInForce.GTT, expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_8', size=10,
                              price=38, status=vega_pb2.Order.Status.Stopped, ordRef=ord_ref_2,
                              tforce=vega_pb2.Order.TimeInForce.GTT,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None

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
    nf1_id_ord_ref = json_resp['reference']
    assert (json_resp['id'] == '')
    request = OrderByReferenceRequest()
    request.reference = nf1_id_ord_ref
    time.sleep(5)
    response = grpc_stub_trd_data.OrderByReference(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert jsons['order']['status'] == 'Rejected', 'Order with insufficient funds not Rejected'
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
    json_resp = json.loads(MessageToJson(response, including_default_value_fields=True))
    nsf_id_ord_ref = json_resp['reference']
    assert (json_resp['id'] == '')
    request = OrderByReferenceRequest()
    request.reference = nsf_id_ord_ref
    time.sleep(5)
    response = grpc_stub_trd_data.OrderByReference(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert jsons['order']['status'] == 'Rejected', 'Non Sufficient Funds GTT Order not Rejected'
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



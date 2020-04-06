import os
import sys
import json
import time
import pytest
from google.protobuf.json_format import MessageToJson

sys.path.append(os.path.abspath('grpc'))
sys.path.append(os.path.abspath('grpc/generated'))
import vega_pb2
import conftest

from trading_pb2 import NotifyTraderAccountRequest
from trading_pb2 import TradesByOrderRequest
from trading_pb2 import TradesByPartyRequest
from trading_pb2 import TradesByMarketRequest
from trading_pb2 import PositionsByPartyRequest
from trading_pb2 import PartyAccountsRequest
from trading_pb2 import OrdersByPartyRequest

from trading_pb2 import VegaTimeResponse

vt_req = VegaTimeResponse()

# return orders_sub_req
MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                traders=['tt_1', 'tt_2']):
    for trader in traders:
        token = wallet_create_auth(trader, conftest.good_pass)
        req = NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(traderID=token,
                                               amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert (str(response).rstrip('\n') == "submitted: true")
        conftest.tradersTokenDict[trader] = token
        print(trader, "- ", token)
    token = wallet_create_auth('tt_3', conftest.good_pass)
    req = NotifyTraderAccountRequest(
        notif=vega_pb2.NotifyTraderAccount(traderID=token,
                                           amount=10000000)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.tradersTokenDict['tt_3'] = token

    token = wallet_create_auth('tt_4', conftest.good_pass)
    req = NotifyTraderAccountRequest(
        notif=vega_pb2.NotifyTraderAccount(traderID=token,
                                           amount=500000)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.tradersTokenDict['tt_4'] = token

    token = wallet_create_auth('tt_5', conftest.good_pass)
    req = NotifyTraderAccountRequest(
        notif=vega_pb2.NotifyTraderAccount(traderID=token,
                                           amount=1000)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.tradersTokenDict['tt_5'] = token

    token = wallet_create_auth('tt_6', conftest.good_pass)
    req = NotifyTraderAccountRequest(
        notif=vega_pb2.NotifyTraderAccount(traderID=token, amount=100000000)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.tradersTokenDict['tt_6'] = token
    for trd in conftest.tradersTokenDict:
        print(trd, "- ", conftest.tradersTokenDict[trd])


# def test_LastTrade(grpc_stub_trd_data):
#       from trading_pb2 import LastTradeRequest

# def test_LastTrade(grpc_stub_trd_data):
#       from trading_pb2 import LastTradeRequest
#       request = LastTradeRequest(marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
#       response = grpc_stub_trd_data.LastTrade(request)
#       jsons = json.loads(MessageToJson(response,
#       including_default_value_fields=True))
#       print (jsons)
#       assert(jsons['trade']['marketID']  ==
#       'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
#       assert(jsons['trade']['price']  == '11')
#       assert(jsons['trade']['buyer']  == 'tt_1')
#       assert(jsons['trade']['seller']  == 'tt_2')
#       assert(jsons['trade']['size']  == '19')
def test_TradesByGTCBuyOrder(grpc_stub_trd_data, CheckOrderOnStream,
                             Limit_Order_Submit):
    Limit_Order_Submit(market=MarketID,
                       size=19,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce=vega_pb2.Order.TimeInForce.GTC)

    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=19,
                                 price=100,
                                 side='Sell',
                                 trader='tt_2',
                                 tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='tt_2', size=19,
                                price=100,
                                status=vega_pb2.Order.Status.Filled,
                                ordRef=ord_ref,
                                tforce=vega_pb2.Order.TimeInForce.GTC,
                                ordtype=vega_pb2.Order.Type.LIMIT)

    assert ord_id is not None

    request = TradesByOrderRequest(orderID=ord_id)
    response = grpc_stub_trd_data.TradesByOrder(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (len(jsons['trades']) > 0)
    assert (jsons['trades'][0]['sellOrder'] == ord_id)
    assert (jsons['trades'][0]['buyer'] ==
            conftest.tradersTokenDict['tt_1'])
    assert (jsons['trades'][0]['seller'] ==
            conftest.tradersTokenDict['tt_2'])
    assert (jsons['trades'][0]['price'] == '100')
    assert (jsons['trades'][0]['size'] == '19')


def test_TradesByGTTBuyOrder(grpc_stub_trd_data,
                             Limit_Order_Submit,
                             CheckOrderOnStream):
    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce=vega_pb2.Order.TimeInForce.GTT,
                       expireInSecs=120)
    ord_ref = Limit_Order_Submit(
        market=MarketID,
        size=50,
        price=100,
        side='Sell',
        trader='tt_2',
        tforce=vega_pb2.Order.TimeInForce.GTT,
        expireInSecs=120)
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status=vega_pb2.Order.Status.Filled,
        tforce=vega_pb2.Order.TimeInForce.GTT,
        ordtype=vega_pb2.Order.Type.LIMIT)
    assert ord_id is not None

    request = TradesByOrderRequest(orderID=ord_id)
    response = grpc_stub_trd_data.TradesByOrder(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (jsons['trades'][0]['sellOrder']
            == ord_id)
    assert (jsons['trades'][0]['buyer']
            == conftest.tradersTokenDict['tt_1'])
    assert (jsons['trades'][0]['seller']
            == conftest.tradersTokenDict['tt_2'])
    assert (jsons['trades'][0]['price']
            == '100')
    assert (jsons['trades'][0]['size']
            == '50')


def test_TradesByIOCBuyOrder(grpc_stub_trd_data,
                             Limit_Order_Submit,
                             Market_Order_Submit,
                             CheckOrderOnStream):
    Limit_Order_Submit(
        market=MarketID,
        size=50,
        price=100,
        side='Buy',
        trader='tt_1',
        tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=50,
                                  side='Sell',
                                  trader='tt_2',
                                  tforce=vega_pb2.Order.TimeInForce.IOC)
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status=vega_pb2.Order.Status.Filled,
        tforce=vega_pb2.Order.TimeInForce.IOC,
        ordtype=vega_pb2.Order.Type.MARKET)
    assert isinstance(ord_id, str)

    request = TradesByOrderRequest(orderID=ord_id)
    response = grpc_stub_trd_data.TradesByOrder(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (jsons['trades'][0]['sellOrder'] == ord_id)
    assert (jsons['trades'][0]['buyer'] ==
            conftest.tradersTokenDict['tt_1'])
    assert (jsons['trades'][0]['seller'] ==
            conftest.tradersTokenDict['tt_2'])
    assert (jsons['trades'][0]['price'] == '100')
    assert (jsons['trades'][0]['size'] == '50')


def test_TradesByFOKBuyOrder(grpc_stub_trd_data,
                             Market_Order_Submit,
                             CheckOrderOnStream,
                             Limit_Order_Submit):
    Limit_Order_Submit(market=MarketID,
                       size=20,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_ref = Market_Order_Submit(
        market=MarketID, size=20, side='Sell',
        trader='tt_2',
        tforce=vega_pb2.Order.TimeInForce.FOK)
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref, size=20,
        status=vega_pb2.Order.Status.Filled,
        tforce=vega_pb2.Order.TimeInForce.FOK,
        ordtype=vega_pb2.Order.Type.MARKET)
    request = TradesByOrderRequest(orderID=ord_id)
    response = grpc_stub_trd_data.TradesByOrder(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (jsons['trades'][0]['sellOrder'] == ord_id)
    assert (jsons['trades'][0]['buyer'] ==
            conftest.tradersTokenDict['tt_1'])
    assert (jsons['trades'][0]['seller'] ==
            conftest.tradersTokenDict['tt_2'])
    assert (jsons['trades'][0]['price'] == '100')
    assert (jsons['trades'][0]['size'] == '20')


def test_TradesByParty(grpc_stub_trd_data):
    request = TradesByPartyRequest(
        partyID=conftest.tradersTokenDict['tt_1'])
    response = grpc_stub_trd_data.TradesByParty(request)
    tt_1_jsons = json.loads(MessageToJson(response,
                                          including_default_value_fields=True))
    request = TradesByPartyRequest(
        partyID=conftest.tradersTokenDict['tt_2'])
    response = grpc_stub_trd_data.TradesByParty(request)
    tt_2_jsons = json.loads(MessageToJson(response,
                                          including_default_value_fields=True))
    assert (len(tt_1_jsons['trades']) == len(tt_2_jsons['trades']))


def test_PositionsByParty(grpc_stub_trd_data):
    request = PositionsByPartyRequest(
        partyID=conftest.tradersTokenDict['tt_1'])
    response = grpc_stub_trd_data.PositionsByParty(request)
    tt_1_jsons = json.loads(MessageToJson(response,
                                          including_default_value_fields=True))
    request = PositionsByPartyRequest(
        partyID=conftest.tradersTokenDict['tt_2'])
    response = grpc_stub_trd_data.PositionsByParty(request)
    tt_2_jsons = json.loads(MessageToJson(response,
                                          including_default_value_fields=True))
    assert (abs(int(tt_1_jsons['positions'][0]['openVolume']))
            == abs(int(tt_2_jsons['positions'][0]['openVolume'])))
    assert (abs(int(tt_1_jsons['positions'][0]['unrealisedPNL']))
            == abs(int(tt_2_jsons['positions'][0]['unrealisedPNL'])))
    assert (abs(int(tt_1_jsons['positions'][0]['realisedPNL']))
            == abs(int(tt_2_jsons['positions'][0]['realisedPNL'])))
    assert (int(tt_1_jsons['positions'][0]['averageEntryPrice'])
            == int(tt_2_jsons['positions'][0]['averageEntryPrice']))


def test_CloseOutTradeGen(Limit_Order_Submit,
                          Market_Order_Submit):
    for i in range(0, 50):
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Buy',
                           trader='tt_4',
                           tforce=vega_pb2.Order.TimeInForce.GTC)
    for i in range(0, 50):
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Buy',
                           trader='tt_5',
                           tforce=vega_pb2.Order.TimeInForce.GTC)
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Sell',
                           trader='tt_6',
                           tforce=vega_pb2.Order.TimeInForce.GTC)
        # time.sleep(0.5)
    Limit_Order_Submit(market=MarketID,
                       size=25,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce=vega_pb2.Order.TimeInForce.GTC)
    Market_Order_Submit(market=MarketID,
                        size=25,
                        side='Sell',
                        trader='tt_2',
                        tforce=vega_pb2.Order.TimeInForce.FOK)

    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce=vega_pb2.Order.TimeInForce.GTT,
                       expireInSecs=120)
    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side='Sell',
                       trader='tt_2',
                       tforce=vega_pb2.Order.TimeInForce.GTT,
                       expireInSecs=120)
    time.sleep(20)


def test_TradesByMarket(grpc_stub_trd_data):
    request = TradesByMarketRequest(marketID=MarketID)
    response = grpc_stub_trd_data.TradesByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (len(jsons['trades']) > 0)


def test_CheckClosedOutTraderPositionsBalance(grpc_stub_trd_data):
    request = TradesByPartyRequest(partyID=conftest.tradersTokenDict['tt_1'])
    response = grpc_stub_trd_data.TradesByParty(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    print(jsons)
    assert (len(jsons['trades']) == 6)

    net_ords_cnt = 0
    for i in range(0, len(jsons['trades'])):
        if jsons['trades'][i]['seller'] == 'network':
            net_ords_cnt += 1
            assert jsons['trades'][i]['type'] == 'NETWORK_CLOSE_OUT_GOOD'
    assert net_ords_cnt == 2, "Network Close Out Good trades mismatch"

    request = PositionsByPartyRequest(
        partyID=conftest.tradersTokenDict['tt_5'])
    response = grpc_stub_trd_data.PositionsByParty(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (abs(int(jsons['positions'][0]['openVolume'])) == 0)
    assert (abs(int(jsons['positions'][0]['unrealisedPNL'])) == 0)
    # rem com
    assert int(jsons['positions'][0]['realisedPNL']) == -1000
    assert (int(jsons['positions'][0]['averageEntryPrice']) == 0)

    request = OrdersByPartyRequest(
        partyID=conftest.tradersTokenDict['tt_5'])
    response = grpc_stub_trd_data.OrdersByParty(request)
    jsons = json.loads(
        MessageToJson(
            response, including_default_value_fields=True))
    net_ords_cnt = 0
    print(jsons)
    for i in range(0, len(jsons['orders'])):
        if jsons['orders'][i]['type'] == 'NETWORK':
            net_ords_cnt += 1
            assert jsons['orders'][i]['side'] == 'Sell'
            assert jsons['orders'][i]['status'] == 'Filled'
            assert jsons['orders'][i]['reference'].startswith('distressed')
            assert jsons['orders'][i]['timeInForce'] == 'FOK'
            #assert jsons['orders'][i]['remaining'] == '0'
    assert net_ords_cnt == 1, "Network Close Out Bad Orders mismatch"

    request = TradesByPartyRequest(partyID=conftest.tradersTokenDict['tt_5'])
    response = grpc_stub_trd_data.TradesByParty(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    net_ords_cnt = 0
    for i in range(0, len(jsons['trades'])):
        if jsons['trades'][i]['buyer'] == 'network':
            net_ords_cnt += 1
            assert jsons['trades'][i]['type'] == 'NETWORK_CLOSE_OUT_BAD'
    assert net_ords_cnt == 1, "Network Close Out Bad trades mismatch"

    request = PartyAccountsRequest(
        partyID=conftest.tradersTokenDict['tt_5'])
    response = grpc_stub_trd_data.PartyAccounts(request)
    if response:
        jsons = json.loads(MessageToJson(response,
                                         including_default_value_fields=True))
        i = 0
        for i in range(0, len(jsons['accounts'])):
            assert (jsons['accounts'][i]['owner'] ==
                    conftest.tradersTokenDict['tt_5'])
            if jsons['accounts'][i]['asset'] == 'VUSD':
                assert jsons['accounts'][i]['balance'] == '0', \
                    "Balance not 0 for: %s" % jsons['accounts'][i]['asset']

    else:
        assert False

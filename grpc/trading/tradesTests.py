import json
import pytest
import time
from google.protobuf.json_format import MessageToJson
import conftest
from proto import vega
from proto.api import trading as trd

vt_req = trd.VegaTimeResponse()
MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                traders=['tt_1', 'tt_2']):
    for trader in traders:
        token = wallet_create_auth(trader, conftest.good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega.NotifyTraderAccount(traderID=token, amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert (str(response).rstrip('\n') == "submitted: true")
        conftest.walletsPubKeys[trader] = token
        print(trader, "- ", token)
    token = wallet_create_auth('tt_3', conftest.good_pass)
    req = trd.NotifyTraderAccountRequest(
        notif=vega.NotifyTraderAccount(traderID=token, amount=10000000)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['tt_3'] = token

    token = wallet_create_auth('tt_4', conftest.good_pass)
    req = trd.NotifyTraderAccountRequest(
        notif=vega.NotifyTraderAccount(traderID=token, amount=500000)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['tt_4'] = token

    token = wallet_create_auth('tt_5', conftest.good_pass)
    req = trd.NotifyTraderAccountRequest(
        notif=vega.NotifyTraderAccount(traderID=token, amount=1000)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['tt_5'] = token

    token = wallet_create_auth('tt_6', conftest.good_pass)
    req = trd.NotifyTraderAccountRequest(
        notif=vega.NotifyTraderAccount(traderID=token, amount=100000000)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['tt_6'] = token
    for trder in conftest.walletsPubKeys:
        print(trder, "- ", conftest.walletsPubKeys[trder])


def test_TradeGTC_ToGTC(grpc_stub_trd_data, CheckOrderOnStream,
                        Limit_Order_Submit,
                        CheckTradeByOrderId):
    Limit_Order_Submit(market=MarketID,
                       size=19,
                       price=100,
                       side=vega.Side.SIDE_BUY,
                       trader='tt_1',
                       tforce=vega.Order.TimeInForce.TIF_GTC)

    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=19,
                                 price=100,
                                 side=vega.Side.SIDE_SELL,
                                 trader='tt_2',
                                 tforce=vega.Order.TimeInForce.TIF_GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='tt_2', size=19,
                                price=100,
                                status=vega.Order.Status.STATUS_FILLED,
                                ordRef=ord_ref,
                                tforce=vega.Order.TimeInForce.TIF_GTC,
                                ordtype=vega.Order.Type.TYPE_LIMIT)

    assert ord_id is not None
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='19'
    )


def test_TradeGTT_ToGTT(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId):
    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side=vega.Side.SIDE_BUY,
                       trader='tt_1',
                       tforce=vega.Order.TimeInForce.TIF_GTT,
                       expireInSecs=120)
    ord_ref = Limit_Order_Submit(
        market=MarketID,
        size=50,
        price=100,
        side=vega.Side.SIDE_SELL,
        trader='tt_2',
        tforce=vega.Order.TimeInForce.TIF_GTT,
        expireInSecs=120)
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status=vega.Order.Status.STATUS_FILLED,
        tforce=vega.Order.TimeInForce.TIF_GTT,
        ordtype=vega.Order.Type.TYPE_LIMIT)
    assert ord_id is not None
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='50'
    )


def test_TradeGTC_ToIOC(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        Market_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId):
    Limit_Order_Submit(
        market=MarketID,
        size=50,
        price=100,
        side=vega.Side.SIDE_BUY,
        trader='tt_1',
        tforce=vega.Order.TimeInForce.TIF_GTC)
    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=50,
                                  side=vega.Side.SIDE_SELL,
                                  trader='tt_2',
                                  tforce=vega.Order.TimeInForce.TIF_IOC)
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status=vega.Order.Status.STATUS_FILLED,
        tforce=vega.Order.TimeInForce.TIF_IOC,
        ordtype=vega.Order.Type.TYPE_MARKET)
    assert isinstance(ord_id, str)

    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='50'
    )


def test_TradeGTC_ToFOK(grpc_stub_trd_data,
                        Market_Order_Submit,
                        CheckOrderOnStream,
                        Limit_Order_Submit,
                        CheckTradeByOrderId):
    Limit_Order_Submit(market=MarketID,
                       size=20,
                       price=100,
                       side=vega.Side.SIDE_BUY,
                       trader='tt_1',
                       tforce=vega.Order.TimeInForce.TIF_GTC)
    ord_ref = Market_Order_Submit(
        market=MarketID, size=20, side=vega.Side.SIDE_SELL,
        trader='tt_2',
        tforce=vega.Order.TimeInForce.TIF_FOK)
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref, size=20,
        status=vega.Order.Status.STATUS_FILLED,
        tforce=vega.Order.TimeInForce.TIF_FOK,
        ordtype=vega.Order.Type.TYPE_MARKET)
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='20'
    )


def test_TradesByParty(grpc_stub_trd_data):
    request = trd.TradesByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_1'])
    response = grpc_stub_trd_data.TradesByParty(request)
    tt_1_jsons = json.loads(MessageToJson(response,
                                          including_default_value_fields=True))
    request = trd.TradesByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_2'])
    response = grpc_stub_trd_data.TradesByParty(request)
    tt_2_jsons = json.loads(MessageToJson(response,
                                          including_default_value_fields=True))
    assert (len(tt_1_jsons['trades']) == len(tt_2_jsons['trades']))


def test_PositionsByParty(grpc_stub_trd_data):
    request = trd.PositionsByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_1'])
    response = grpc_stub_trd_data.PositionsByParty(request)
    tt_1_jsons = json.loads(MessageToJson(response,
                                          including_default_value_fields=True))
    request = trd.PositionsByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_2'])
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
                          Market_Order_Submit,
                          CheckTransfers):
    for i in range(0, 50):
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side=vega.Side.SIDE_BUY,
                           trader='tt_4',
                           tforce=vega.Order.TimeInForce.TIF_GTC)
    for i in range(0, 50):
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side=vega.Side.SIDE_BUY,
                           trader='tt_5',
                           tforce=vega.Order.TimeInForce.TIF_GTC)
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side=vega.Side.SIDE_SELL,
                           trader='tt_6',
                           tforce=vega.Order.TimeInForce.TIF_GTC)
        # time.sleep(0.5)
    Limit_Order_Submit(market=MarketID,
                       size=25,
                       price=100,
                       side=vega.Side.SIDE_BUY,
                       trader='tt_1',
                       tforce=vega.Order.TimeInForce.TIF_GTC)
    Market_Order_Submit(market=MarketID,
                        size=25,
                        side=vega.Side.SIDE_SELL,
                        trader='tt_2',
                        tforce=vega.Order.TimeInForce.TIF_FOK)

    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side=vega.Side.SIDE_BUY,
                       trader='tt_1',
                       tforce=vega.Order.TimeInForce.TIF_GTT,
                       expireInSecs=120)
    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side=vega.Side.SIDE_SELL,
                       trader='tt_2',
                       tforce=vega.Order.TimeInForce.TIF_GTT,
                       expireInSecs=120)
    # CheckTransfers()
    time.sleep(20)


def test_TradesByMarket(grpc_stub_trd_data):
    request = trd.TradesByMarketRequest(marketID=MarketID)
    response = grpc_stub_trd_data.TradesByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (len(jsons['trades']) > 0)


def test_CheckClosedOutTraderPositionsBalance(grpc_stub_trd_data,
                                              CheckMarketAcctBal,
                                              AssertMarkPrice,
                                              AssertLastTrade):
    request = trd.TradesByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_1'])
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

    request = trd.PositionsByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_5'])
    response = grpc_stub_trd_data.PositionsByParty(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (abs(int(jsons['positions'][0]['openVolume'])) == 0)
    assert (abs(int(jsons['positions'][0]['unrealisedPNL'])) == 0)
    # rem com
    assert int(jsons['positions'][0]['realisedPNL']) == -1000
    assert (int(jsons['positions'][0]['averageEntryPrice']) == 0)

    request = trd.OrdersByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_5'])
    response = grpc_stub_trd_data.OrdersByParty(request)
    jsons = json.loads(
        MessageToJson(
            response, including_default_value_fields=True))
    net_ords_cnt = 0
    print(jsons)
    for i in range(0, len(jsons['orders'])):
        if jsons['orders'][i]['type'] == 'NETWORK':
            net_ords_cnt += 1
            assert jsons['orders'][i]['side'] == 'SIDE_SELL'
            assert jsons['orders'][i]['status'] == 'Filled'
            assert jsons['orders'][i]['reference'] \
                .startswith('distressed')
            assert jsons['orders'][i]['timeInForce'] == 'FOK'
            assert jsons['orders'][i]['remaining'] == '0'
    assert net_ords_cnt == 1, "Network Close Out Bad Orders mismatch"

    request = trd.TradesByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_5'])
    response = grpc_stub_trd_data.TradesByParty(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    net_ords_cnt = 0
    for i in range(0, len(jsons['trades'])):
        if jsons['trades'][i]['buyer'] == 'network':
            net_ords_cnt += 1
            assert jsons['trades'][i]['type'] == 'NETWORK_CLOSE_OUT_BAD'
    assert net_ords_cnt == 1, "Network Close Out Bad trades mismatch"

    request = trd.PartyAccountsRequest(
        partyID=conftest.walletsPubKeys['tt_5'])
    response = grpc_stub_trd_data.PartyAccounts(request)
    if response:
        jsons = json.loads(MessageToJson(response,
                                         including_default_value_fields=True))
        i = 0
        for i in range(0, len(jsons['accounts'])):
            assert (jsons['accounts'][i]['owner'] ==
                    conftest.walletsPubKeys['tt_5'])
            if jsons['accounts'][i]['asset'] == 'VUSD':
                assert jsons['accounts'][i]['balance'] == '0', \
                    "Balance not 0 for: %s" % jsons['accounts'][i]['asset']
    else:
        assert False
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='INSURANCE',
                       asset='VUSD',
                       balance='1000')
    AssertMarkPrice(MarketID, '150')
    AssertLastTrade(marketId=MarketID,
                    price='100',
                    buyer='network',
                    seller='tt_5',
                    size='75')


def test_TradeGTT_ToIOC(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId):
    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side=vega.Side.SIDE_BUY,
                       trader='tt_1',
                       tforce=vega.Order.TimeInForce.TIF_GTT,
                       expireInSecs=120)
    ord_ref = Limit_Order_Submit(
        market=MarketID,
        size=50,
        price=100,
        side=vega.Side.SIDE_SELL,
        trader='tt_2',
        tforce=vega.Order.TimeInForce.TIF_GTT,
        expireInSecs=120)
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status=vega.Order.Status.STATUS_FILLED,
        tforce=vega.Order.TimeInForce.TIF_GTT,
        ordtype=vega.Order.Type.TYPE_LIMIT)
    assert ord_id is not None
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='50'
    )

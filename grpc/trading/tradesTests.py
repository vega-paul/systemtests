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
                                traders=['tt_1', 'tt_2', 'tt_7',
                                         'tt_8', 'tt_9']):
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


'''
GTC order is matched with another GTC order.
'''


def test_TradeGTC_ToGTC(grpc_stub_trd_data, CheckOrderOnStream,
                        Limit_Order_Submit,
                        CheckTradeByOrderId):
    Limit_Order_Submit(market=MarketID,
                       size=19,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTC')

    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=19,
                                 price=100,
                                 side='Sell',
                                 trader='tt_2',
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='tt_2', size=19,
                                price=100,
                                status='Filled',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')

    assert ord_id is not None
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='19'
    )


'''
GTT order is matched with another GTT order
'''


def test_TradeGTT_ToGTT(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId):
    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTT',
                       expireInSecs=120)
    ord_ref = Limit_Order_Submit(
        market=MarketID,
        size=50,
        price=100,
        side='Sell',
        trader='tt_2',
        tforce='GTT',
        expireInSecs=120)
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status='Filled',
        tforce='GTT',
        ordtype='Limit')
    assert ord_id is not None
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='50'
    )


'''
GTC order is matched with another IOC order
'''


def test_TradeGTC_ToIOC(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        Market_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId):
    Limit_Order_Submit(
        market=MarketID,
        size=50,
        price=100,
        side='Buy',
        trader='tt_1',
        tforce='GTC')
    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=50,
                                  side='Sell',
                                  trader='tt_2',
                                  tforce='IOC')
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status='Filled',
        tforce='IOC',
        ordtype='Market')
    assert isinstance(ord_id, str)

    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='50'
    )


'''
GTC order is matched with another FOK order
'''


def test_TradeGTC_ToFOK(grpc_stub_trd_data,
                        Market_Order_Submit,
                        CheckOrderOnStream,
                        Limit_Order_Submit,
                        CheckTradeByOrderId):
    Limit_Order_Submit(market=MarketID,
                       size=20,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTC')
    ord_ref = Market_Order_Submit(
        market=MarketID, size=20, side='Sell',
        trader='tt_2',
        tforce='FOK')
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref, size=20,
        status='Filled',
        tforce='FOK',
        ordtype='Market')
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='20'
    )


'''
Check trades from the parties that traded in previous
tests.
'''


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


'''
Check positions of the parties that
traded in previous tests.
'''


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


'''
Generate trades that will close out trader tt_5
'''


def test_CloseOutTradeGen(Limit_Order_Submit,
                          Market_Order_Submit,
                          CheckTransfers):
    for i in range(0, 50):
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Buy',
                           trader='tt_4',
                           tforce='GTC')
    for i in range(0, 50):
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Buy',
                           trader='tt_5',
                           tforce='GTC')
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Sell',
                           trader='tt_6',
                           tforce='GTC')
        # time.sleep(0.5)
    Limit_Order_Submit(market=MarketID,
                       size=25,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTC')
    Market_Order_Submit(market=MarketID,
                        size=25,
                        side='Sell',
                        trader='tt_2',
                        tforce='FOK')

    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side='Sell',
                       trader='tt_2',
                       tforce='GTT',
                       expireInSecs=120)
    # CheckTransfers()
    time.sleep(20)


'''
Check trades for the market.
'''


def test_TradesByMarket(grpc_stub_trd_data):
    request = trd.TradesByMarketRequest(marketID=MarketID)
    response = grpc_stub_trd_data.TradesByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (len(jsons['trades']) > 0)


'''
'''


def test_CheckClosedOutTraderPositionsBalance(grpc_stub_trd_data,
                                              CheckMarketAcctBal,
                                              AssertMarkPrice,
                                              AssertLastTrade,
                                              CheckTraderAcctBal):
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
            assert \
                jsons['trades'][i]['type'] \
                == conftest.tradeTypeStrD.get('CloseOutGood')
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
        if jsons['orders'][i]['type'] == \
                conftest.orderTypeStrD.get('Network'):
            net_ords_cnt += 1
            assert \
                jsons['orders'][i]['side'] \
                == conftest.sideStrD.get('Sell')
            assert \
                jsons['orders'][i]['status'] \
                == conftest.statusStrD.get('Filled')
            assert jsons['orders'][i]['reference'] \
                .startswith('distressed')
            assert \
                jsons['orders'][i]['timeInForce'] \
                == conftest.tifStrD.get('FOK')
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
            assert \
                jsons['trades'][i]['type'] \
                == conftest.tradeTypeStrD.get('CloseOutBad')
    assert net_ords_cnt == 1, "Network Close Out Bad trades mismatch"
    CheckTraderAcctBal('tt_5', 'VUSD',
                       'General', 0)
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Insurance',
                       asset='VUSD',
                       balance='1000')
    AssertMarkPrice(MarketID, '150')
    AssertLastTrade(marketId=MarketID,
                    price='100',
                    buyer='network',
                    seller='tt_5',
                    size='75')


'''
GTT trade is matched with an IOC trade
'''


def test_TradeGTT_ToIOC(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId,
                        AssertMarkPrice):
    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTT',
                       expireInSecs=120)
    ord_ref = Limit_Order_Submit(
        market=MarketID,
        size=50,
        price=100,
        side='Sell',
        trader='tt_2',
        tforce='GTT',
        expireInSecs=120)
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status='Filled',
        tforce='GTT',
        ordtype='Limit')
    assert ord_id is not None
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='50'
    )
    AssertMarkPrice(MarketID, '100')


'''
GTT trade is matched with an FOK trade
'''


def test_TradeGTT_ToFOK(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId,
                        Market_Order_Submit,
                        AssertMarkPrice):
    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTT',
                       expireInSecs=120)
    ord_ref = Market_Order_Submit(
        market=MarketID,
        size=50,
        side='Sell',
        trader='tt_2',
        tforce='FOK')
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status='Filled',
        tforce='FOK',
        ordtype='Market')
    assert ord_id is not None
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='50'
    )
    AssertMarkPrice(MarketID, '100')


'''
GTC order is not matched with Rejected order
'''


@pytest.mark.xfail(reason='https://github.com/vegaprotocol/vega/issues/1766')
def test_NoTradeGTC_ToStopped(grpc_stub_trd_data,
                              Market_Order_Submit,
                              CheckOrderOnStream,
                              Limit_Order_Submit,
                              CheckTradeByOrderId):
    Limit_Order_Submit(market=MarketID,
                       size=20,
                       price=120,
                       side='Buy',
                       trader='tt_8',
                       tforce='GTC')
    ord_ref = Market_Order_Submit(
        market=MarketID, size=200000, side='Sell',
        trader='tt_9',
        tforce='FOK')
    assert CheckOrderOnStream(
        market=MarketID,
        trader='tt_9',
        ordRef=ord_ref,
        size=200000,
        side='Sell',
        status='Rejected',
        reason='MarginCheckFailed',
        tforce='FOK',
        ordtype='Market')

    assert CheckTradeByOrderId() is None

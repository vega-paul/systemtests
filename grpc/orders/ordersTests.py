import json
import time
import pytest

from google.protobuf.json_format import MessageToJson

import conftest
from proto import vega
from proto.api import trading as trd


vt_req = trd.VegaTimeResponse()

# return orders_sub_req
MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'


# @pytest.fixture(scope='module')
# def george_wallet_login(wallet_conn_login):
#     return wallet_conn_login("george", "Password1$")
# local
# try:
#     response = requests.post(conftest.token_fetch_url,
#     data='{ "wallet": "george","passphrase":"Password1$"}')
#     json_resp = json.loads(response.text)
#     return json_resp['Data']
# except:
#     return None
# @pytest.fixture(scope='module')
# def george_pub_key(george_auth_token):
#     try:
#         hdrs = 'Authorization: Bearer ' + george_auth_token
#         pub_key_resp = requests.post(conftest.pub_key_fetch_url,
#         headers=hdrs, data='{"passphrase":"Password1$", "meta" : []}')
#         return pub_key_resp['Data']
#     except:
#         return None
#     #dev


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                traders=['george', 'test_trader_1',
                                         'test_trader_2',
                                         'test_trader_3', 'test_trader_4',
                                         'test_trader_5', 'test_trader_6',
                                         'test_trader_7']):
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega.NotifyTraderAccount(traderID=pubKey, amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert response.submitted
        conftest.walletsPubKeys[trader] = pubKey
        conftest.orders[trader] = []
        print(trader, " - ", pubKey)


def test_StoppedFOK_NonMatch(Market_Order_Submit, CheckOrderOnStream):
    ord_ref = Market_Order_Submit(market=MarketID, size=50,
                                  side=vega.Side.SIDE_BUY,
                                  trader='george',
                                  tforce=vega.Order.TimeInForce.TIF_FOK)
    assert CheckOrderOnStream(market=MarketID,
                              trader='george',
                              ordRef=ord_ref,
                              size=50,
                              status=vega.Order.Status.STATUS_STOPPED,
                              tforce=vega.Order.TimeInForce.TIF_FOK,
                              ordtype=vega.Order.Type.TYPE_MARKET) is not None


def test_RejectedFOK_MarginCheckFail(Market_Order_Submit, CheckOrderOnStream):
    ord_ref = Market_Order_Submit(market=MarketID, size=2500000000,
                                  side=vega.Side.SIDE_BUY,
                                  trader='george',
                                  tforce=vega.Order.TimeInForce.TIF_FOK)
    assert CheckOrderOnStream(market=MarketID,
                              trader='george',
                              ordRef=ord_ref,
                              size=2500000000,
                              status=vega.Order.Status.STATUS_REJECTED,
                              tforce=vega.Order.TimeInForce.TIF_FOK,
                              ordtype=vega.Order.Type.TYPE_MARKET,
                              reason=vega.OrderError.ORDER_ERROR_MARGIN_CHECK_FAILED
                              ) is not None


def test_FilledFOKOrder(Market_Order_Submit, Limit_Order_Submit,
                        CheckOrderOnStream,
                        CheckMarginLevels,
                        CheckTransfers,
                        AssertMarkPrice):
    Limit_Order_Submit(market=MarketID, size=5,
                       price=100,
                       side=vega.Side.SIDE_BUY,
                       trader='test_trader_5',
                       tforce=vega.Order.TimeInForce.TIF_GTC)
    time.sleep(2)
    CheckMarginLevels(MarketID,
                      conftest.walletsPubKeys['test_trader_5'],
                      asset='VUSD',
                      initMargin='445237')
    ord_ref = Market_Order_Submit(market=MarketID, size=5,
                                  side=vega.Side.SIDE_SELL,
                                  trader='george',
                                  tforce=vega.Order.TimeInForce.TIF_FOK)
    assert CheckOrderOnStream(market=MarketID,
                              trader='george',
                              ordRef=ord_ref,
                              size=5,
                              status=vega.Order.Status.STATUS_FILLED,
                              tforce=vega.Order.TimeInForce.TIF_FOK,
                              ordtype=vega.Order.Type.TYPE_MARKET) is not None
    conftest.orders['george'].append(ord_ref)

    # CheckTransfers()
    time.sleep(2)
    AssertMarkPrice(MarketID, '100')
    CheckMarginLevels(MarketID,
                      conftest.walletsPubKeys['george'],
                      asset='VUSD',
                      initMargin='33')


def test_StoppedFOK_MatchPartially(Market_Order_Submit, Limit_Order_Submit,
                                   CheckOrderOnStream, AssertMarkPrice):
    Limit_Order_Submit(market=MarketID, size=15,
                       price=11,
                       side=vega.Side.SIDE_BUY,
                       trader='test_trader_5',
                       tforce=vega.Order.TimeInForce.TIF_GTC)
    ord_ref = Market_Order_Submit(market=MarketID, size=800,
                                  side=vega.Side.SIDE_SELL,
                                  trader='george',
                                  tforce=vega.Order.TimeInForce.TIF_FOK)
    assert CheckOrderOnStream(market=MarketID,
                              trader='george',
                              ordRef=ord_ref,
                              size=800,
                              status=vega.Order.Status.STATUS_STOPPED,
                              tforce=vega.Order.TimeInForce.TIF_FOK,
                              ordtype=vega.Order.Type.TYPE_MARKET) is not None
    AssertMarkPrice(MarketID, '100')


def test_StoppedIOC_NonMatch(CheckOrderOnStream,
                             Market_Order_Submit,
                             AssertMarkPrice):
    ord_ref = Market_Order_Submit(market=MarketID, size=100,
                                  side=vega.Side.SIDE_BUY,
                                  trader='test_trader_1',
                                  tforce=vega.Order.TimeInForce.TIF_IOC)
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_1',
                              ordRef=ord_ref,
                              size=100,
                              status=vega.Order.Status.STATUS_STOPPED,
                              tforce=vega.Order.TimeInForce.TIF_IOC,
                              ordtype=vega.Order.Type.TYPE_MARKET) is not None
    conftest.orders['test_trader_1'].append(ord_ref)
    AssertMarkPrice(MarketID, '100')


def test_StoppedIOC_PartialMatch(CheckOrderOnStream, Market_Order_Submit,
                                 AssertMarkPrice):
    ord_ref = Market_Order_Submit(market=MarketID, size=100,
                                  side=vega.Side.SIDE_BUY,
                                  trader='test_trader_1',
                                  tforce=vega.Order.TimeInForce.TIF_IOC)
    Market_Order_Submit(market=MarketID, size=14,
                        side=vega.Side.SIDE_SELL,
                        trader='george',
                        tforce=vega.Order.TimeInForce.TIF_FOK)

    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_1',
                              ordRef=ord_ref,
                              size=100,
                              status=vega.Order.Status.STATUS_STOPPED,
                              tforce=vega.Order.TimeInForce.TIF_IOC,
                              ordtype=vega.Order.Type.TYPE_MARKET) is not None
    conftest.orders['test_trader_1'].append(ord_ref)
    AssertMarkPrice(MarketID, '100')


def test_RejectedIOC_MarginCheckFail(CheckOrderOnStream,
                                     Market_Order_Submit,
                                     AssertMarkPrice):
    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=100000000000,
                                  side=vega.Side.SIDE_BUY,
                                  trader='test_trader_1',
                                  tforce=vega.Order.TimeInForce.TIF_IOC)
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_1',
                              ordRef=ord_ref, size=100000000000,
                              status=vega.Order.Status.STATUS_REJECTED,
                              tforce=vega.Order.TimeInForce.TIF_IOC,
                              ordtype=vega.Order.Type.TYPE_MARKET,
                              reason=vega.OrderError.ORDER_ERROR_MARGIN_CHECK_FAILED
                              ) is not None
    conftest.orders['test_trader_1'].append(ord_ref)
    AssertMarkPrice(MarketID, '11')


def test_FilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                        Market_Order_Submit, AssertMarkPrice):
    Limit_Order_Submit(market=MarketID, size=5,
                       price=15,
                       side=vega.Side.SIDE_BUY,
                       trader='test_trader_5',
                       tforce=vega.Order.TimeInForce.TIF_GTC)

    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=5,
                                  side=vega.Side.SIDE_SELL,
                                  trader='george',
                                  tforce=vega.Order.TimeInForce.TIF_IOC)
    assert CheckOrderOnStream(market=MarketID,
                              trader='george',
                              status=vega.Order.Status.STATUS_FILLED,
                              tforce=vega.Order.TimeInForce.TIF_IOC,
                              ordtype=vega.Order.Type.TYPE_MARKET,
                              ordRef=ord_ref, size=5) is not None
    time.sleep(2)
    AssertMarkPrice(MarketID, '15')


# def test_PartiallyFilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
#                                  Market_Order_Submit, AssertMarkPrice):
#     Limit_Order_Submit(market=MarketID, size=5, price=21,
#                        side=vega.Side.SIDE_BUY,
#                        trader='test_trader_5',
#                        tforce=vega.Order.TimeInForce.TIF_GTC)
#
#     ord_ref = Market_Order_Submit(market=MarketID,
#                                   size=15,
#                                   side=vega.Side.SIDE_SELL,
#                                   trader='george',
#                                   tforce=vega.Order.TimeInForce.TIF_IOC)
#     assert CheckOrderOnStream(market=MarketID, trader='george',
#                               status=vega.Order.Status.STATUS_PARTIALLY_FILLED,
#                               tforce=vega.Order.TimeInForce.TIF_IOC,
#                               ordtype=vega.Order.Type.TYPE_MARKET,
#                               ordRef=ord_ref, size=15) is not None
#     time.sleep(5)
#     AssertMarkPrice(MarketID, '21')


def test_ActiveGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=21,
                                   price=22,
                                   side=vega.Side.SIDE_BUY,
                                   trader='test_trader_2',
                                   tforce=vega.Order.TimeInForce.TIF_GTC)
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_2',
                              size=21,
                              price=22, status=vega.Order.Status.STATUS_ACTIVE,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTC,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None
    conftest.orders['test_trader_2'].append(ord_ref_1)
    time.sleep(4)
    # uncomment when mark price bug fixed
    AssertMarkPrice(MarketID, '15')


def test_RejectedGTC_MarginCheckFail(CheckOrderOnStream,
                                     Limit_Order_Submit):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=500000000000,
                                   price=220000, side=vega.Side.SIDE_BUY,
                                   trader='test_trader_2',
                                   tforce=vega.Order.TimeInForce.TIF_GTC)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_2',
                              size=500000000000,
                              price=220000,
                              status=vega.Order.Status.STATUS_REJECTED,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTC,
                              ordtype=vega.Order.Type.TYPE_LIMIT,
                              reason=vega.OrderError.ORDER_ERROR_MARGIN_CHECK_FAILED
                              ) is not None
    conftest.orders['test_trader_2'].append(ord_ref_1)


def test_FilledGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side=vega.Side.SIDE_BUY,
                                   trader='test_trader_5',
                                   tforce=vega.Order.TimeInForce.TIF_GTC)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_5', size=19,
                              price=25,
                              status=vega.Order.Status.STATUS_ACTIVE,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTC,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None
    Limit_Order_Submit(market=MarketID, size=19, price=25, side=vega.Side.SIDE_SELL,
                       trader='test_trader_6',
                       tforce=vega.Order.TimeInForce.TIF_GTC)
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_5',
                              size=19,
                              price=25,
                              status=vega.Order.Status.STATUS_FILLED,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTC,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None
    time.sleep(2)
    AssertMarkPrice(MarketID, '25')


def test_PartiallyFilledGTC(CheckOrderOnStream, Limit_Order_Submit,
                            AssertMarkPrice):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=30, price=33,
                                   side=vega.Side.SIDE_BUY,
                                   trader='test_trader_5',
                                   tforce=vega.Order.TimeInForce.TIF_GTC)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_5',
                              size=30,
                              price=33,
                              status=vega.Order.Status.STATUS_ACTIVE,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTC,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None
    Limit_Order_Submit(market=MarketID, size=20, price=33,
                       side=vega.Side.SIDE_SELL,
                       trader='test_trader_6',
                       tforce=vega.Order.TimeInForce.TIF_GTC)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_5',
                              size=30,
                              price=33,
                              status=vega.Order.Status.STATUS_ACTIVE,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTC,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None
    time.sleep(2)
    AssertMarkPrice(MarketID, '33')


def test_FilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=50, price=38,
                                   side=vega.Side.SIDE_BUY,
                                   trader='test_trader_3',
                                   tforce=vega.Order.TimeInForce.TIF_GTT,
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_3',
                              size=50,
                              price=38,
                              status=vega.Order.Status.STATUS_ACTIVE,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTT,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None
    oref = Limit_Order_Submit(market=MarketID, size=50, price=38, side=vega.Side.SIDE_SELL,
                              trader='test_trader_4',
                              tforce=vega.Order.TimeInForce.TIF_GTT,
                              expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_3',
                              size=50,
                              price=38,
                              status=vega.Order.Status.STATUS_FILLED,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTT,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None
    conftest.orders['test_trader_4'].append(oref)
    time.sleep(2)
    # ucomment when mark price bug fixed
    AssertMarkPrice(MarketID, '38')


# assert CheckOrderOnStream(market=MarketID,
# trader='test_trader_4', ordRef=ord_ref_2,
#                          size=19,price=11,
#                          status=vega.Order.Status.STATUS_FILLED,
#                          tforce=vega.Order.TimeInForce.TIF_GTT,
#                          ordtype=vega.Order.Type.TYPE_LIMIT)
# def test_LastTrade(grpc_stub_trd_data):
#       from trading_pb2 import LastTradeRequest
#       request = LastTradeRequest
#       (marketID='VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
#       response = grpc_stub_trd_data.LastTrade(request)
#       jsons = json.loads(MessageToJson
#       (response,including_default_value_fields=True))
#       print (jsons)
#       assert(jsons['trade']['marketID']  ==
#       'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67')
#       assert(jsons['trade']['price']  == '6')
#       assert(jsons['trade']['buyer']  == 'test_trader_1')
#       assert(jsons['trade']['seller']  == 'test_trader_2')


def test_ExpiredGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                         AssertMarkPrice):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=300, price=40,
                                   side=vega.Side.SIDE_SELL,
                                   trader='test_trader_5',
                                   tforce=vega.Order.TimeInForce.TIF_GTT,
                                   expireInSecs=4)
    time.sleep(3)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_5',
                              size=300,
                              price=40,
                              status=vega.Order.Status.STATUS_EXPIRED,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTT,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None
    AssertMarkPrice(MarketID, '38')

# @pytest.mark.xfail(reason="Issue #809")
# def test_OrderByReference(grpc_stub_trd_data, Market_Order_Submit):
#     ord_ref = Market_Order_Submit(market=MarketID,
#                                   size=15, side=vega.Side.SIDE_SELL,
#                                   trader='george',
#                                   tforce=vega.Order.TimeInForce.TIF_FOK)
#     request = trd.OrderByReferenceRequest()
#     request.reference = str(ord_ref)
#     time.sleep(5)
#     response = grpc_stub_trd_data.OrderByReference(request)
#     jsons = json.loads(
#         MessageToJson(response,
#                       including_default_value_fields=True))
#     assert (jsons['order']['partyID'] ==
#             conftest.walletsPubKeys['george'])
#     assert (jsons['order']['type'] == 'TYPE_MARKET')
#     assert (jsons['order']['marketID'] == MarketID)
#     assert (jsons['order']['size'] == '15')
#     # assert (jsons['order']['remaining'] == '15')
#     assert (jsons['order']['timeInForce'] == 'FOK')
#     assert (jsons['order']['reference'] == str(ord_ref))
#     assert ('price' not in jsons['order'])


def test_GetGTCOrderByMarketId(Limit_Order_Submit, grpc_stub_trd_data,
                               CheckOrderOnStream):
    ord_ref = Limit_Order_Submit(market=MarketID, size=19,
                                 price=25,
                                 side=vega.Side.SIDE_BUY,
                                 trader='test_trader_6',
                                 tforce=vega.Order.TimeInForce.TIF_GTC)
    ordid = CheckOrderOnStream(market=MarketID, trader='test_trader_6',
                               size=19,
                               price=25, status=vega.Order.Status.STATUS_ACTIVE,
                               ordRef=ord_ref,
                               tforce=vega.Order.TimeInForce.TIF_GTC,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    request = trd.OrderByMarketAndIdRequest(
        marketID=MarketID,
        orderID=ordid)
    response = grpc_stub_trd_data.OrderByMarketAndID(request)
    jsons = json.loads(
        MessageToJson(response,
                      including_default_value_fields=True))
    assert (jsons['order']['partyID'] ==
            conftest.walletsPubKeys['test_trader_6'])
    assert (jsons['order']['type'] == 'TYPE_LIMIT')
    assert (jsons['order']['marketID'] == MarketID)
    assert (jsons['order']['size'] == '19')
    assert (jsons['order']['price'] == '25')
    assert (jsons['order']['remaining'] == '19')
    assert (jsons['order']['timeInForce'] == 'TIF_GTC')
    assert (jsons['order']['reference'] == str(ord_ref))
    # assert (ordStream.orders[i].status == vega.Order.Status.STATUS_ACTIVE)


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/795")
def test_NonActiveOrdersByMarket(grpc_stub_trd, grpc_stub_trd_data):
    request = trd.OrdersByMarketRequest(marketID=MarketID,
                                        open=False)
    response = grpc_stub_trd_data.OrdersByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    print(jsons)
    for i in range(0, len(jsons['orders'])):
        assert getattr(vega.Order.Status, jsons['orders'][i].get('status')) != vega.Order.Status.STATUS_ACTIVE


def test_ActiveOrdersByMarket(grpc_stub_trd,
                              grpc_stub_trd_data):
    request = trd.OrdersByMarketRequest(marketID=MarketID,
                                        open=True)
    response = grpc_stub_trd_data.OrdersByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    print(jsons)
    for i in range(0, len(jsons['orders'])):
        assert getattr(vega.Order.Status, jsons['orders'][i].get('status')) == vega.Order.Status.STATUS_ACTIVE


def test_OrdersByPartyId(grpc_stub_trd_data):
    request = trd.OrdersByPartyRequest(
        partyID=conftest.walletsPubKeys['test_trader_1'])
    response = grpc_stub_trd_data.OrdersByParty(request)
    jsons = json.loads(
        MessageToJson(
            response, including_default_value_fields=True))
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i].get('partyID') == \
               conftest.walletsPubKeys['test_trader_1']
        assert jsons['orders'][i].get(
            'reference') in conftest.orders['test_trader_1']


def test_OrdersByOrderId(grpc_stub_trd_data, Get_Order_ById):
    ord_id = ''
    request = trd.OrdersByPartyRequest(
        partyID=conftest.walletsPubKeys['test_trader_2'])
    response = grpc_stub_trd_data.OrdersByParty(request)
    jsons = json.loads(
        MessageToJson(
            response, including_default_value_fields=True))
    for i in range(0, len(jsons['orders'])):
        ord_id = jsons['orders'][i].get('id')
        break
    if ord_id != '':
        response = Get_Order_ById(ord_id)
        assert \
            response.get('partyID') \
            == conftest.walletsPubKeys['test_trader_2']
        assert response.get('reference') in conftest.orders['test_trader_2']
    else:
        assert False


def test_OrderByReferenceId(grpc_stub_trd_data):
    ref_id = ''
    request = trd.OrdersByPartyRequest(
        partyID=conftest.walletsPubKeys['test_trader_4'])
    response = grpc_stub_trd_data.OrdersByParty(request)
    jsons = json.loads(
        MessageToJson(
            response, including_default_value_fields=True))
    print(jsons)
    for i in range(0, len(jsons['orders'])):
        ref_id = jsons['orders'][i].get('reference')
        break
    if ref_id != '':
        request = trd.OrderByReferenceIDRequest(
            referenceID=str(ref_id))
        response = grpc_stub_trd_data.OrderByReferenceID(request)
        jsons = json.loads(
            MessageToJson(
                response, including_default_value_fields=True))
        assert \
            jsons.get('partyID') \
            == conftest.walletsPubKeys['test_trader_4']
        assert jsons.get('reference') in conftest.orders['test_trader_4']
    else:
        assert False

# def test_OrderNewWalletKeyPair(Market_Order_Submit,
#                                wallet_new_token,
#                                Limit_Order_Submit,
#                                CheckOrderOnStream):
#     print(conftest.walletsPubKeys['george'])
#     conftest.walletsPubKeys['george'] = wallet_new_token(
#         'george', conftest.good_pass)
#     print(conftest.walletsPubKeys['george'])
#
#     Limit_Order_Submit(market=MarketID, size=15,
#                        price=11,
#                        side=vega.Side.SIDE_BUY,
#                        trader='test_trader_5',
#                        tforce=vega.Order.TimeInForce.TIF_GTC)
#     ord_ref = Market_Order_Submit(market=MarketID, size=15,
#                                   side=vega.Side.SIDE_SELL,
#                                   trader='george',
#                                   tforce=vega.Order.TimeInForce.TIF_FOK)
#     assert CheckOrderOnStream(market=MarketID,
#                               trader='george',
#                               ordRef=ord_ref,
#                               size=15,
#                               status=vega.Order.Status.STATUS_FILLED,
#                               tforce=vega.Order.TimeInForce.TIF_FOK,
#                               ordtype=vega.Order.Type.TYPE_MARKET) is not None

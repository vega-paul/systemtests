import json
import time
import conftest
import pytest
from google.protobuf.json_format import MessageToJson
import vega_pb2
import trading_pb2 as trd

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
        token = wallet_create_auth(trader, conftest.good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(traderID=token,
                                               amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert response.submitted
        conftest.walletsPubKeys[trader] = token
        conftest.orders[trader] = []


def test_StoppedFOK_NonMatch(Market_Order_Submit, CheckOrderOnStream):
    ord_ref = Market_Order_Submit(market=MarketID, size=50,
                                  side='Buy',
                                  trader='george',
                                  tforce=vega_pb2.Order.TimeInForce.FOK)
    assert CheckOrderOnStream(market=MarketID,
                              trader='george',
                              ordRef=ord_ref,
                              size=50,
                              status=vega_pb2.Order.Status.Stopped,
                              tforce=vega_pb2.Order.TimeInForce.FOK,
                              ordtype=vega_pb2.Order.Type.MARKET) is not None


def test_RejectedFOK_MarginCheckFail(Market_Order_Submit, CheckOrderOnStream):
    ord_ref = Market_Order_Submit(market=MarketID, size=2500000000,
                                  side='Buy',
                                  trader='george',
                                  tforce=vega_pb2.Order.TimeInForce.FOK)
    assert CheckOrderOnStream(market=MarketID,
                              trader='george',
                              ordRef=ord_ref,
                              size=2500000000,
                              status=vega_pb2.Order.Status.Rejected,
                              tforce=vega_pb2.Order.TimeInForce.FOK,
                              ordtype=vega_pb2.Order.Type.MARKET,
                              reason=vega_pb2.OrderError.MARGIN_CHECK_FAILED
                              ) is not None


def test_FilledFOKOrder(Market_Order_Submit, Limit_Order_Submit,
                        CheckOrderOnStream):
    Limit_Order_Submit(market=MarketID, size=15,
                       price=11,
                       side='Buy',
                       trader='test_trader_5',
                       tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_ref = Market_Order_Submit(market=MarketID, size=15,
                                  side='Sell',
                                  trader='george',
                                  tforce=vega_pb2.Order.TimeInForce.FOK)
    assert CheckOrderOnStream(market=MarketID,
                              trader='george',
                              ordRef=ord_ref,
                              size=15,
                              status=vega_pb2.Order.Status.Filled,
                              tforce=vega_pb2.Order.TimeInForce.FOK,
                              ordtype=vega_pb2.Order.Type.MARKET) is not None
    conftest.orders['george'].append(ord_ref)


def test_StoppedFOK_MatchPartially(Market_Order_Submit, Limit_Order_Submit,
                                   CheckOrderOnStream):
    Limit_Order_Submit(market=MarketID, size=15,
                       price=11,
                       side='Buy',
                       trader='test_trader_5',
                       tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_ref = Market_Order_Submit(market=MarketID, size=800,
                                  side='Sell',
                                  trader='george',
                                  tforce=vega_pb2.Order.TimeInForce.FOK)
    assert CheckOrderOnStream(market=MarketID,
                              trader='george',
                              ordRef=ord_ref,
                              size=800,
                              status=vega_pb2.Order.Status.Stopped,
                              tforce=vega_pb2.Order.TimeInForce.FOK,
                              ordtype=vega_pb2.Order.Type.MARKET) is not None


def test_StoppedIOC_NonMatch(CheckOrderOnStream, Market_Order_Submit):
    ord_ref = Market_Order_Submit(market=MarketID, size=100,
                                  side='Buy',
                                  trader='test_trader_1',
                                  tforce=vega_pb2.Order.TimeInForce.IOC)
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_1',
                              ordRef=ord_ref,
                              size=100,
                              status=vega_pb2.Order.Status.Stopped,
                              tforce=vega_pb2.Order.TimeInForce.IOC,
                              ordtype=vega_pb2.Order.Type.MARKET) is not None
    conftest.orders['test_trader_1'].append(ord_ref)


def test_StoppedIOC_PartialMatch(CheckOrderOnStream, Market_Order_Submit):
    ord_ref = Market_Order_Submit(market=MarketID, size=100,
                                  side='Buy',
                                  trader='test_trader_1',
                                  tforce=vega_pb2.Order.TimeInForce.IOC)
    Market_Order_Submit(market=MarketID, size=14,
                        side='Sell',
                        trader='george',
                        tforce=vega_pb2.Order.TimeInForce.FOK)

    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_1',
                              ordRef=ord_ref,
                              size=100,
                              status=vega_pb2.Order.Status.Stopped,
                              tforce=vega_pb2.Order.TimeInForce.IOC,
                              ordtype=vega_pb2.Order.Type.MARKET) is not None
    conftest.orders['test_trader_1'].append(ord_ref)


def test_RejectedIOC_MarginCheckFail(CheckOrderOnStream,
                                     Market_Order_Submit):
    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=100000000000,
                                  side='Buy',
                                  trader='test_trader_1',
                                  tforce=vega_pb2.Order.TimeInForce.IOC)
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_1',
                              ordRef=ord_ref, size=100000000000,
                              status=vega_pb2.Order.Status.Rejected,
                              tforce=vega_pb2.Order.TimeInForce.IOC,
                              ordtype=vega_pb2.Order.Type.MARKET,
                              reason=vega_pb2.OrderError.MARGIN_CHECK_FAILED
                              ) is not None
    conftest.orders['test_trader_1'].append(ord_ref)


def test_FilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                        Market_Order_Submit):
    Limit_Order_Submit(market=MarketID, size=5,
                       price=11,
                       side='Buy',
                       trader='test_trader_5',
                       tforce=vega_pb2.Order.TimeInForce.GTC)

    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=5,
                                  side='Sell',
                                  trader='george',
                                  tforce=vega_pb2.Order.TimeInForce.IOC)
    assert CheckOrderOnStream(market=MarketID,
                              trader='george',
                              status=vega_pb2.Order.Status.Filled,
                              tforce=vega_pb2.Order.TimeInForce.IOC,
                              ordtype=vega_pb2.Order.Type.MARKET,
                              ordRef=ord_ref, size=5) is not None


def test_PartiallyFilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                 Market_Order_Submit):
    Limit_Order_Submit(market=MarketID, size=5, price=21,
                       side='Buy',
                       trader='test_trader_5',
                       tforce=vega_pb2.Order.TimeInForce.GTC)

    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=1500,
                                  side='Sell',
                                  trader='george',
                                  tforce=vega_pb2.Order.TimeInForce.IOC)
    assert CheckOrderOnStream(market=MarketID, trader='george',
                              status=vega_pb2.Order.Status.PartiallyFilled,
                              tforce=vega_pb2.Order.TimeInForce.IOC,
                              ordtype=vega_pb2.Order.Type.MARKET,
                              ordRef=ord_ref, size=1500) is not None


def test_ActiveGTCOrder(CheckOrderOnStream, Limit_Order_Submit):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='test_trader_2',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_2',
                              size=21,
                              price=22, status=vega_pb2.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None
    conftest.orders['test_trader_2'].append(ord_ref_1)


def test_RejectedGTC_MarginCheckFail(CheckOrderOnStream,
                                     Limit_Order_Submit):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=500000000000,
                                   price=220000, side='Buy',
                                   trader='test_trader_2',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_2',
                              size=500000000000,
                              price=220000,
                              status=vega_pb2.Order.Status.Rejected,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT,
                              reason=vega_pb2.OrderError.MARGIN_CHECK_FAILED
                              ) is not None
    conftest.orders['test_trader_2'].append(ord_ref_1)


def test_FilledGTCOrder(CheckOrderOnStream, Limit_Order_Submit):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='test_trader_5',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_5', size=19,
                              price=25,
                              status=vega_pb2.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None
    Limit_Order_Submit(market=MarketID, size=19, price=25, side='Sell',
                       trader='test_trader_6',
                       tforce=vega_pb2.Order.TimeInForce.GTC)
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_5',
                              size=19,
                              price=25,
                              status=vega_pb2.Order.Status.Filled,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None


def test_PartiallyFilledGTC(CheckOrderOnStream, Limit_Order_Submit):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=300, price=33,
                                   side='Buy',
                                   trader='test_trader_5',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_5',
                              size=300,
                              price=33,
                              status=vega_pb2.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None
    Limit_Order_Submit(market=MarketID, size=100, price=33,
                       side='Sell',
                       trader='test_trader_6',
                       tforce=vega_pb2.Order.TimeInForce.GTC)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_5',
                              size=300,
                              price=33,
                              status=vega_pb2.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None


def test_FilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=500, price=38,
                                   side='Buy',
                                   trader='test_trader_3',
                                   tforce=vega_pb2.Order.TimeInForce.GTT,
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_3',
                              size=500,
                              price=38,
                              status=vega_pb2.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTT,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None
    oref = Limit_Order_Submit(market=MarketID, size=500, price=38, side='Sell',
                              trader='test_trader_4',
                              tforce=vega_pb2.Order.TimeInForce.GTT,
                              expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_3',
                              size=500,
                              price=38,
                              status=vega_pb2.Order.Status.Filled,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTT,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None
    conftest.orders['test_trader_4'].append(oref)
    # assert CheckOrderOnStream(market=MarketID, trader='test_trader_4',
    # ordRef=ord_ref_2,
    #                          size=19,price=11,
    #                          status=vega_pb2.Order.Status.Filled,
    #                          tforce=vega_pb2.Order.TimeInForce.GTT,
    #                          ordtype=vega_pb2.Order.Type.LIMIT)


# assert CheckOrderOnStream(market=MarketID,
# trader='test_trader_4', ordRef=ord_ref_2,
#                          size=19,price=11,
#                          status=vega_pb2.Order.Status.Filled,
#                          tforce=vega_pb2.Order.TimeInForce.GTT,
#                          ordtype=vega_pb2.Order.Type.LIMIT)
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


def test_ExpiredGTTOrder(CheckOrderOnStream, Limit_Order_Submit):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=300, price=40,
                                   side='Sell',
                                   trader='test_trader_5',
                                   tforce=vega_pb2.Order.TimeInForce.GTT,
                                   expireInSecs=4)
    time.sleep(3)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_5',
                              size=300,
                              price=40,
                              status=vega_pb2.Order.Status.Expired,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTT,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None


# @pytest.mark.xfail(reason="Issue #809")
# def test_OrderByReference(grpc_stub_trd_data, Market_Order_Submit):
#     ord_ref = Market_Order_Submit(market=MarketID,
#                                   size=15, side='Sell',
#                                   trader='george',
#                                   tforce=vega_pb2.Order.TimeInForce.FOK)
#     request = trd.OrderByReferenceRequest()
#     request.reference = str(ord_ref)
#     time.sleep(5)
#     response = grpc_stub_trd_data.OrderByReference(request)
#     jsons = json.loads(
#         MessageToJson(response,
#                       including_default_value_fields=True))
#     assert (jsons['order']['partyID'] ==
#             conftest.walletsPubKeys['george'])
#     assert (jsons['order']['type'] == 'MARKET')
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
                                 side='Buy',
                                 trader='test_trader_6',
                                 tforce=vega_pb2.Order.TimeInForce.GTC)
    ordid = CheckOrderOnStream(market=MarketID, trader='test_trader_6',
                               size=19,
                               price=25, status=vega_pb2.Order.Status.Active,
                               ordRef=ord_ref,
                               tforce=vega_pb2.Order.TimeInForce.GTC,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    request = trd.OrderByMarketAndIdRequest(
        marketID=MarketID,
        orderID=ordid)
    response = grpc_stub_trd_data.OrderByMarketAndID(request)
    jsons = json.loads(
        MessageToJson(response,
                      including_default_value_fields=True))
    assert (jsons['order']['partyID'] ==
            conftest.walletsPubKeys['test_trader_6'])
    assert (jsons['order']['type'] == 'LIMIT')
    assert (jsons['order']['marketID'] == MarketID)
    assert (jsons['order']['size'] == '19')
    assert (jsons['order']['price'] == '25')
    assert (jsons['order']['remaining'] == '19')
    assert (jsons['order']['timeInForce'] == 'GTC')
    assert (jsons['order']['reference'] == str(ord_ref))
    # assert (ordStream.orders[i].status == vega_pb2.Order.Status.Active)


@pytest.mark.ordbymrkt
@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/795")
def test_NonActiveOrdersByMarket(grpc_stub_trd, grpc_stub_trd_data):
    request = trd.OrdersByMarketRequest(marketID=MarketID,
                                        open=False)
    response = grpc_stub_trd_data.OrdersByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    print(jsons)
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i].get('status') != 'Active'


def test_ActiveOrdersByMarket(grpc_stub_trd,
                              grpc_stub_trd_data):
    request = trd.OrdersByMarketRequest(marketID=MarketID,
                                        open=True)
    response = grpc_stub_trd_data.OrdersByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    print(jsons)
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i].get('status') == 'Active'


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
#                        side='Buy',
#                        trader='test_trader_5',
#                        tforce=vega_pb2.Order.TimeInForce.GTC)
#     ord_ref = Market_Order_Submit(market=MarketID, size=15,
#                                   side='Sell',
#                                   trader='george',
#                                   tforce=vega_pb2.Order.TimeInForce.FOK)
#     assert CheckOrderOnStream(market=MarketID,
#                               trader='george',
#                               ordRef=ord_ref,
#                               size=15,
#                               status=vega_pb2.Order.Status.Filled,
#                               tforce=vega_pb2.Order.TimeInForce.FOK,
#                               ordtype=vega_pb2.Order.Type.MARKET) is not None

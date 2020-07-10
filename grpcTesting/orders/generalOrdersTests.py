import json
import pytest

from google.protobuf.json_format import MessageToJson

from grpcTesting import conftest
from proto import vega
from proto.api import trading as trd

vt_req = trd.VegaTimeResponse()

# return orders_sub_req
MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'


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


'''
Submit GTC order.
Retrieve order using OrderByMarketID
and check fields and values.
'''


def test_GetGTCOrderByMarketId(Limit_Order_Submit, grpc_stub_trd_data,
                               CheckOrderOnStream, Verify_Order):
    ord_ref = Limit_Order_Submit(market=MarketID, size=19,
                                 price=25,
                                 side='Buy',
                                 trader='test_trader_6',
                                 tforce='GTC')
    ordid = CheckOrderOnStream(market=MarketID, trader='test_trader_6',
                               size=19,
                               price=25, status='Active',
                               ordRef=ord_ref,
                               tforce='GTC',
                               ordtype='Limit')
    request = trd.OrderByMarketAndIdRequest(
        marketID=MarketID,
        orderID=ordid)
    response = grpc_stub_trd_data.OrderByMarketAndID(request)
    order = json.loads(
        MessageToJson(response,
                      including_default_value_fields=True))
    Verify_Order(order['order'], id=ordid,
                 marketId=MarketID,
                 partyId='test_trader_6',
                 size='19',
                 price='25',
                 remaining='19',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')
    conftest.orders['test_trader_6'].append(ord_ref)


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/795")
def test_NonActiveOrdersByMarket(grpc_stub_trd, grpc_stub_trd_data):
    request = trd.OrdersByMarketRequest(marketID=MarketID,
                                        open=False)
    response = grpc_stub_trd_data.OrdersByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    print(jsons)
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i].get('status') != \
               conftest.statusStrD.get('Active')


'''
Check only orders with status Active
are displayed.
'''


def test_ActiveOrdersByMarket(grpc_stub_trd,
                              grpc_stub_trd_data):
    request = trd.OrdersByMarketRequest(marketID=MarketID,
                                        open=True)
    response = grpc_stub_trd_data.OrdersByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    print(jsons)
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i].get('status') == \
               conftest.statusStrD.get('Active')


'''
Check that orders belong to the give
PartyId using OrdersByPart.
'''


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


'''
Check that orders can be retrieved
with OrdersByOrderId.
'''


def test_OrdersByOrderId(grpc_stub_trd_data, Get_Order_ById):
    ord_id = ''
    request = trd.OrdersByPartyRequest(
        partyID=conftest.walletsPubKeys['test_trader_6'])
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
            == conftest.walletsPubKeys['test_trader_6']
        assert response.get('reference') in conftest.orders['test_trader_6']
    else:
        assert False


'''
Check that orders can be retrieved
with OrdersByReferenceId.
'''


def test_OrderByReferenceId(grpc_stub_trd_data):
    ref_id = ''
    request = trd.OrdersByPartyRequest(
        partyID=conftest.walletsPubKeys['test_trader_6'])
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
            == conftest.walletsPubKeys['test_trader_6']
        assert jsons.get('reference') in conftest.orders['test_trader_6']
    else:
        assert False

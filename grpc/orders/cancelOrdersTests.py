import binascii
import json
import os
import pytest
import time

from google.protobuf.json_format import MessageToJson

import conftest
from proto import vega
from proto.api import trading as trd

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'
MarketID_1 = 'LBXRA65PN4FN5HBWRI2YBCOYDG2PBGYU'

tradersBTCBal = {}


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd, GetAccBalance,
                                wallet_create_auth,
                                traders=['c_ord_tt1', 'c_ord_tt2',
                                         'c_ord_tt3',
                                         'c_ord_tt4', 'c_ord_tt5',
                                         'c_ord_tt6']):
    for trader in traders:
        token = wallet_create_auth(trader, conftest.good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega.NotifyTraderAccount(traderID=token, amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert response.submitted
        conftest.walletsPubKeys[trader] = token
        print(trader, " - ", token)
    tradersBTCBal['c_ord_tt6'] = GetAccBalance(
        market='!', trader='c_ord_tt6', asset="BTC")
    print(tradersBTCBal['c_ord_tt6'])
    conftest.walletsPubKeys['c_ord_tt7'] = binascii.b2a_hex(os.urandom(64))


'''
User Submits a GTC order.
Order is Active before being Cancelled.
Order status is set to Cancelled.
'''


def test_CancelGTCOrder(Limit_Order_Submit, CheckOrderOnStream,
                        Cancel_Order, Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side=vega.Side.SIDE_BUY,
                                   trader='c_ord_tt6',
                                   tforce=vega.Order.TimeInForce.TIF_GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt6',
                               size=19,
                               price=25, status=vega.Order.Status.STATUS_ACTIVE,
                               ordRef=ord_ref_1,
                               tforce=vega.Order.TimeInForce.TIF_GTC,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt6', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'STATUS_CANCELLED'


'''
User Submits a GTT order.
Order is Active before being Cancelled.
Order status is set to Cancelled.
'''


def test_CancelGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                        Cancel_Order, Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=40, side=vega.Side.SIDE_SELL,
                                   trader='c_ord_tt6',
                                   tforce=vega.Order.TimeInForce.TIF_GTT,
                                   expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt6',
                               size=10,
                               price=40, status=vega.Order.Status.STATUS_ACTIVE,
                               ordRef=ord_ref_1,
                               tforce=vega.Order.TimeInForce.TIF_GTT,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    assert isinstance(ordId, str)
    time.sleep(2)
    Cancel_Order(market=MarketID, trader='c_ord_tt6', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'STATUS_CANCELLED'


'''
User Submits a GTT order.
Order is Active before being Cancelled.
Order status is set to Cancelled.
User Cancels the order for the second time.
'''


def test_CancelCancelledOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Cancel_Order, Get_Order_ById,
                              Exception_Order_Cancellation):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=40, side=vega.Side.SIDE_SELL,
                                   trader='c_ord_tt6',
                                   tforce=vega.Order.TimeInForce.TIF_GTT,
                                   expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt6',
                               size=10,
                               price=40, status=vega.Order.Status.STATUS_ACTIVE,
                               ordRef=ord_ref_1,
                               tforce=vega.Order.TimeInForce.TIF_GTT,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    assert isinstance(ordId, str)
    time.sleep(2)
    Cancel_Order(market=MarketID, trader='c_ord_tt6', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'STATUS_CANCELLED'
    time.sleep(2)
    Cancel_Order(market=MarketID, trader='c_ord_tt6', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'STATUS_CANCELLED'


'''
User Submits IOC order that is PartiallyFilled.
User attempts to Cancel IOC order and it fails.
'''


def test_CancelPartiallyFilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                       Market_Order_Submit, Cancel_Order,
                                       Get_Order_ById):
    Limit_Order_Submit(market=MarketID, size=5, price=41,
                       side=vega.Side.SIDE_SELL,
                       trader='c_ord_tt3',
                       tforce=vega.Order.TimeInForce.TIF_GTC)

    ord_ref = Market_Order_Submit(market=MarketID, size=80,
                                  side=vega.Side.SIDE_BUY, trader='c_ord_tt4',
                                  tforce=vega.Order.TimeInForce.TIF_IOC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt4',
                               ordRef=ord_ref, size=80,
                               status=vega.Order.Status.STATUS_PARTIALLY_FILLED,
                               tforce=vega.Order.TimeInForce.TIF_IOC,
                               ordtype=vega.Order.Type.TYPE_MARKET)
    time.sleep(2)
    Cancel_Order(market=MarketID, trader='c_ord_tt4', orderId=ordId)
    time.sleep(1)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'PartiallyFilled'


'''
User Submits a GTC order.
Order is PartiallyFilled by another order.
User successfully cancels GTC order.
'''


def test_CancelPartiallyFilledGTCOrder(Limit_Order_Submit, CheckOrderOnStream,
                                       Cancel_Order, Market_Order_Submit,
                                       Get_Order_ById):
    ord_ref = Limit_Order_Submit(market=MarketID, size=50,
                                 price=25, side=vega.Side.SIDE_BUY,
                                 trader='c_ord_tt1',
                                 tforce=vega.Order.TimeInForce.TIF_GTC)
    Market_Order_Submit(market=MarketID, size=20, side=vega.Side.SIDE_SELL,
                        trader='c_ord_tt2',
                        tforce=vega.Order.TimeInForce.TIF_IOC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=50,
                               price=25,
                               status=vega.Order.Status.STATUS_ACTIVE,
                               ordRef=ord_ref,
                               tforce=vega.Order.TimeInForce.TIF_GTC,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'STATUS_CANCELLED'


'''
User Submits a GTC order.
Order is Filled by another order.
User is unable to Cancel Filled order.
'''


def test_CancelFilledGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Cancel_Order, Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10, price=40,
                                   side=vega.Side.SIDE_BUY,
                                   trader='c_ord_tt4',
                                   tforce=vega.Order.TimeInForce.TIF_GTC)
    assert CheckOrderOnStream(market=MarketID, trader='c_ord_tt4', size=10,
                              price=40,
                              status=vega.Order.Status.STATUS_ACTIVE,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTC,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None
    Limit_Order_Submit(market=MarketID, size=10, price=40, side=vega.Side.SIDE_SELL,
                       trader='c_ord_tt5',
                       tforce=vega.Order.TimeInForce.TIF_GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt4',
                               size=10,
                               price=40, status=vega.Order.Status.STATUS_FILLED,
                               ordRef=ord_ref_1,
                               tforce=vega.Order.TimeInForce.TIF_GTC,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Filled'


'''
User Submits a GTT order.
Order is Filled by another order.
User is unable to Cancel Filled order.
'''


def test_CancelFilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Cancel_Order, Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=41,
                                   side=vega.Side.SIDE_BUY,
                                   trader='c_ord_tt4',
                                   tforce=vega.Order.TimeInForce.TIF_GTT,
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='c_ord_tt4',
                              size=10,
                              price=41, status=vega.Order.Status.STATUS_ACTIVE,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTT,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None
    Limit_Order_Submit(market=MarketID, size=10, price=41, side=vega.Side.SIDE_SELL,
                       trader='c_ord_tt5',
                       tforce=vega.Order.TimeInForce.TIF_GTT,
                       expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt4',
                               size=10,
                               price=41, status=vega.Order.Status.STATUS_FILLED,
                               ordRef=ord_ref_1,
                               tforce=vega.Order.TimeInForce.TIF_GTT,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Filled'


'''
User Submits an IOC order.
Order is Filled by another order.
User is unable to Cancel Filled order.
'''


def test_CancelFilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Market_Order_Submit,
                              Cancel_Order, Get_Order_ById):
    Limit_Order_Submit(market=MarketID, size=5,
                       price=41,
                       side=vega.Side.SIDE_SELL,
                       trader='c_ord_tt3',
                       tforce=vega.Order.TimeInForce.TIF_GTC)

    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=5,
                                  side=vega.Side.SIDE_BUY,
                                  trader='c_ord_tt4',
                                  tforce=vega.Order.TimeInForce.TIF_IOC)
    ordId = CheckOrderOnStream(market=MarketID,
                               trader='c_ord_tt4',
                               ordRef=ord_ref,
                               size=5,
                               status=vega.Order.Status.STATUS_FILLED,
                               tforce=vega.Order.TimeInForce.TIF_IOC,
                               ordtype=vega.Order.Type.TYPE_MARKET)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Filled'


'''
User Submits a FOK order.
Order is Filled by another order.
User is unable to Cancel Filled order.
'''


def test_CancelFilledFOKOrder(Market_Order_Submit, Limit_Order_Submit,
                              CheckOrderOnStream,
                              Cancel_Order, Get_Order_ById):
    Limit_Order_Submit(market=MarketID, size=15, price=42,
                       side=vega.Side.SIDE_BUY,
                       trader='c_ord_tt4',
                       tforce=vega.Order.TimeInForce.TIF_GTC)
    ord_ref = Market_Order_Submit(market=MarketID, size=15,
                                  side=vega.Side.SIDE_SELL, trader='c_ord_tt5',
                                  tforce=vega.Order.TimeInForce.TIF_FOK)
    ordId = CheckOrderOnStream(market=MarketID,
                               trader='c_ord_tt5',
                               ordRef=ord_ref,
                               size=15,
                               status=vega.Order.Status.STATUS_FILLED,
                               tforce=vega.Order.TimeInForce.TIF_FOK,
                               ordtype=vega.Order.Type.TYPE_MARKET)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Filled'


'''
User Submits a IOC order that is not Filled.
User is unable to Cancel Stopped order.
'''


def test_CancelStoppedIOC(CheckOrderOnStream, Market_Order_Submit,
                          Cancel_Order, Get_Order_ById):
    ord_ref = Market_Order_Submit(market=MarketID, size=100,
                                  side=vega.Side.SIDE_BUY,
                                  trader='c_ord_tt1',
                                  tforce=vega.Order.TimeInForce.TIF_IOC)
    ordId = CheckOrderOnStream(market=MarketID,
                               trader='c_ord_tt1',
                               ordRef=ord_ref,
                               size=100,
                               status=vega.Order.Status.STATUS_STOPPED,
                               tforce=vega.Order.TimeInForce.TIF_IOC,
                               ordtype=vega.Order.Type.TYPE_MARKET)
    time.sleep(2)
    Cancel_Order(market=MarketID, trader='c_ord_tt1',
                 orderId=ordId)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Stopped'


'''
User Submits a GTT order that expires.
User is unable to Cancel Expired order.
'''


def test_CancelExpiredGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                               Cancel_Order,
                               Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=300, price=40,
                                   side=vega.Side.SIDE_SELL,
                                   trader='c_ord_tt1',
                                   tforce=vega.Order.TimeInForce.TIF_GTT,
                                   expireInSecs=4)
    time.sleep(3)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=300,
                               price=40,
                               status=vega.Order.Status.STATUS_EXPIRED,
                               ordRef=ord_ref_1,
                               tforce=vega.Order.TimeInForce.TIF_GTT,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Expired'


'''
User is unable to Cancel order with Invalid Id.
'''


def test_CancelInvalidOrderId(Cancel_Order,
                              Get_Order_ById):
    Cancel_Order(market=MarketID,
                 trader='c_ord_tt5',
                 orderId="V1234001877-0000000118")
    time.sleep(3)
    response = Get_Order_ById("V1234001877-0000000118")
    assert 'order not found' in str(response)


'''
User is unable to Cancel order with Invalid Id and Party Id.
'''


def test_CancelAllParamsInvalid(Cancel_Order, Get_Order_ById):
    Cancel_Order(market=conftest.stringRand(10),
                 trader='c_ord_tt7',
                 orderId="V1234001877-0000000118",
                 )
    time.sleep(3)
    response = Get_Order_ById("V1234001877-0000000118")
    assert 'order not found' in str(response)


'''
User is unable to Cancel order using wrong Market ID.
'''


def test_CancelIncorrectMarketId(Limit_Order_Submit,
                                 CheckOrderOnStream,
                                 Cancel_Order, Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side=vega.Side.SIDE_BUY,
                                   trader='c_ord_tt1',
                                   tforce=vega.Order.TimeInForce.TIF_GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status=vega.Order.Status.STATUS_ACTIVE,
                               ordRef=ord_ref_1,
                               tforce=vega.Order.TimeInForce.TIF_GTC,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID_1, trader='c_ord_tt1', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'STATUS_ACTIVE'


'''
User is unable to Cancel order using different Party ID.
'''


def test_CancelIncorrectPartyId(Limit_Order_Submit,
                                CheckOrderOnStream,
                                Cancel_Order, Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side=vega.Side.SIDE_BUY,
                                   trader='c_ord_tt1',
                                   tforce=vega.Order.TimeInForce.TIF_GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status=vega.Order.Status.STATUS_ACTIVE,
                               ordRef=ord_ref_1,
                               tforce=vega.Order.TimeInForce.TIF_GTC,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt2', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'STATUS_ACTIVE'


def test_CheckPositionsAccountsForCancelledOrders(grpc_stub_trd_data):
    request = trd.PositionsByPartyRequest(
        partyID=conftest.walletsPubKeys['c_ord_tt6'])
    response = grpc_stub_trd_data.PositionsByParty(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (abs(int(jsons['positions'][0]['openVolume'])) == 0)
    assert (abs(int(jsons['positions'][0]['unrealisedPNL'])) == 0)
    assert (abs(int(jsons['positions'][0]['realisedPNL'])) == 0)
    assert (int(jsons['positions'][0]['averageEntryPrice']) == 0)
    request = trd.PartyAccountsRequest(
        partyID=conftest.walletsPubKeys['c_ord_tt6'])
    response = grpc_stub_trd_data.PartyAccounts(request)
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        i = 0
        print(jsons['accounts'])
        for i in range(0, len(jsons['accounts'])):
            if 'type' in jsons['accounts'][i]:
                if jsons['accounts'][i]['type'] == 'GENERAL' and (
                        jsons['accounts'][i]['asset'] == 'BTC'
                        or jsons['accounts'][i]['asset'] == 'VUSD'):
                    assert tradersBTCBal['c_ord_tt6'] == \
                           int(jsons['accounts'][i]['balance'])
                elif jsons['accounts'][i]['type'] == 'MARGIN':
                    assert 0 == int(jsons['accounts'][i]['balance']), \
                        "Margin not set to 0"
    else:
        assert False


'''
Unable to Cancel order if Party ID not specified.
'''


def test_CancelNoPubKey(Limit_Order_Submit,
                        CheckOrderOnStream,
                        Exception_Order_Cancellation):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side=vega.Side.SIDE_BUY,
                                   trader='c_ord_tt1',
                                   tforce=vega.Order.TimeInForce.TIF_GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status=vega.Order.Status.STATUS_ACTIVE,
                               ordRef=ord_ref_1,
                               tforce=vega.Order.TimeInForce.TIF_GTC,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    assert isinstance(ordId, str)
    Exception_Order_Cancellation(market=MarketID,
                                 trader=None,
                                 orderId=ordId, errMsg="cancel order failure")


'''
Unable to Cancel order if Market ID not specified.
'''


def test_CancelEmptyMarket(Limit_Order_Submit,
                           CheckOrderOnStream,
                           Exception_Order_Cancellation):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side=vega.Side.SIDE_BUY,
                                   trader='c_ord_tt1',
                                   tforce=vega.Order.TimeInForce.TIF_GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status=vega.Order.Status.STATUS_ACTIVE,
                               ordRef=ord_ref_1,
                               tforce=vega.Order.TimeInForce.TIF_GTC,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    assert isinstance(ordId, str)
    Exception_Order_Cancellation(market=None,
                                 trader='c_ord_tt1',
                                 orderId=ordId, errMsg="cancel order failure")


'''
Unable to Cancel order if Order ID not specified.
'''


def test_CancelNoOrderId(Limit_Order_Submit,
                         CheckOrderOnStream,
                         Exception_Order_Cancellation):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side=vega.Side.SIDE_BUY,
                                   trader='c_ord_tt1',
                                   tforce=vega.Order.TimeInForce.TIF_GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status=vega.Order.Status.STATUS_ACTIVE,
                               ordRef=ord_ref_1,
                               tforce=vega.Order.TimeInForce.TIF_GTC,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    assert isinstance(ordId, str)
    Exception_Order_Cancellation(market=MarketID,
                                 trader='c_ord_tt1',
                                 orderId=None, errMsg="cancel order failure")


'''
User submits GTC order.
User submits order Cancellation
for OrderID that has extra characters.
Order is not Cancelled.
'''


def test_CancelOrderIdExtra(Limit_Order_Submit,
                            CheckOrderOnStream,
                            Cancel_Order,
                            Get_Order_ById,
                            Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side=vega.Side.SIDE_BUY,
                                   trader='c_ord_tt1',
                                   tforce=vega.Order.TimeInForce.TIF_GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status=vega.Order.Status.STATUS_ACTIVE,
                               ordRef=ord_ref_1,
                               tforce=vega.Order.TimeInForce.TIF_GTC,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt2',
                 orderId=ordId + conftest.stringRand(10))
    time.sleep(3)
    order = Get_Order_ById(ordId)
    Verify_Order(order, id=ordId,
                 marketId=MarketID,
                 partyId='c_ord_tt1',
                 size='19',
                 price='25',
                 remaining='19',
                 tif='TIF_GTC',
                 status='STATUS_ACTIVE',
                 side=vega.Side.SIDE_BUY,
                 kind='TYPE_LIMIT')


'''
User submits GTC order.
User generates new key and attempts to Cancel
the order. Order is still Active.
'''


def test_CancelNewPubKey(Limit_Order_Submit,
                         CheckOrderOnStream,
                         Exception_Order_Cancellation,
                         Get_Order_ById,
                         GenNewKeyAddFunds,
                         Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side=vega.Side.SIDE_BUY,
                                   trader='c_ord_tt1',
                                   tforce=vega.Order.TimeInForce.TIF_GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status=vega.Order.Status.STATUS_ACTIVE,
                               ordRef=ord_ref_1,
                               tforce=vega.Order.TimeInForce.TIF_GTC,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    assert isinstance(ordId, str)
    pubKey = conftest.walletsPubKeys['c_ord_tt1']
    GenNewKeyAddFunds('c_ord_tt1', 1000000)
    Exception_Order_Cancellation(market=None,
                                 trader='c_ord_tt1',
                                 orderId=ordId, errMsg="cancel order failure")
    order = Get_Order_ById(ordId)
    Verify_Order(order, id=ordId,
                 marketId=MarketID,
                 partyId=pubKey,
                 size='19',
                 price='25',
                 remaining='19',
                 tif='TIF_GTC',
                 status='STATUS_ACTIVE',
                 side=vega.Side.SIDE_BUY,
                 kind='TYPE_LIMIT')


'''
User Submits a GTC order.
User Amends order size.
User Cancels the order.
Order status is set to Cancelled.
'''


def test_AmendCancelGTCOrder(Limit_Order_Submit, CheckOrderOnStream,
                             Cancel_Order, Get_Order_ById, Amend_Order,
                             Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side=vega.Side.SIDE_BUY,
                                   trader='c_ord_tt6',
                                   tforce=vega.Order.TimeInForce.TIF_GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt6',
                               size=19,
                               price=25, status=vega.Order.Status.STATUS_ACTIVE,
                               ordRef=ord_ref_1,
                               tforce=vega.Order.TimeInForce.TIF_GTC,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    assert isinstance(ordId, str)
    Amend_Order(market=MarketID,
                trader='c_ord_tt6',
                orderId=ordId,
                sizeDelta=2)
    assert CheckOrderOnStream(market=MarketID,
                              trader='c_ord_tt6',
                              size=21,
                              price=25, status=vega.Order.Status.STATUS_ACTIVE,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTC,
                              ordtype=vega.Order.Type.TYPE_LIMIT)
    Cancel_Order(market=MarketID, trader='c_ord_tt6', orderId=ordId)
    time.sleep(3)
    order = Get_Order_ById(ordId)
    Verify_Order(order, id=ordId,
                 marketId=MarketID,
                 partyId='c_ord_tt6',
                 size='21',
                 price='25',
                 remaining='21',
                 tif='TIF_GTC',
                 status='STATUS_CANCELLED',
                 side=vega.Side.SIDE_BUY,
                 kind='TYPE_LIMIT')


'''
User Submits a GTT order.
Order is Filled by another order.
User is unable to Cancel Filled order.
'''


def test_CancelPartiallyFilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                                       Cancel_Order,
                                       Get_Order_ById, Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=20,
                                   price=41,
                                   side=vega.Side.SIDE_BUY,
                                   trader='c_ord_tt4',
                                   tforce=vega.Order.TimeInForce.TIF_GTT,
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='c_ord_tt4',
                              size=20,
                              price=41, status=vega.Order.Status.STATUS_ACTIVE,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTT,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None
    Limit_Order_Submit(market=MarketID, size=15, price=41, side=vega.Side.SIDE_SELL,
                       trader='c_ord_tt5',
                       tforce=vega.Order.TimeInForce.TIF_GTT,
                       expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt4',
                               size=20,
                               price=41, status=vega.Order.Status.STATUS_ACTIVE,
                               ordRef=ord_ref_1,
                               tforce=vega.Order.TimeInForce.TIF_GTT,
                               ordtype=vega.Order.Type.TYPE_LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt4', orderId=ordId)
    time.sleep(2)
    order = Get_Order_ById(ordId)
    Verify_Order(order, id=ordId,
                 marketId=MarketID,
                 partyId='c_ord_tt4',
                 size='20',
                 price='41',
                 remaining='5',
                 tif='TIF_GTT',
                 status='STATUS_CANCELLED',
                 side=vega.Side.SIDE_BUY,
                 kind='TYPE_LIMIT')

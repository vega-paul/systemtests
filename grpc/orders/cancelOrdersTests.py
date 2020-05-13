import pytest
import time
import json
import binascii
import os
import conftest
import vega_pb2
import trading_pb2 as trd
from google.protobuf.json_format import MessageToJson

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
            notif=vega_pb2.NotifyTraderAccount(traderID=token, amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert response.submitted
        conftest.walletsPubKeys[trader] = token
        print(trader, " - ", token)
    tradersBTCBal['c_ord_tt6'] = GetAccBalance(
        market='!', trader='c_ord_tt6', asset="BTC")
    print(tradersBTCBal['c_ord_tt6'])
    conftest.walletsPubKeys['c_ord_tt7'] = binascii.b2a_hex(os.urandom(64))


def test_CancelGTCOrder(Limit_Order_Submit, CheckOrderOnStream,
                        Cancel_Order, Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='c_ord_tt6',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt6',
                               size=19,
                               price=25, status=vega_pb2.Order.Status.Active,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTC,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt6', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Cancelled'


def test_CancelGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                        Cancel_Order, Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=40, side='Sell',
                                   trader='c_ord_tt6',
                                   tforce=vega_pb2.Order.TimeInForce.GTT,
                                   expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt6',
                               size=10,
                               price=40, status=vega_pb2.Order.Status.Active,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTT,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    time.sleep(2)
    Cancel_Order(market=MarketID, trader='c_ord_tt6', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Cancelled'


def test_CancelCancelledOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Cancel_Order, Get_Order_ById,
                              Exception_Order_Cancellation):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=40, side='Sell',
                                   trader='c_ord_tt6',
                                   tforce=vega_pb2.Order.TimeInForce.GTT,
                                   expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt6',
                               size=10,
                               price=40, status=vega_pb2.Order.Status.Active,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTT,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    time.sleep(2)
    Cancel_Order(market=MarketID, trader='c_ord_tt6', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Cancelled'
    time.sleep(2)
    Cancel_Order(market=MarketID, trader='c_ord_tt6', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Cancelled'


def test_CancelPartiallyFilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                       Market_Order_Submit, Cancel_Order,
                                       Get_Order_ById):
    Limit_Order_Submit(market=MarketID, size=5, price=41,
                       side='Sell',
                       trader='c_ord_tt3',
                       tforce=vega_pb2.Order.TimeInForce.GTC)

    ord_ref = Market_Order_Submit(market=MarketID, size=80,
                                  side='Buy', trader='c_ord_tt4',
                                  tforce=vega_pb2.Order.TimeInForce.IOC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt4',
                               ordRef=ord_ref, size=80,
                               status=vega_pb2.Order.Status.PartiallyFilled,
                               tforce=vega_pb2.Order.TimeInForce.IOC,
                               ordtype=vega_pb2.Order.Type.MARKET)
    time.sleep(2)
    Cancel_Order(market=MarketID, trader='c_ord_tt4', orderId=ordId)
    time.sleep(1)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'PartiallyFilled'


def test_CancelPartiallyFilledGTCOrder(Limit_Order_Submit, CheckOrderOnStream,
                                       Cancel_Order, Market_Order_Submit,
                                       Get_Order_ById):
    ord_ref = Limit_Order_Submit(market=MarketID, size=50,
                                 price=25, side='Buy',
                                 trader='c_ord_tt1',
                                 tforce=vega_pb2.Order.TimeInForce.GTC)
    Market_Order_Submit(market=MarketID, size=20, side='Sell',
                        trader='c_ord_tt2',
                        tforce=vega_pb2.Order.TimeInForce.IOC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=50,
                               price=25,
                               status=vega_pb2.Order.Status.Active,
                               ordRef=ord_ref,
                               tforce=vega_pb2.Order.TimeInForce.GTC,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Cancelled'


def test_CancelFilledGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Cancel_Order, Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10, price=40,
                                   side='Buy',
                                   trader='c_ord_tt4',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    assert CheckOrderOnStream(market=MarketID, trader='c_ord_tt4', size=10,
                              price=40,
                              status=vega_pb2.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None
    Limit_Order_Submit(market=MarketID, size=10, price=40, side='Sell',
                       trader='c_ord_tt5',
                       tforce=vega_pb2.Order.TimeInForce.GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt4',
                               size=10,
                               price=40, status=vega_pb2.Order.Status.Filled,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTC,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Filled'


def test_CancelFilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Cancel_Order, Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=41,
                                   side='Buy',
                                   trader='c_ord_tt4',
                                   tforce=vega_pb2.Order.TimeInForce.GTT,
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='c_ord_tt4',
                              size=10,
                              price=41, status=vega_pb2.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTT,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None
    Limit_Order_Submit(market=MarketID, size=10, price=41, side='Sell',
                       trader='c_ord_tt5',
                       tforce=vega_pb2.Order.TimeInForce.GTT,
                       expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt4',
                               size=10,
                               price=41, status=vega_pb2.Order.Status.Filled,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTT,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Filled'


def test_CancelFilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Market_Order_Submit,
                              Cancel_Order, Get_Order_ById):
    Limit_Order_Submit(market=MarketID, size=5,
                       price=41,
                       side='Sell',
                       trader='c_ord_tt3',
                       tforce=vega_pb2.Order.TimeInForce.GTC)

    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=5,
                                  side='Buy',
                                  trader='c_ord_tt4',
                                  tforce=vega_pb2.Order.TimeInForce.IOC)
    ordId = CheckOrderOnStream(market=MarketID,
                               trader='c_ord_tt4',
                               ordRef=ord_ref,
                               size=5,
                               status=vega_pb2.Order.Status.Filled,
                               tforce=vega_pb2.Order.TimeInForce.IOC,
                               ordtype=vega_pb2.Order.Type.MARKET)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Filled'


def test_CancelFilledFOKOrder(Market_Order_Submit, Limit_Order_Submit,
                              CheckOrderOnStream,
                              Cancel_Order, Get_Order_ById):
    Limit_Order_Submit(market=MarketID, size=15, price=42,
                       side='Buy',
                       trader='c_ord_tt4',
                       tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_ref = Market_Order_Submit(market=MarketID, size=15,
                                  side='Sell', trader='c_ord_tt5',
                                  tforce=vega_pb2.Order.TimeInForce.FOK)
    ordId = CheckOrderOnStream(market=MarketID,
                               trader='c_ord_tt5',
                               ordRef=ord_ref,
                               size=15,
                               status=vega_pb2.Order.Status.Filled,
                               tforce=vega_pb2.Order.TimeInForce.FOK,
                               ordtype=vega_pb2.Order.Type.MARKET)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Filled'


def test_CancelStoppedIOC(CheckOrderOnStream, Market_Order_Submit,
                          Cancel_Order, Get_Order_ById):
    ord_ref = Market_Order_Submit(market=MarketID, size=100,
                                  side='Buy',
                                  trader='c_ord_tt1',
                                  tforce=vega_pb2.Order.TimeInForce.IOC)
    ordId = CheckOrderOnStream(market=MarketID,
                               trader='c_ord_tt1',
                               ordRef=ord_ref,
                               size=100,
                               status=vega_pb2.Order.Status.Stopped,
                               tforce=vega_pb2.Order.TimeInForce.IOC,
                               ordtype=vega_pb2.Order.Type.MARKET)
    time.sleep(2)
    Cancel_Order(market=MarketID, trader='c_ord_tt1',
                 orderId=ordId)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Stopped'


def test_CancelExpiredGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                               Cancel_Order,
                               Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=300, price=40,
                                   side='Sell',
                                   trader='c_ord_tt1',
                                   tforce=vega_pb2.Order.TimeInForce.GTT,
                                   expireInSecs=4)
    time.sleep(3)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=300,
                               price=40,
                               status=vega_pb2.Order.Status.Expired,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTT,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Expired'


def test_CancelInvalidOrderId(Cancel_Order,
                              Get_Order_ById):
    Cancel_Order(market=MarketID,
                 trader='c_ord_tt5',
                 orderId="V1234001877-0000000118")
    time.sleep(3)
    response = Get_Order_ById("V1234001877-0000000118")
    assert 'order not found' in str(response)


def test_CancelAllParamsInvalid(Cancel_Order, Get_Order_ById):
    Cancel_Order(market=conftest.stringRand(10),
                 trader='c_ord_tt7',
                 orderId="V1234001877-0000000118",
                 )
    time.sleep(3)
    response = Get_Order_ById("V1234001877-0000000118")
    assert 'order not found' in str(response)


@pytest.mark.skip(reason="PrepareCancelOrder rewrite")
def test_CancelInvalidPubKey(Cancel_Order, Limit_Order_Submit,
                             CheckOrderOnStream, Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='c_ord_tt1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status=vega_pb2.Order.Status.Active,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTC,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(2)
    # Exception_Order_Cancellation(market=MarketID,
    #                              trader='not_there',
    #                              orderId=ordId,
    #                              errMsg="cancel order failure")
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Expired'


def test_CancelIncorrectMarketId(Limit_Order_Submit,
                                 CheckOrderOnStream,
                                 Cancel_Order, Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='c_ord_tt1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status=vega_pb2.Order.Status.Active,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTC,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID_1, trader='c_ord_tt1', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Active'


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1611")
def test_CancelIncorrectPartyId(Limit_Order_Submit,
                                CheckOrderOnStream,
                                Cancel_Order, Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='c_ord_tt1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status=vega_pb2.Order.Status.Active,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTC,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt2', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Active'


@pytest.mark.skip(reason="PrepareCancelOrder")
def test_CancelNonExistPartyId(Limit_Order_Submit,
                               CheckOrderOnStream,
                               Exception_Order_Cancellation):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='c_ord_tt1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status=vega_pb2.Order.Status.Active,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTC,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    Exception_Order_Cancellation(market=MarketID,
                                 trader='anon',
                                 orderId=ordId, errMsg="cancel order failure")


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


def test_CancelNoPubKey(Limit_Order_Submit,
                        CheckOrderOnStream,
                        Exception_Order_Cancellation):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='c_ord_tt1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status=vega_pb2.Order.Status.Active,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTC,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    Exception_Order_Cancellation(market=MarketID,
                                 trader=None,
                                 orderId=ordId, errMsg="cancel order failure")


def test_CancelEmptyMarket(Limit_Order_Submit,
                           CheckOrderOnStream,
                           Exception_Order_Cancellation):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='c_ord_tt1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status=vega_pb2.Order.Status.Active,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTC,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    Exception_Order_Cancellation(market=None,
                                 trader='c_ord_tt1',
                                 orderId=ordId, errMsg="cancel order failure")


def test_CancelNoOrderId(Limit_Order_Submit,
                         CheckOrderOnStream,
                         Exception_Order_Cancellation):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='c_ord_tt1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status=vega_pb2.Order.Status.Active,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTC,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    Exception_Order_Cancellation(market=MarketID,
                                 trader='c_ord_tt1',
                                 orderId=None, errMsg="cancel order failure")


@pytest.mark.skip(reason="removed from PrepareCancelOrder")
def test_CancelOrderIdOverflow(Limit_Order_Submit,
                               CheckOrderOnStream,
                               Cancel_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='c_ord_tt1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status=vega_pb2.Order.Status.Active,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTC,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt2',
                 orderId=conftest.stringRand(100000))
    time.sleep(3)
    # response = Get_Order_ById(ordId)
    # assert response.get('status') == 'Active'


def test_CancelNewPubKey(Limit_Order_Submit,
                         CheckOrderOnStream,
                         Exception_Order_Cancellation,
                         GenNewKeyAddFunds):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='c_ord_tt1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status=vega_pb2.Order.Status.Active,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTC,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    GenNewKeyAddFunds('c_ord_tt1', 1000000)
    Exception_Order_Cancellation(market=None,
                                 trader='c_ord_tt1',
                                 orderId=ordId, errMsg="cancel order failure")

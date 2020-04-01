import os
import sys
import pytest
import time
import conftest

sys.path.append(os.path.abspath('grpc'))
sys.path.append(os.path.abspath('grpc/generated'))
import vega_pb2
from trading_pb2 import NotifyTraderAccountRequest

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'
MarketID_1 = 'LBXRA65PN4FN5HBWRI2YBCOYDG2PBGYU'


@pytest.fixture(scope='function', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd, wallet_create_auth,
                                traders=['c_ord_tt1', 'c_ord_tt2', 'c_ord_tt3',
                                         'c_ord_tt4', 'c_ord_tt5']):
    for trader in traders:
        token = wallet_create_auth(trader, conftest.good_pass)
        req = NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(traderID=token, amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert str(response).rstrip('\n') == "submitted: true"
        conftest.tradersTokenDict[trader] = token

@pytest.mark.xfail(reason="Issue #813")
def test_CancelGTCOrder(Limit_Order_Submit, CheckOrderOnStream,
                        Cancel_Order, Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='c_ord_tt1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25, status=vega_pb2.Order.Status.Active,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTC,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(1)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Cancelled'


@pytest.mark.xfail(reason="Issue #813")
def test_CancelGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                        Cancel_Order, Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=40, side='Sell',
                                   trader='c_ord_tt2',
                                   tforce=vega_pb2.Order.TimeInForce.GTT,
                                   expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt2',
                               size=10,
                               price=40, status=vega_pb2.Order.Status.Active,
                               ordRef=ord_ref_1,
                               tforce=vega_pb2.Order.TimeInForce.GTT,
                               ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt2', orderId=ordId)
    time.sleep(1)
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
    time.sleep(1)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Active'


def test_CancelFilledGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Exception_Order_Cancellation, Get_Order_ById):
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
    Exception_Order_Cancellation(market=MarketID, trader='c_ord_tt5',
                                 orderId=ordId,
                                 errMsg="cancel order failure")
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Filled'


def test_CancelFilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Exception_Order_Cancellation, Get_Order_ById):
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
    Exception_Order_Cancellation(market=MarketID, trader='c_ord_tt5',
                                 orderId=ordId, errMsg="cancel order failure")
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Filled'


def test_CancelFilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Market_Order_Submit,
                              Exception_Order_Cancellation, Get_Order_ById):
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
    Exception_Order_Cancellation(market=MarketID, trader='c_ord_tt4',
                                 orderId=ordId, errMsg="cancel order failure")
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Filled'


def test_CancelFilledFOKOrder(Market_Order_Submit, Limit_Order_Submit,
                              CheckOrderOnStream,
                              Exception_Order_Cancellation, Get_Order_ById):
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
    Exception_Order_Cancellation(market=MarketID, trader='c_ord_tt5',
                                 orderId=ordId, errMsg="cancel order failure")
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Filled'


@pytest.mark.xfail(reason="Issue #814")
def test_CancelExpiredGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                               Exception_Order_Cancellation,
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
    Exception_Order_Cancellation(market=MarketID, trader='c_ord_tt1',
                                 orderId=ordId, errMsg="cancel order failure")
    # Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    response = Get_Order_ById(ordId)
    assert response.get('status') == 'Expired'


def test_CancelInvalidOrderId(Exception_Order_Cancellation):
    Exception_Order_Cancellation(market=MarketID,
                                 trader='c_ord_tt5',
                                 orderId="V1234001877-0000000118",
                                 errMsg="cancel order failure")


def test_CancelInvalidPubKey(Exception_Order_Cancellation):
    Exception_Order_Cancellation(market=MarketID,
                                 trader='not_there',
                                 orderId="V1234001877-0000000118",
                                 errMsg="cancel order failure")


def test_CancelInvalidMarketId(Limit_Order_Submit,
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
    Exception_Order_Cancellation(market=MarketID_1,
                                 trader='c_ord_tt1',
                                 orderId=ordId, errMsg="cancel order failure")


def test_CancelIncorrectPartyId(Limit_Order_Submit,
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
                                 trader='c_ord_tt2',
                                 orderId=ordId, errMsg="cancel order failure")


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
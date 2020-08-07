import time
import pytest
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
User can submit a GTC order.
Order status is set to Active.
'''


def test_ActiveGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='test_trader_2',
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_2',
                              size=21,
                              price=22,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    conftest.orders['test_trader_2'].append(ord_ref_1)
    time.sleep(4)
    # uncomment when mark price bug fixed
    AssertMarkPrice(MarketID, '1410000')


'''
User submits a GTC order where size and price
are too big causing Margin Check Failure.
Order status is set to Rejected.
'''


def test_RejectedGTC_MarginCheckFail(CheckOrderOnStream,
                                     Limit_Order_Submit):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=500000000000,
                                   price=220000, side='Buy',
                                   trader='test_trader_2',
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_2',
                              size=500000000000,
                              price=220000,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              reason='MarginCheckFailed'
                              ) is not None
    conftest.orders['test_trader_2'].append(ord_ref_1)


'''
Submit GTC order which gets Filled
by another order. markPrice is updated.
'''


def test_FilledGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='test_trader_5',
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_5', size=19,
                              price=25,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=MarketID, size=19, price=25, side='Sell',
                       trader='test_trader_6',
                       tforce='GTC')
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_5',
                              size=19,
                              price=25,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    time.sleep(2)
    AssertMarkPrice(MarketID, '25')


'''
Submits a GTC order which get PartiallyFilled(Active).
markPrice is being updated.
'''


def test_PartiallyFilledGTC(CheckOrderOnStream, Limit_Order_Submit,
                            AssertMarkPrice):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=30, price=33,
                                   side='Buy',
                                   trader='test_trader_5',
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_5',
                              size=30,
                              price=33,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=MarketID, size=20, price=33,
                       side='Sell',
                       trader='test_trader_6',
                       tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_5',
                              size=30,
                              price=33,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    time.sleep(2)
    AssertMarkPrice(MarketID, '33')


'''
Submit GTT order which gets Filled
by another order. markPrice is updated.
'''


def test_FilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=50, price=38,
                                   side='Buy',
                                   trader='test_trader_3',
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_3',
                              size=50,
                              price=38,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    oref = Limit_Order_Submit(market=MarketID, size=50, price=38, side='Sell',
                              trader='test_trader_4',
                              tforce='GTT',
                              expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_3',
                              size=50,
                              price=38,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    conftest.orders['test_trader_4'].append(oref)
    time.sleep(2)
    # ucomment when mark price bug fixed
    AssertMarkPrice(MarketID, '38')


'''
Submit GTT order which Expires without
being Filled. markPrice is not updated.
'''


def test_ExpiredGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                         AssertMarkPrice, Get_Order_ById, Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=300, price=40,
                                   side='Sell',
                                   trader='test_trader_5',
                                   tforce='GTT',
                                   expireInSecs=4)
    time.sleep(3)
    ord_id = CheckOrderOnStream(market=MarketID, trader='test_trader_5',
                                size=300,
                                price=40,
                                status='Expired',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    AssertMarkPrice(MarketID, '38')
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='test_trader_5',
                 size='300',
                 price='40',
                 remaining='300',
                 tif='GTT',
                 status='Expired',
                 side='Sell',
                 kind='Limit')


'''
Submit GTT order which gets Partially Filled
by another order. markPrice is updated.
'''


def test_PartiallyFilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                                 AssertMarkPrice, Get_Order_ById,
                                 Verify_Order, CheckTradeByOrderId):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=50, price=20,
                                   side='Buy',
                                   trader='test_trader_3',
                                   tforce='GTT',
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=MarketID, trader='test_trader_3',
                                size=50,
                                price=20,
                                status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    assert ord_id is not None
    oref = Limit_Order_Submit(market=MarketID, size=50, price=20, side='Sell',
                              trader='test_trader_4',
                              tforce='GTT',
                              expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_3',
                              size=50,
                              price=20,
                              status='Active',
                              remaining=31,
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    conftest.orders['test_trader_4'].append(oref)
    time.sleep(2)
    AssertMarkPrice(MarketID, '20')
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='test_trader_3',
                 size='50',
                 price='20',
                 remaining='31',
                 tif='GTT',
                 status='Active',
                 side='Buy',
                 kind='Limit')
    CheckTradeByOrderId(
        direction='buy',
        orderId=ord_id,
        buyer='test_trader_3',
        seller='test_trader_4',
        price='20',
        size='19'
    )


'''
Submit GTT order which gets Partially Filled
and then Expires. markPrice is updated.
'''


def test_ExpirePartiallyFilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                                       AssertMarkPrice, Get_Order_ById,
                                       Verify_Order, CheckTradeByOrderId):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=70, price=25,
                                   side='Buy',
                                   trader='test_trader_3',
                                   tforce='GTT',
                                   expireInSecs=5)
    ord_id = CheckOrderOnStream(market=MarketID, trader='test_trader_3',
                                size=70,
                                price=25,
                                status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    assert ord_id is not None
    oref = Limit_Order_Submit(market=MarketID, size=50, price=25, side='Sell',
                              trader='test_trader_4',
                              tforce='GTT',
                              expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_3',
                              size=70,
                              price=25,
                              status='Active',
                              remaining=20,
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    conftest.orders['test_trader_4'].append(oref)
    time.sleep(5)
    AssertMarkPrice(MarketID, '25')
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='test_trader_3',
                 size='70',
                 price='25',
                 remaining='20',
                 tif='GTT',
                 status='Expired',
                 side='Buy',
                 kind='Limit')
    CheckTradeByOrderId(
        direction='buy',
        orderId=ord_id,
        buyer='test_trader_3',
        seller='test_trader_4',
        price='25',
        size='50'
    )


'''
User can submit a FOK Limit order.
Order status is set to Filled.
'''


def test_FilledFOKOrder(CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=1,
                                   price=75, side='Buy',
                                   trader='test_trader_5',
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_5', size=1,
                              price=75,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=1,
                                   price=75,
                                   side='Sell',
                                   trader='test_trader_2',
                                   tforce='FOK')
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_2',
                              size=1,
                              price=75,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='FOK',
                              ordtype='Limit') is not None
    conftest.orders['test_trader_2'].append(ord_ref_1)
    time.sleep(4)
    AssertMarkPrice(MarketID, '75')


'''
User can submit a IOC Limit order.
Order status is set to Filled.
'''


def test_FilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=1,
                                   price=77, side='Buy',
                                   trader='test_trader_5',
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_5', size=1,
                              price=77,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=1,
                                   price=77,
                                   side='Sell',
                                   trader='test_trader_2',
                                   tforce='IOC')
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_2',
                              size=1,
                              price=77,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='IOC',
                              ordtype='Limit') is not None
    conftest.orders['test_trader_2'].append(ord_ref_1)
    time.sleep(4)
    AssertMarkPrice(MarketID, '77')


'''
Submit IOC Limit order which can be only Partially Filled
by another order. IOC order is Stopped.
'''


def test_PartiallyFilled_IOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                  AssertMarkPrice, Get_Order_ById,
                                  Verify_Order, CheckTradeByOrderId):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=5, price=78,
                                   side='Buy',
                                   trader='test_trader_3',
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=MarketID, trader='test_trader_3',
                                size=5,
                                price=78,
                                status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    assert ord_id is not None
    oref = Limit_Order_Submit(market=MarketID, size=8, price=78, side='Sell',
                              trader='test_trader_4',
                              tforce='IOC')
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='test_trader_4',
                                size=8,
                                price=78,
                                status='PartiallyFilled',
                                remaining=3,
                                ordRef=oref,
                                tforce='IOC',
                                ordtype='Limit')
    assert ord_id is not None
    conftest.orders['test_trader_4'].append(oref)
    time.sleep(2)
    AssertMarkPrice(MarketID, '78')
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='test_trader_4',
                 size='8',
                 price='78',
                 remaining='3',
                 tif='IOC',
                 status='PartiallyFilled',
                 side='Sell',
                 kind='Limit')


'''
User submits a GTT order where size and price
are too big causing Margin Check Failure.
Order status is set to Rejected.
'''


def test_RejectedGTT_MarginCheckFail(CheckOrderOnStream,
                                     Limit_Order_Submit):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=500000000000,
                                   price=220000, side='Buy',
                                   trader='test_trader_2',
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_2',
                              size=500000000000,
                              price=220000,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              reason='MarginCheckFailed'
                              ) is not None

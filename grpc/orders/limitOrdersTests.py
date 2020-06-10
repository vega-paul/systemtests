import time
import pytest
import conftest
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

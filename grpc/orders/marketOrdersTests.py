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


'''
User submits FOK Market order which is not matched
immediately. Order is Stopped.
'''


def test_StoppedFOK_NonMatch(Market_Order_Submit, CheckOrderOnStream):
    ord_ref = Market_Order_Submit(market=MarketID, size=50,
                                  side='Buy',
                                  trader='george',
                                  tforce='FOK')
    assert CheckOrderOnStream(market=MarketID,
                              trader='george',
                              ordRef=ord_ref,
                              size=50,
                              status='Stopped',
                              tforce='FOK',
                              ordtype='Market') is not None


'''
User submits FOK Market order which is too big in size.
Margin check fails and order is Rejected.
'''


def test_RejectedFOK_MarginCheckFail(Market_Order_Submit, CheckOrderOnStream):
    ord_ref = Market_Order_Submit(market=MarketID, size=2500000000,
                                  side='Buy',
                                  trader='george',
                                  tforce='FOK')
    assert CheckOrderOnStream(market=MarketID,
                              trader='george',
                              ordRef=ord_ref,
                              size=2500000000,
                              status='Rejected',
                              tforce='FOK',
                              ordtype='Market',
                              reason='MarginCheckFailed'
                              ) is not None


'''
User submits FOK Market order which is matched
immediately. Order is Filled.
'''


def test_FilledFOKOrder(Market_Order_Submit, Limit_Order_Submit,
                        CheckOrderOnStream,
                        CheckMarginLevels,
                        CheckTransfers,
                        AssertMarkPrice):
    Limit_Order_Submit(market=MarketID, size=5,
                       price=100,
                       side='Buy',
                       trader='test_trader_5',
                       tforce='GTC')
    time.sleep(2)
    CheckMarginLevels(MarketID,
                      conftest.walletsPubKeys['test_trader_5'],
                      asset='VUSD',
                      initMargin='445237')
    ord_ref = Market_Order_Submit(market=MarketID, size=5,
                                  side='Sell',
                                  trader='george',
                                  tforce='FOK')
    assert CheckOrderOnStream(market=MarketID,
                              trader='george',
                              ordRef=ord_ref,
                              size=5,
                              status='Filled',
                              tforce='FOK',
                              ordtype='Market') is not None
    conftest.orders['george'].append(ord_ref)

    # CheckTransfers()
    time.sleep(2)
    AssertMarkPrice(MarketID, '100')
    CheckMarginLevels(MarketID,
                      conftest.walletsPubKeys['george'],
                      asset='VUSD',
                      initMargin='33')


'''
User submits FOK Market order which is matched
partially by another order. Order is Partially Filled.
'''


def test_StoppedFOK_MatchPartially(Market_Order_Submit, Limit_Order_Submit,
                                   CheckOrderOnStream, AssertMarkPrice):
    Limit_Order_Submit(market=MarketID, size=15,
                       price=11,
                       side='Buy',
                       trader='test_trader_5',
                       tforce='GTC')
    ord_ref = Market_Order_Submit(market=MarketID, size=800,
                                  side='Sell',
                                  trader='george',
                                  tforce='FOK')
    assert CheckOrderOnStream(market=MarketID,
                              trader='george',
                              ordRef=ord_ref,
                              size=800,
                              status='Stopped',
                              tforce='FOK',
                              ordtype='Market') is not None
    AssertMarkPrice(MarketID, '100')


'''
User submits IOC Market order which is not matched
by another order. Order is Stopped.
'''


def test_StoppedIOC_NonMatch(CheckOrderOnStream,
                             Market_Order_Submit,
                             AssertMarkPrice):
    ord_ref = Market_Order_Submit(market=MarketID, size=100,
                                  side='Buy',
                                  trader='test_trader_1',
                                  tforce='IOC')
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_1',
                              ordRef=ord_ref,
                              size=100,
                              status='Stopped',
                              tforce='IOC',
                              ordtype='Market') is not None
    conftest.orders['test_trader_1'].append(ord_ref)
    AssertMarkPrice(MarketID, '100')


'''
User submits IOC Market order which is partially matched
by another order. Order is Partially matched.
'''


def test_StoppedIOC_PartialMatch(CheckOrderOnStream, Market_Order_Submit,
                                 AssertMarkPrice):
    ord_ref = Market_Order_Submit(market=MarketID, size=100,
                                  side='Buy',
                                  trader='test_trader_1',
                                  tforce='IOC')
    Market_Order_Submit(market=MarketID, size=14,
                        side='Sell',
                        trader='george',
                        tforce='FOK')

    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_1',
                              ordRef=ord_ref,
                              size=100,
                              status='Stopped',
                              tforce='IOC',
                              ordtype='Market') is not None
    conftest.orders['test_trader_1'].append(ord_ref)
    # AssertMarkPrice(MarketID, '100')


'''
User submits IOC Market order which is Rejected
as it fails Margin check.
'''


def test_RejectedIOC_MarginCheckFail(CheckOrderOnStream,
                                     Market_Order_Submit,
                                     AssertMarkPrice):
    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=100000000000,
                                  side='Buy',
                                  trader='test_trader_1',
                                  tforce='IOC')
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_1',
                              ordRef=ord_ref, size=100000000000,
                              status='Rejected',
                              tforce='IOC',
                              ordtype='Market',
                              reason='MarginCheckFailed'
                              ) is not None
    conftest.orders['test_trader_1'].append(ord_ref)
    AssertMarkPrice(MarketID, '11')


'''
User submits IOC Market order which is matched
immediately. Order is immediately Filled.
'''


def test_FilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                        Market_Order_Submit, AssertMarkPrice):
    Limit_Order_Submit(market=MarketID, size=5,
                       price=15,
                       side='Buy',
                       trader='test_trader_5',
                       tforce='GTC')

    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=5,
                                  side='Sell',
                                  trader='george',
                                  tforce='IOC')
    assert CheckOrderOnStream(market=MarketID,
                              trader='george',
                              status='Filled',
                              tforce='IOC',
                              ordtype='Market',
                              ordRef=ord_ref, size=5) is not None
    time.sleep(2)
    AssertMarkPrice(MarketID, '15')


# def test_PartiallyFilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
#                                  Market_Order_Submit, AssertMarkPrice):
#     Limit_Order_Submit(market=MarketID, size=5, price=21,
#                        side='Buy',
#                        trader='test_trader_5',
#                        tforce='GTC')
#
#     ord_ref = Market_Order_Submit(market=MarketID,
#                                   size=15,
#                                   side='Sell',
#                                   trader='george',
#                                   tforce='IOC')
#     assert CheckOrderOnStream(market=MarketID, trader='george',
#                               status='PartiallyFilled',
#                               tforce='IOC',
#                               ordtype='Market',
#                               ordRef=ord_ref, size=15) is not None
#     time.sleep(5)
#     AssertMarkPrice(MarketID, '21')

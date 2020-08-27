import time
import pytest
from grpcTesting import conftest
from proto.api import trading as trd

vt_req = trd.VegaTimeResponse()

# return orders_sub_req
MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'
# traders = [traders[0], traders[1], traders[2], traders[3],
#            traders[4], traders[5], traders[6],
#            traders[7]]


traders = []
for n in range(8):
    traders.append(conftest.stringRand(10))


def pytest_namespace():
    return {'VUSD_ID': None}


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                DepositAsset,
                                FindAssetId):
    pytest.VUSD_ID = FindAssetId('VUSD')
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.VUSD_ID,
                     amount=10000000)
        conftest.orders[trader] = []
        print(trader, " - ", pubKey)


@pytest.mark.must_pass_dev
def test_StoppedFOK_NonMatch(Market_Order_Submit, CheckOrderOnStream):
    """
    User submits FOK Market order which is not matched
    immediately. Order is Stopped.
    """
    ord_ref = Market_Order_Submit(market=MarketID, size=50,
                                  side='Buy',
                                  trader=traders[0],
                                  tforce='FOK')
    assert CheckOrderOnStream(market=MarketID,
                              trader=traders[0],
                              ordRef=ord_ref,
                              size=50,
                              status='Stopped',
                              tforce='FOK',
                              ordtype='Market') is not None


@pytest.mark.must_pass_dev
def test_RejectedFOK_MarginCheckFail(Market_Order_Submit, CheckOrderOnStream):
    """
    User submits FOK Market order which is too big in size.
    Margin check fails and order is Rejected.
    """
    ord_ref = Market_Order_Submit(market=MarketID, size=2500000000,
                                  side='Buy',
                                  trader=traders[0],
                                  tforce='FOK')
    assert CheckOrderOnStream(market=MarketID,
                              trader=traders[0],
                              ordRef=ord_ref,
                              size=2500000000,
                              status='Rejected',
                              tforce='FOK',
                              ordtype='Market',
                              reason='MarginCheckFailed'
                              ) is not None


# @pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1881")
@pytest.mark.must_pass_dev
def test_FilledFOKOrder(Market_Order_Submit, Limit_Order_Submit,
                        CheckOrderOnStream,
                        CheckMarginLevels,
                        AssertMarkPrice):
    """
    User submits FOK Market order which is matched
    immediately. Order is Filled.
    """
    Limit_Order_Submit(market=MarketID, size=5,
                       price=100,
                       side='Buy',
                       trader=traders[5],
                       tforce='GTC')
    time.sleep(2)
    CheckMarginLevels(MarketID,
                      conftest.walletsPubKeys[traders[5]],
                      asset=pytest.VUSD_ID,
                      initMargin='445237')
    ord_ref = Market_Order_Submit(market=MarketID, size=5,
                                  side='Sell',
                                  trader=traders[0],
                                  tforce='FOK')
    assert CheckOrderOnStream(market=MarketID,
                              trader=traders[0],
                              ordRef=ord_ref,
                              size=5,
                              status='Filled',
                              tforce='FOK',
                              ordtype='Market') is not None
    conftest.orders[traders[0]].append(ord_ref)

    # CheckTransfers()
    time.sleep(2)
    AssertMarkPrice(MarketID, '100')
    CheckMarginLevels(MarketID,
                      conftest.walletsPubKeys[traders[0]],
                      asset=pytest.VUSD_ID,
                      initMargin='33')


@pytest.mark.must_pass_dev
def test_StoppedFOK_MatchPartially(Market_Order_Submit, Limit_Order_Submit,
                                   CheckOrderOnStream, AssertMarkPrice):
    """
    User submits FOK Market order which is matched
    partially by another order. Order is Partially Filled.
    """
    Limit_Order_Submit(market=MarketID, size=15,
                       price=11,
                       side='Buy',
                       trader=traders[5],
                       tforce='GTC')
    ord_ref = Market_Order_Submit(market=MarketID, size=800,
                                  side='Sell',
                                  trader=traders[0],
                                  tforce='FOK')
    assert CheckOrderOnStream(market=MarketID,
                              trader=traders[0],
                              ordRef=ord_ref,
                              size=800,
                              status='Stopped',
                              tforce='FOK',
                              ordtype='Market') is not None
    AssertMarkPrice(MarketID, '100')


@pytest.mark.must_pass_dev
def test_StoppedIOC_NonMatch(CheckOrderOnStream,
                             Market_Order_Submit,
                             AssertMarkPrice):
    """
    User submits IOC Market order which is not matched
    by another order. Order is Stopped.
    """
    ord_ref = Market_Order_Submit(market=MarketID, size=100,
                                  side='Buy',
                                  trader=traders[1],
                                  tforce='IOC')
    assert CheckOrderOnStream(market=MarketID,
                              trader=traders[1],
                              ordRef=ord_ref,
                              size=100,
                              status='Stopped',
                              tforce='IOC',
                              ordtype='Market') is not None
    conftest.orders[traders[1]].append(ord_ref)
    AssertMarkPrice(MarketID, '100')


@pytest.mark.must_pass_dev
def test_StoppedIOC_PartialMatch(CheckOrderOnStream, Market_Order_Submit,
                                 AssertMarkPrice):
    """
    User submits IOC Market order which is partially matched
    by another order. Order is Partially matched.
    """
    ord_ref = Market_Order_Submit(market=MarketID, size=100,
                                  side='Buy',
                                  trader=traders[1],
                                  tforce='IOC')
    Market_Order_Submit(market=MarketID, size=14,
                        side='Sell',
                        trader=traders[0],
                        tforce='FOK')

    assert CheckOrderOnStream(market=MarketID,
                              trader=traders[1],
                              ordRef=ord_ref,
                              size=100,
                              status='Stopped',
                              tforce='IOC',
                              ordtype='Market') is not None
    conftest.orders[traders[1]].append(ord_ref)
    # AssertMarkPrice(MarketID, '100')


@pytest.mark.must_pass_dev
def test_RejectedIOC_MarginCheckFail(CheckOrderOnStream,
                                     Market_Order_Submit,
                                     AssertMarkPrice):
    """
    User submits IOC Market order which is Rejected
    as it fails Margin check.
    """
    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=100000000000,
                                  side='Buy',
                                  trader=traders[1],
                                  tforce='IOC')
    assert CheckOrderOnStream(market=MarketID,
                              trader=traders[1],
                              ordRef=ord_ref, size=100000000000,
                              status='Rejected',
                              tforce='IOC',
                              ordtype='Market',
                              reason='MarginCheckFailed'
                              ) is not None
    conftest.orders[traders[1]].append(ord_ref)
    AssertMarkPrice(MarketID, '11')


@pytest.mark.must_pass_dev
def test_FilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                        Market_Order_Submit, AssertMarkPrice):
    """
    User submits IOC Market order which is matched
    immediately. Order is immediately Filled.
    """
    Limit_Order_Submit(market=MarketID, size=5,
                       price=15,
                       side='Buy',
                       trader=traders[5],
                       tforce='GTC')

    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=5,
                                  side='Sell',
                                  trader=traders[0],
                                  tforce='IOC')
    assert CheckOrderOnStream(market=MarketID,
                              trader=traders[0],
                              status='Filled',
                              tforce='IOC',
                              ordtype='Market',
                              ordRef=ord_ref, size=5) is not None
    time.sleep(2)
    AssertMarkPrice(MarketID, '15')

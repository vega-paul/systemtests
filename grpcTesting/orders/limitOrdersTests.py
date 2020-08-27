import time
import pytest
from grpcTesting import conftest
from proto.api import trading as trd

vt_req = trd.VegaTimeResponse()

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'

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
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.VUSD_ID,
                     amount=10000000)
        conftest.orders[trader] = []
        print(trader, " - ", pubKey)


@pytest.mark.must_pass_dev
def test_ActiveGTCOrder(rp_logger, CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice, GetMarkPrice):
    """
    User can submit a GTC order.
    Order status is set to Active.
    """
    rp_logger.info("Step1. Get current markPrice")
    mprice = GetMarkPrice(MarketID)
    rp_logger.info("Step2. Submit Limit Order")
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader=traders[1],
                                   tforce='GTC')
    rp_logger.info("Step3. Check order received on stream")
    assert CheckOrderOnStream(market=MarketID,
                              trader=traders[1],
                              size=21,
                              price=22,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    conftest.orders[traders[1]].append(ord_ref_1)
    time.sleep(4)
    rp_logger.info("Step3. Check markPrice remains the same")
    AssertMarkPrice(MarketID, mprice)


def test_RejectedGTC_MarginCheckFail(CheckOrderOnStream,
                                     Limit_Order_Submit):
    """
    User submits a GTC order where size and price
    are too big causing Margin Check Failure.
    Order status is set to Rejected.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=500000000000,
                                   price=220000, side='Buy',
                                   trader=traders[1],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader=traders[1],
                              size=500000000000,
                              price=220000,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              reason='MarginCheckFailed'
                              ) is not None
    conftest.orders[traders[2]].append(ord_ref_1)


@pytest.mark.must_pass_dev
def test_FilledGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice):
    """
    Submit GTC order which gets Filled
    by another order. markPrice is updated.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader=traders[5],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader=traders[5], size=19,
                              price=25,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=MarketID, size=19, price=25, side='Sell',
                       trader=traders[6],
                       tforce='GTC')
    assert CheckOrderOnStream(market=MarketID,
                              trader=traders[5],
                              size=19,
                              price=25,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    time.sleep(2)
    AssertMarkPrice(MarketID, '25')


@pytest.mark.must_pass_dev
def test_PartiallyFilledGTC(CheckOrderOnStream, Limit_Order_Submit,
                            AssertMarkPrice):
    """
    Submits a GTC order which get PartiallyFilled(Active).
    markPrice is being updated.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=30, price=33,
                                   side='Buy',
                                   trader=traders[5],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader=traders[5],
                              size=30,
                              price=33,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=MarketID, size=20, price=33,
                       side='Sell',
                       trader=traders[6],
                       tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader=traders[5],
                              size=30,
                              price=33,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    time.sleep(2)
    AssertMarkPrice(MarketID, '33')


@pytest.mark.must_pass_dev
def test_FilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice):
    """
    Submit GTT order which gets Filled
    by another order. markPrice is updated.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=50, price=38,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader=traders[3],
                              size=50,
                              price=38,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    oref = Limit_Order_Submit(market=MarketID, size=50, price=38, side='Sell',
                              trader=traders[4],
                              tforce='GTT',
                              expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader=traders[3],
                              size=50,
                              price=38,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    conftest.orders[traders[4]].append(oref)
    time.sleep(2)
    # ucomment when mark price bug fixed
    AssertMarkPrice(MarketID, '38')


@pytest.mark.must_pass_dev
def test_ExpiredGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                         AssertMarkPrice, Get_Order_ById, Verify_Order):
    """
    Submit GTT order which Expires without
    being Filled. markPrice is not updated.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=300, price=40,
                                   side='Sell',
                                   trader=traders[5],
                                   tforce='GTT',
                                   expireInSecs=4)
    time.sleep(3)
    ord_id = CheckOrderOnStream(market=MarketID, trader=traders[5],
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
                 partyId=traders[5],
                 size='300',
                 price='40',
                 remaining='300',
                 tif='GTT',
                 status='Expired',
                 side='Sell',
                 kind='Limit')


@pytest.mark.must_pass_dev
def test_PartiallyFilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                                 AssertMarkPrice, Get_Order_ById,
                                 Verify_Order, CheckTradeByOrderId):
    """
    Submit GTT order which gets Partially Filled
    by another order. markPrice is updated.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=50, price=20,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTT',
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=MarketID, trader=traders[3],
                                size=50,
                                price=20,
                                status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    assert ord_id is not None
    oref = Limit_Order_Submit(market=MarketID, size=50, price=20, side='Sell',
                              trader=traders[4],
                              tforce='GTT',
                              expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID,
                              trader=traders[3],
                              size=50,
                              price=20,
                              status='Active',
                              remaining=31,
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    conftest.orders[traders[4]].append(oref)
    time.sleep(2)
    AssertMarkPrice(MarketID, '20')
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId=traders[3],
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
        buyer=traders[3],
        seller=traders[4],
        price='20',
        size='19'
    )


@pytest.mark.must_pass_dev
def test_ExpirePartiallyFilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                                       AssertMarkPrice, Get_Order_ById,
                                       Verify_Order, CheckTradeByOrderId):
    """
    Submit GTT order which gets Partially Filled
    and then Expires. markPrice is updated.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=70, price=25,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTT',
                                   expireInSecs=5)
    ord_id = CheckOrderOnStream(market=MarketID, trader=traders[3],
                                size=70,
                                price=25,
                                status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    assert ord_id is not None
    oref = Limit_Order_Submit(market=MarketID, size=50, price=25, side='Sell',
                              trader=traders[4],
                              tforce='GTT',
                              expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID,
                              trader=traders[3],
                              size=70,
                              price=25,
                              status='Active',
                              remaining=20,
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    conftest.orders[traders[4]].append(oref)
    time.sleep(5)
    AssertMarkPrice(MarketID, '25')
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId=traders[3],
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
        buyer=traders[3],
        seller=traders[4],
        price='25',
        size='50'
    )


def test_FilledFOKOrder(CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice):
    """
    User can submit a FOK Limit order.
    Order status is set to Filled.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=1,
                                   price=75, side='Buy',
                                   trader=traders[5],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader=traders[5], size=1,
                              price=75,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=1,
                                   price=75,
                                   side='Sell',
                                   trader=traders[2],
                                   tforce='FOK')
    assert CheckOrderOnStream(market=MarketID,
                              trader=traders[2],
                              size=1,
                              price=75,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='FOK',
                              ordtype='Limit') is not None
    conftest.orders[traders[2]].append(ord_ref_1)
    time.sleep(4)
    AssertMarkPrice(MarketID, '75')


def test_FilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice):
    """
    User can submit a IOC Limit order.
    Order status is set to Filled.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=1,
                                   price=77, side='Buy',
                                   trader=traders[5],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader=traders[5], size=1,
                              price=77,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=1,
                                   price=77,
                                   side='Sell',
                                   trader=traders[2],
                                   tforce='IOC')
    assert CheckOrderOnStream(market=MarketID,
                              trader=traders[2],
                              size=1,
                              price=77,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='IOC',
                              ordtype='Limit') is not None
    conftest.orders[traders[2]].append(ord_ref_1)
    time.sleep(4)
    AssertMarkPrice(MarketID, '77')


def test_PartiallyFilled_IOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                  AssertMarkPrice, Get_Order_ById,
                                  Verify_Order, CheckTradeByOrderId):
    """
    Submit IOC Limit order which can be only Partially Filled
    by another order. IOC order is Stopped.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=5, price=78,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=MarketID, trader=traders[3],
                                size=5,
                                price=78,
                                status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    assert ord_id is not None
    oref = Limit_Order_Submit(market=MarketID, size=8, price=78, side='Sell',
                              trader=traders[4],
                              tforce='IOC')
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader=traders[4],
                                size=8,
                                price=78,
                                status='PartiallyFilled',
                                remaining=3,
                                ordRef=oref,
                                tforce='IOC',
                                ordtype='Limit')
    assert ord_id is not None
    conftest.orders[traders[4]].append(oref)
    time.sleep(2)
    AssertMarkPrice(MarketID, '78')
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId=traders[4],
                 size='8',
                 price='78',
                 remaining='3',
                 tif='IOC',
                 status='PartiallyFilled',
                 side='Sell',
                 kind='Limit')


def test_RejectedGTT_MarginCheckFail(CheckOrderOnStream,
                                     Limit_Order_Submit):
    """
    User submits a GTT order where size and price
    are too big causing Margin Check Failure.
    Order status is set to Rejected.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=500000000000,
                                   price=220000, side='Buy',
                                   trader=traders[2],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader=traders[2],
                              size=500000000000,
                              price=220000,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              reason='MarginCheckFailed'
                              ) is not None


@pytest.mark.skip(reason="need market to propose the high fees")
def test_RejectedGTT_InsufficientFees(CheckOrderOnStream, DepositAsset,
                                      GetPartyAccountBal,
                                      wallet_create_auth,
                                      GetMarkPrice, Limit_Order_Submit):
    """
    User submits a GTT order but doesn't have
    sufficient funds for the fees.
    Order status is set to Rejected.
    """

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    print(pubKey)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=10000000)
    bal = GetPartyAccountBal(
        ruser, 'General', pytest.VUSD_ID)
    print(bal)
    mprice = GetMarkPrice(MarketID)
    print(mprice)
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=120,
                                   price=100, side='Buy',
                                   trader=ruser,
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader=ruser,
                              size=120,
                              price=100,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit'
                              ) is not None

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    print(pubKey)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=600)
    bal = GetPartyAccountBal(
        ruser, 'General', pytest.VUSD_ID)
    print(bal)
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=120,
                                   price=100, side='Sell',
                                   trader=ruser,
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader=ruser,
                              size=120,
                              price=100,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              reason='InsufficientFeeFunds'
                              ) is not None
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=1,
                                   price=75, side='Buy',
                                   trader=traders[5],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader=traders[5], size=1,
                              price=75,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=1,
                                   price=75,
                                   side='Sell',
                                   trader=traders[2],
                                   tforce='FOK')
    assert CheckOrderOnStream(market=MarketID,
                              trader=traders[2],
                              size=1,
                              price=75,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='FOK',
                              ordtype='Limit') is not None


def test_WithdrawAllFilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                                   WithdrawAsset, GetAccBalance,
                                   AssertMarkPrice):
    """
    Submit GTT order which gets Filled
    after party has withdrawn all funds. markPrice is updated.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10, price=10000,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader=traders[3],
                              size=10,
                              price=10000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    bal = 0
    while bal == 0:
        bal = GetAccBalance(market='!',
                            trader=traders[3],
                            asset=pytest.VUSD_ID)
        time.sleep(1)
    WithdrawAsset(trader=traders[3],
                  assetId=pytest.VUSD_ID,
                  amount=int(bal))
    oref = Limit_Order_Submit(market=MarketID, size=10,
                              price=10000, side='Sell',
                              trader=traders[4],
                              tforce='GTT',
                              expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader=traders[3],
                              size=10,
                              price=10000,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    conftest.orders[traders[4]].append(oref)
    time.sleep(2)
    AssertMarkPrice(MarketID, '10000')
    assert False


def test_WithdrawAllFundsGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                  wallet_create_auth, DepositAsset,
                                  GetAccBalance, WithdrawAsset):
    """
    Submit GTC order when all the funds are withdrawn.
    Order is Rejected.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=10000000)
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=5,
                                   price=10000, side='Buy',
                                   trader=ruser,
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader=ruser, size=5,
                              price=10000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    bal = 0
    while bal == 0:
        bal = GetAccBalance(market='!',
                            trader=ruser,
                            asset=pytest.VUSD_ID)
        time.sleep(1)
    WithdrawAsset(trader=ruser,
                  assetId=pytest.VUSD_ID,
                  amount=int(bal))
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=5,
                                   price=1000, side='Buy',
                                   trader=ruser,
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader=ruser,
                              size=5,
                              price=1000,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              reason='MarginCheckFailed'
                              ) is not None

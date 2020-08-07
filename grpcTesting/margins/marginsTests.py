import asyncio
import pytest
import time
from grpcTesting import conftest
from proto import vega
from proto.api import trading as trd
from concurrent.futures import ThreadPoolExecutor

vt_req = trd.VegaTimeResponse()

# return orders_sub_req
MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'
_executor = ThreadPoolExecutor(20)


def pytest_namespace():
    return {'VUSD_ID': None}


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


def marginlevs_sub(market, pubKey, grpc_stub_trd_data):
    margins_sub_req = trd.MarginLevelsSubscribeRequest(
        marketID=market, partyID=pubKey)

    return grpc_stub_trd_data.MarginLevelsSubscribe(
        margins_sub_req, timeout=15)


def acct_sub(market, pubKey, asset, accttype, grpc_stub_trd_data):
    accounts_sub_req = trd.AccountsSubscribeRequest(
        marketID=market, partyID=pubKey, asset=asset)
    accounts_sub_req.type = conftest.accTypeDict.get(accttype)
    return grpc_stub_trd_data.AccountsSubscribe(
        accounts_sub_req, timeout=10)


traders = ['margt_2', 'margt_3', 'margt_4',
           'margt_5', 'margt_6', 'margt_7',
           'margt_8']


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                FindAssetId,
                                DepositAsset):
    pytest.VUSD_ID = FindAssetId('VUSD')
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        # req = trd.NotifyTraderAccountRequest(
        #     notif=vega.NotifyTraderAccount(traderID=pubKey, amount=10000000)
        # )
        # response = grpc_stub_trd.NotifyTraderAccount(req)
        # assert response.submitted
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.VUSD_ID,
                     amount=10000000)
    pubKey = wallet_create_auth('margt_1', conftest.good_pass)
    # req = trd.NotifyTraderAccountRequest(
    #     notif=vega.NotifyTraderAccount(traderID=pubKey, amount=100000)
    # )
    # response = grpc_stub_trd.NotifyTraderAccount(req)
    # assert response.submitted
    conftest.walletsPubKeys['margt_1'] = pubKey
    DepositAsset(partyId='margt_1',
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=100000)
    print('margt_1', " - ", pubKey)


@pytest.mark.asyncio
# @pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/2065")
async def test_MarginLevel_StoppedFOK(Market_Order_Submit,
                                      grpc_stub_trd_data,
                                      CheckOrderOnStream,
                                      Limit_Order_Submit,
                                      AssertMarkPrice,
                                      GetPartyAccountBal,
                                      GetSubStreamAcc,
                                      CheckSubMarginLevels):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='margt_2',
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID,
                              trader='margt_2', size=19,
                              price=25,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=MarketID, size=19,
                       price=25, side='Sell',
                       trader='margt_3',
                       tforce='GTC')
    assert CheckOrderOnStream(market=MarketID,
                              trader='margt_2',
                              size=19,
                              price=25,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    time.sleep(2)
    AssertMarkPrice(MarketID, '25')
    mlevs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        marginlevs_sub,
                        MarketID,
                        conftest.walletsPubKeys['margt_1'],
                        grpc_stub_trd_data)

    accs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        acct_sub,
                        MarketID,
                        conftest.walletsPubKeys['margt_1'],
                        'VUSD',
                        'Margin',
                        grpc_stub_trd_data)

    ord_ref = Market_Order_Submit(market=MarketID, size=50000,
                                  side='Buy',
                                  trader='margt_1',
                                  tforce='FOK')
    assert GetSubStreamAcc(accs, 'VUSD', 'Margin', 0), \
        "Margin acc bal not set to 0"
    assert CheckOrderOnStream(market=MarketID,
                              trader='margt_1',
                              ordRef=ord_ref,
                              size=50000,
                              status='Stopped',
                              tforce='FOK',
                              ordtype='Market') is not None
    CheckSubMarginLevels(mlevs, asset=pytest.VUSD_ID, maintMargin=65786,
                         initMargin=78943,
                         searchLev=72364,
                         collRelLev=92100)
    assert GetPartyAccountBal('margt_1', 'Margin', pytest.VUSD_ID) == '0'


'''
Submits a GTC order which get PartiallyFilled(Active).
markPrice is being updated.
'''


@pytest.mark.asyncio
async def test_MarginLev_PartFillGTC(grpc_stub_trd_data, CheckOrderOnStream,
                                     Limit_Order_Submit,
                                     CheckSubMarginLevels,
                                     AssertMarkPrice):
    mlevs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        marginlevs_sub,
                        MarketID,
                        conftest.walletsPubKeys['margt_5'],
                        grpc_stub_trd_data)
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=4, price=100000,
                                   side='Buy',
                                   trader='margt_5',
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader='margt_5',
                              size=4,
                              price=100000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=MarketID, size=3, price=100000,
                       side='Sell',
                       trader='margt_6',
                       tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader='margt_5',
                              size=4,
                              price=100000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              remaining=1,
                              ordtype='Limit') is not None
    time.sleep(2)
    AssertMarkPrice(MarketID, '100000')
    CheckSubMarginLevels(mlevs, asset=pytest.VUSD_ID, maintMargin=21052,
                         initMargin=25262,
                         searchLev=23157,
                         collRelLev=29472)


@pytest.mark.asyncio
async def test_RemainOne_PartFill_IOC(Market_Order_Submit,
                                      grpc_stub_trd_data,
                                      CheckOrderOnStream,
                                      Limit_Order_Submit,
                                      AssertMarkPrice,
                                      GetPartyAccountBal,
                                      GetSubStreamAcc,
                                      CheckSubMarginLevels):
    mlevs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        marginlevs_sub,
                        MarketID,
                        conftest.walletsPubKeys['margt_7'],
                        grpc_stub_trd_data)

    ord_ref = Market_Order_Submit(market=MarketID, size=501,
                                  side='Sell',
                                  trader='margt_7',
                                  tforce='IOC')

    assert CheckOrderOnStream(market=MarketID,
                              trader='margt_7',
                              ordRef=ord_ref,
                              size=501,
                              status='PartiallyFilled',
                              remaining=500,
                              tforce='IOC',
                              ordtype='Market') is not None

    CheckSubMarginLevels(mlevs, asset=pytest.VUSD_ID, maintMargin=5530,
                         initMargin=6636,
                         searchLev=6083,
                         collRelLev=7741)
    time.sleep(2)
    assert GetPartyAccountBal('margt_7', 'Margin', pytest.VUSD_ID) == '6636'


'''
Trader submits both Buy and Sell order
trying to create a Wash Trade.
Second Sell order is Stopped.
Margin Levels for the trader are back to
the state after the 1st order.
'''


@pytest.mark.asyncio
@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/2069")
async def test_MargLev_WashGTC(Limit_Order_Submit,
                               CheckOrderOnStream,
                               Get_Order_ByRef,
                               grpc_stub_trd_data,
                               CheckSubMarginLevels,
                               GetPartyAccountBal,
                               Cancel_Order,
                               Verify_Order):
    mlevs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        marginlevs_sub,
                        MarketID,
                        conftest.walletsPubKeys['margt_8'],
                        grpc_stub_trd_data)
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=38,
                                   side='Buy',
                                   trader='margt_8',
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader='margt_8',
                              size=10,
                              price=38,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    CheckSubMarginLevels(mlevs, asset=pytest.VUSD_ID, maintMargin=52629,
                         initMargin=63154,
                         searchLev=57891,
                         collRelLev=73680)
    ord_ref_2 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=38, side='Sell',
                                   trader='margt_8',
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='margt_8',
                              size=10,
                              price=38,
                              status='Rejected',
                              ordRef=ord_ref_2,
                              tforce='GTT',
                              ordtype='Limit') is not None
    # CheckSubMarginLevels(mlevs, asset='VUSD', maintMargin=55300,
    #                      initMargin=66360,
    #                      searchLev=60830,
    #                      collRelLev=77420)
    order = Get_Order_ByRef(ord_ref_2)
    print(order)
    Verify_Order(order,
                 marketId=MarketID,
                 partyId='margt_8',
                 size='10',
                 price='38',
                 remaining='10',
                 tif='GTT',
                 status='Rejected',
                 side='Sell',
                 reason='SelfTrading',
                 kind='Limit')
    time.sleep(2)
    ord_ref_2 = Limit_Order_Submit(market=MarketID, size=1,
                                   price=10000000000,
                                   side='Sell',
                                   trader='margt_8',
                                   tforce='GTC')
    ordid = CheckOrderOnStream(market=MarketID, trader='margt_8',
                               size=1,
                               price=10000000000,
                               status='Active',
                               ordRef=ord_ref_2,
                               tforce='GTC',
                               ordtype='Limit')
    Cancel_Order(market=MarketID, trader='margt_8', orderId=ordid)
    # Limit_Order_Submit(market=MarketID, size=1, price=100000,
    #                    side='Sell',
    #                    trader='margt_6',
    #                    tforce='GTC')
    assert GetPartyAccountBal('margt_8', 'Margin', pytest.VUSD_ID) == '52629'

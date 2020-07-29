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


traders = ['margt_2', 'margt_3', 'margt_4']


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
async def test_MarginLevel_StoppedFOK(Market_Order_Submit,
                                      grpc_stub_trd_data,
                                      CheckOrderOnStream,
                                      Limit_Order_Submit,
                                      AssertMarkPrice,
                                      GetPartyAccountBal,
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

    ord_ref = Market_Order_Submit(market=MarketID, size=50000,
                                  side='Buy',
                                  trader='margt_1',
                                  tforce='FOK')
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
def test_MarginLev_PartFillGTC(CheckOrderOnStream, Limit_Order_Submit,
                               AssertMarkPrice):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=4, price=100000,
                                   side='Buy',
                                   trader='margt_3',
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader='margt_3',
                              size=4,
                              price=100000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=MarketID, size=3, price=100000,
                       side='Sell',
                       trader='margt_4',
                       tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader='margt_3',
                              size=4,
                              price=100000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    time.sleep(2)
    AssertMarkPrice(MarketID, '100000')

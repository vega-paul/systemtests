import pytest
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from CoreTesting import conftest
from proto import (
    events_pb2 as events
)

_executor = ThreadPoolExecutor(2)
traders = []
for n in range(5):
    traders.append(conftest.stringRand(10))


def pytest_configure():
    pytest.AssetID_Declined = None
    pytest.AssetID_Open = None
    pytest.AssetID_Passed = None
    pytest.AssetID_Rejected = None


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield loop
    loop.close()


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def setup_BuiltIn_Asset_AuctionMarkets(
        rp_logger, NewMarket, CheckMrktDataStream,
        DepositAsset, grpc_stub_trd_data,
        EBusMarketAccounts, NewAsset, Limit_Order_Submit,
        wallet_create_auth, CheckOrderOnStream,
        CheckMarketData,

):
    for trader in traders[:3]:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=100)
        print(trader, "- ", pubKey)
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=100000000)
    pytest.MarketID_Enacted = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed')
    # horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8])
    time.sleep(1)


@pytest.mark.skip
@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_TargetStake(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
        Checks that the correct target stake is shown in the
        market data.
        """

    for i in range(0, 10):
        oref = Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=order_param[0],
                                   side=order_param[1],
                                   trader=order_param[2],
                                   tforce=order_param[3],
                                   pegRef=order_param[4],
                                   pegOffset=order_param[5]
                                   )
        CheckOrderOnStream(market=pytest.MarketID_Enacted,
                           trader=order_param[2],
                           size=order_param[0],
                           side=order_param[1],
                           ordRef=oref,
                           tforce=order_param[3],
                           ordtype='Limit',
                           )
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=order_param[0],
                           price=1250 + (i * 10),
                           side=order_param[1],
                           trader=order_param[2],
                           tforce=order_param[3]
                           )
        oref = Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=order_param[7],
                                   side=order_param[8],
                                   trader=order_param[9],
                                   tforce=order_param[10],
                                   pegRef=order_param[11],
                                   pegOffset=order_param[12]
                                   )
        CheckOrderOnStream(market=pytest.MarketID_Enacted,
                           trader=order_param[9],
                           size=order_param[7],
                           side=order_param[8],
                           ordRef=oref,
                           tforce=order_param[10],
                           ordtype='Limit',
                           )
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=order_param[7],
                           price=950 + (i * 10),
                           side=order_param[8],
                           trader=order_param[9],
                           tforce=order_param[10]
                           )
        time.sleep(4)
        mdata = GetMarketData(marketId=pytest.MarketID_Enacted)
        print(mdata)
    for i in range(0, 10):
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=order_param[0],
                           price=550 + (i * 10),
                           side=order_param[1],
                           trader=order_param[2],
                           tforce=order_param[3]
                           )
    for i in range(0, 20):
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=order_param[7],
                           price=450 + (i * 10),
                           side=order_param[8],
                           trader=order_param[9],
                           tforce=order_param[10]
                           )
    time.sleep(4)
    mdata = GetMarketData(marketId=pytest.MarketID_Enacted)
    # print(mdata)
    assert mdata['marketData']['targetStake'] == '4089.085612947789'


# WIP
@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_BasicProvideLiquidity(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Basic test for Liquidity Provision.
    """
    newMarketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed')
    auct_evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_AUCTION]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=22)
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=5500 + order_param[5],
                       side=order_param[1],
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=5000 - order_param[12],
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    bshape = [[2, 'bestBidPrice', -500]]
    sshape = [[13, 'bestOfferPrice', 500]]
    ProvideLiquidity(marketId=newMarketId, trader=traders[2],
                     commitment=100000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True
    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)

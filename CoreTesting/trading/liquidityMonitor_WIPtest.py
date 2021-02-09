import pytest
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from CoreTesting import conftest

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
        EBusGetAllEvents, NewAsset, Limit_Order_Submit,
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
    # evtBusTypeList = [conftest.busEventTypeDict.get('Deposit')['Val']]
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=45)
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=1000000)
    # allEvts = EBusGetAllEvents(ebus)
    # print(allEvts)
    pytest.MarketID_Enacted = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed')
    # horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8])
    time.sleep(1)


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
        NewMarket, GetRiskFactorsFromEBus, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, GetMDatalListFromEBus, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetNetworkParams,
        GetLiqProvOrders, CalcAssertTargetStakeForMarket
):
    """
        Checks that the correct target stake is shown in the
        market data.
        """
    for i in range(0, 5):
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
        # time.sleep(4)
        # mdata = GetMarketData(marketId=pytest.MarketID_Enacted)
        # print(mdata)
    for i in range(0, 5):
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=order_param[0],
                           price=550 + (i * 10),
                           side=order_param[1],
                           trader=order_param[2],
                           tforce=order_param[3]
                           )
    evtBusTypeList = [conftest.busEventTypeDict.get('RiskFactor')['Val'],
                      conftest.busEventTypeDict.get('MarketData')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList,
        marketId=pytest.MarketID_Enacted,
        tmout=20)
    for i in range(0, 10):
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=order_param[7],
                           price=450 + (i * 10),
                           side=order_param[8],
                           trader=order_param[9],
                           tforce=order_param[10]
                           )
    allEvents = EBusGetAllEvents(ebus)
    CalcAssertTargetStakeForMarket(validate=True,
                                   busEvents=allEvents,
                                   marketId=pytest.MarketID_Enacted)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_ProvideLiquidityOpenAuctionOnly(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Liquidity is provided during an Opening Auction only.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=45)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500],
                             [2, 'midPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500],
                            [13, 'midPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=40, state='Passed',
        liqProv=liqProvDict)
    mdstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.mdepth_sub,
                        newMarketId,
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=5500 + order_param[5],
                       side=order_param[1],
                       trader=traders[0],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=5000 - order_param[12],
                       side='Sell',
                       trader=traders[1],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=10,
                       price=5500,
                       side=order_param[1],
                       trader=traders[3],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=5000,
                       side='Sell',
                       trader=traders[4],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=3500,
                       side='Buy',
                       trader=traders[3],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=8500,
                       side='Buy',
                       trader=traders[4],
                       tforce='GTC',
                       )
    Pegged_Order_Submit(market=newMarketId,
                        size=order_param[0],
                        side=order_param[1],
                        trader=order_param[2],
                        tforce=order_param[3],
                        pegRef=order_param[4],
                        pegOffset=order_param[5],
                        )
    Pegged_Order_Submit(market=newMarketId,
                        size=order_param[7],
                        side=order_param[8],
                        trader=order_param[9],
                        tforce=order_param[10],
                        pegRef=order_param[11],
                        pegOffset=order_param[12],
                        )
    MarketDepthStream(mdstrm)
    assert EBusCheckAuctionEnd(ebus, marketId=newMarketId) is True
    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_ProvideLiquidityOpenAuctContTrading(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity in both OpenAuction and Cont. trading.
    Liquidity provided in Cont. trading replaces the liq.
    from Opening Auction.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketUpdated')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=25)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    mdstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.mdepth_sub,
                        newMarketId,
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=5500 + order_param[5],
                       side=order_param[1],
                       trader=traders[0],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=5000 - order_param[12],
                       side='Sell',
                       trader=traders[1],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=10,
                       price=5500,
                       side=order_param[1],
                       trader=traders[2],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=5000,
                       side='Sell',
                       trader=traders[2],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=3500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=8500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Pegged_Order_Submit(market=newMarketId,
                        size=order_param[0],
                        side=order_param[1],
                        trader=order_param[2],
                        tforce=order_param[3],
                        pegRef=order_param[4],
                        pegOffset=order_param[5],
                        )
    Pegged_Order_Submit(market=newMarketId,
                        size=order_param[7],
                        side=order_param[8],
                        trader=order_param[9],
                        tforce=order_param[10],
                        pegRef=order_param[11],
                        pegOffset=order_param[12],
                        )
    MarketDepthStream(mdstrm)
    assert EBusCheckAuctionEnd(ebus, marketId=newMarketId) is True
    CheckMarketData(marketId=newMarketId, state='Continuous')
    bshape = [[10, 'bestBidPrice', -1000],
              [13, 'midPrice', -1500]]
    sshape = [[10, 'bestOfferPrice', 2000],
              [13, 'bestOfferPrice', 1000]]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=4)
    ProvideLiquidity(marketId=newMarketId, trader=traders[2],
                     commitment=200000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_ProvideLiquidityContTrading(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Cont. trading only
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketUpdated')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=25)

    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed')
    mdstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.mdepth_sub,
                        newMarketId,
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=5500 + order_param[5],
                       side=order_param[1],
                       trader=traders[0],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=5000 - order_param[12],
                       side='Sell',
                       trader=traders[1],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=10,
                       price=5500,
                       side=order_param[1],
                       trader=traders[2],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=5000,
                       side='Sell',
                       trader=traders[2],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=3500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=8500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Pegged_Order_Submit(market=newMarketId,
                        size=order_param[0],
                        side=order_param[1],
                        trader=order_param[2],
                        tforce=order_param[3],
                        pegRef=order_param[4],
                        pegOffset=order_param[5],
                        )
    Pegged_Order_Submit(market=newMarketId,
                        size=order_param[7],
                        side=order_param[8],
                        trader=order_param[9],
                        tforce=order_param[10],
                        pegRef=order_param[11],
                        pegOffset=order_param[12],
                        )
    MarketDepthStream(mdstrm)
    assert EBusCheckAuctionEnd(ebus, marketId=newMarketId) is True
    CheckMarketData(marketId=newMarketId, state='Continuous')
    bshape = [[22, 'midPrice', -800],
              [64, 'midPrice', -900]]
    sshape = [[45, 'midPrice', 1200],
              [66, 'midPrice', 1300]]
    ProvideLiquidity(marketId=newMarketId, trader=traders[2],
                     commitment=195000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_FailAmendLPOrders(
        grpc_stub_trd_data, Get_Order_ById, Cancel_Order, order_param,
        CheckOrderOnStream, Amend_Order, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    LP Orders cannot be amended so attempt to amend them fails.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=45)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500],
                             [2, 'midPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500],
                            [13, 'midPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=40, state='Passed',
        liqProv=liqProvDict)
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=5500 + order_param[5],
                       side=order_param[1],
                       trader=traders[0],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=5000 - order_param[12],
                       side='Sell',
                       trader=traders[1],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=10,
                       price=5500,
                       side=order_param[1],
                       trader=traders[3],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=5000,
                       side='Sell',
                       trader=traders[4],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=3500,
                       side='Buy',
                       trader=traders[3],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=8500,
                       side='Buy',
                       trader=traders[4],
                       tforce='GTC',
                       )
    assert EBusCheckAuctionEnd(ebus, marketId=newMarketId) is True
    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)
    sellordIds = [y['orderId'] for y in
                  [x for x in lp['liquidityProvisions'][0]['sells']]]
    buyordIds = [y['orderId'] for y in
                 [x for x in lp['liquidityProvisions'][0]['buys']]]
    print(sellordIds)
    print(buyordIds)
    response = Get_Order_ById(sellordIds[0])
    print(response)
    Amend_Order(market=newMarketId,
                trader=traders[2],
                orderId=sellordIds[0],
                sizeDelta=20)
    time.sleep(3)
    response = Get_Order_ById(sellordIds[0])
    print(response)
    Cancel_Order(market=newMarketId,
                 trader=traders[2], orderId=sellordIds[1])
    time.sleep(3)
    response = Get_Order_ById(sellordIds[1])
    print(response)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_ZeroCommitment(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision shapes but zero commitment.
    LP Submission is Rejected
    """
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=25)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 0
    liqProvDict['fee'] = '0.02'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True

    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_CeaseLiquidityProvisionOpenAuction(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Stops providing initial liquidity when sending
    additional liquidity with zero commitment during
    an Opening Auction.
    """
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=50)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500],
                             [2, 'midPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500],
                            [13, 'midPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=40, state='Passed',
        liqProv=liqProvDict)
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=5500 + order_param[5],
                       side=order_param[1],
                       trader=traders[0],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=5000 - order_param[12],
                       side='Sell',
                       trader=traders[1],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=10,
                       price=5500,
                       side=order_param[1],
                       trader=traders[3],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=5000,
                       side='Sell',
                       trader=traders[4],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=3500,
                       side='Buy',
                       trader=traders[3],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=8500,
                       side='Buy',
                       trader=traders[4],
                       tforce='GTC',
                       )

    bshape = [[2, 'bestBidPrice', -500],
              [2, 'midPrice', -500]]
    sshape = [[13, 'bestOfferPrice', 500],
              [13, 'midPrice', 500]]
    ProvideLiquidity(marketId=newMarketId, trader=traders[2],
                     commitment=0, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True

    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)


@pytest.mark.lm
@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_CeaseLiquidityProvisionContinuos(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Stops providing initial liquidity when sending
    additional liquidity with zero commitment during
    Continuous Trading.
    """
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=30)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500],
                             [2, 'midPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500],
                            [13, 'midPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=5500 + order_param[5],
                       side=order_param[1],
                       trader=traders[0],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=5000 - order_param[12],
                       side='Sell',
                       trader=traders[1],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=10,
                       price=5500,
                       side=order_param[1],
                       trader=traders[3],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=5000,
                       side='Sell',
                       trader=traders[4],
                       tforce='GTC',
                       )
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True
    CheckMarketData(marketId=newMarketId, state='Continuous')
    bshape = [[2, 'bestBidPrice', -500],
              [2, 'midPrice', -500]]
    sshape = [[13, 'bestOfferPrice', 500],
              [13, 'midPrice', 500]]
    ProvideLiquidity(marketId=newMarketId, trader=traders[2],
                     commitment=0, fee='0.01', buyshape=bshape,
                     sellshape=sshape)

    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_OverCommitment(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision shapes but commitment is
    greater than the General account balance.
    LP Submission is Rejected
    """
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=25)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 1100000
    liqProvDict['fee'] = '0.02'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True

    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_NegativeFee(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    LP Submission with the negative fees
    LP Submission is Rejected
    """
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=25)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 1000000
    liqProvDict['fee'] = '-0.05'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True
    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_MultiTraderLPSubmission(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Two traders provide liquidity for the same market
    during an Opening Auction.
    """
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=25)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 100000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    bshape = [[10, 'bestBidPrice', -1000],
              [13, 'midPrice', -1500]]
    sshape = [[10, 'bestOfferPrice', 2000],
              [13, 'bestOfferPrice', 1000]]
    ProvideLiquidity(marketId=newMarketId, trader=traders[0],
                     commitment=200000, fee='0.02', buyshape=bshape,
                     sellshape=sshape)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True
    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)
    lp = GetLiqProvOrders(partyId=traders[0], marketId=newMarketId)
    print(lp)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_InvalidShape(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    LP Submission with the invalid buy/sell shapes
    LP Submission is Rejected
    """
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=25)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 1000000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', 500],
                             [5, 'bestBidPrice', 1500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', -500],
                            [25, 'bestOfferPrice', -1500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True

    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_LargeProportion(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision shapes where proportion
    are quite large.
    LP Submission is accepted.
    """
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=25)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 100000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[567, 'bestBidPrice', -500]]
    liqProvDict['shape'] = [[783, 'bestOfferPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True

    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_MidPriceOnlyShape(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision where shapes are
    only referencing midPrice
    LP Submission is Accepted.
    """
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=25)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 100000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[20, 'midPrice', -500]]
    liqProvDict['shape'] = [[35, 'midPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=5000,
                       side='Sell',
                       trader=traders[2],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=100,
                       price=3500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )

    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_ZeroProportion(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision shapes but proportion
    for one of the shape is 0.
    LP Submission is Rejected
    """
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=25)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 1000000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[1, 'bestBidPrice', -500]]
    liqProvDict['shape'] = [[0, 'bestOfferPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True

    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_InsufficientCommitment(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, wallet_create_auth, EBusGetAllEvents,
        DepositAsset, ProvideLiquidity, GetLiqProvOrders
):
    """
    LP Submission where trader has 0 funds in the General acc.
    LP Submission is Rejected
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=0)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1)
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=25)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 100000
    liqProvDict['fee'] = '0.05'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=ruser,
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True

    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_NoBuyShape(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision without the Buy shape
    LP Submission is Rejected.
    """
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=25)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 1000000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[]]
    liqProvDict['shape'] = [[10, 'bestOfferPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True

    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_NoSellShape(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision without the Sell shape
    LP Submission is Rejected.
    """
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=25)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 1000000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500]]
    liqProvDict['shape'] = [[]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True

    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_LPRejectThenAccept(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision which gets Rejected.
    Trader resubmits LP which gets Accepted.
    """
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=25)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 1000000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500]]
    liqProvDict['shape'] = [[]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    bshape = [[10, 'bestBidPrice', -1000],
              [13, 'midPrice', -1500]]
    sshape = [[10, 'bestOfferPrice', 2000],
              [13, 'bestOfferPrice', 1000]]
    ProvideLiquidity(marketId=newMarketId, trader=traders[2],
                     commitment=200000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True

    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)

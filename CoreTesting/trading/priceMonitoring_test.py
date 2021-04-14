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


def get_test_asset_id(state):
    if state == 'Declined':
        return pytest.AssetID_Declined
    if state == 'Open':
        return pytest.AssetID_Open
    if state == 'Passed':
        return pytest.AssetID_Passed
    if state == 'Rejected':
        pytest.AssetID_Rejected
    return None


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
        CheckMarketData, EBusCheckAuctionEnd, EndLiqMonAuct

):
    tradersDict = {}
    for trader in traders[:3]:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId='VOTE',
                 amount=100)
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
    for trader in traders:
        if trader not in tradersDict:
            pubKey = wallet_create_auth(trader, conftest.good_pass)
            tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    liqProvDict = dict()
    liqProvDict['commitment'] = 16000000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -10],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 10],
                            ]
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=35)
    pytest.MarketID_Enacted = await NewMarket(
        proposer=traders[0], voter=traders[2],
        assetId=pytest.AssetID_Enacted,
        sgm=2.0, enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict, horizon=[5, 10],
        probability=[0.95, 0.99], auctExt=[6, 8])
    time.sleep(1)
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=1,
                              price=100000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              size=1,
                              price=100000,
                              status='Active',
                              ordRef=oref,
                              tforce='GFA',
                              ordtype='Limit') is not None
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=100000,
        trader=traders[1],
        tforce='GFA')
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=5,
                       price=95000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=5,
                       price=107000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    assert EBusCheckAuctionEnd(
        auct_ebus, marketId=pytest.MarketID_Enacted) is True
    EndLiqMonAuct(pytest.MarketID_Enacted, traders)
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')


@pytest.mark.asyncio
async def test_TriggerBreachNonPersistentOrder(
        grpc_stub_trd_data,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Cancel_Order,
        NewMarket, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate
):
    """
    Both triggers have been hit and auction is extended.
    """

    oref = Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=99844,
        trader=traders[1],
        tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                               trader=traders[1],
                               size=1,
                               price=99844,
                               status='Active',
                               ordRef=oref,
                               tforce='GTC',
                               ordtype='Limit')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=99844,
        trader=traders[0],
        tforce='FOK')
    Cancel_Order(market=pytest.MarketID_Enacted,
                 trader=traders[1], orderId=ordId)
    time.sleep(4)
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val'],
                           conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=15)
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=100291,
        trader=traders[1],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=100291,
        trader=traders[0],
        tforce='GTC')
    assert WaitMarkPriceUpdate(pytest.MarketID_Enacted, 100000) is True
    allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    a = [x for x in allevts if hasattr(x, 'auction') and
         x.auction.market_id == pytest.MarketID_Enacted
         and x.auction.trigger == conftest.auctionTriggerDict.get(
        'Price')['Val']]
    assert len(a) > 0
    assert WaitMarkPriceUpdate(pytest.MarketID_Enacted,
                               100291) is True
    txfrList = GetTxfrBalListFromEBus(
        allevts,
        fromAcct=conftest.walletsPubKeys[traders[0]])
    assert ((conftest.txferTypeDict.get('InfraPayFee')['Name'],
             51) in txfrList)
    txfrList = GetTxfrBalListFromEBus(
        allevts,
        fromAcct=conftest.walletsPubKeys[traders[1]])
    assert ((conftest.txferTypeDict.get('InfraPayFee')['Name'],
             51) in txfrList)
    txfrList = GetTxfrBalListFromEBus(
        allevts,
        fromAcct=conftest.walletsPubKeys[traders[0]])
    assert ((conftest.txferTypeDict.get('LiqPayFee')['Name'],
             15044) in txfrList)
    txfrList = GetTxfrBalListFromEBus(
        allevts,
        fromAcct=conftest.walletsPubKeys[traders[1]])
    assert ((conftest.txferTypeDict.get('LiqPayFee')['Name'],
             15044) in txfrList)
    # allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    # mdata = GetMarketData(pytest.MarketID_Enacted)
    # print(mdata)


@pytest.mark.asyncio
async def test_NoAuctionOutOfBounds(
        grpc_stub_trd_data, GetMarketData,
        CheckOrderOnStream, EBusCheckAuctionEnd,
        Limit_Order_Submit, Cancel_Order,
        NewMarket, GetMarkPrice, EBusGetAllEvents,
        CheckMarketData,
        WaitMarkPriceUpdate,
):
    """
    Prices for submitted orders are out of bounds so
    no price monitoring auctions.
    """

    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=100447,
        trader=traders[1],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=100447,
        trader=traders[0],
        tforce='GTC')
    assert WaitMarkPriceUpdate(pytest.MarketID_Enacted, 100447) is True
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')


@pytest.mark.asyncio
async def test_TriggerWithMarketOrder(
        grpc_stub_trd_data, GetMarketData,
        CheckOrderOnStream, EBusCheckAuctionEnd,
        Limit_Order_Submit, Cancel_Order,
        NewMarket, GetMarkPrice, EBusGetAllEvents,
        CheckMarketData, EBusMarketAccounts,
        GetFeeFactorForMarket, Market_Order_Submit
):
    """
    Auction is extended as the new trigger has been hit
    using Market Order where both triggers are breached.
    """
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=100448,
        trader=traders[1],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=100448,
        trader=traders[0],
        tforce='GTC')
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=2, side='Buy',
        price=100213,
        trader=traders[0],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=100050,
        trader=traders[0],
        tforce='GTC')

    time.sleep(2)
    Market_Order_Submit(market=pytest.MarketID_Enacted,
                        size=3,
                        side='Sell',
                        trader=traders[1],
                        tforce='FOK')
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val'],
                           conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList)
    assert EBusCheckAuctionEnd(auct_ebus,
                               marketId=pytest.MarketID_Enacted) is True
    # allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    time.sleep(2)


@pytest.mark.asyncio
async def test_TriggerWithLowerBounds(
        grpc_stub_trd_data, GetMarketData,
        CheckOrderOnStream, EBusCheckAuctionEnd,
        Limit_Order_Submit, Cancel_Order, WaitMarkPriceUpdate,
        NewMarket, GetMarkPrice, EBusGetAllEvents,
        CheckMarketData, EBusMarketAccounts,
        GetFeeFactorForMarket, Market_Order_Submit
):
    """
    Auction is triggered
    using lower price monitoring bound.
    """
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=100292,
        trader=traders[1],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=100292,
        trader=traders[0],
        tforce='GTC')
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')
    assert WaitMarkPriceUpdate(pytest.MarketID_Enacted, 100292) is True
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=100650,
        trader=traders[1],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=100650,
        trader=traders[0],
        tforce='GTC')
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val'],
                           conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList)
    assert EBusCheckAuctionEnd(auct_ebus,
                               marketId=pytest.MarketID_Enacted) is True
    # allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    assert WaitMarkPriceUpdate(pytest.MarketID_Enacted, 100650) is True
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')


@pytest.mark.asyncio
async def test_TriggerWithGFN(
        grpc_stub_trd_data, Pegged_Order_Submit,
        CheckOrderOnStream, EBusCheckAuctionEnd,
        Limit_Order_Submit, WaitMarkPriceUpdate,
        GetMarkPrice, EBusGetAllEvents,
        CheckMarketData, GetMarketData
):
    """
    Auction is extended as the new trigger has been hit
    using GFN Order.
    """
    # mdata = GetMarketData(pytest.MarketID_Enacted)
    # print(mdata)
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=100808,
        trader=traders[1],
        tforce='GFN')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=100808,
        trader=traders[0],
        tforce='GTC')
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val'],
                           conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList)
    # allevts = EBusGetAllEvents(auct_ebus)
    # a = [x for x in allevts if hasattr(x, 'auction') and
    #      x.auction.marketID == pytest.MarketID_Enacted
    #      and x.auction.trigger == conftest.auctionTriggerDict.get('Price')]
    # assert len(a) > 0
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=99555,
        trader=traders[1],
        tforce='GFA')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=99555,
        trader=traders[0],
        tforce='GFA')
    assert EBusCheckAuctionEnd(auct_ebus,
                               marketId=pytest.MarketID_Enacted) is True
    assert WaitMarkPriceUpdate(pytest.MarketID_Enacted, 100650) is True
    time.sleep(2)
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')


@pytest.mark.asyncio
async def test_TriggerWithGTT(
        grpc_stub_trd_data, Pegged_Order_Submit,
        CheckOrderOnStream, EBusCheckAuctionEnd,
        Limit_Order_Submit, WaitMarkPriceUpdate,
        GetMarkPrice, EBusGetAllEvents,
        CheckMarketData, GetMarketData
):
    """
    Auction is extended as the new trigger has been hit
    using GTT Order.
    """
    # mdata = GetMarketData(pytest.MarketID_Enacted)
    # print(mdata)
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=100807,
        trader=traders[1],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=100807,
        trader=traders[0],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=2, side='Sell',
        price=99457,
        trader=traders[2],
        expireInSecs=6,
        tforce='GTT')
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val'],
                           conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=4)
    allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    a = [x for x in allevts if hasattr(x, 'auction') and
         x.auction.market_id == pytest.MarketID_Enacted
         and x.auction.trigger == conftest.auctionTriggerDict.get(
        'Price')['Val']]
    assert len(a) > 0
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=4)
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=5, side='Sell',
        price=99000,
        trader=traders[1],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=99950,
        trader=traders[0],
        tforce='GTC')
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    assert WaitMarkPriceUpdate(pytest.MarketID_Enacted, 99475) is True
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')


# @pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/3291")
@pytest.mark.asyncio
async def test_TriggerWithAmendOrder(
        grpc_stub_trd_data, Pegged_Order_Submit,
        CheckOrderOnStream, EBusCheckAuctionEnd,
        Limit_Order_Submit, WaitMarkPriceUpdate,
        GetMarkPrice, EBusGetAllEvents, Amend_Order,
        CheckMarketData, GetMarketData
):
    """
    Auction is triggered by amending an order's price.
    """
    # mdata = GetMarketData(pytest.MarketID_Enacted)
    # print(mdata)
    # 99350
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=3, side='Sell',
        price=99850,
        trader=traders[1],
        tforce='GTC')
    oref = Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=5, side='Buy',
        price=99600,
        trader=traders[3],
        tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                               trader=traders[3],
                               size=5,
                               side='Buy',
                               price=99600,
                               status='Active',
                               ordRef=oref,
                               tforce='GTC',
                               ordtype='Limit',
                               )
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val'],
                           conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList)
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get('Order')['Val']],
        tmout=6)
    Amend_Order(market=pytest.MarketID_Enacted,
                trader=traders[3],
                orderId=ordId,
                price=100100
                )
    ordEvts = EBusGetAllEvents(ebus_ord)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[3],
                              size=5,
                              side='Buy',
                              price=100100,  # 99900
                              status='Filled',
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit',
                              ebusOrdList=ordEvts) is not None

    assert EBusCheckAuctionEnd(auct_ebus,
                               marketId=pytest.MarketID_Enacted) is True


@pytest.mark.parametrize(
    'order_param',
    ([35, 'Buy', traders[3], 'GTC', 'bestBidPrice', -1000,
      'bestStaticBidPrice',
      35, 'Sell', traders[2], 'GTC', 'bestOfferPrice', 3000],
     ),
    indirect=True
)
@pytest.mark.asyncio
async def test_TriggerCloseOut(
        grpc_stub_trd_data, Pegged_Order_Submit,
        CheckOrderOnStream, EBusCheckAuctionEnd,
        Limit_Order_Submit, DepositAsset, WaitMarkPriceUpdate,
        GetMarkPrice, EBusGetAllEvents, wallet_create_auth,
        CheckMarketData, order_param, GetMarketData
):
    """
    Auction is triggered and distressed trader needs to be closed out
    at the same time.
    """
    # 100000
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=750000)
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=10, side='Buy',
        price=1100,
        trader=traders[0],
        tforce='GFN')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=10, side='Sell',
        price=1200,
        trader=traders[1],
        tforce='GFN')
    Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                        size=3,
                        side='Buy',
                        trader=traders[3],
                        tforce='GTC',
                        pegRef='bestBidPrice',
                        pegOffset=-900,
                        )
    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 60
    time.sleep(3)
    ref = int(GetMarketData(pytest.MarketID_Enacted,
                            marketData=order_param[6]))
    evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=15)
    if ref < 1200:
        if order_param[4] == 'midPrice' or order_param[4] == 'bestBidPrice':
            Limit_Order_Submit(market=pytest.MarketID_Enacted,
                               size=20,
                               price=5500 + order_param[5],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce='GTC',
                               )
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=20,
                           price=6000 - order_param[5],
                           side='Sell',
                           trader=traders[2],
                           tforce='GTC',
                           )
        time.sleep(2)

    # allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    # a = [x for x in allevts if hasattr(x, 'auction') and
    #      x.auction.market_id == pytest.MarketID_Enacted
    #      and x.auction.trigger == conftest.auctionTriggerDict.get(
    #     'Price')['Val']]
    # assert len(a) > 0
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=50, side='Buy',
        price=107500,
        trader=ruser,
        tforce='GTC')
    # allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    # a = [x for x in allevts if hasattr(x, 'auction') and
    #      x.auction.market_id == pytest.MarketID_Enacted
    #      and x.auction.trigger == conftest.auctionTriggerDict.get(
    #     'Price')['Val']]
    # assert len(a) > 0
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=70, side='Buy',
        price=106000,
        trader=traders[3],
        tforce='GFA')
    for i in range(1):
        Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                            size=order_param[0],
                            side=order_param[1],
                            trader=ruser,
                            tforce=order_param[3],
                            pegRef=order_param[4],
                            pegOffset=order_param[5],
                            expireInSecs=expireAt)
        Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                            size=order_param[7],
                            side=order_param[8],
                            trader=ruser,
                            tforce=order_param[10],
                            pegRef=order_param[11],
                            pegOffset=order_param[12],
                            expireInSecs=expireAt)
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=30, side='Sell',
        price=85000,
        trader=traders[1],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=80, side='Sell',
        price=105000,
        trader=traders[1],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=50, side='Buy',
        price=106000,
        trader=traders[3],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=81, side='Buy',
        price=111000,
        trader=traders[3],
        tforce='GFA')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=120, side='Sell',
        price=92000,
        trader=traders[1],
        tforce='GFA')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=81, side='Buy',
        price=105000,
        trader=traders[3],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=4, side='Buy',
        price=98000,
        trader=traders[3],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=40, side='Sell',
        price=95000,
        trader=traders[1],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=90, side='Buy',
        price=55000,
        trader=traders[3],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=90, side='Sell',
        price=58000,
        trader=traders[1],
        tforce='GTC')
    Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                        size=100,
                        side='Buy',
                        trader=traders[0],
                        tforce='GTC',
                        pegRef='bestBidPrice',
                        pegOffset=-5000,
                        expireInSecs=expireAt)
    Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                        size=95,
                        side='Sell',
                        trader=traders[1],
                        tforce='GTC',
                        pegRef='bestOfferPrice',
                        pegOffset=1000,
                        expireInSecs=expireAt)
    assert EBusCheckAuctionEnd(ebus, marketId=pytest.MarketID_Enacted) is True
    # time.sleep(3)
    # CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3342")
@pytest.mark.asyncio
async def test_TriggerLiqMonNoBestAsk(
        grpc_stub_trd_data, Pegged_Order_Submit,
        CheckOrderOnStream, EBusCheckAuctionEnd,
        Limit_Order_Submit, WaitMarkPriceUpdate,
        GetMarkPrice, EBusGetAllEvents,
        CheckMarketData, GetMarketData
):
    """
    Liq Mon Auction is triggered as there is no bestOffer price.
    """
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val'],
                           conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList)
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=140,
                       price=110000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    assert EBusCheckAuctionEnd(auct_ebus,
                               marketId=pytest.MarketID_Enacted) is True
    # assert WaitMarkPriceUpdate(pytest.MarketID_Enacted, 100650) is True
    time.sleep(2)
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='MonitorAuction')
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=145,
                       price=95000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    time.sleep(2)
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=140,
                       price=110000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3342")
@pytest.mark.asyncio
async def test_LiqMonNoBestAsk(
        grpc_stub_trd_data, Pegged_Order_Submit,
        CheckOrderOnStream, EBusCheckAuctionEnd,
        Limit_Order_Submit, WaitMarkPriceUpdate,
        GetMarkPrice, EBusGetAllEvents, Cancel_Order,
        CheckMarketData, GetMarketData, EndAuction
):
    """
    Liq Mon Auction is triggered as there is no bestOffer price.
    """
    # EndAuction(pytest.MarketID_Enacted, traders)
    # time.sleep(2)
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')
    oref = Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=99844,
        trader=traders[1],
        tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                               trader=traders[1],
                               size=1,
                               price=99844,
                               status='Active',
                               ordRef=oref,
                               tforce='GTC',
                               ordtype='Limit')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=99844,
        trader=traders[0],
        tforce='FOK')
    Cancel_Order(market=pytest.MarketID_Enacted,
                 trader=traders[1], orderId=ordId)
    time.sleep(4)
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val'],
                           conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=15)
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=100291,
        trader=traders[1],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=100291,
        trader=traders[0],
        tforce='GTC')
    assert WaitMarkPriceUpdate(pytest.MarketID_Enacted, 100000) is True
    allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    a = [x for x in allevts if hasattr(x, 'auction') and
         x.auction.market_id == pytest.MarketID_Enacted
         and x.auction.trigger == conftest.auctionTriggerDict.get(
        'Price')['Val']]
    assert len(a) > 0
    assert WaitMarkPriceUpdate(pytest.MarketID_Enacted,
                               100291) is True
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=106, side='Buy',
        price=110000,
        trader=traders[3],
        tforce='GTC')
    Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                        size=3,
                        side='Buy',
                        trader=traders[3],
                        tforce='GTC',
                        pegRef='bestBidPrice',
                        pegOffset=-900,
                        )
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val'],
                           conftest.busEventTypeDict.get('Txfer')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList)
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=5,
                       price=108500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    assert EBusCheckAuctionEnd(auct_ebus,
                               marketId=pytest.MarketID_Enacted) is True
    # assert WaitMarkPriceUpdate(pytest.MarketID_Enacted, 100650) is True
    time.sleep(2)
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='MonitorAuction')
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList)
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=125,
                       price=95000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    assert EBusCheckAuctionEnd(auct_ebus,
                               marketId=pytest.MarketID_Enacted) is True
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=140,
                       price=110000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')

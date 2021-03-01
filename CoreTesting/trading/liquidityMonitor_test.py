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
        CheckMarketData, EndOpenAuction

):
    for trader in traders[:3]:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=100)
        print(trader, "- ", pubKey)
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
    # evtBusTypeList = [
    #     conftest.busEventTypeDict.get('Auction')['Val']]
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=50000000)
    pytest.MarketID_Enacted = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed')
    EndOpenAuction(pytest.MarketID_Enacted, traders)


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
     -1000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_OpenAuctionLP(
        grpc_stub_trd_data, order_param,
        DepositAsset,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, GetMarkPrice, EndOpenAuction,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Liquidity is provided during an Opening Auction only.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('Order')['Val'],
        conftest.busEventTypeDict.get('RiskFactor')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=35)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -50],
                             [7, 'midPrice', -50]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 50],
                            [5, 'midPrice', 50]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    allevts = EBusGetAllEvents(ebus)
    print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    # check marketValue proxy
    ts = CalcAssertTargetStakeForMarket(
        busEvents=allevts,
        marketId=newMarketId)
    print(ts)
    txfrList = GetTxfrBalListFromEBus(
        allevts,
        fromAcct=pubKey,
        toAcct=pubKey)
    lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 525),
                    (conftest.txferTypeDict.get('LiqDistFee')['Name'], 495),
                    (conftest.txferTypeDict.get('LiqDistFee')['Name'], 1020)]
    txfrFList = [x in txfrList for x in lfeedistList]
    assert any(txfrFList)
    time.sleep(5)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '7289564'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '42511570'


# @pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/3042")
@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -1000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_OpenAuctLPGFA(
        grpc_stub_trd_data, order_param,
        DepositAsset, Pegged_Order_Submit,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, GetMarkPrice, EndOpenAuction,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Liquidity is provided during an Opening Auction only.
    GFA orders are also provided by the LP.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('Order')['Val'],
        conftest.busEventTypeDict.get('RiskFactor')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=35)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [7, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [5, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=1800,
                       side='Sell',
                       trader=ruser,
                       tforce='GFA')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=9800,
                       side='Buy',
                       trader=traders[1],
                       tforce='GFA')
    EndOpenAuction(newMarketId, traders)
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=1250,
                       side='Sell',
                       trader=traders[0],
                       tforce='GTC')
    allevts = EBusGetAllEvents(ebus)
    print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    # check marketValue proxy
    # ts = CalcAssertTargetStakeForMarket(
    #     busEvents=allevts,
    #     marketId=newMarketId)
    txfrList = GetTxfrBalListFromEBus(
        allevts,
        fromAcct=pubKey,
        toAcct=pubKey)
    lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 525),
                    (conftest.txferTypeDict.get('LiqDistFee')['Name'], 495),
                    (conftest.txferTypeDict.get('LiqDistFee')['Name'], 1020)]
    txfrFList = [x in txfrList for x in lfeedistList]
    assert any(txfrFList)
    time.sleep(5)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '7289564'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '42511570'


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -1000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_OpenAuctLPPegged(
        grpc_stub_trd_data, order_param,
        DepositAsset, Pegged_Order_Submit,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, GetMarkPrice, EndOpenAuction,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Liquidity is provided during an Opening Auction only.
    Pegged and GFA orders are also provided by the LP.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('Order')['Val'],
        conftest.busEventTypeDict.get('RiskFactor')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=35)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -50],
                             [7, 'midPrice', -50]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 50],
                            [5, 'midPrice', 50]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    Pegged_Order_Submit(market=newMarketId,
                        size=1000,
                        side='Buy',
                        trader=ruser,
                        tforce='GTC',
                        pegRef='bestBidPrice',
                        pegOffset=-50,
                        )
    EndOpenAuction(newMarketId, traders)
    allevts = EBusGetAllEvents(ebus)
    print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    # check marketValue proxy
    # ts = CalcAssertTargetStakeForMarket(
    #     busEvents=allevts,
    #     marketId=newMarketId)
    txfrList = GetTxfrBalListFromEBus(
        allevts,
        fromAcct=pubKey,
        toAcct=pubKey)
    lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 525),
                    (conftest.txferTypeDict.get('LiqDistFee')['Name'], 495),
                    (conftest.txferTypeDict.get('LiqDistFee')['Name'], 1020)]
    txfrFList = [x in txfrList for x in lfeedistList]
    assert any(txfrFList)
    time.sleep(5)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '6190930'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '43610204'


# @pytest.mark.issue(reason="https://github.com/vegaprotocol/vega/issues/3064")
@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/3065")
@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_LPOpenAuctThenContTrading(
        grpc_stub_trd_data, order_param, GetPartyAccountBal,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, Get_Order_ById, EndOpenAuction, GetMarketData,
        CheckMarketData, GetOrdersByParty, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, wallet_create_auth, DepositAsset
):
    """
    Provides Liquidity in both OpenAuction and Cont. trading.
    Liquidity provided in Cont. trading replaces the liq.
    from Opening Auction.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('Order')['Val'],
        conftest.busEventTypeDict.get('MarketUpdated')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.04'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -50]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 50]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict_init = GetLPResponseData(lp)
    print(lpdict_init)

    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=10)
    bshape = [[10, 'bestBidPrice', -10]]
    sshape = [[10, 'bestOfferPrice', 20]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=200000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=10000,
                       side='Sell',
                       trader=traders[2],
                       tforce='GFN')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=9000,
                       side='Buy',
                       trader=traders[1],
                       tforce='GFN')
    # MarketDepthStream(mdstrm)
    allevts = EBusGetAllEvents(ebus)
    print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    time.sleep(3)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '200000'
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict_init.get(bs):
            response = Get_Order_ById(ordId)
            assert response.get('status') == \
                   conftest.statusDict['Cancelled']['Name']


@pytest.mark.skip("will not be possible due to liq monitoring")
@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_LPContTrading(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus, DepositAsset,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, EndOpenAuction, wallet_create_auth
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
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed')
    EndOpenAuction(newMarketId, traders)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=15)
    bshape = [[22, 'midPrice', -8],
              [64, 'midPrice', -9]]
    sshape = [[45, 'midPrice', 12],
              [66, 'midPrice', 13]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=195000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    allevts = EBusGetAllEvents(ebus)
    print(allevts)
    assert '' not in lpdict.get('sells')
    assert '' not in lpdict.get('buys')


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_FailAmendLPCont(
        grpc_stub_trd_data, Get_Order_ById, Cancel_Order, order_param,
        CheckOrderOnStream, Amend_Order, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity,
        GetLiqProvOrders, GetLPResponseData, EndOpenAuction
):
    """
    LP Orders cannot be amended so attempt to amend them fails
    during Cont. trading.
    """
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
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    response = Get_Order_ById(lpdict.get('sells')[0])
    print(response)
    Amend_Order(market=newMarketId,
                trader=traders[2],
                orderId=lpdict.get('sells')[0],
                sizeDelta=20)
    time.sleep(3)
    response = Get_Order_ById(lpdict.get('sells')[0])
    print(response)
    Cancel_Order(market=newMarketId,
                 trader=traders[2], orderId=lpdict.get('sells')[1])
    time.sleep(3)
    response = Get_Order_ById(lpdict.get('sells')[1])
    print(response)


# TO DO - set assertions for the amend/cancel failures


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_ZeroCommitment(
        grpc_stub_trd_data, order_param, EndOpenAuction,
        CheckOrderOnStream, GetTxfrBalListFromEBus, wallet_create_auth,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        DepositAsset, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision shapes but zero commitment.
    LP Submission is Rejected
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 0
    liqProvDict['fee'] = '0.02'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    # check no Bond account created


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_CeaseLPOpenAuction(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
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
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=25)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -50],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)

    bshape = [[2, 'bestBidPrice', -15],
              [8, 'midPrice', -25]]
    sshape = [[15, 'bestOfferPrice', 45],
              [19, 'midPrice', 65]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=0, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    EndOpenAuction(newMarketId, traders)

    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    allevts = EBusGetAllEvents(auct_ebus)
    print(allevts)
    # check Bond account 0
    # check all orders are Cancelled
    # check gen account back to 5000000
    # check allowed to cancel


# @pytest.mark.issue(reason="https://github.com/vegaprotocol/vega/issues/3006")
@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_CeaseLPCont(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Stops providing initial liquidity when sending
    additional liquidity with zero commitment during
    Cont. Trading.
    """
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=50)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    bshape = [[2, 'bestBidPrice', -15],
              [8, 'midPrice', -25]]
    sshape = [[15, 'bestOfferPrice', 45],
              [19, 'midPrice', 65]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=0, fee='0.01', buyshape=bshape,
                     sellshape=sshape)

    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    allevts = EBusGetAllEvents(auct_ebus)
    print(allevts)
    # check Bond account 0
    # check all orders are Cancelled
    # check gen account back to 5000000
    # check allowed to cancel


# @pytest.mark.issue(reason="https://github.com/vegaprotocol/vega/issues/3006")
@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_DecreaseCommitLPCont(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Decrease the commitment from initial liquidity when sending
    additional liquidity with smaller commitment amount.
    """
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=5000000)
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=50)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -900]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    bshape = [[20, 'bestBidPrice', -15],
              [80, 'midPrice', -2005]]
    sshape = [[80, 'bestOfferPrice', 45],
              [20, 'midPrice', 65]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=100000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    allevts = EBusGetAllEvents(auct_ebus)
    print(allevts)
    # check Bond account 0


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_IncreaseCommitInsuffFundsCont(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Try to increase the commitment from initial liquidity when sending
    additional liquidity with greater commitment amount,
    but not sufficient funds in Gen. account.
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
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=50)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [7, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    bshape = [[20, 'bestBidPrice', -15],
              [80, 'midPrice', -2005]]
    sshape = [[80, 'bestOfferPrice', 45],
              [20, 'midPrice', 65]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=590001, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    allevts = EBusGetAllEvents(auct_ebus)
    print(allevts)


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
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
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
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000)
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=20)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500],
                             [2, 'midPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500],
                            [13, 'midPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    allevts = EBusGetAllEvents(auct_ebus)
    print(allevts)
    # check LP is Rejected
    # check Gen balance
    # check Bond account exists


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
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    LP Submission with the negative fees
    LP Submission is Rejected
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    # auct_ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=20)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '-0.05'
    liqProvDict['bshape'] = [[82, 'bestBidPrice', -5],
                             [82, 'midPrice', -5]]
    liqProvDict['shape'] = [[73, 'bestOfferPrice', 5],
                            [53, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    # allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    # check LP is Rejected
    # check Gen balance
    # check Bond account exists


# @pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3045")
@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_MultiTraderLPSameFees(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, GetMarketData,
        CheckMarketData, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Two traders provide liquidity for the same market
    during an Opening Auction.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    ruser_1 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_1, conftest.good_pass)
    conftest.walletsPubKeys[ruser_1] = pubKey
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    # auct_ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=20)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.02'
    liqProvDict['bshape'] = [[10, 'bestBidPrice', -10],
                             [13, 'midPrice', -15]]
    liqProvDict['shape'] = [[10, 'bestOfferPrice', 20],
                            [13, 'midPrice', 10]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    bshape = [[10, 'bestBidPrice', -10],
              [13, 'midPrice', -15]]
    sshape = [[10, 'bestOfferPrice', 20],
              [13, 'bestOfferPrice', 10]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser_1,
                     commitment=200000, fee='0.02', buyshape=bshape,
                     sellshape=sshape)
    EndOpenAuction(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lp = GetLiqProvOrders(partyId=ruser_1, marketId=newMarketId)
    print(lp)
    # allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    # check Gen bal fees distribution


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_MultiTraderLPDiffFees(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, GetMarketData,
        CheckMarketData,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Three traders provide liquidity for the same market
    during an Opening Auction. They all supply
    different fees.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    ruser_1 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_1, conftest.good_pass)
    conftest.walletsPubKeys[ruser_1] = pubKey
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    ruser_2 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_2, conftest.good_pass)
    conftest.walletsPubKeys[ruser_2] = pubKey
    DepositAsset(partyId=ruser_2,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    # auct_ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=30)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 10000
    liqProvDict['fee'] = '0.05'
    liqProvDict['bshape'] = [[10, 'bestBidPrice', -5],
                             [13, 'midPrice', -5]]
    liqProvDict['shape'] = [[10, 'bestOfferPrice', 5],
                            [13, 'midPrice', 10]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    bshape = [[10, 'bestBidPrice', -10],
              [13, 'midPrice', -15]]
    sshape = [[10, 'bestOfferPrice', 20],
              [13, 'bestOfferPrice', 10]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser_1,
                     commitment=15000, fee='0.04', buyshape=bshape,
                     sellshape=sshape)
    bshape = [[10, 'bestBidPrice', -10],
              [13, 'midPrice', -15]]
    sshape = [[10, 'bestOfferPrice', 20],
              [13, 'bestOfferPrice', 10]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser_2,
                     commitment=12000, fee='0.07', buyshape=bshape,
                     sellshape=sshape)
    EndOpenAuction(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lp = GetLiqProvOrders(partyId=ruser_1, marketId=newMarketId)
    print(lp)
    lp = GetLiqProvOrders(partyId=ruser_2, marketId=newMarketId)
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
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    LP Submission with the invalid buy/sell shapes
    LP Submission is Rejected
    """
    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 1000000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', 5],
                             [5, 'bestBidPrice', 15]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', -5],
                            [25, 'bestOfferPrice', -15]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)
    # check status of the LP submission
    # check bond/gen account balances


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_LargeShapesProportions(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, wallet_create_auth, GetMarketData,
        CheckMarketData, EndOpenAuction, EBusGetAllEvents,
        DepositAsset, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision with large shapes and proportions.
    LP Submission is accepted.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=5000000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 300000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[7, 'bestBidPrice', -5],
                             [7, 'midPrice', -3],
                             [867, 'midPrice', -4],
                             [153, 'midPrice', -2],
                             [83, 'bestBidPrice', -2],
                             [45, 'bestBidPrice', -9],
                             [55, 'bestBidPrice', -7],
                             [35, 'midPrice', -11]]
    liqProvDict['shape'] = [[3, 'bestOfferPrice', 5],
                            [13, 'midPrice', 7],
                            [952, 'bestOfferPrice', 8],
                            [911, 'midPrice', 9],
                            [413, 'bestOfferPrice', 5],
                            [4113, 'midPrice', 3]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)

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
async def test_MidPriceOnlyShape(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EndOpenAuction, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision where shapes are
    only referencing midPrice
    LP Submission is Accepted.
    """
    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 100000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[20, 'midPrice', -500]]
    liqProvDict['shape'] = [[35, 'midPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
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
        NewMarket, GetMarkPrice, EndOpenAuction, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision shapes but proportion
    for one of the shape is 0.
    LP Submission is Rejected
    """
    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 1000000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[1, 'bestBidPrice', -5]]
    liqProvDict['shape'] = [[0, 'bestOfferPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)

    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=900,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=2500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')


# @pytest.mark.lm
@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_WithdrawGenAccTradeLps(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, wallet_create_auth,
        Limit_Order_Submit, Pegged_Order_Submit, GetPartyAccountBal,
        NewMarket, GetMarkPrice, EndOpenAuction, GetMarketData,
        CheckMarketData, WithdrawAsset, EBusGetAllEvents,
        DepositAsset, GetSubStreamAcc, GetLiqProvOrders
):
    """
    Provides Liquidity Provision but withdraws
    all the funds from the Gen. acc.
    LP Submission is accepted.
    LP orders are being traded
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -50],
                             [7, 'midPrice', -50]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 50],
                            [5, 'midPrice', 50]]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=25)
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=30, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders, duration=25)
    time.sleep(5)
    accbal = int(GetPartyAccountBal(trader=ruser, accType='General',
                                    asset=pytest.AssetID_Enacted))
    if accbal:
        accs = await asyncio.get_event_loop(). \
            run_in_executor(_executor,
                            conftest.acc_sub,
                            '!',
                            conftest.walletsPubKeys[ruser],
                            pytest.AssetID_Enacted,
                            'General',
                            grpc_stub_trd_data)
        WithdrawAsset(trader=ruser,
                      assetId=pytest.AssetID_Enacted,
                      amount=accbal)
        assert GetSubStreamAcc(accs, pytest.AssetID_Enacted, 'General', 0) \
               is True, "General acc bal for asset: {} not set to 0".format(
            pytest.AssetID_Enacted)
    else:
        assert False, f"No Gen. acc bal for: {pubKey}"

    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    Limit_Order_Submit(market=newMarketId,
                       size=2720,
                       price=9500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    allevts = EBusGetAllEvents(auct_ebus)
    print(allevts)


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
        NewMarket, GetMarkPrice, EndOpenAuction, GetMarketData,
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
                 amount=1)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=100)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 100000
    liqProvDict['fee'] = '0.05'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=ruser,
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)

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
        Limit_Order_Submit, Pegged_Order_Submit,
        NewMarket, GetMarkPrice,
        CheckMarketData, EndOpenAuction, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision without the Buy shape
    LP Submission is Rejected.
    """
    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 1000000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[]]
    liqProvDict['shape'] = [[10, 'bestOfferPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)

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
        NewMarket, GetMarkPrice, EndOpenAuction, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision without the Sell shape
    LP Submission is Rejected.
    """
    # auct_evtBusTypeList = [
    #     conftest.busEventTypeDict.get('Auction')['Val'],
    #     conftest.busEventTypeDict.get('Account')['Val'],
    #     conftest.busEventTypeDict.get('MarketData')['Val'],
    #     conftest.busEventTypeDict.get('MarketCreated')['Val'],
    #     conftest.busEventTypeDict.get(
    #         'LiqProvision')['Val'],
    #     conftest.busEventTypeDict.get('Txfer')['Val']]
    # auct_ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=25)

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 1000000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500]]
    liqProvDict['shape'] = [[]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)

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
async def test_LPInValidThenValid(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus, EndOpenAuction,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision which gets Rejected.
    Trader resubmits LP which gets Accepted and LP
    is Active.
    """

    evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val'],
                      conftest.busEventTypeDict.get(
                          'LiqProvision')['Val'],
                      ]

    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 1000000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500]]
    liqProvDict['shape'] = [[]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    bshape = [[10, 'bestBidPrice', -10],
              [13, 'midPrice', -15]]
    sshape = [[10, 'bestOfferPrice', 20],
              [13, 'bestOfferPrice', 10]]
    ProvideLiquidity(marketId=newMarketId, trader=traders[2],
                     commitment=200000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    EndOpenAuction(newMarketId, traders)
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=1900,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=1500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    evts = EBusGetAllEvents(ebus)
    print(evts)
    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)
    # check LP Active, Bond


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_LPValidThenInvalid(
        grpc_stub_trd_data, order_param, wallet_create_auth,
        CheckOrderOnStream, GetTxfrBalListFromEBus, EndOpenAuction,
        Limit_Order_Submit, Pegged_Order_Submit, DepositAsset,
        NewMarket, GetMarkPrice, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision which is Accepted.
    Trader resubmits LP which gets Rejected.
    """

    evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val'],
                      conftest.busEventTypeDict.get(
                          'LiqProvision')['Val'],
                      ]

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    bshape = [[10, 'bestBidPrice', 10],
              [13, 'midPrice', -15]]
    sshape = [[10, 'bestOfferPrice', -20],
              [13, 'bestOfferPrice', 10]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=200000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    EndOpenAuction(newMarketId, traders)
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=1900,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=1500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    evts = EBusGetAllEvents(ebus)
    print(evts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    # check LP is still active, commitment etc.


@pytest.mark.asyncio
async def test_CloseOutLPTraderCont(
        Limit_Order_Submit,
        CheckTradesForParty,
        CheckPositionsForParty, ProvideLiquidity,
        grpc_stub_trd_data, EndOpenAuctBookOpen,
        CheckTraderAcctBal, EBusGetAllEvents,
        AssertLastTrade, wallet_create_auth,
        GetTxfrBalListFromEBus, NewMarket,
        CheckMarketData, CheckMarketAcctBal,
        CheckNetworkOrder, DepositAsset, GetLiqProvOrders):
    """
    Trader has been closed out shortly after
    providing Liquidity during Cont. Trading.
    """
    ruser_4 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_4, conftest.good_pass)
    conftest.walletsPubKeys[ruser_4] = pubKey
    DepositAsset(partyId=ruser_4,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    ruser_5 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_5, conftest.good_pass)
    conftest.walletsPubKeys[ruser_5] = pubKey
    print(pubKey)
    DepositAsset(partyId=ruser_5,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=40046)
    # DepositAsset(partyId=ruser_5,
    #              pubKey=pubKey,
    #              assetId='VOTE',
    #              amount=100)
    ruser_6 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_6, conftest.good_pass)
    conftest.walletsPubKeys[ruser_6] = pubKey
    DepositAsset(partyId=ruser_6,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ruser_10 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_10, conftest.good_pass)
    conftest.walletsPubKeys[ruser_10] = pubKey
    DepositAsset(partyId=ruser_10,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    ruser_11 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_11, conftest.good_pass)
    conftest.walletsPubKeys[ruser_11] = pubKey
    DepositAsset(partyId=ruser_11,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketUpdated')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('Trade')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    liqProvDict = dict()
    liqProvDict['provider'] = ruser_5
    liqProvDict['commitment'] = 5000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -50]
                             ]
    liqProvDict['shape'] = [[2, 'bestOfferPrice', 50]
                            ]
    marketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuctBookOpen(marketId, traders)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=25)
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=8000,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(
        market=marketId,
        size=5,
        price=8000,
        side='Sell',
        trader=ruser_11,
        tforce='GTT',
        expireInSecs=120)
    for i in range(0, 2):
        Limit_Order_Submit(market=marketId,
                           size=2,
                           price=10000,
                           side='Sell',
                           trader=ruser_10,
                           tforce='GTC')
    for i in range(0, 1):
        Limit_Order_Submit(market=marketId,
                           size=2,
                           price=6500,
                           side='Sell',
                           trader=ruser_5,
                           tforce='GTC')
        Limit_Order_Submit(market=marketId,
                           size=2,
                           price=6500,
                           side='Buy',
                           trader=ruser_4,
                           tforce='GTC')

    time.sleep(5)
    assert CheckTradesForParty(partyId=ruser_10,
                               direction='buyer',
                               nettradeType='CloseOutGood'
                               ) == 1
    assert CheckTradesForParty(partyId=ruser_5,
                               direction='seller',
                               nettradeType='CloseOutBad'
                               ) == 1
    CheckNetworkOrder(partyId=ruser_5, side='Buy')
    CheckPositionsForParty(ruser_5, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-24339, averageEntryPrice=0)
    CheckMarketAcctBal(marketId=marketId,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='9089')
    AssertLastTrade(marketId=marketId,
                    price='8333',
                    buyer=ruser_5,
                    seller='network',
                    size='6')
    allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[ruser_5],
        toAcct=conftest.walletsPubKeys[ruser_5])
    assert (conftest.txferTypeDict.get('Confiscated')['Name'], 9089) in \
           txfrList
    CheckTraderAcctBal(ruser_5, pytest.AssetID_Enacted,
                       'General', 0)
    CheckTraderAcctBal(ruser_5, pytest.AssetID_Enacted,
                       'Bond', 0)
    CheckTraderAcctBal(ruser_5, pytest.AssetID_Enacted,
                       'Margin', 0)

    DepositAsset(partyId=ruser_5,
                 pubKey=conftest.walletsPubKeys[ruser_5],
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val'],
                      conftest.busEventTypeDict.get(
                          'LiqProvision')['Val'],
                      ]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=25)
    bshape = [[10, 'bestBidPrice', 1000],
              [13, 'midPrice', -1500]]
    sshape = [[10, 'bestOfferPrice', -2000],
              [13, 'bestOfferPrice', 1000]]
    ProvideLiquidity(marketId=marketId, trader=ruser_5,
                     commitment=200000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)
    lp = GetLiqProvOrders(partyId=ruser_5, marketId=marketId)
    print(lp)


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/2946")
@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_ProvideLiquidityCancelAll(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EndOpenAuction, GetMarketData,
        CheckMarketData, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, wallet_create_auth, DepositAsset,
        Cancel_Order, GetOrdersByParty
):
    """
    Provides Liquidity during Opening Auction.
    During Cont. trading trader cancels all
    of the orders for the market.
    """

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)

    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)
    Cancel_Order(market=newMarketId, trader=ruser)
    time.sleep(6)
    jsons = GetOrdersByParty(ruser)
    print(jsons)
    # implement checks


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_RepriceLPOrders(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, Verify_Order,
        Limit_Order_Submit, Get_Order_ById,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EndOpenAuction, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, wallet_create_auth, DepositAsset
):
    """
    Liquidity orders are repriced when reference price
    changes.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    Limit_Order_Submit(market=newMarketId,
                       size=200,
                       price=2400,
                       side='Sell',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=200,
                       price=1200,
                       side='Buy',
                       trader=traders[1],
                       tforce='GTC',
                       )
    lpdict = GetLPResponseData(lp)
    time.sleep(5)
    order = Get_Order_ById(lpdict.get('sells')[0])
    print(order)
    Verify_Order(order,
                 marketId=newMarketId,
                 partyId=ruser,
                 price='2405',
                 tif='GTC',
                 status='Active',
                 side='Sell',
                 kind='Limit')
    order = Get_Order_ById(lpdict.get('sells')[1])
    print(order)
    Verify_Order(order,
                 marketId=newMarketId,
                 partyId=ruser,
                 price='1805',
                 tif='GTC',
                 status='Active',
                 side='Sell',
                 kind='Limit')
    order = Get_Order_ById(lpdict.get('buys')[0])
    print(order)
    Verify_Order(order,
                 marketId=newMarketId,
                 partyId=ruser,
                 price='1195',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')
    order = Get_Order_ById(lpdict.get('buys')[1])
    print(order)
    Verify_Order(order,
                 marketId=newMarketId,
                 partyId=ruser,
                 price='1795',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_WashTradeTradeLP(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, EndOpenAuction,
        Limit_Order_Submit,
        NewMarket, GetOrdersByParty,
        CheckMarketData,
        ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, wallet_create_auth, DepositAsset
):
    """
    Liquidity orders are not Traded as it
    will create a Wash Trade.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=95500000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    # Limit_Order_Submit(market=newMarketId,
    #                    size=100,
    #                    price=800,
    #                    side='Sell',
    #                    trader=traders[0],
    #                    tforce='GTC',
    #                    )
    oref = Limit_Order_Submit(market=newMarketId,
                              size=1300,
                              price=9500,
                              side='Buy',
                              trader=ruser,
                              tforce='GTC',
                              )
    assert CheckOrderOnStream(
        market=newMarketId,
        trader=ruser,
        ordRef=oref,
        size=1300,
        price=9500,
        side='Buy',
        status='Stopped',
        reason='SelfTrading',
        tforce='GTC',
        ordtype='Limit') is not None


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_MarginCheckFailLPAfterUncross(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, EndOpenAuction,
        Limit_Order_Submit,
        NewMarket, GetOrdersByParty,
        CheckMarketData,
        ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, wallet_create_auth, DepositAsset
):
    """
    Liquidity orders fail margin check after uncrossing.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=155000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    # check LP orders not Stopped/Cancelled
    time.sleep(5)
    jsons = GetOrdersByParty(ruser)
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i]['status'] \
               == conftest.statusDict.get('Stopped')['Name']


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_TradeLPInsuffFees(
        grpc_stub_trd_data, order_param, EndOpenAuction,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, wallet_create_auth, DepositAsset
):
    """
    Liquidity orders are not Traded on Uncrossing
    as there are no sufficient funds for the trades.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    print(pubKey)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    print(pubKey)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=85500)
    oref = Limit_Order_Submit(market=newMarketId,
                              size=30,
                              price=9500,
                              side='Buy',
                              trader=ruser,
                              tforce='GTC',
                              )
    assert CheckOrderOnStream(market=newMarketId,
                              trader=ruser,
                              size=1300,
                              price=9500,
                              status='Rejected',
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit',
                              reason='InsufficientFeeFunds'
                              ) is not None

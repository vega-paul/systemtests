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
        rp_logger, NewMarket,
        DepositAsset, grpc_stub_trd_data,
        NewAsset,
        wallet_create_auth,
        EndOpenAuction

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


@pytest.mark.asyncio
async def test_OpenAuctionLP(
        grpc_stub_trd_data,
        DepositAsset,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction,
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
    # # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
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
    lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 630)]
    txfrFList = [x in txfrList for x in lfeedistList]
    assert any(txfrFList)
    time.sleep(2)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '49505529'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '295210'


@pytest.mark.skip("continue with half depoyed half not")
@pytest.mark.asyncio
async def test_TradeAllInitLPOrder(
        grpc_stub_trd_data,
        DepositAsset,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuctBookOpen,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    All of the initial LP orders have been traded
    during Cont. trading.
    """
    evtBusTypeList = [
        # conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Trade')['Val'],
        # conftest.busEventTypeDict.get('Order')['Val'],
        # conftest.busEventTypeDict.get('RiskFactor')['Val'],
        # conftest.busEventTypeDict.get('MarketData')['Val'],
        # conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000)
    ruser_1 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_1, conftest.good_pass)
    conftest.walletsPubKeys[ruser_1] = pubKey
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=300000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 1000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -50],
                             [17, 'midPrice', -50],
                             [8, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 50],
                            [5, 'midPrice', 5],
                            [15, 'bestOfferPrice', 10],
                            [25, 'midPrice', 15]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8],
        liqProv=liqProvDict)
    EndOpenAuctBookOpen(newMarketId, traders)
    bshp = [[2, 'bestBidPrice', -3],
            [7, 'midPrice', -12]]
    sshp = [[13, 'bestOfferPrice', 15],
            [5, 'midPrice', 15]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser_1,
                     commitment=60000, fee='0.02', buyshape=bshp,
                     sellshape=sshp, ref="lp2")
    EndOpenAuctBookOpen(newMarketId, traders)
    time.sleep(2)
    Limit_Order_Submit(market=newMarketId,
                       size=2,
                       price=1300,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=2,
                       price=800,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=1050,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=1060,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    # lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    # print(lp)
    # lpdict = GetLPResponseData(lp)
    # assert '' not in lpdict.get('sells')
    # assert conftest.liqProvisionDict.get('Active')['Name'] in \
    #        lpdict.get('status')
    # assert '' not in lpdict.get('buys')
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=15)
    for i in range(2):
        Limit_Order_Submit(market=newMarketId,
                           size=10,
                           price=1300 * (i + 1),
                           side='Sell',
                           trader=traders[1],
                           tforce='GTC',
                           )
        Limit_Order_Submit(market=newMarketId,
                           size=10,
                           price=800 * (i + 1),
                           side='Buy',
                           trader=traders[1],
                           tforce='GTC',
                           )
        Limit_Order_Submit(market=newMarketId,
                           size=5,
                           price=1000 * (i + 1),
                           side='Sell',
                           trader=traders[0],
                           tforce='GTC',
                           )
        Limit_Order_Submit(market=newMarketId,
                           size=5,
                           price=1100 * (i + 1),
                           side='Buy',
                           trader=traders[1],
                           tforce='GTC',
                           )
    allevts = EBusGetAllEvents(ebus)
    print(allevts)
    # txfrList = GetTxfrBalListFromEBus(
    #     allevts,
    #     fromAcct=pubKey,
    #     toAcct=pubKey)
    # lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 630)]
    # txfrFList = [x in txfrList for x in lfeedistList]
    # assert any(txfrFList)
    # time.sleep(2)
    # assert GetPartyAccountBal(
    #     ruser, 'Bond', pytest.AssetID_Enacted,
    #     marketId=newMarketId) == '200000'
    # assert GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted) == '49505529'
    # assert GetPartyAccountBal(
    #     ruser, 'Margin', pytest.AssetID_Enacted) == '295210'


@pytest.mark.asyncio
async def test_OpenAuctLPGFA(
        grpc_stub_trd_data,
        DepositAsset,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction,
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
                       price=980,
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
    time.sleep(5)
    # print(allevts)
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
    lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 631),
                    (conftest.txferTypeDict.get('LiqDistFee')['Name'], 314),
                    (conftest.txferTypeDict.get('LiqDistFee')['Name'], 317),
                    ]
    txfrFList = [x in txfrList for x in lfeedistList]
    assert any(txfrFList)

    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '49573740'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '226911'


@pytest.mark.asyncio
async def test_OpenAuctLPPegged(
        grpc_stub_trd_data,
        DepositAsset, Pegged_Order_Submit,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuctBookOpen,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Liquidity is provided during an Opening Auction.
    Pegged order is also provided by the LP during
    Open Auction which contributes to the party's LP.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=35)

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
    EndOpenAuctBookOpen(newMarketId, traders)
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' in lpdict.get('buys')
    # check marketValue proxy
    # ts = CalcAssertTargetStakeForMarket(
    #     busEvents=allevts,
    #     marketId=newMarketId)
    # txfrList = GetTxfrBalListFromEBus(
    #     allevts,
    #     fromAcct=pubKey,
    #     toAcct=pubKey)
    # lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 630)]
    # txfrFList = [x in txfrList for x in lfeedistList]
    # assert any(txfrFList)
    time.sleep(5)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '49172208'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '627792'


@pytest.mark.asyncio
async def test_OpenAuctLPPeggedGTT(
        grpc_stub_trd_data,
        DepositAsset, Pegged_Order_Submit,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuctBookOpen,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Liquidity is provided during an Opening Auction.
    Pegged GTT order is also provided by the LP during
    Order expires before the Open Auction ends so
    it doesn't contributes to the party's LP.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=35)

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
    EndOpenAuctBookOpen(newMarketId, traders)
    Pegged_Order_Submit(market=newMarketId,
                        size=50,
                        side='Buy',
                        trader=ruser,
                        tforce='GTT',
                        pegRef='bestBidPrice',
                        pegOffset=-50,
                        expireInSecs=5
                        )
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    time.sleep(6)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')

    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '49532199'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '267801'


@pytest.mark.asyncio
async def test_ContLPPegged(
        grpc_stub_trd_data,
        DepositAsset, Pegged_Order_Submit,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuctBookOpen,
        wallet_create_auth, EBusGetAllEvents,
        Get_Order_ById, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Liquidity is provided during an Opening Auction.
    Pegged order is also provided by the LP
    during Cont. trading and that order counts
    towards the party's LP.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=35)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -3],
                             [7, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [5, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuctBookOpen(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict_init = GetLPResponseData(lp)
    print(lpdict_init)
    Pegged_Order_Submit(market=newMarketId,
                        size=50,
                        side='Buy',
                        trader=ruser,
                        tforce='GTC',
                        pegRef='bestBidPrice',
                        pegOffset=-10,
                        )
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    time.sleep(5)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '49585517'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '214483'
    bsList = ['buys', 'sells']
    for ordId in lpdict_init.get('buys'):
        response = Get_Order_ById(ordId)
        assert response.get('status') == \
               conftest.statusDict['Cancelled']['Name']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            response = Get_Order_ById(ordId)
            assert response.get('status') == \
                   conftest.statusDict['Active']['Name']


# @pytest.mark.issue(reason="https://github.com/vegaprotocol/vega/issues/3064")
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3065")
@pytest.mark.asyncio
async def test_LPOpenAuctThenContTrading(
        grpc_stub_trd_data, GetPartyAccountBal,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit,
        NewMarket, Get_Order_ById, EndOpenAuction,
        CheckMarketData, GetOrdersByParty, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, wallet_create_auth, DepositAsset
):
    """
    Provides Liquidity in both OpenAuction and Cont. trading.
    Liquidity provided in Cont. trading replaces the liq.
    from Opening Auction.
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
    lpdict_init = GetLPResponseData(lp)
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
    bshape = [[10, 'bestBidPrice', -10]]
    sshape = [[5, 'bestOfferPrice', 20]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=20000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    # MarketDepthStream(mdstrm)
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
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
@pytest.mark.asyncio
async def test_LPContTrading(
        grpc_stub_trd_data,
        CheckOrderOnStream, GetTxfrBalListFromEBus, DepositAsset,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, EndOpenAuction, wallet_create_auth
):
    """
    Provides Liquidity Cont. trading only
    """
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
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    assert '' not in lpdict.get('sells')
    assert '' not in lpdict.get('buys')


@pytest.mark.asyncio
async def test_FailAmendCancelLPCont(
        grpc_stub_trd_data, Get_Order_ById, Cancel_Order,
        CheckOrderOnStream, Amend_Order, GetTxfrBalListFromEBus,
        Limit_Order_Submit, EndOpenAuctBookOpen, MarketDepthStream,
        NewMarket, GetMarketData,
        CheckMarketData, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity,
        GetLiqProvOrders, GetLPResponseData
):
    """
    LP Orders cannot be amended so attempt to amend them fails
    during Cont. trading.
    """
    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuctBookOpen(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    Amend_Order(market=newMarketId,
                trader=traders[2],
                orderId=lpdict.get('sells')[0],
                sizeDelta=20,
                price=3000,
                timeInForce='Unspecified')
    time.sleep(3)
    response = Get_Order_ById(lpdict.get('sells')[0])
    # assert response['size'] == '11355'
    # assert response['price'] == '2505'
    assert response['timeInForce'] == conftest.tifDict.get(
        'GTC')['Name']
    Cancel_Order(market=newMarketId,
                 trader=traders[2], orderId=lpdict.get('sells')[0])
    time.sleep(3)
    response = Get_Order_ById(lpdict.get('sells')[0])
    assert response['status'] == conftest.statusDict.get(
        'Active')['Name']


# TO DO - set assertions for the amend/cancel failures

@pytest.mark.asyncio
async def test_ZeroCommitment(
        grpc_stub_trd_data, EndOpenAuction,
        CheckOrderOnStream, EndOpenAuctBookOpen, wallet_create_auth,
        Limit_Order_Submit, GetLPResponseData,
        NewMarket, GetPartyAccountBal,
        CheckMarketData, EBusGetAllEvents,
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
    EndOpenAuctBookOpen(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '500000'
    # check no Bond account created


@pytest.mark.asyncio
async def test_CeaseLPOpenAuction(
        grpc_stub_trd_data,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetLPResponseData, MarketDepthStream,
        NewMarket, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, GetPartyAccountBal, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Stops providing initial liquidity when sending
    additional liquidity with zero commitment during
    an Opening Auction.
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

    # bshape = [[2, 'bestBidPrice', -15],
    #           [8, 'midPrice', -25]]
    # sshape = [[15, 'bestOfferPrice', 45],
    #           [19, 'midPrice', 65]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=0, fee=None, buyshape=None,
                     sellshape=None)
    EndOpenAuction(newMarketId, traders)

    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    # allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    time.sleep(3)
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '0'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '5000000'
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '0'
    assert conftest.liqProvisionDict.get('Cancelled')['Name'] in \
           lpdict.get('status')
    # check Bond account 0
    # check all orders are Cancelled
    # check gen account back to 5000000
    # check allowed to cancel


@pytest.mark.asyncio
async def test_CeaseLPBellowTargetStake(
        grpc_stub_trd_data,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetPartyAccountBal,
        NewMarket, GetMarkPrice, EndOpenAuctBookOpen,
        CheckMarketData, GetLPResponseData, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Party tries to stops providing LP, but the
    request is Rejected as it is below the target
    stake threshold.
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
    liqProvDict['commitment'] = 15000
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
    EndOpenAuctBookOpen(newMarketId, traders)
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=0, buyshape=None,
                     sellshape=None)

    # allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    time.sleep(3)
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '14541'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '4970459'
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '15000'
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    # check Bond account 0
    # check all orders are Cancelled
    # check gen account back to 5000000
    # check allowed to cancel


@pytest.mark.asyncio
async def test_CeaseLPAboveTargetStake(
        grpc_stub_trd_data, CheckMarketData,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetPartyAccountBal,
        NewMarket, EndOpenAuctBookOpen,
        GetOrdersByParty, GetLPResponseData, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Party tries to stops providing LP, the
    request is Accepted as it is above the target
    stake threshold.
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
                 amount=90000000)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser_1
    liqProvDict['commitment'] = 26000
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
    bshape = [[2, 'bestBidPrice', -15],
              [8, 'midPrice', -25]]
    sshape = [[15, 'bestOfferPrice', 45],
              [19, 'midPrice', 65]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=15000, fee='0.02',
                     buyshape=bshape,
                     sellshape=sshape)
    EndOpenAuctBookOpen(newMarketId, traders)
    CheckMarketData(marketId=newMarketId, sstake='41000')
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=0, buyshape=None,
                     sellshape=None)

    # allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    time.sleep(5)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    jsons = GetOrdersByParty(ruser)
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i]['status'] \
               == conftest.statusDict.get('Cancelled')['Name'] or \
               jsons['orders'][i]['status'] \
               == conftest.statusDict.get('Rejected')['Name']
    CheckMarketData(marketId=newMarketId, sstake='26000')
    # assert GetPartyAccountBal(
    #     ruser, 'Margin', pytest.AssetID_Enacted) == '0'
    # assert GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted) == '499850'
    assert conftest.liqProvisionDict.get('Cancelled')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '0'
    # check Bond account 0
    # check all orders are Cancelled
    # check gen account back to 5000000
    # check allowed to cancel


@pytest.mark.asyncio
async def test_DecreaseCommitSuffFunds(
        grpc_stub_trd_data, Get_Order_ById,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetPartyAccountBal,
        NewMarket, GetOrdersByParty, EndOpenAuctBookOpen,
        CheckMarketData, GetLPResponseData, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Decrease the commitment from initial liquidity when sending
    additional liquidity with smaller commitment amount.
    Party has sufficient funds for the margin.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)
    ruser_1 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_1, conftest.good_pass)
    conftest.walletsPubKeys[ruser_1] = pubKey
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser_1
    liqProvDict['commitment'] = 27000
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
    bshape = [[2, 'bestBidPrice', -15],
              [8, 'midPrice', -25]]
    sshape = [[15, 'bestOfferPrice', 4],
              [19, 'midPrice', 5]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=15000, fee='0.02',
                     buyshape=bshape,
                     sellshape=sshape)
    EndOpenAuctBookOpen(newMarketId, traders)
    CheckMarketData(marketId=newMarketId, sstake='42000')
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=10000, fee='0.03', buyshape=bshape,
                     sellshape=sshape)

    # allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    time.sleep(5)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            response = Get_Order_ById(ordId)
            assert response.get('status') == \
                   conftest.statusDict['Active']['Name']
    # jsons = GetOrdersByParty(ruser)
    # if not jsons['orders']:
    #     assert False, "Expected orders but got none"
    # for i in range(0, len(jsons['orders'])):
    #     assert jsons['orders'][i]['status'] \
    #            == conftest.statusDict.get('Cancelled')['Name'] or \
    #            jsons['orders'][i]['status'] \
    #            == conftest.statusDict.get('Rejected')['Name']
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '9694'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '89980306'
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '10000'
    CheckMarketData(marketId=newMarketId, sstake='37000')
    # check Bond account 0
    # check all orders are Cancelled
    # check gen account back to 5000000
    # check allowed to cancel


@pytest.mark.asyncio
async def test_DecreaseCommitInSuffFunds(
        grpc_stub_trd_data,
        CheckOrderOnStream, DepositAsset, Get_Order_ById,
        Limit_Order_Submit, GetPartyAccountBal,
        NewMarket, GetOrdersByParty, EndOpenAuctBookOpen,
        CheckMarketData, GetLPResponseData, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Decrease the commitment from initial liquidity when sending
    additional liquidity with smaller commitment amount.
    Party has insufficient funds for the margin.
    LP Submission is Rejected, but the initial LP
    is preserved.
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
                 amount=90000000)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser_1
    liqProvDict['commitment'] = 27000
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
    bshape = [[2, 'bestBidPrice', -15],
              [8, 'midPrice', -25]]
    sshape = [[15, 'bestOfferPrice', 4],
              [19, 'midPrice', 5]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=15000, fee='0.02',
                     buyshape=bshape,
                     sellshape=sshape)
    EndOpenAuctBookOpen(newMarketId, traders)
    CheckMarketData(marketId=newMarketId, sstake='42000')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '15000'
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            if ordId != '':
                response = Get_Order_ById(ordId)
                assert response.get('status') == \
                       conftest.statusDict['Active']['Name']
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=10000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)

    # allevts = EBusGetAllEvents(auct_ebus)
    # # # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)

    time.sleep(5)
    # jsons = GetOrdersByParty(ruser)
    # if not jsons['orders']:
    #     assert False, "Expected orders but got none"
    # for i in range(0, len(jsons['orders'])):
    #     assert jsons['orders'][i]['status'] \
    #            == conftest.statusDict.get('Cancelled')['Name'] or \
    #            jsons['orders'][i]['status'] \
    #            == conftest.statusDict.get('Rejected')['Name']
    # assert GetPartyAccountBal(
    #     ruser, 'Margin', pytest.AssetID_Enacted) == '4024279'
    # assert GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted) == '85975621'
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '10000'
    CheckMarketData(marketId=newMarketId, sstake='37000')
    # check Bond account 0
    # check all orders are Cancelled
    # check gen account back to 5000000
    # check allowed to cancel


@pytest.mark.asyncio
async def test_IncreaseValidCommit(
        grpc_stub_trd_data, Get_Order_ById,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetPartyAccountBal,
        NewMarket, GetOrdersByParty, EndOpenAuctBookOpen,
        CheckMarketData, GetLPResponseData, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Increase the commitment from initial liquidity when sending
    additional liquidity with larger commitment amount.
    New LP submission is Accepted and Active.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)
    ruser_1 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_1, conftest.good_pass)
    conftest.walletsPubKeys[ruser_1] = pubKey
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser_1
    liqProvDict['commitment'] = 26000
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
    bshape = [[2, 'bestBidPrice', -15],
              [8, 'midPrice', -25]]
    sshape = [[15, 'bestOfferPrice', 45],
              [19, 'midPrice', 65]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=15000, fee='0.02',
                     buyshape=bshape,
                     sellshape=sshape, ref="lp1")
    EndOpenAuctBookOpen(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            if ordId != '':
                response = Get_Order_ById(ordId)
                assert response.get('status') == \
                       conftest.statusDict['Active']['Name']
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=15500, fee='0.03', buyshape=bshape,
                     sellshape=sshape, ref="lp2")

    # allevts = EBusGetAllEvents(auct_ebus)
    # # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            if ordId != '':
                response = Get_Order_ById(ordId)
                assert response.get('status') == \
                       conftest.statusDict['Active']['Name']
    time.sleep(5)
    # jsons = GetOrdersByParty(ruser)
    # if not jsons['orders']:
    #     assert False, "Expected orders but got none"
    # for i in range(0, len(jsons['orders'])):
    #     assert jsons['orders'][i]['status'] \
    #            == conftest.statusDict.get('Cancelled')['Name'] or \
    #            jsons['orders'][i]['status'] \
    #            == conftest.statusDict.get('Rejected')['Name']
    # assert GetPartyAccountBal(
    #     ruser, 'Margin', pytest.AssetID_Enacted) == '0'
    # assert GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted) == '499850'
    # assert conftest.liqProvisionDict.get('Cancelled')['Name'] in \
    #        lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '15500'
    CheckMarketData(marketId=newMarketId, sstake='41500')
    # check Bond account 0
    # check all orders are Cancelled
    # check gen account back to 5000000
    # check allowed to cancel


@pytest.mark.asyncio
async def test_IncreaseInvalidCommitRejected(
        grpc_stub_trd_data, GetPartyAccountBal,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetOrdersByParty,
        NewMarket, GetMarkPrice, EndOpenAuctBookOpen,
        CheckMarketData, GetLPResponseData, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Try to increase the commitment from initial liquidity when sending
    additional liquidity with greater commitment amount,
    but not sufficient funds in Gen. account.
    LP Submission is Rejected.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)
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
    EndOpenAuctBookOpen(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    bshape = [[20, 'bestBidPrice', -15],
              [80, 'midPrice', -2005]]
    sshape = [[80, 'bestOfferPrice', 45],
              [20, 'midPrice', 65]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=90000000,
                     fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    # allevts = EBusGetAllEvents(auct_ebus)
    # # print(allevts)
    time.sleep(5)
    jsons = GetOrdersByParty(ruser)
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i]['status'] \
               == conftest.statusDict.get('Active')['Name']
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '141777'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '89708223'
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '150000'
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_OverCommitment(
        grpc_stub_trd_data, GetOrdersByParty,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetPartyAccountBal,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, GetLPResponseData, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision shapes but commitment is
    greater than the General account balance.
    LP Submission is Rejected
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 110000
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
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    # allevts = EBusGetAllEvents(auct_ebus)
    # # print(allevts)
    lpdict = GetLPResponseData(lp)
    time.sleep(5)
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '0'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '100000'
    assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
           lpdict.get('status')
    # check LP is Rejected
    # check Gen balance
    # check Bond account exists


@pytest.mark.asyncio
async def test_NegativeFee(
        grpc_stub_trd_data, GetPartyAccountBal,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetLPResponseData,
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
                 amount=50000000)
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
    lpdict = GetLPResponseData(lp)
    time.sleep(5)
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '50000000'
    assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
           lpdict.get('status')
    # allevts = EBusGetAllEvents(auct_ebus)
    # # print(allevts)
    # check LP is Rejected
    # check Gen balance
    # check Bond account exists


@pytest.mark.asyncio
async def test_ZeroFee(
        grpc_stub_trd_data, GetPartyAccountBal,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetLPResponseData,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    LP Submission with the zero fees
    LP Submission is Accepted
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    # auct_ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=20)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0'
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
    lpdict = GetLPResponseData(lp)
    time.sleep(5)
    # assert GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted) == '50000000'
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_GtThanMaxFee(
        grpc_stub_trd_data, GetPartyAccountBal,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetLPResponseData,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    LP Submission with the fee bid that is greater
    than the network parameter max liquidity fee
    LP Submission is Rejected
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    # auct_ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=20)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.5'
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
    lpdict = GetLPResponseData(lp)
    time.sleep(5)
    # assert GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted) == '50000000'
    assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_MultiTraderLPSameFees(
        grpc_stub_trd_data, Get_Order_ById,
        CheckOrderOnStream, DepositAsset, GetPartyAccountBal,
        Limit_Order_Submit, GetLPResponseData,
        NewMarket, GetMarkPrice, GetMarketData,
        CheckMarketData, EBusGetAllEvents,
        EndOpenAuctBookOpen, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Two traders provide liquidity for the same market
    during an Opening Auction.
    Both LP Submissions are Active.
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
    EndOpenAuctBookOpen(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    # print(lp)
    lpdict = GetLPResponseData(lp)
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            if ordId != '':
                response = Get_Order_ById(ordId)
                assert response.get('status') == \
                       conftest.statusDict['Active']['Name']
    time.sleep(5)
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '200000'
    lp = GetLiqProvOrders(partyId=ruser_1, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            if ordId != '':
                response = Get_Order_ById(ordId)
                assert response.get('status') == \
                       conftest.statusDict['Active']['Name']
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser_1, 'Bond', pytest.AssetID_Enacted) == '200000'
    CheckMarketData(marketId=newMarketId, sstake='400000')
    # check for equitylikeshare and averageEntry
    # allevts = EBusGetAllEvents(auct_ebus)
    # # print(allevts)
    # check Gen bal fees distribution


@pytest.mark.asyncio
async def test_MultiTraderLPDiffFees(
        grpc_stub_trd_data, Get_Order_ById,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, EBusGetAllEvents,
        NewMarket, GetMarkPrice, GetMarketData,
        CheckMarketData, GetLPResponseData,
        EndOpenAuctBookOpen, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders, GetPartyAccountBal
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
                 amount=50000000)
    ruser_1 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_1, conftest.good_pass)
    conftest.walletsPubKeys[ruser_1] = pubKey
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    ruser_2 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_2, conftest.good_pass)
    conftest.walletsPubKeys[ruser_2] = pubKey
    DepositAsset(partyId=ruser_2,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    # auct_ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=30)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 80000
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
                     commitment=80000, fee='0.04', buyshape=bshape,
                     sellshape=sshape)
    bshape = [[10, 'bestBidPrice', -10],
              [13, 'midPrice', -15]]
    sshape = [[10, 'bestOfferPrice', 20],
              [13, 'bestOfferPrice', 10]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser_2,
                     commitment=90000, fee='0.07', buyshape=bshape,
                     sellshape=sshape)
    EndOpenAuctBookOpen(newMarketId, traders)
    # allevts = EBusGetAllEvents(auct_ebus)
    time.sleep(5)
    # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            if ordId != '':
                response = Get_Order_ById(ordId)
                assert response.get('status') == \
                       conftest.statusDict['Active']['Name']
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '80000'
    lp = GetLiqProvOrders(partyId=ruser_1, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            if ordId != '':
                response = Get_Order_ById(ordId)
                assert response.get('status') == \
                       conftest.statusDict['Active']['Name']
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser_1, 'Bond', pytest.AssetID_Enacted) == '80000'
    lp = GetLiqProvOrders(partyId=ruser_2, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            if ordId != '':
                response = Get_Order_ById(ordId)
                assert response.get('status') == \
                       conftest.statusDict['Active']['Name']
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser_2, 'Bond', pytest.AssetID_Enacted) == '90000'


@pytest.mark.asyncio
async def test_InvalidShape(
        grpc_stub_trd_data, GetLPResponseData,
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
    liqProvDict['commitment'] = 10000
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
    lpdict = GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
           lpdict.get('status')
    # assert GetPartyAccountBal(
    #     ruser_2, 'Bond', pytest.AssetID_Enacted) == '9000'


@pytest.mark.asyncio
async def test_LargeShapesProportions(
        grpc_stub_trd_data, GetLPResponseData,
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
    liqProvDict['commitment'] = 30000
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
    lpdict = GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_OverMaxShapesAllowed(
        grpc_stub_trd_data, GetLPResponseData,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, wallet_create_auth, GetMarketData,
        CheckMarketData, EndOpenAuction, EBusGetAllEvents,
        DepositAsset, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision with shapes that
    are greater than 10, which is max allowed as
    per network parameter.
    LP Submission is Rejected.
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
    liqProvDict['commitment'] = 30000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[7, 'bestBidPrice', -5],
                             [7, 'midPrice', -3],
                             [867, 'midPrice', -4],
                             [153, 'midPrice', -2],
                             [83, 'bestBidPrice', -2],
                             [45, 'bestBidPrice', -9],
                             [55, 'bestBidPrice', -7],
                             [35, 'midPrice', -11],
                             [25, 'bestBidPrice', -9],
                             [23, 'bestBidPrice', -8],
                             [24, 'bestBidPrice', -6]
                             ]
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
    lpdict = GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_MidPriceOnlyShape(
        grpc_stub_trd_data, GetLPResponseData,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, MarketDepthStream,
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
    liqProvDict['commitment'] = 10000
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
    lpdict = GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_ZeroProportion(
        grpc_stub_trd_data, GetLPResponseData,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, MarketDepthStream,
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
    liqProvDict['commitment'] = 10000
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
    lpdict = GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_WithdrawGenAccTradeLps(
        grpc_stub_trd_data, GetLPResponseData,
        CheckOrderOnStream, wallet_create_auth,
        Limit_Order_Submit, EndOpenAuctBookOpen, GetPartyAccountBal,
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
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -50],
                             [7, 'midPrice', -50]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 50],
                            [5, 'midPrice', 50]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=30, state='Passed',
        liqProv=liqProvDict)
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
    EndOpenAuctBookOpen(newMarketId, traders, duration=25)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)

    Limit_Order_Submit(market=newMarketId,
                       size=2720,
                       price=9500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=2720,
                       price=9500,
                       side='Sell',
                       trader=traders[0],
                       tforce='GTC',
                       )
    # allevts = EBusGetAllEvents(auct_ebus)
    # # print(allevts)
    assert conftest.liqProvisionDict.get('Cancelled')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_InsufficientCommitment(
        grpc_stub_trd_data, GetLPResponseData,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, MarketDepthStream,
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
    lpdict = GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_NoBuyShape(
        grpc_stub_trd_data,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit,
        NewMarket, GetLPResponseData,
        CheckMarketData, EndOpenAuction, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision without the Buy shape
    LP Submission is Rejected.
    """
    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 10000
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
    lpdict = GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_NoSellShape(
        grpc_stub_trd_data, GetLPResponseData,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EndOpenAuction, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision without the Sell shape
    LP Submission is Rejected.
    """
    liqProvDict = dict()
    liqProvDict['provider'] = traders[2]
    liqProvDict['commitment'] = 10000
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
    lpdict = GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_LPInValidThenValid(
        grpc_stub_trd_data,
        GetLPResponseData, GetTxfrBalListFromEBus, EndOpenAuction,
        Limit_Order_Submit, GetPartyAccountBal, DepositAsset,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, wallet_create_auth, EBusGetAllEvents,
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
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=5000000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 100000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5]]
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
    lpdict = GetLPResponseData(lp)
    time.sleep(3)
    # assert GetPartyAccountBal(
    #     ruser, 'Margin', pytest.AssetID_Enacted) == '0'
    # assert GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted) == '500000'
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '200000'
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    # check LP Active, Bond


@pytest.mark.asyncio
async def test_LPValidThenInvalid(
        grpc_stub_trd_data, wallet_create_auth,
        CheckOrderOnStream, GetTxfrBalListFromEBus, EndOpenAuction,
        Limit_Order_Submit, GetLPResponseData, DepositAsset,
        NewMarket, GetPartyAccountBal,
        CheckMarketData, EBusGetAllEvents,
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
    lpdict = GetLPResponseData(lp)
    time.sleep(3)
    # assert GetPartyAccountBal(
    #     ruser, 'Margin', pytest.AssetID_Enacted) == '0'
    # assert GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted) == '500000'
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '150000'
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/3086")
@pytest.mark.asyncio
async def test_CloseOutLPTraderCont(
        Limit_Order_Submit, GetPartyAccountBal,
        CheckTradesForParty, GetLPResponseData,
        CheckPositionsForParty, ProvideLiquidity,
        grpc_stub_trd_data, EndOpenAuctBookOpen,
        CheckTraderAcctBal, EBusGetAllEvents,
        AssertLastTrade, wallet_create_auth,
        GetTxfrBalListFromEBus, NewMarket,
        CheckMarketData, CheckMarketAcctBal, Get_Order_ById,
        CheckNetworkOrder, DepositAsset, GetLiqProvOrders):
    """
    Trader has been closed out shortly after
    providing Liquidity during Cont. Trading.
    """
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
    print(pubKey)
    DepositAsset(partyId=ruser_2,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=8600)
    ruser_3 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_3, conftest.good_pass)
    conftest.walletsPubKeys[ruser_3] = pubKey
    DepositAsset(partyId=ruser_3,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Trade')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    liqProvDict = dict()
    liqProvDict['provider'] = ruser_2
    liqProvDict['commitment'] = 2000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5]
                             ]
    liqProvDict['shape'] = [[2, 'bestOfferPrice', 5]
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
                       size=3,
                       price=5000,
                       side='Sell',
                       trader=ruser_3,
                       tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=2,
                       price=4500,
                       side='Sell',
                       trader=ruser_2,
                       tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=4,
                       price=4500,
                       side='Buy',
                       trader=ruser_1,
                       tforce='GTC')

    time.sleep(5)
    assert CheckTradesForParty(partyId=ruser_3,
                               direction='buyer',
                               nettradeType='CloseOutGood'
                               ) == 1
    assert CheckTradesForParty(partyId=ruser_2,
                               direction='seller',
                               nettradeType='CloseOutBad'
                               ) == 1
    CheckNetworkOrder(partyId=ruser_2, side='Buy')
    CheckPositionsForParty(ruser_2, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-8615, averageEntryPrice=0)
    CheckMarketAcctBal(marketId=marketId,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='4040')
    AssertLastTrade(marketId=marketId,
                    price='5000',
                    buyer=ruser_2,
                    seller='network',
                    size='3')
    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[ruser_2],
        toAcct=conftest.walletsPubKeys[ruser_2])
    assert (conftest.txferTypeDict.get('Confiscated')['Name'], 4040) in \
           txfrList
    CheckTraderAcctBal(ruser_2, pytest.AssetID_Enacted,
                       'General', 0)
    CheckTraderAcctBal(ruser_2, pytest.AssetID_Enacted,
                       'Bond', 0)
    CheckTraderAcctBal(ruser_2, pytest.AssetID_Enacted,
                       'Margin', 0)
    lp = GetLiqProvOrders(partyId=ruser_2, marketId=marketId)
    print(lp)
    DepositAsset(partyId=ruser_2,
                 pubKey=conftest.walletsPubKeys[ruser_2],
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)
    evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val'],
                      conftest.busEventTypeDict.get(
                          'LiqProvision')['Val'],
                      ]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=25)
    bshape = [[10, 'bestBidPrice', -10],
              [13, 'midPrice', -15]]
    sshape = [[10, 'bestOfferPrice', 20],
              [13, 'midPrice', 10]]
    ProvideLiquidity(marketId=marketId, trader=ruser_2,
                     commitment=200000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    oref = Limit_Order_Submit(market=marketId,
                              size=4,
                              price=4400,
                              side='Sell',
                              trader=ruser_2,
                              tforce='GTC')
    print(oref)
    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)
    lp = GetLiqProvOrders(partyId=ruser_2, marketId=marketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    assert GetPartyAccountBal(
        ruser_2, 'Bond', pytest.AssetID_Enacted) == '200000'
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            response = Get_Order_ById(ordId)
            assert response.get('status') == \
                   conftest.statusDict['Active']['Name']


@pytest.mark.asyncio
async def test_CancelAllOrdersMarket(
        grpc_stub_trd_data,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Get_Order_ById,
        NewMarket, GetPartyAccountBal,
        EndOpenAuction, GetMarketData,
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
                 amount=90000000)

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
    Limit_Order_Submit(market=newMarketId,
                       size=200,
                       price=2400,
                       side='Sell',
                       trader=ruser,
                       tforce='GTC',
                       )
    # ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
    #                            trader=ruser,
    #                            size=200,
    #                            side='Sell',
    #                            price=2400,
    #                            status='Active',
    #                            ordRef=oref,
    #                            tforce='GTC',
    #                            ordtype='Limit',
    #                            )
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    Cancel_Order(market=newMarketId, trader=ruser)
    time.sleep(6)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            if ordId != '':
                response = Get_Order_ById(ordId)
                assert response.get('status') == \
                       conftest.statusDict['Active']['Name']
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '150000'
    CheckMarketData(marketId=newMarketId, sstake='150000')
    jsons = GetOrdersByParty(ruser)
    print(jsons)
    # implement checks


@pytest.mark.asyncio
async def test_CancelAllOrdersParty(
        grpc_stub_trd_data,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Get_Order_ById,
        NewMarket, GetPartyAccountBal,
        EndOpenAuction, GetMarketData,
        CheckMarketData, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, wallet_create_auth, DepositAsset,
        Cancel_Order, GetOrdersByParty
):
    """
    Provides Liquidity during Opening Auction.
    During Cont. trading trader cancels all
    of the orders for the party.
    """

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)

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
    Limit_Order_Submit(market=newMarketId,
                       size=200,
                       price=2400,
                       side='Sell',
                       trader=ruser,
                       tforce='GTC',
                       )
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    Cancel_Order(trader=ruser)
    time.sleep(6)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            if ordId != '':
                response = Get_Order_ById(ordId)
                assert response.get('status') == \
                       conftest.statusDict['Active']['Name']
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '150000'
    CheckMarketData(marketId=newMarketId, sstake='150000')
    jsons = GetOrdersByParty(ruser)
    print(jsons)


@pytest.mark.asyncio
async def test_RepriceLPOrders(
        grpc_stub_trd_data,
        CheckOrderOnStream, Verify_Order,
        Limit_Order_Submit, Get_Order_ById,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd,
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
    Limit_Order_Submit(market=newMarketId,
                       size=200,
                       price=1400,
                       side='Sell',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=200,
                       price=1300,
                       side='Buy',
                       trader=traders[1],
                       tforce='GTC',
                       )
    time.sleep(2)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    time.sleep(5)
    order = Get_Order_ById(lpdict.get('sells')[0])
    print(order)
    Verify_Order(order,
                 marketId=newMarketId,
                 partyId=ruser,
                 price='1205',
                 tif='GTC',
                 status='Active',
                 side='Sell',
                 kind='Limit')
    time.sleep(3)
    order = Get_Order_ById(lpdict.get('sells')[1])
    print(order)
    Verify_Order(order,
                 marketId=newMarketId,
                 partyId=ruser,
                 price='1055',
                 tif='GTC',
                 status='Active',
                 side='Sell',
                 kind='Limit')
    order = Get_Order_ById(lpdict.get('buys')[0])
    print(order)
    Verify_Order(order,
                 marketId=newMarketId,
                 partyId=ruser,
                 price='895',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')
    order = Get_Order_ById(lpdict.get('buys')[1])
    print(order)
    Verify_Order(order,
                 marketId=newMarketId,
                 partyId=ruser,
                 price='1045',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')


@pytest.mark.asyncio
async def test_WashTradeTradeLP(
        grpc_stub_trd_data,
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


@pytest.mark.marg
@pytest.mark.asyncio
async def test_MarginCheckFailLPAfterUncross(
        grpc_stub_trd_data,
        CheckOrderOnStream, EndOpenAuction,
        Limit_Order_Submit,
        NewMarket, GetOrdersByParty,
        CheckMarketData,
        ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, wallet_create_auth, DepositAsset
):
    """
    Liquidity orders fail margin check after uncrossing.
    All of the LP orders should be Rejected or Cancelled.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=550)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[52, 'bestBidPrice', -5],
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
               == conftest.statusDict.get('Rejected')['Name'] or \
               jsons['orders'][i]['status'] \
               == conftest.statusDict.get('Cancelled')['Name']


@pytest.mark.skip(reason="WIP")
@pytest.mark.cont
@pytest.mark.asyncio
async def test_TradeLPInsuffFees(
        grpc_stub_trd_data, EndOpenAuction,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EndOpenAuctBookOpen,
        CheckMarketData, EBusGetAllEvents,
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
    evtBusTypeList = [conftest.busEventTypeDict.get('Txfer')['Val'],
                      ]

    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuctBookOpen(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    print(pubKey)
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=100,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=96,
                       price=100,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    # print(oref, oref_1)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1131)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=5)
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=400,
                       side='Sell',
                       trader=ruser,
                       tforce='GTC',
                       )
    oref = Limit_Order_Submit(market=newMarketId,
                              size=20,
                              price=100,
                              side='Buy',
                              trader=ruser,
                              tforce='GTC',
                              )
    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)
    assert CheckOrderOnStream(market=newMarketId,
                              trader=ruser,
                              size=20,
                              price=100,
                              status='Rejected',
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit',
                              reason='InsufficientFeeFunds'
                              ) is not None


@pytest.mark.asyncio
async def test_InvalidAssetLP(
        grpc_stub_trd_data,
        DepositAsset,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, NewAsset, EndOpenAuction,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Liquidity is provided by the party who doesn't
    have valid asset for the market.
    """
    assetId = await NewAsset(traders[0], traders[1])
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=assetId,
                 amount=50000)
    print(pubKey)
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=35)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 110000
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
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    assert '' in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
           lpdict.get('status')
    assert '' in lpdict.get('buys')


# @pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/3155")
@pytest.mark.asyncio
async def test_OnlyMidPriceProbTrad(
        grpc_stub_trd_data,
        DepositAsset,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, GetMarkPrice, EndOpenAuction,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Liquidity is provided during an Opening Auction
    and Price Monitoring Auct.
    Only shapes where midPrice is ref have prob
    of trading.
    LP submission is Active and Pegged midPrice orders created.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('Order')['Val'],
        # conftest.busEventTypeDict.get('RiskFactor')['Val'],
        # conftest.busEventTypeDict.get('MarketData')['Val'],
        # conftest.busEventTypeDict.get(
        #     'LiqProvision')['Val'],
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
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             [7, 'midPrice', -2]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            [5, 'midPrice', 2]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict,
        horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8]
    )
    EndOpenAuction(newMarketId, traders)
    allevts = EBusGetAllEvents(ebus)
    print(allevts)
    time.sleep(10)
    # check marketValue proxy
    # ts = CalcAssertTargetStakeForMarket(
    #     busEvents=allevts,
    #     marketId=newMarketId)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    accbal = int(GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted))
    i = 0
    while accbal != 47882560:
        time.sleep(1)
        i += 1
        accbal = int(GetPartyAccountBal(
            ruser, 'General', pytest.AssetID_Enacted))
        if i > 15:
            assert False, f"Gen acc bal: {accbal}, Exp: 47882560"
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '1917756'
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    assert '' in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' in lpdict.get('buys')


@pytest.mark.asyncio
async def test_FullProbTradingShape(
        grpc_stub_trd_data,
        DepositAsset,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, GetMarkPrice, EndOpenAuctBookOpen,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Liquidity is provided during an Opening Auction
    and Price Monitoring Auct.
    Both shapes have full prob. of trading
    4 LP orders will be created.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        # conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('Order')['Val'],
        # conftest.busEventTypeDict.get('RiskFactor')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val']]
    # conftest.busEventTypeDict.get('Txfer')['Val']]
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=55)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             [7, 'midPrice', -2]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            [5, 'midPrice', 2]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict,
        horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8]
    )
    EndOpenAuctBookOpen(newMarketId, traders)
    time.sleep(2)
    Limit_Order_Submit(market=newMarketId,
                       size=2,
                       price=1300,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=2,
                       price=800,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=1050,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=1060,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    EBusGetAllEvents(ebus)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '45332759'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '4467871'


@pytest.mark.skip("WIP")
@pytest.mark.asyncio
async def test_HalfProbTradingShape(
        grpc_stub_trd_data,
        DepositAsset,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, GetMarkPrice, EndOpenAuctBookOpen,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Liquidity is provided during an Opening Auction
    and Price Monitoring Auct.
    Both shapes have full prob. of trading
    4 LP orders will be created.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        # conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('Order')['Val'],
        # conftest.busEventTypeDict.get('RiskFactor')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val']]
    # conftest.busEventTypeDict.get('Txfer')['Val']]
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=55)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             [7, 'midPrice', -2]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            [5, 'midPrice', 2]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict,
        horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8]
    )
    EndOpenAuctBookOpen(newMarketId, traders)
    time.sleep(2)
    Limit_Order_Submit(market=newMarketId,
                       size=2,
                       price=1300,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=2,
                       price=800,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=1050,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=1060,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    EBusGetAllEvents(ebus)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '45332759'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '4467871'


@pytest.mark.asyncio
async def test_MultiMarketOneLP(
        grpc_stub_trd_data, Get_Order_ById,
        CheckOrderOnStream, DepositAsset, GetPartyAccountBal,
        Limit_Order_Submit, GetLPResponseData,
        NewMarket, GetMarkPrice, GetMarketData,
        CheckMarketData, EBusGetAllEvents,
        EndOpenAuctBookOpen, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Party submits LP on two markets.
    Both LP Submissions are Active.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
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
    EndOpenAuctBookOpen(newMarketId, traders)
    liqProvDict['commitment'] = 400000
    newMarketId_1 = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuctBookOpen(newMarketId_1, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            if ordId != '':
                response = Get_Order_ById(ordId)
                assert response.get('status') == \
                       conftest.statusDict['Active']['Name']
    time.sleep(5)
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    CheckMarketData(marketId=newMarketId, sstake='200000')
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId_1)
    print(lp)
    lpdict = GetLPResponseData(lp)
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            if ordId != '':
                response = Get_Order_ById(ordId)
                assert response.get('status') == \
                       conftest.statusDict['Active']['Name']
    time.sleep(5)
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId_1) == '400000'
    CheckMarketData(marketId=newMarketId_1, sstake='400000')


@pytest.mark.asyncio
async def test_DeclinedMarket(
        grpc_stub_trd_data, Get_Order_ById,
        CheckOrderOnStream, DepositAsset, GetPartyAccountBal,
        Limit_Order_Submit, GetLPResponseData,
        NewMarket, GetMarkPrice, GetMarketData,
        CheckMarketData, EBusGetAllEvents,
        EndOpenAuctBookOpen, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('Order')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=15)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.02'
    liqProvDict['bshape'] = [[10, 'bestBidPrice', -10],
                             [13, 'midPrice', -15]]
    liqProvDict['shape'] = [[10, 'bestOfferPrice', 20],
                            [13, 'midPrice', 10]]
    newMarketId = await NewMarket(
        proposer=traders[0], voter=traders[1], voteVal='N',
        assetId=pytest.AssetID_Enacted, state='Declined',
        liqProv=liqProvDict)
    allevts = EBusGetAllEvents(ebus)
    print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get('Undeployed')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '0'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '50000000'

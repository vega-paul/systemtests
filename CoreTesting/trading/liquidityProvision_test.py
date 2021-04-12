import pytest
import asyncio
import time
import random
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
    liqProvDict = dict()
    liqProvDict['commitment'] = 390500
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    pytest.MarketID_Enacted = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed', liqProv=liqProvDict)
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
        DepositAsset, WaitUpdatePartyAccountBal,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction, EndAuction,
        wallet_create_auth, EBusGetAllEvents, GetMarketData,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal, CheckLPOrders
):
    """
    Liquidity is provided during an Opening Auction only.
    LP orders are Deployed after Liq. Mon. Auction
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    print(pubKey)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -50],
                             [7, 'midPrice', -50]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 50],
                            [5, 'midPrice', 50]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders, openBook=True)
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
    # time.sleep(2)
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=49608540)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=191460)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    CheckLPOrders(lpd=lpdict, status='Active')


@pytest.mark.asyncio
async def test_TradeLPOrder(
        grpc_stub_trd_data,
        DepositAsset, Market_Order_Submit,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction, CheckMarketData,
        wallet_create_auth, EBusGetAllEvents, EndAuction,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal, CheckLPOrders
):
    """
    LP orders are traded
    during Cont. trading with the Market orders.
    LP orders are refreshed.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Trade')['Val'],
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 37000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -2],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 2],
                            ]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        #  horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8],
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders, openBook=True)
    # EndAuction(newMarketId, traders)
    CheckMarketData(marketId=newMarketId, state='Continuous')
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict_init = GetLPResponseData(lp)
    assert '' not in lpdict_init.get('sells')
    assert '' not in lpdict_init.get('buys')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict_init.get('status')
    Market_Order_Submit(market=newMarketId,
                        size=2,
                        side='Sell',
                        trader=traders[2],
                        tforce='FOK')
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=1060,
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
    allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    txfrList = GetTxfrBalListFromEBus(
        allevts,
        fromAcct=pubKey,
        toAcct=pubKey)
    # print(txfrList)
    lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 18)]
    txfrFList = [x in txfrList for x in lfeedistList]
    assert any(txfrFList), \
        f"No liq fee distrib txfer of 41 for {pubKey}, Txfers: {txfrList}"
    # time.sleep(2)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '37000'
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    assert len(lpdict.get('buys')) == 1
    assert len(lpdict.get('sells')) == 1
    CheckLPOrders(lpd=lpdict_init, status='Cancelled')
    CheckLPOrders(lpd=lpdict, status='Active')


@pytest.mark.asyncio
async def test_OpenAuctLPGFA(
        grpc_stub_trd_data,
        DepositAsset, WaitUpdatePartyAccountBal,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction, CheckMarketData,
        wallet_create_auth, EBusGetAllEvents, CheckLPOrders,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Liquidity is provided during an Opening Auction only.
    GFA orders are also provided by the LP.
    GFA orders do not count towards LP obligations.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [7, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [5, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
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
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=10)
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=1250,
                       side='Sell',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=1150,
                       side='Buy',
                       trader=ruser,
                       tforce='GTC')
    # allevts = EBusGetAllEvents(ebus)
    time.sleep(2)
    CheckMarketData(marketId=newMarketId, state='Continuous')
    # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    assert len(lpdict.get('buys')) == 2
    assert len(lpdict.get('sells')) == 2
    # check marketValue proxy
    # ts = CalcAssertTargetStakeForMarket(
    #     busEvents=allevts,
    #     marketId=newMarketId)
    # txfrList = GetTxfrBalListFromEBus(
    #     allevts,
    #     fromAcct=pubKey,
    #     toAcct=pubKey)
    # lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 22)
    #                 ]
    # txfrFList = [x in txfrList for x in lfeedistList]
    # assert any(txfrFList), f"No liq fee distrib txfer of 22 for {pubKey}"
    CheckLPOrders(lpd=lpdict, status='Active')
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=49675187)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=124813)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'


@pytest.mark.asyncio
async def test_OpenAuctLPPegged(
        grpc_stub_trd_data, CheckLPOrders,
        DepositAsset, Pegged_Order_Submit,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction, WaitUpdatePartyAccountBal,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Liquidity is provided during an Opening Auction.
    Buy Pegged order is also provided by the LP during
    Open Auction which contributes to the party's LP.
    No Buy Pegged orders are deployed.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -50],
                             [7, 'midPrice', -50]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 50],
                            [5, 'midPrice', 50]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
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
    EndOpenAuction(newMarketId, traders, openBook=True)
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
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
    CheckLPOrders(lpd=lpdict, status='Active')
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=49172208)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=627792)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'


@pytest.mark.asyncio
async def test_OpenAuctLPPeggedGTT(
        grpc_stub_trd_data, WaitUpdatePartyAccountBal,
        DepositAsset, Pegged_Order_Submit,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction, Get_Order_ById,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal, CheckLPOrders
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -50],
                             [7, 'midPrice', -50]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 50],
                            [5, 'midPrice', 50]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders, openBook=True)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict_init = GetLPResponseData(lp)
    Pegged_Order_Submit(market=newMarketId,
                        size=50,
                        side='Buy',
                        trader=ruser,
                        tforce='GTT',
                        pegRef='bestBidPrice',
                        pegOffset=-50,
                        expireInSecs=65
                        )
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    time.sleep(6)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    CheckLPOrders(lpd=lpdict_init, status='Cancelled', sides='buys')
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=49608540)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=191460)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'


@pytest.mark.asyncio
async def test_ContLPPegged(
        grpc_stub_trd_data,
        DepositAsset, Pegged_Order_Submit,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction, WaitUpdatePartyAccountBal,
        wallet_create_auth, EBusGetAllEvents, CheckLPOrders,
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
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
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders, openBook=True)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict_init = GetLPResponseData(lp)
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
    lpdict = GetLPResponseData(lp)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=49642470)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=157530)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    CheckLPOrders(lpd=lpdict_init, status='Cancelled', sides='buys')
    CheckLPOrders(lpd=lpdict, status='Active')


@pytest.mark.asyncio
async def test_LPOpenAuctThenCont(
        grpc_stub_trd_data, GetPartyAccountBal,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, CheckLPOrders,
        NewMarket, Get_Order_ById, EndOpenAuction, EndAuction,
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 44000
    liqProvDict['fee'] = '0.04'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -50]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 50]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders, openBook=True)
    time.sleep(3)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict_init = GetLPResponseData(lp)
    assert '' not in lpdict_init.get('sells')
    assert '' not in lpdict_init.get('buys')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict_init.get('status')
    CheckMarketData(marketId=newMarketId, state='Continuous')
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
    bshape = [[10, 'bestBidPrice', -20]]
    sshape = [[5, 'bestOfferPrice', 30]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=50000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    time.sleep(3)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    time.sleep(3)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '50000'
    CheckLPOrders(lpd=lpdict_init, status='Cancelled', sides='buys')
    CheckLPOrders(lpd=lpdict, status='Active')


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3282")
@pytest.mark.asyncio
async def test_CloseOutLPFromLPOrders(
        grpc_stub_trd_data, GetPartyAccountBal,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Market_Order_Submit,
        NewMarket, Get_Order_ById, EndOpenAuction, EndAuction,
        CheckMarketData, GetOrdersByParty, EBusGetAllEvents,
        CheckPositionsForParty, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, wallet_create_auth, DepositAsset
):
    """
    LP party gets closed out as the LP orders get traded
    and party's position is distressed.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=6000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    ruser_1 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_1, conftest.good_pass)
    conftest.walletsPubKeys[ruser_1] = pubKey
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 6000
    liqProvDict['fee'] = '0.02'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -2]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    bshape = [[7, 'bestBidPrice', -2]]
    sshape = [[3, 'bestOfferPrice', 5]
              ]
    ProvideLiquidity(marketId=newMarketId, trader=ruser_1,
                     commitment=600000, fee='0.05', buyshape=bshape,
                     sellshape=sshape)
    EndOpenAuction(newMarketId, traders)
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=1000,
                       side='Sell',
                       trader=traders[2],
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=900,
                       side='Buy',
                       trader=traders[1],
                       tforce='GTC')
    CheckMarketData(marketId=newMarketId, state='Continuous')
    Limit_Order_Submit(market=newMarketId,
                       size=55,
                       side='Buy',
                       price=1100,
                       trader=traders[0],
                       tforce='GTC')
    # Market_Order_Submit(market=newMarketId,
    #                     size=510,
    #                     side='Sell',
    #                     trader=traders[2],
    #                     tforce='IOC')
    Limit_Order_Submit(market=newMarketId,
                       size=55,
                       price=850,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    # Limit_Order_Submit(market=newMarketId,
    #                    size=35,
    #                    price=1100,
    #                    side='Buy',
    #                    trader=traders[2],
    #                    tforce='GTC')
    time.sleep(3)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get('Cancelled')['Name'] in \
           lpdict.get('status')
    CheckPositionsForParty(ruser, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-30195, averageEntryPrice=0)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '0'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '0'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '0'


@pytest.mark.asyncio
async def test_FailAmendCancelLPCont(
        grpc_stub_trd_data, Get_Order_ById, Cancel_Order,
        CheckOrderOnStream, Amend_Order, GetTxfrBalListFromEBus,
        Limit_Order_Submit, EndOpenAuction, MarketDepthStream,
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
    EndOpenAuction(newMarketId, traders, openBook=True)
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
    assert response['timeInForce'] == conftest.tifDict.get(
        'GTC')['Name']
    Cancel_Order(market=newMarketId,
                 trader=traders[2], orderId=lpdict.get('sells')[0])
    time.sleep(3)
    response = Get_Order_ById(lpdict.get('sells')[0])
    assert response['status'] == conftest.statusDict.get(
        'Active')['Name']


@pytest.mark.asyncio
async def test_ZeroCommitment(
        grpc_stub_trd_data, EndOpenAuction,
        CheckOrderOnStream, wallet_create_auth,
        Limit_Order_Submit, GetLPResponseData,
        NewMarket, GetPartyAccountBal, FailPrepareNewMarket,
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
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 0
    liqProvDict['fee'] = '0.02'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5]]
    FailPrepareNewMarket(proposer=ruser, assetId=pytest.AssetID_Enacted,
                         errmsg='proposal commitment amount is 0 or missing',
                         liqProv=liqProvDict)


@pytest.mark.asyncio
async def test_CeaseLPOpenAuction(
        grpc_stub_trd_data,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetLPResponseData, MarketDepthStream,
        NewMarket, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, GetPartyAccountBal, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders, EndLiqMonAuct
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -50],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=0, fee=None, buyshape=None,
                     sellshape=None)
    EndOpenAuction(newMarketId, traders, openBook=True)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get('Cancelled')['Name'] in \
           lpdict.get('status')
    time.sleep(3)
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '0'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '5000000'
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '0'
    assert conftest.liqProvisionDict.get('Cancelled')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_CeaseLPBellowTargetStake(
        grpc_stub_trd_data,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetPartyAccountBal,
        NewMarket, GetMarkPrice, EndOpenAuction,
        CheckMarketData, GetLPResponseData, EBusGetAllEvents,
        wallet_create_auth, EndLiqMonAuct,
        ProvideLiquidity, GetLiqProvOrders, WaitUpdatePartyAccountBal
):
    """
    Party tries to stops providing LP, but the
    request is Rejected as it is below the target
    stake threshold.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    print(pubKey)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=5000000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders, openBook=True)
    EndLiqMonAuct(newMarketId, traders)
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=0, buyshape=None,
                     sellshape=None)

    # allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=4954612)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=19388)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '26000'
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_CeaseLPAboveTargetStake(
        grpc_stub_trd_data, CheckMarketData,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetPartyAccountBal,
        NewMarket, EndOpenAuction,
        GetOrdersByParty, GetLPResponseData, EBusGetAllEvents,
        wallet_create_auth,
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
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser_1
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser_1, voter=traders[2],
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
    EndOpenAuction(newMarketId, traders, openBook=True)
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
               == conftest.statusDict.get('Cancelled')['Name']
    CheckMarketData(marketId=newMarketId, sstake='26000')
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '0'
    assert int(GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted)) == 500000
    assert conftest.liqProvisionDict.get('Cancelled')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '0'


@pytest.mark.asyncio
async def test_DecreaseCommitSuffFunds(
        grpc_stub_trd_data, Get_Order_ById,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetPartyAccountBal,
        NewMarket, GetOrdersByParty, WaitUpdatePartyAccountBal,
        CheckMarketData, GetLPResponseData, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders, CheckLPOrders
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
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser_1
    liqProvDict['commitment'] = 27000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser_1, voter=traders[2],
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
    EndOpenAuction(newMarketId, traders, openBook=True)
    CheckMarketData(marketId=newMarketId, sstake='42000')
    CheckMarketData(marketId=newMarketId, state='Continuous')
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict_init = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict_init, status='Active')
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=10000, fee='0.03', buyshape=bshape,
                     sellshape=sshape)

    # allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    time.sleep(5)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict_init, status='Cancelled')
    CheckLPOrders(lpd=lpdict, status='Active')
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=89981518)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=19388)
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '10000'
    CheckMarketData(marketId=newMarketId, sstake='37000')


@pytest.mark.asyncio
async def test_DecreaseCommitInSuffFunds(
        grpc_stub_trd_data,
        CheckOrderOnStream, DepositAsset, Get_Order_ById,
        Limit_Order_Submit, GetPartyAccountBal,
        NewMarket, GetOrdersByParty, WaitUpdatePartyAccountBal,
        CheckMarketData, GetLPResponseData, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders, CheckLPOrders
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
                 amount=100000)
    ruser_1 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_1, conftest.good_pass)
    conftest.walletsPubKeys[ruser_1] = pubKey
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser_1
    liqProvDict['commitment'] = 27000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser_1, voter=traders[2],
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
    EndOpenAuction(newMarketId, traders, openBook=True)
    CheckMarketData(marketId=newMarketId, sstake='42000')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '15000'
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict_init = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict_init, status='Active')
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=90000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)

    # allevts = EBusGetAllEvents(auct_ebus)
    # # # print(allevts)
    time.sleep(5)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict, status='Active')
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=74094)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=10906)
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '15000'
    CheckMarketData(marketId=newMarketId, sstake='42000')


@pytest.mark.asyncio
async def test_IncreaseValidCommit(
        grpc_stub_trd_data, Get_Order_ById,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetPartyAccountBal,
        NewMarket, GetOrdersByParty, WaitUpdatePartyAccountBal,
        CheckMarketData, GetLPResponseData, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders, CheckLPOrders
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
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser_1
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser_1, voter=traders[2],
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
    EndOpenAuction(newMarketId, traders, openBook=True)
    CheckMarketData(marketId=newMarketId, sstake='41000')
    CheckMarketData(marketId=newMarketId, state='Continuous')
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict_init = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict_init, status='Active')
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=25500, fee='0.03', buyshape=bshape,
                     sellshape=sshape, ref="lp2")

    # allevts = EBusGetAllEvents(auct_ebus)
    # # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict, status='Active')
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=89939358)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=35142)
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '25500'
    CheckMarketData(marketId=newMarketId, sstake='51500')
    CheckLPOrders(lpd=lpdict_init, status='Cancelled')


@pytest.mark.asyncio
async def test_IncreaseInvalidCommitRejected(
        grpc_stub_trd_data, GetPartyAccountBal,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetOrdersByParty,
        NewMarket, GetMarkPrice, WaitUpdatePartyAccountBal,
        CheckMarketData, GetLPResponseData, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders, CheckLPOrders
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [7, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders, openBook=True)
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
    CheckLPOrders(lpd=lpdict, status='Active')
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=89743365)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=106635)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '150000'
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_OverCommitment(
        DepositAsset, CheckFinalProposalState,
        NewMarket, wallet_create_auth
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 110000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Rejected',
        liqProv=liqProvDict)
    assert CheckFinalProposalState(
        ref=None,
        propId=newMarketId,
        state='Rejected',
        rejectReason='FailMarketInit') is not None
    # EndOpenAuction(newMarketId, traders)
    # lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    # print(lp)
    # # allevts = EBusGetAllEvents(auct_ebus)
    # # # print(allevts)
    # lpdict = GetLPResponseData(lp)
    # time.sleep(5)
    # assert GetPartyAccountBal(
    #     ruser, 'Margin', pytest.AssetID_Enacted) == '0'
    # assert GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted) == '100000'
    # assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
    #        lpdict.get('status')
    # check LP is Rejected
    # check Gen balance
    # check Bond account exists


@pytest.mark.asyncio
async def test_NegativeFee(
        FailPrepareNewMarket
):
    """
    LP Submission with the negative fees
    LP Submission is Rejected
    """
    # ruser = conftest.stringRand(10)
    # pubKey = wallet_create_auth(ruser, conftest.good_pass)
    # conftest.walletsPubKeys[ruser] = pubKey
    # DepositAsset(partyId=ruser,
    #              pubKey=pubKey,
    #              assetId=pytest.AssetID_Enacted,
    #              amount=50000000)
    # DepositAsset(partyId=ruser,
    #              pubKey=pubKey,
    #              assetId='VOTE',
    #              amount=1000)
    # auct_ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=20)

    liqProvDict = dict()
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '-0.05'
    liqProvDict['bshape'] = [[82, 'bestBidPrice', -5],
                             [82, 'midPrice', -5]]
    liqProvDict['shape'] = [[73, 'bestOfferPrice', 5],
                            [53, 'midPrice', 5]]
    FailPrepareNewMarket(proposer=traders[0], assetId=pytest.AssetID_Enacted,
                         errmsg='invalid liquidity provision fee',
                         liqProv=liqProvDict)
    # newMarketId = await NewMarket(
    #     proposer=ruser, voter=traders[2],
    #     assetId=pytest.AssetID_Enacted, sgm=20.0,
    #     state='Passed',
    #     liqProv=liqProvDict)
    # EndOpenAuction(newMarketId, traders)
    # lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    # print(lp)
    # lpdict = GetLPResponseData(lp)
    # time.sleep(5)
    # assert GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted) == '50000000'
    # assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
    #        lpdict.get('status')


@pytest.mark.asyncio
async def test_ZeroFee(
        grpc_stub_trd_data, GetPartyAccountBal,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetLPResponseData,
        NewMarket, GetMarkPrice, WaitUpdatePartyAccountBal,
        Get_Order_ById, CheckLPOrders,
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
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
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders, openBook=True)
    time.sleep(5)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict, status='Active')
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=49739729)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=110271)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '150000'


@pytest.mark.asyncio
async def test_GtThanMaxFee(
        FailPrepareNewMarket
):
    """
    LP Submission with the fee bid that is greater
    than the network parameter max liquidity fee
    LP Submission is Rejected
    """
    # ruser = conftest.stringRand(10)
    # pubKey = wallet_create_auth(ruser, conftest.good_pass)
    # conftest.walletsPubKeys[ruser] = pubKey
    # DepositAsset(partyId=ruser,
    #              pubKey=pubKey,
    #              assetId=pytest.AssetID_Enacted,
    #              amount=50000000)
    # DepositAsset(partyId=ruser,
    #              pubKey=pubKey,
    #              assetId='VOTE',
    #              amount=1000)

    liqProvDict = dict()
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.5'
    liqProvDict['bshape'] = [[82, 'bestBidPrice', -5],
                             [82, 'midPrice', -5]]
    liqProvDict['shape'] = [[73, 'bestOfferPrice', 5],
                            [53, 'midPrice', 5]]
    FailPrepareNewMarket(proposer=traders[0], assetId=pytest.AssetID_Enacted,
                         errmsg='invalid liquidity provision fee',
                         liqProv=liqProvDict)
    # newMarketId = await NewMarket(
    #     proposer=ruser, voter=traders[2],
    #     assetId=pytest.AssetID_Enacted, sgm=20.0,
    #     state='Passed',
    #     liqProv=liqProvDict)
    # EndOpenAuction(newMarketId, traders)
    # lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    # print(lp)
    # lpdict = GetLPResponseData(lp)
    # time.sleep(5)
    # assert GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted) == '50000000'
    # assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
    #        lpdict.get('status')


@pytest.mark.asyncio
async def test_MultiTraderLPSameFees(
        grpc_stub_trd_data, Get_Order_ById,
        CheckOrderOnStream, DepositAsset, GetPartyAccountBal,
        Limit_Order_Submit, GetLPResponseData,
        NewMarket, GetMarkPrice, GetMarketData,
        CheckMarketData, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders, CheckLPOrders
):
    """
    Two traders provide valid liquidity for the same market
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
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
        proposer=ruser, voter=traders[2],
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
    EndOpenAuction(newMarketId, traders, openBook=True)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    # print(lp)
    lpdict = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict, status='Active')
    time.sleep(5)
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '200000'
    lp = GetLiqProvOrders(partyId=ruser_1, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict, status='Active')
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
        EndOpenAuction, wallet_create_auth, CheckLPOrders,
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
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
        proposer=ruser, voter=traders[2],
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
    EndOpenAuction(newMarketId, traders, openBook=True)
    # allevts = EBusGetAllEvents(auct_ebus)
    time.sleep(5)
    # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict, status='Active')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '80000'
    lp = GetLiqProvOrders(partyId=ruser_1, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict, status='Active')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser_1, 'Bond', pytest.AssetID_Enacted) == '80000'
    lp = GetLiqProvOrders(partyId=ruser_2, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict, status='Active')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser_2, 'Bond', pytest.AssetID_Enacted) == '90000'


@pytest.mark.asyncio
async def test_InvalidShape(
        FailPrepareNewMarket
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
    FailPrepareNewMarket(proposer=traders[2], assetId=pytest.AssetID_Enacted,
                         errmsg='order in buy side shape offset must be',
                         liqProv=liqProvDict)
    # newMarketId = await NewMarket(
    #     proposer=traders[2], voter=traders[2],
    #     assetId=pytest.AssetID_Enacted, sgm=20.0,
    #     enactTimeOffset=20, state='Passed',
    #     liqProv=liqProvDict)
    # EndOpenAuction(newMarketId, traders)
    # lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    # print(lp)
    # # check status of the LP submission
    # # check bond/gen account balances
    # lpdict = GetLPResponseData(lp)
    # assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
    #        lpdict.get('status')
    # assert GetPartyAccountBal(
    #     ruser_2, 'Bond', pytest.AssetID_Enacted) == '9000'


@pytest.mark.asyncio
async def test_LargeShapesProportions(
        grpc_stub_trd_data, GetLPResponseData,
        NewMarket, wallet_create_auth,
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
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
        proposer=ruser, voter=traders[2],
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
        FailPrepareNewMarket
):
    """
    Provides Liquidity Provision with shapes that
    are greater than 10, which is max allowed as
    per network parameter.
    LP Submission is Rejected.
    """
    # ruser = conftest.stringRand(10)
    # pubKey = wallet_create_auth(ruser, conftest.good_pass)
    # conftest.walletsPubKeys[ruser] = pubKey
    # DepositAsset(partyId=ruser,
    #              pubKey=pubKey,
    #              assetId=pytest.AssetID_Enacted,
    #              amount=50000000)
    # DepositAsset(partyId=ruser,
    #              pubKey=pubKey,
    #              assetId='VOTE',
    #              amount=1000)
    liqProvDict = dict()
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
    FailPrepareNewMarket(proposer=traders[2], assetId=pytest.AssetID_Enacted,
                         errmsg='shape size exceed max',
                         liqProv=liqProvDict)
    # newMarketId = await NewMarket(
    #     proposer=ruser, voter=traders[2],
    #     assetId=pytest.AssetID_Enacted, sgm=20.0,
    #     enactTimeOffset=20, state='Passed',
    #     liqProv=liqProvDict)
    # EndOpenAuction(newMarketId, traders)
    #
    # lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    # print(lp)
    # lpdict = GetLPResponseData(lp)
    # assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
    #        lpdict.get('status')


@pytest.mark.asyncio
async def test_MidPriceOnlyShape(
        grpc_stub_trd_data, GetLPResponseData,
        NewMarket, GetMarkPrice, Limit_Order_Submit,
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
    liqProvDict['commitment'] = 26000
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
        FailPrepareNewMarket
):
    """
    Provides Liquidity Provision shapes but proportion
    for one of the shape is 0.
    LP Submission is Rejected
    """
    liqProvDict = dict()
    liqProvDict['commitment'] = 10000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[1, 'bestBidPrice', -5]]
    liqProvDict['shape'] = [[0, 'bestOfferPrice', 5]]
    FailPrepareNewMarket(proposer=traders[2], assetId=pytest.AssetID_Enacted,
                         errmsg='order in shape without a proportion',
                         liqProv=liqProvDict)
    # newMarketId = await NewMarket(
    #     proposer=traders[2], voter=traders[2],
    #     assetId=pytest.AssetID_Enacted, sgm=20.0,
    #     enactTimeOffset=20, state='Passed',
    #     liqProv=liqProvDict)
    # EndOpenAuction(newMarketId, traders)
    #
    # lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    # print(lp)
    # lpdict = GetLPResponseData(lp)
    # assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
    #        lpdict.get('status')


@pytest.mark.asyncio
async def test_WithdrawGenAccTradeLps(
        grpc_stub_trd_data, GetLPResponseData,
        CheckOrderOnStream, wallet_create_auth,
        Limit_Order_Submit, GetPartyAccountBal,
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=10000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -50],
                             [7, 'midPrice', -50]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 50],
                            [5, 'midPrice', 50]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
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
    EndOpenAuction(newMarketId, traders, duration=25, openBook=True)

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
    time.sleep(2)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    # allevts = EBusGetAllEvents(auct_ebus)
    # # print(allevts)
    assert conftest.liqProvisionDict.get('Cancelled')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_InsufficientCommitment(
        wallet_create_auth, CheckFinalProposalState,
        DepositAsset, NewMarket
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
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 100000
    liqProvDict['fee'] = '0.05'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=ruser,
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Rejected',
        liqProv=liqProvDict)
    assert CheckFinalProposalState(
        ref=None,
        propId=newMarketId,
        state='Rejected',
        rejectReason='FailMarketInit') is not None
    # EndOpenAuction(newMarketId, traders)
    #
    # lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    # lpdict = GetLPResponseData(lp)
    # assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
    #        lpdict.get('status')
    # lpPartyList = GetMarketData(newMarketId, 'liqProviderParties')
    # assert lpPartyList == [], \
    #     f"There is LP party for market: {newMarketId} : {lpPartyList}"


@pytest.mark.asyncio
async def test_NoBuyShape(
        FailPrepareNewMarket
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
    FailPrepareNewMarket(proposer=traders[2], assetId=pytest.AssetID_Enacted,
                         errmsg='empty SIDE_BUY shape',
                         liqProv=liqProvDict)
    # newMarketId = await NewMarket(
    #     proposer=traders[2], voter=traders[2],
    #     assetId=pytest.AssetID_Enacted, sgm=20.0,
    #     enactTimeOffset=20, state='Passed',
    #     liqProv=liqProvDict)
    # EndOpenAuction(newMarketId, traders)
    #
    # lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    # print(lp)
    # lpdict = GetLPResponseData(lp)
    # assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
    #        lpdict.get('status')


@pytest.mark.asyncio
async def test_NoSellShape(
        FailPrepareNewMarket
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
    FailPrepareNewMarket(proposer=traders[2], assetId=pytest.AssetID_Enacted,
                         errmsg='empty SIDE_SELL shape',
                         liqProv=liqProvDict)
    # newMarketId = await NewMarket(
    #     proposer=traders[2], voter=traders[2],
    #     assetId=pytest.AssetID_Enacted, sgm=20.0,
    #     state='Passed',
    #     liqProv=liqProvDict)
    # EndOpenAuction(newMarketId, traders)
    # lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    # print(lp)
    # lpdict = GetLPResponseData(lp)
    # assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
    #        lpdict.get('status')


@pytest.mark.skip(reason="obsolete")
@pytest.mark.asyncio
async def test_LPInValidThenValid(
        grpc_stub_trd_data, Get_Order_ById,
        GetLPResponseData, EndOpenAuction, WaitUpdatePartyAccountBal,
        Limit_Order_Submit, GetPartyAccountBal, DepositAsset,
        NewMarket, wallet_create_auth, EBusGetAllEvents,
        ProvideLiquidity, GetLiqProvOrders, CheckLPOrders
):
    """
    Provides Liquidity Provision which gets Rejected.
    Trader resubmits LP which gets Accepted and LP
    is Active.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=5000000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 100000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5]]
    liqProvDict['shape'] = [[]]

    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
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
    time.sleep(4)
    # evts = EBusGetAllEvents(ebus)
    # print(evts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict, status='Active')
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=4698212)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=101788)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '200000'
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_LPValidThenInvalid(
        grpc_stub_trd_data, wallet_create_auth,
        EndOpenAuction, Get_Order_ById,
        Limit_Order_Submit, GetLPResponseData, DepositAsset,
        NewMarket, GetPartyAccountBal, WaitUpdatePartyAccountBal,
        EBusGetAllEvents, CheckLPOrders,
        ProvideLiquidity, GetLiqProvOrders
):
    """
    Provides Liquidity Provision which is Accepted.
    Trader resubmits LP which gets Rejected.
    Initial submission is still Active.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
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
    time.sleep(4)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    # check LP is still active, commitment etc.

    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=788199)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=61801)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '150000'
    lpdict = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict, status='Active')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_CloseOutLPWithLimitTrades(
        Limit_Order_Submit, GetPartyAccountBal,
        CheckTradesForParty, GetLPResponseData,
        CheckPositionsForParty, ProvideLiquidity,
        grpc_stub_trd_data, EndOpenAuction,
        CheckTraderAcctBal, EBusGetAllEvents,
        AssertLastTrade, wallet_create_auth,
        CheckLPOrders, NewMarket, EndAuction, GetTxfrBalListFromEBus,
        CheckMarketData, CheckMarketAcctBal, Get_Order_ById,
        CheckNetworkOrder, DepositAsset, GetLiqProvOrders):
    """
    Trader has been closed out shortly after
    providing Liquidity during Cont.Trading.
    by placing Limit Orders.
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
                 amount=28600)
    DepositAsset(partyId=ruser_2,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    ruser_3 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_3, conftest.good_pass)
    conftest.walletsPubKeys[ruser_3] = pubKey
    DepositAsset(partyId=ruser_3,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('Trade')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    liqProvDict = dict()
    liqProvDict['provider'] = ruser_2
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5]
                             ]
    liqProvDict['shape'] = [[2, 'bestOfferPrice', 5]
                            ]
    marketId = await NewMarket(
        proposer=ruser_2, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(marketId, traders)
    EndAuction(marketId, traders)
    time.sleep(3)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=25)
    CheckMarketData(marketId=marketId, state='Continuous')
    Limit_Order_Submit(market=marketId,
                       size=10,
                       price=5000,
                       side='Sell',
                       trader=ruser_3,
                       tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=7,
                       price=4500,
                       side='Sell',
                       trader=ruser_2,
                       tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=28,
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
                           realisedPNL=-28726, averageEntryPrice=0)
    # CheckMarketAcctBal(marketId=marketId,
    #                    acctype='Insurance',
    #                    asset=pytest.AssetID_Enacted,
    #                    balance='28201')
    AssertLastTrade(marketId=marketId,
                    price='5000',
                    buyer=ruser_2,
                    seller='network',
                    size='7')
    allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[ruser_2],
        toAcct=conftest.walletsPubKeys[ruser_2])
    assert (conftest.txferTypeDict.get('Confiscated')['Name'], 28201) in \
           txfrList
    CheckTraderAcctBal(ruser_2, pytest.AssetID_Enacted,
                       'General', 0)
    CheckTraderAcctBal(ruser_2, pytest.AssetID_Enacted,
                       'Bond', 0)
    CheckTraderAcctBal(ruser_2, pytest.AssetID_Enacted,
                       'Margin', 0)
    lp = GetLiqProvOrders(partyId=ruser_2, marketId=marketId)
    lpdict = GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get('Cancelled')['Name'] in \
           lpdict.get('status')
    DepositAsset(partyId=ruser_2,
                 pubKey=conftest.walletsPubKeys[ruser_2],
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)
    bshape = [[10, 'bestBidPrice', -10],
              [13, 'midPrice', -15]]
    sshape = [[10, 'bestOfferPrice', 20],
              [13, 'midPrice', 10]]
    ProvideLiquidity(marketId=marketId, trader=ruser_2,
                     commitment=1000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    Limit_Order_Submit(market=marketId,
                       size=4,
                       price=1200,
                       side='Sell',
                       trader=ruser_3,
                       tforce='GTC')

    accbal = int(GetPartyAccountBal(
        ruser_2, 'Bond', pytest.AssetID_Enacted,
        marketId=marketId))
    i = 0
    while accbal != 1000:
        time.sleep(1)
        i += 1
        accbal = int(GetPartyAccountBal(
            ruser_2, 'Bond', pytest.AssetID_Enacted,
            marketId=marketId))
        if i > 15:
            assert False, f"Bond acc bal: {accbal}, Exp: 1000"
    lp = GetLiqProvOrders(partyId=ruser_2, marketId=marketId)
    lpdict = GetLPResponseData(lp)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    CheckLPOrders(lpd=lpdict, status='Active')


@pytest.mark.asyncio
async def test_CancelAllOrdersMarketLiqMon(
        grpc_stub_trd_data,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Get_Order_ById,
        NewMarket, GetPartyAccountBal,
        EndOpenAuction, GetMarketData, WaitUpdatePartyAccountBal,
        CheckMarketData, EBusGetAllEvents, EndAuction,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, wallet_create_auth, DepositAsset,
        Cancel_Order, GetOrdersByParty, CheckLPOrders
):
    """
    Provides Liquidity during Opening Auction.
    During Liq Mon trader cancels all
    of the orders for the market.
    """

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict_init = GetLPResponseData(lp)
    print(lp)
    Cancel_Order(market=newMarketId, trader=ruser)
    EndAuction(newMarketId, traders, bestBid=1050, bestAsk=1060)
    time.sleep(3)
    CheckLPOrders(lpd=lpdict_init, status='Cancelled')
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=89771235)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=78765)
    CheckMarketData(marketId=newMarketId, state='Continuous')
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict, status='Active')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '150000'
    CheckMarketData(marketId=newMarketId, sstake='150000')


@pytest.mark.asyncio
async def test_CancelAllOrdersPartyCont(
        grpc_stub_trd_data, WaitUpdatePartyAccountBal,
        CheckOrderOnStream, CheckLPOrders,
        Limit_Order_Submit, Get_Order_ById,
        NewMarket, GetPartyAccountBal,
        EndOpenAuction, GetMarketData,
        CheckMarketData, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, wallet_create_auth, DepositAsset,
        Cancel_Order, GetOrdersByParty, EndAuction
):
    """
    Provides Liquidity during Opening Auction.
    During Cont. trading trader cancels all
    of the orders for the party. LP orders
    cannot be cancelled and are Active.
    """

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    EndAuction(newMarketId, traders, bestBid=1050, bestAsk=1060)
    Cancel_Order(trader=ruser)
    time.sleep(6)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict, status='Active')
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=89771235)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=78765)
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '150000'
    CheckMarketData(marketId=newMarketId, sstake='150000')
    # jsons = GetOrdersByParty(ruser)
    # print(jsons)


@pytest.mark.asyncio
async def test_RepriceLPOrders(
        grpc_stub_trd_data, EndAuction,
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders, openBook=True)
    # EndAuction(newMarketId, traders, bestBid=1050, bestAsk=1060)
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders, openBook=True)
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


@pytest.mark.asyncio
async def test_MarginCheckFailLPAfterUncross(
        grpc_stub_trd_data,
        CheckOrderOnStream, EndOpenAuction,
        Limit_Order_Submit,
        NewMarket, GetOrdersByParty,
        CheckMarketData, EndLiqMonAuct,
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    ruser_2 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_2, conftest.good_pass)
    conftest.walletsPubKeys[ruser_2] = pubKey
    DepositAsset(partyId=ruser_2,
                 pubKey=conftest.walletsPubKeys[ruser_2],
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[52, 'bestBidPrice', -5],
                             [2, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [13, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    bshape = [[10, 'bestBidPrice', -10],
              [13, 'midPrice', -15]]
    sshape = [[10, 'bestOfferPrice', 20],
              [13, 'midPrice', 10]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser_2,
                     commitment=30000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    EndOpenAuction(newMarketId, traders)
    EndLiqMonAuct(newMarketId, traders)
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


@pytest.mark.asyncio
async def test_CloseOutWithLPOrder(
        grpc_stub_trd_data, EndOpenAuction,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Market_Order_Submit,
        NewMarket, GetMarkPrice, GetPartyAccountBal,
        CheckMarketData, EBusGetAllEvents, EndAuction,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, wallet_create_auth, DepositAsset
):
    """
    Distressed trader has been closed out.
    Network order is created via one of the
    LP orders.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    print(pubKey)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=5000000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 36000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            ]

    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    EndAuction(newMarketId, traders, bestBid=1000, bestAsk=1100)
    time.sleep(3)
    CheckMarketData(marketId=newMarketId, state='Continuous')
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    ruser_1 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_1, conftest.good_pass)
    conftest.walletsPubKeys[ruser_1] = pubKey
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=2178)
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=5)

    oref = Market_Order_Submit(market=newMarketId,
                               size=2,
                               side='Sell',
                               trader=ruser_1,
                               tforce='FOK')
    assert CheckOrderOnStream(market=newMarketId,
                              trader=ruser_1,
                              size=2,
                              status='Filled',
                              ordRef=oref,
                              tforce='FOK',
                              ordtype='Market'
                              ) is not None
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=600,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=700,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    time.sleep(4)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    # print(lp)
    lpdict = GetLPResponseData(lp)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    assert GetPartyAccountBal(
        ruser_1, 'General', pytest.AssetID_Enacted) == '0'
    assert GetPartyAccountBal(
        ruser_1, 'Margin', pytest.AssetID_Enacted) == '0'
    # allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)


@pytest.mark.asyncio
async def test_InvalidAssetLP(
        DepositAsset, NewAsset,
        CheckFinalProposalState,
        wallet_create_auth, NewMarket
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=35)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 11000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -50],
                             [7, 'midPrice', -50]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 50],
                            [5, 'midPrice', 50]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Rejected',
        liqProv=liqProvDict)
    assert CheckFinalProposalState(
        ref=None,
        propId=newMarketId,
        state='Rejected',
        rejectReason='FailMarketInit') is not None
    # EndOpenAuction(newMarketId, traders)
    # # allevts = EBusGetAllEvents(ebus)
    # # print(allevts)
    # lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    # print(lp)
    # lpdict = GetLPResponseData(lp)
    # print(lpdict)
    # assert '' in lpdict.get('sells')
    # assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
    #        lpdict.get('status')
    # assert '' in lpdict.get('buys')


@pytest.mark.asyncio
async def test_OnlyMidPriceProbTrad(
        grpc_stub_trd_data, WaitUpdatePartyAccountBal,
        DepositAsset, CheckLPOrders, EndAuction,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, GetMarkPrice, EndOpenAuction,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal, CheckMarketData
):
    """
    Liquidity is provided during an Opening Auction
    and Price Monitoring Auct.
    Only shapes where midPrice is ref have prob
    of trading.
    LP submission is Active and Pegged midPrice orders created.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -100],
                             [7, 'midPrice', -2]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 100],
                            [5, 'midPrice', 2]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict,
        horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8]
    )
    EndOpenAuction(newMarketId, traders)
    EndAuction(newMarketId, traders, bestBid=975, bestAsk=1000)
    time.sleep(4)
    CheckMarketData(marketId=newMarketId, state='Continuous')
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    assert '' in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' in lpdict.get('buys')
    CheckLPOrders(lpd=lpdict, status='Active')
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=23496815)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=26303185)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    assert '' in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' in lpdict.get('buys')
    assert len([x for x in lpdict.get('buys') if x != '']) == 1
    assert len([x for x in lpdict.get('sells') if x != '']) == 1


@pytest.mark.asyncio
async def test_FullProbTradingShape(
        grpc_stub_trd_data,
        DepositAsset, CheckLPOrders,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, GetMarkPrice, EndOpenAuction,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal, WaitUpdatePartyAccountBal
):
    """
    Liquidity is provided during an Opening Auction
    and Price Monitoring Auct.
    Both shapes have full prob. of trading
    4 LP orders will be created.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             [7, 'midPrice', -2]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            [5, 'midPrice', 2]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict,
        horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8]
    )
    EndOpenAuction(newMarketId, traders, openBook=True)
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
    # EBusGetAllEvents(ebus)
    time.sleep(5)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    # assert GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted) == '45348028'
    CheckLPOrders(lpd=lpdict, status='Active')
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=45348028)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=4451994)
    assert len(lpdict.get('buys')) == 2
    assert len(lpdict.get('sells')) == 2


@pytest.mark.asyncio
async def test_NoTxferFeeToInactiveLP(
        grpc_stub_trd_data,
        DepositAsset,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, GetMarkPrice, EndOpenAuction,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal, CheckMarketData
):
    """
    Liquidity is provided during an Opening Auction
    and Price Monitoring Auct.
    Only Sell shapes have full prob. of trading
    No LP orders will be deployed and there is
    no txfer of liq. fee for the LP party.
    Once party submits valid shape the liq.
    fee is distributed to the LP party.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        # conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('Order')['Val'],
        # conftest.busEventTypeDict.get('TxError')['Val'],
        # conftest.busEventTypeDict.get('MarketData')['Val'],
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=55)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -100],
                             [7, 'midPrice', -200]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            [5, 'midPrice', 2]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict,
        horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8]
    )
    EndOpenAuction(newMarketId, traders, openBook=True)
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
    allEvts = EBusGetAllEvents(ebus)
    print(allEvts)
    txfrList = GetTxfrBalListFromEBus(
        allEvts,
        toAcct=pubKey)
    lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 22)]
    if len(txfrList) > 0:
        txfrFList = [x in txfrList for x in lfeedistList]
        assert False in txfrFList, \
            f"Liq Fee Distrib txfer of 22 for inactive: {pubKey} "
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    assert '' in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Pending')['Name'] in \
           lpdict.get('status')
    assert '' in lpdict.get('buys')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '49800000'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '0'
    bshape = [[10, 'bestBidPrice', -5],
              ]
    sshape = [[10, 'bestOfferPrice', 5],
              ]
    CheckMarketData(marketId=newMarketId, state='Continuous')
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=10)
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=200000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    allEvts = EBusGetAllEvents(ebus)
    # print(allEvts)
    txfrList = GetTxfrBalListFromEBus(
        allEvts,
        toAcct=pubKey)
    lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 22)]
    txfrFList = [x in txfrList for x in lfeedistList]
    assert any(txfrFList), f"No Liq Fee Distrib of 22 for: {pubKey}"
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')


@pytest.mark.asyncio
async def test_MultiMarketOneLP(
        grpc_stub_trd_data, Get_Order_ById,
        CheckOrderOnStream, DepositAsset, GetPartyAccountBal,
        Limit_Order_Submit, GetLPResponseData,
        NewMarket, GetMarkPrice, GetMarketData,
        CheckMarketData, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders, CheckLPOrders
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
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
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
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders, openBook=True)
    liqProvDict['commitment'] = 400000
    newMarketId_1 = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId_1, traders, openBook=True)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict, status='Active')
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
    CheckLPOrders(lpd=lpdict, status='Active')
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
        wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
):
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.02'
    liqProvDict['bshape'] = [[10, 'bestBidPrice', -10],
                             [13, 'midPrice', -15]]
    liqProvDict['shape'] = [[10, 'bestOfferPrice', 20],
                            [13, 'midPrice', 10]]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[1], voteVal='N',
        assetId=pytest.AssetID_Enacted, state='Declined',
        liqProv=liqProvDict)
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get('Stopped')['Name'] in \
           lpdict.get('status')
    accbal = int(GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId))
    i = 0
    while accbal != 0:
        time.sleep(1)
        i += 1
        accbal = int(GetPartyAccountBal(
            ruser, 'Bond', pytest.AssetID_Enacted,
            marketId=newMarketId))
        if i > 15:
            assert False, f"Bond acc bal: {accbal}, Exp: 0"
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '50000000'


@pytest.mark.asyncio
async def test_BondSlashParty(
        grpc_stub_trd_data,
        DepositAsset, CheckMarketData,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Party provides liquidity for the market
    during an Opening Auction. Party suffers
    bond slashing as it's unable to meet the
    margin requirements.
    """
    evtBusTypeList = [
        # conftest.busEventTypeDict.get('Trade')['Val'],
        # conftest.busEventTypeDict.get('Auction')['Val'],
        # conftest.busEventTypeDict.get(
        #     'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    parties = []
    for m in range(2):
        parties.append(conftest.stringRand(10))
    tradersDict = {}
    for trader in parties:
        if trader not in tradersDict:
            pubKey = wallet_create_auth(trader, conftest.good_pass)
            tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    print(pubKey)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=88000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['commitment'] = 1000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            ]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8],
        liqProv=liqProvDict)

    bshp = [[2, 'bestBidPrice', -3]]
    sshp = [[13, 'bestOfferPrice', 6]]
    fees = ['0.01', '0.02', '0.03', '0']
    commitments = [10000, 100000, 40000, 50000]
    for party in parties[1:]:
        c = random.choice(commitments)
        f = random.choice(fees)
        ProvideLiquidity(marketId=newMarketId, trader=party,
                         commitment=c,
                         fee=f,
                         buyshape=bshp,
                         sellshape=sshp, ref=party)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=25)
    EndOpenAuction(newMarketId, traders, openBook=True)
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
    # for i in range(2):
    #     Limit_Order_Submit(market=newMarketId,
    #                        size=5,
    #                        price=5050 + i,
    #                        side='Buy',
    #                        trader=ruser,
    #                        tforce='GTC',
    #                        )
    time.sleep(2)
    CheckMarketData(marketId=newMarketId, state='Continuous')
    for i in range(10):
        Limit_Order_Submit(market=newMarketId,
                           size=10,
                           price=5045 + i,
                           side='Buy',
                           trader=traders[0],
                           tforce='GTC',
                           )
        Limit_Order_Submit(market=newMarketId,
                           size=10,
                           price=5060 - i,
                           side='Sell',
                           trader=traders[1],
                           tforce='GTC',
                           )

    # DepositAsset(partyId=ruser,
    #              pubKey=pubKey,
    #              assetId=pytest.AssetID_Enacted,
    #              amount=9000000)
    allevts = EBusGetAllEvents(ebus)
    txfrList = GetTxfrBalListFromEBus(
        allevts,
        fromAcct=pubKey)
    lfeedistList = [(conftest.txferTypeDict.get('BondSlashing')['Name'], 22)]
    if txfrList:
        print(txfrList)
        txfrFList = [x in txfrList for x in lfeedistList]
        assert any(txfrFList), f"No BondSlashing of 22 for: {pubKey}"
    else:
        assert False, f"No txfers for: {pubKey}"
    # print(allevts)
    # print(pubKey)


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3337")
@pytest.mark.asyncio
async def test_MultiPartyBondSlash(
        grpc_stub_trd_data, Cancel_Order,
        DepositAsset, CheckMarketData,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction, Pegged_Order_Submit,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Bond Accounts slashed after orders fail Margin check.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Trade')['Val'],
        # conftest.busEventTypeDict.get('Auction')['Val'],
        # conftest.busEventTypeDict.get(
        #     'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    parties = []
    for m in range(5):
        parties.append(conftest.stringRand(10))
    tradersDict = {}
    for trader in parties:
        if trader not in tradersDict:
            pubKey = wallet_create_auth(trader, conftest.good_pass)
            tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId=pytest.AssetID_Enacted,
                 amount=170000)
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=108000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['commitment'] = 1000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            ]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8],
        liqProv=liqProvDict)

    bshp = [[2, 'bestBidPrice', -3],
            [7, 'midPrice', -2]]
    sshp = [[13, 'bestOfferPrice', 5],
            [5, 'midPrice', 5]]
    fees = ['0.01', '0.02', '0.03', '0']
    commitments = [10000, 20000, 30000, 40000]
    i = 0
    for party in parties[1:]:
        # c = random.choice(commitments)
        # f = random.choice(fees)
        ProvideLiquidity(marketId=newMarketId, trader=party,
                         commitment=commitments[i],
                         fee=fees[i],
                         buyshape=bshp,
                         sellshape=sshp, ref=party)
        i += 1
    EndOpenAuction(newMarketId, traders, openBook=True)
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
    time.sleep(2)
    CheckMarketData(marketId=newMarketId, state='Continuous')
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    for i in range(5):
        Limit_Order_Submit(market=newMarketId,
                           size=10,
                           price=5045 + i,
                           side='Buy',
                           trader=traders[0],
                           tforce='GTC',
                           )
        Limit_Order_Submit(market=newMarketId,
                           size=10,
                           price=5060 - i,
                           side='Sell',
                           trader=traders[1],
                           tforce='GTC',
                           )
        Pegged_Order_Submit(market=newMarketId,
                            size=2,
                            side='Buy',
                            trader=parties[0],
                            tforce='GTC',
                            pegRef='bestBidPrice',
                            pegOffset=-3,
                            )
        Pegged_Order_Submit(market=newMarketId,
                            size=3,
                            side='Sell',
                            trader=parties[1],
                            tforce='GTC',
                            pegRef='bestOfferPrice',
                            pegOffset=1,
                            )
        Pegged_Order_Submit(market=newMarketId,
                            size=4,
                            side='Buy',
                            trader=parties[2],
                            tforce='GTC',
                            pegRef='midPrice',
                            pegOffset=-2,
                            )
        # Cancel_Order(market=newMarketId,
        #              trader=parties[2])
    # ProvideLiquidity(marketId=newMarketId, trader=ruser,
    #                  commitment=1500,
    #                  fee='0.02',
    #                  buyshape=bshp,
    #                  sellshape=sshp, ref=ruser)
    # Limit_Order_Submit(market=newMarketId,
    #                    size=3,
    #                    price=1055,
    #                    side='Buy',
    #                    trader=traders[0],
    #                    tforce='GTC',
    #                    )
    # Limit_Order_Submit(market=newMarketId,
    #                    size=3,
    #                    price=1054,
    #                    side='Sell',
    #                    trader=traders[1],
    #                    tforce='GTC',
    #                    )
    allevts = EBusGetAllEvents(ebus)
    print(allevts)
    # add checks on bond slashing

    # txfrList = GetTxfrBalListFromEBus(
    #     allevts,
    #     fromAcct=pubKey)
    # assert ((conftest.txferTypeDict.get('BondLow')['Name'],
    #          1500) in txfrList)
    # # print(allevts)
    # lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    # print(lp)
    # lpdict = GetLPResponseData(lp)
    # assert '' not in lpdict.get('sells')
    # assert conftest.liqProvisionDict.get('Active')['Name'] in \
    #        lpdict.get('status')
    # assert '' not in lpdict.get('buys')
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=25)
    # ProvideLiquidity(marketId=newMarketId, trader=ruser,
    #                  commitment=0,
    #                  fee='0.00000000001',
    #                  buyshape=bshp,
    #                  sellshape=sshp, ref=ruser)
    # Limit_Order_Submit(market=newMarketId,
    #                    size=4,
    #                    price=1056,
    #                    side='Buy',
    #                    trader=traders[0],
    #                    tforce='GTC',
    #                    )
    # Limit_Order_Submit(market=newMarketId,
    #                    size=4,
    #                    price=1053,
    #                    side='Sell',
    #                    trader=traders[1],
    #                    tforce='GTC',
    #                    )
    # allevts = EBusGetAllEvents(ebus)
    # txfrList = GetTxfrBalListFromEBus(
    #     allevts,
    #     fromAcct=pubKey)
    # assert ((conftest.txferTypeDict.get('BondHigh')['Name'],
    #          1500) in txfrList)


@pytest.mark.asyncio
async def test_CancelPeggedDeployLP(
        grpc_stub_trd_data, Cancel_Order,
        DepositAsset, Pegged_Order_Submit, WaitUpdatePartyAccountBal,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction, CheckLPOrders,
        wallet_create_auth, EBusGetAllEvents,
        Get_Order_ById, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal, CheckMarketData
):
    """
    Liquidity is provided during an Opening Auction.
    Pegged order are also provided by the same party.
    Pegged orders are then cancelled. LP is deployed.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=10000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -3],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            ]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8],
        liqProv=liqProvDict)
    Pegged_Order_Submit(market=newMarketId,
                        size=1604,
                        side='Buy',
                        trader=ruser,
                        tforce='GTC',
                        pegRef='bestBidPrice',
                        pegOffset=-3,
                        )
    Pegged_Order_Submit(market=newMarketId,
                        size=14676,
                        side='Sell',
                        trader=ruser,
                        tforce='GTC',
                        pegRef='bestOfferPrice',
                        pegOffset=5,
                        )
    EndOpenAuction(newMarketId, traders, openBook=True)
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
    Cancel_Order(trader=ruser)
    time.sleep(10)
    CheckMarketData(marketId=newMarketId, state='Continuous')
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
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    CheckLPOrders(lpd=lpdict, status='Active')
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=31126910)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=18673112)


@pytest.mark.asyncio
async def test_AmendSizePeggedDeployLP(
        grpc_stub_trd_data, Cancel_Order,
        DepositAsset, Pegged_Order_Submit, Amend_Order,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction, CheckOrderOnStream,
        wallet_create_auth, GetOrdersByParty,
        Get_Order_ById, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Liquidity is provided during an Opening Auction.
    Pegged order are also provided by the same party.
    Pegged orders sizes are then amended. LP orders are
    created to replenish the amended size.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -3],
                             [5, 'bestBidPrice', -4]
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [16, 'bestOfferPrice', 6]
                            ]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8],
        liqProv=liqProvDict)
    ord_ref = Pegged_Order_Submit(market=newMarketId,
                                  size=1604,
                                  side='Buy',
                                  trader=ruser,
                                  tforce='GTC',
                                  pegRef='bestBidPrice',
                                  pegOffset=-3,
                                  )
    ord_id = CheckOrderOnStream(market=newMarketId,
                                trader=ruser,
                                size=1604,
                                side='Buy',
                                status='Parked',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    ord_ref = Pegged_Order_Submit(market=newMarketId,
                                  size=14676,
                                  side='Sell',
                                  trader=ruser,
                                  tforce='GTC',
                                  pegRef='bestOfferPrice',
                                  pegOffset=5,
                                  )
    ord_id_1 = CheckOrderOnStream(market=newMarketId,
                                  trader=ruser,
                                  size=14676,
                                  side='Sell',
                                  status='Parked',
                                  ordRef=ord_ref,
                                  tforce='GTC',
                                  ordtype='Limit')
    EndOpenAuction(newMarketId, traders, openBook=True)
    time.sleep(2)
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=35)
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
    Amend_Order(market=newMarketId,
                trader=ruser,
                orderId=ord_id,
                sizeDelta=-10)
    Amend_Order(market=newMarketId,
                trader=ruser,
                orderId=ord_id_1,
                sizeDelta=-10)
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    time.sleep(25)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    # assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    # assert '' not in lpdict.get('buys')
    # assert len(lpdict.get('buys')) == 2
    # assert len(lpdict.get('sells')) == 2
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    # assert GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted) == '31126910'
    # assert GetPartyAccountBal(
    #     ruser, 'Margin', pytest.AssetID_Enacted) == '18673720'
    jsons = GetOrdersByParty(ruser)
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i]['status'] == conftest.statusDict.get(
            'Active')['Name']


@pytest.mark.asyncio
async def test_MarketOrderFromLP(
        grpc_stub_trd_data, EBusGetAllEvents, CheckMarketData,
        DepositAsset, Market_Order_Submit, Amend_Order,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction, CheckOrderOnStream,
        wallet_create_auth, GetOrdersByParty,
        Get_Order_ById, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal, CheckLPOrders
):
    """
    Liquidity is provided during an Opening Auction.
    LP party also submits market order which does not
    contribute to the LP obligations.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Trade')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -2],

                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 2],

                            ]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8],
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders, openBook=True)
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
    time.sleep(15)
    CheckMarketData(marketId=newMarketId, state='Continuous')
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict, status='Active')
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=10)
    Market_Order_Submit(market=newMarketId,
                        size=1,
                        side='Buy',
                        trader=ruser,
                        tforce='FOK')
    allevts = EBusGetAllEvents(ebus)
    txfrList = GetTxfrBalListFromEBus(
        allevts,
        fromAcct=pubKey,
        toAcct=pubKey)
    lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 11)]
    txfrFList = [x in txfrList for x in lfeedistList]
    assert any(txfrFList), f"No Liq. Fee Txfer of 11 for: {pubKey}"
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    CheckLPOrders(lpd=lpdict, status='Active')


@pytest.mark.asyncio
async def test_LPFeeFactorFromMany(
        grpc_stub_trd_data, Get_Order_ById,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, EBusGetAllEvents,
        NewMarket, GetMarkPrice, GetMarketData, WithdrawAsset,
        CheckMarketData, GetLPResponseData, FindTradeInEventBus,
        EndOpenAuction, wallet_create_auth, GetFeeFactorForMarket,
        ProvideLiquidity, GetLiqProvOrders, GetPartyAccountBal
):
    """
    Three traders provide liquidity for the same market
    during an Opening Auction. They all supply
    different fees.Fee that meets the target stake is used
    for trading. As the targetStake moves LP is unable
    to withdraw stake that would fall below the target stake.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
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
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 20000
    liqProvDict['fee'] = '0.05'
    liqProvDict['bshape'] = [[10, 'bestBidPrice', -5],
                             ]
    liqProvDict['shape'] = [[10, 'bestOfferPrice', 5],
                            ]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    bshape = [[10, 'bestBidPrice', -10],
              ]
    sshape = [[10, 'bestOfferPrice', 20],
              ]
    ProvideLiquidity(marketId=newMarketId, trader=ruser_1,
                     commitment=20000, fee='0.04', buyshape=bshape,
                     sellshape=sshape)
    bshape = [[10, 'bestBidPrice', -10],
              ]
    sshape = [[10, 'bestOfferPrice', 20],
              ]
    ProvideLiquidity(marketId=newMarketId, trader=ruser_2,
                     commitment=15000, fee='0.3', buyshape=bshape,
                     sellshape=sshape)
    EndOpenAuction(newMarketId, traders, openBook=True)
    (Mfee, Lfee, Ifee) = GetFeeFactorForMarket(
        newMarketId)
    assert Lfee == 0.05, "Expected Liq. fee. factor of 0.3"
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Trade')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=7)
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=1050,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    ord_ref = Limit_Order_Submit(market=newMarketId,
                                 size=5,
                                 price=1040,
                                 side='Sell',
                                 trader=traders[1],
                                 tforce='GTC',
                                 )
    ord_id = CheckOrderOnStream(market=newMarketId,
                                trader=traders[1],
                                size=5,
                                price=1040, status='Filled',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    allEvents = EBusGetAllEvents(ebus)
    assert FindTradeInEventBus(
        allEvents, sOrdId=ord_id, buyer=traders[0],
        seller=traders[1],
        price=1050, size=5, sliqFee=263)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=7)
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=1070,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    ord_ref = Limit_Order_Submit(market=newMarketId,
                                 size=5,
                                 price=1060,
                                 side='Sell',
                                 trader=traders[1],
                                 tforce='GTC',
                                 )
    ord_id_1 = CheckOrderOnStream(market=newMarketId,
                                  trader=traders[1],
                                  size=5,
                                  price=1060, status='Filled',
                                  ordRef=ord_ref,
                                  tforce='GTC',
                                  ordtype='Limit')
    allEvents = EBusGetAllEvents(ebus)
    assert FindTradeInEventBus(
        allEvents, sOrdId=ord_id_1, buyer=traders[0],
        seller=traders[1],
        price=1070, size=5, sliqFee=1605)
    # time.sleep(5)
    # print(allEvents)
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=1000, fee='0.15', buyshape=bshape,
                     sellshape=sshape)
    time.sleep(3)
    (Mfee, Lfee, Ifee) = GetFeeFactorForMarket(
        newMarketId)
    assert Lfee == 0.3, "Expected Liq. fee. factor of 0.3"
    CheckMarketData(marketId=newMarketId, sstake='55000')
    ProvideLiquidity(marketId=newMarketId, trader=ruser_2,
                     commitment=50000, fee='0.20', buyshape=bshape,
                     sellshape=sshape)
    time.sleep(3)
    (Mfee, Lfee, Ifee) = GetFeeFactorForMarket(
        newMarketId)
    assert Lfee == 0.2, "Expected Liq. fee. factor of 0.2"
    CheckMarketData(marketId=newMarketId, sstake='90000')
    lpPartyList = GetMarketData(newMarketId, 'liqProviderParties')
    print(lpPartyList)
    assert len(lpPartyList) == 3, \
        f"Expected 3 LP parties for market:{newMarketId}"
    # # accbal = int(GetPartyAccountBal(
    # #     ruser, 'General', pytest.AssetID_Enacted))
    # # WithdrawAsset(trader=ruser,
    # #               assetId=pytest.AssetID_Enacted,
    # #               amount=accbal)
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=25)
    # for i in range(10):
    #     Limit_Order_Submit(market=newMarketId,
    #                        size=5,
    #                        price=1090 + i,
    #                        side='Buy',
    #                        trader=ruser,
    #                        tforce='GTC',
    #                        )
    #     ord_ref = Limit_Order_Submit(market=newMarketId,
    #                                  size=5,
    #                                  price=1080 + i,
    #                                  side='Sell',
    #                                  trader=traders[1],
    #                                  tforce='GTC',
    #                                  )
    #     # ord_id_1 = CheckOrderOnStream(market=newMarketId,
    #     #                               trader=traders[1],
    #     #                               size=5,
    #     #                               price=1080 + i, status='Filled',
    #     #                               ordRef=ord_ref,
    #     #                               tforce='GTC',
    #     #                               ordtype='Limit')
    # allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    # print(conftest.walletsPubKeys[ruser])
    # lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    # lpdict = GetLPResponseData(lp)
    # bsList = ['buys', 'sells']
    # for bs in bsList:
    #     for ordId in lpdict.get(bs):
    #         if ordId != '':
    #             response = Get_Order_ById(ordId)
    #             assert response.get('status') == \
    #                    conftest.statusDict['Active']['Name']
    # assert conftest.liqProvisionDict.get('Active')['Name'] in \
    #        lpdict.get('status')
    # assert GetPartyAccountBal(
    #     ruser, 'Bond', pytest.AssetID_Enacted) == '80000'
    # lp = GetLiqProvOrders(partyId=ruser_1, marketId=newMarketId)
    # lpdict = GetLPResponseData(lp)
    # bsList = ['buys', 'sells']
    # for bs in bsList:
    #     for ordId in lpdict.get(bs):
    #         if ordId != '':
    #             response = Get_Order_ById(ordId)
    #             assert response.get('status') == \
    #                    conftest.statusDict['Active']['Name']
    # assert conftest.liqProvisionDict.get('Active')['Name'] in \
    #        lpdict.get('status')
    # assert GetPartyAccountBal(
    #     ruser_1, 'Bond', pytest.AssetID_Enacted) == '80000'
    # lp = GetLiqProvOrders(partyId=ruser_2, marketId=newMarketId)
    # print(lp)
    # lpdict = GetLPResponseData(lp)
    # bsList = ['buys', 'sells']
    # for bs in bsList:
    #     for ordId in lpdict.get(bs):
    #         if ordId != '':
    #             response = Get_Order_ById(ordId)
    #             assert response.get('status') == \
    #                    conftest.statusDict['Active']['Name']
    # assert conftest.liqProvisionDict.get('Active')['Name'] in \
    #        lpdict.get('status')
    # assert GetPartyAccountBal(
    #     ruser_2, 'Bond', pytest.AssetID_Enacted) == '90000'


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3317")
@pytest.mark.asyncio
async def test_LowCollateralLP(
        grpc_stub_trd_data, Get_Order_ById,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, EBusGetAllEvents,
        NewMarket, GetMarkPrice, GetMarketData, WithdrawAsset,
        CheckMarketData, GetLPResponseData, FindTradeInEventBus,
        EndOpenAuction, wallet_create_auth, GetFeeFactorForMarket,
        ProvideLiquidity, GetLiqProvOrders, GetPartyAccountBal
):
    """
    Two parties have provided LP.
    One party has a very low collateral.
    When trading occurs party is unable to meet the
    margin requirements.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1200)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 700
    liqProvDict['fee'] = '0.000005'
    liqProvDict['bshape'] = [[10, 'bestBidPrice', -5],
                             ]
    liqProvDict['shape'] = [[10, 'bestOfferPrice', 5],
                            ]
    newMarketId = await NewMarket(
        proposer=ruser, voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    ruser_1 = conftest.stringRand(10)
    pubKey_1 = wallet_create_auth(ruser_1, conftest.good_pass)
    conftest.walletsPubKeys[ruser_1] = pubKey_1
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey_1,
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)
    bshp = [[2, 'bestBidPrice', -3]]
    sshp = [[13, 'bestOfferPrice', 6]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser_1,
                     commitment=100000,
                     fee='0.000001',
                     buyshape=bshp,
                     sellshape=sshp, ref=ruser_1)
    EndOpenAuction(newMarketId, traders, openBook=True)
    # (Mfee, Lfee, Ifee) = GetFeeFactorForMarket(
    #     newMarketId)
    # mdata = GetMarketData(marketId=newMarketId)
    CheckMarketData(marketId=newMarketId, sstake='100700')
    # evtBusTypeList = [
    #     conftest.busEventTypeDict.get('Trade')['Val'],
    #     conftest.busEventTypeDict.get('Txfer')['Val']]
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=15)
    for i in range(25):
        Limit_Order_Submit(market=newMarketId,
                           size=5,
                           price=880 + i,
                           side='Buy',
                           trader=traders[0],
                           tforce='GTC',
                           )
        Limit_Order_Submit(market=newMarketId,
                           size=6,
                           price=870 + i,
                           side='Sell',
                           trader=traders[1],
                           tforce='GTC',
                           )
    # allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '700'

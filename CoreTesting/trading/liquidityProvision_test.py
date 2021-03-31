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
        NewMarket, EndOpenAuction, EndAuction,
        wallet_create_auth, EBusGetAllEvents, GetMarketData,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Liquidity is provided during an Opening Auction only.
    LP orders are Deployed after Liq. Mon. Auction
    """
    # evtBusTypeList = [
    #     conftest.busEventTypeDict.get('Auction')['Val'],
    #     conftest.busEventTypeDict.get('Account')['Val'],
    #     conftest.busEventTypeDict.get('Order')['Val'],
    #     conftest.busEventTypeDict.get('RiskFactor')['Val'],
    #     conftest.busEventTypeDict.get('MarketData')['Val'],
    #     conftest.busEventTypeDict.get('MarketCreated')['Val'],
    #     conftest.busEventTypeDict.get(
    #         'LiqProvision')['Val'],
    #     conftest.busEventTypeDict.get('Txfer')['Val']]
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    print(pubKey)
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
    EndOpenAuction(newMarketId, traders)
    EndAuction(newMarketId, traders, bestBid=100, bestAsk=1000)
    # allevts = EBusGetAllEvents(ebus)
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
    # txfrList = GetTxfrBalListFromEBus(
    #     allevts,
    #     fromAcct=pubKey,
    #     toAcct=pubKey)
    # lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 21)]
    # txfrFList = [x in txfrList for x in lfeedistList]
    #
    #
    # assert any(txfrFList), \
    #     f"No liq. fee. txer of 21 for: {pubKey}, Txfers: {txfrList}"
    # time.sleep(2)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    # assert GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted) == '49589553'
    # assert GetPartyAccountBal(
    #     ruser, 'Margin', pytest.AssetID_Enacted) == '210627'


@pytest.mark.asyncio
async def test_TradeLPOrder(
        grpc_stub_trd_data,
        DepositAsset, Market_Order_Submit,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction, CheckMarketData,
        wallet_create_auth, EBusGetAllEvents, EndAuction,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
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
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -2],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 2],
                            ]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        #  horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8],
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders, openBook=True)
    EndAuction(newMarketId, traders)
    CheckMarketData(marketId=newMarketId, state='Continuous')
    Market_Order_Submit(market=newMarketId,
                        size=2,
                        side='Sell',
                        trader=traders[2],
                        tforce='FOK')
    Market_Order_Submit(market=newMarketId,
                        size=1,
                        side='Buy',
                        trader=traders[3],
                        tforce='FOK')
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    assert '' not in lpdict.get('sells')
    assert '' not in lpdict.get('buys')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=10)
    Limit_Order_Submit(market=newMarketId,
                       size=1,
                       price=1060,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    Market_Order_Submit(market=newMarketId,
                        size=1,
                        side='Buy',
                        trader=traders[3],
                        tforce='FOK')
    allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    txfrList = GetTxfrBalListFromEBus(
        allevts,
        fromAcct=pubKey,
        toAcct=pubKey)
    # print(txfrList)
    lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 41)]
    txfrFList = [x in txfrList for x in lfeedistList]
    assert any(txfrFList), f"No liq fee distrib txfer of 41 for {pubKey}"
    # time.sleep(2)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '26000'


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
    # evtBusTypeList = [
    #     conftest.busEventTypeDict.get('Auction')['Val'],
    #     conftest.busEventTypeDict.get('Trade')['Val'],
    #     # conftest.busEventTypeDict.get('Account')['Val'],
    #     # conftest.busEventTypeDict.get('Order')['Val'],
    #     # conftest.busEventTypeDict.get('RiskFactor')['Val'],
    #     # conftest.busEventTypeDict.get('MarketData')['Val'],
    #     # conftest.busEventTypeDict.get('MarketCreated')['Val'],
    #     # conftest.busEventTypeDict.get(
    #     #     'LiqProvision')['Val'],
    #     conftest.busEventTypeDict.get('Txfer')['Val']]
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)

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

    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '49675237'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '124813'


@pytest.mark.asyncio
async def test_OpenAuctLPPegged(
        grpc_stub_trd_data,
        DepositAsset, Pegged_Order_Submit,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction,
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
    time.sleep(5)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '49172208'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '627842'


@pytest.mark.asyncio
async def test_OpenAuctLPPeggedGTT(
        grpc_stub_trd_data,
        DepositAsset, Pegged_Order_Submit,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction, Get_Order_ById,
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
    for ordId in lpdict_init.get('buys'):
        response = Get_Order_ById(ordId)
        assert response.get('status') == \
               conftest.statusDict['Cancelled']['Name']
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '49608540'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '191510'


@pytest.mark.asyncio
async def test_ContLPPegged(
        grpc_stub_trd_data,
        DepositAsset, Pegged_Order_Submit,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction,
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
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '49642470'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '157580'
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


@pytest.mark.asyncio
async def test_LPOpenAuctThenCont(
        grpc_stub_trd_data, GetPartyAccountBal,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit,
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
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 44000
    liqProvDict['fee'] = '0.04'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -50]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 50]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    time.sleep(3)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict_init = GetLPResponseData(lp)
    assert '' in lpdict_init.get('sells')
    assert '' in lpdict_init.get('buys')
    assert conftest.liqProvisionDict.get('Undeployed')['Name'] in \
           lpdict_init.get('status')
    EndAuction(newMarketId, traders)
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
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')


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
        proposer=traders[2], voter=traders[2],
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
        CheckOrderOnStream, wallet_create_auth,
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
    EndOpenAuction(newMarketId, traders, openBook=True)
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
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=0, fee=None, buyshape=None,
                     sellshape=None)
    EndOpenAuction(newMarketId, traders)
    EndLiqMonAuct(newMarketId, traders)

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


@pytest.mark.asyncio
async def test_CeaseLPBellowTargetStake(
        grpc_stub_trd_data,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetPartyAccountBal,
        NewMarket, GetMarkPrice, EndOpenAuction,
        CheckMarketData, GetLPResponseData, EBusGetAllEvents,
        wallet_create_auth, EndLiqMonAuct,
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
    print(pubKey)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=5000000)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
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
    EndOpenAuction(newMarketId, traders, openBook=True)
    EndLiqMonAuct(newMarketId, traders)
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=0, buyshape=None,
                     sellshape=None)

    # allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    time.sleep(4)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '19438'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '4954612'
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
        ruser, 'General', pytest.AssetID_Enacted)) >= 500018
    assert conftest.liqProvisionDict.get('Cancelled')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '0'


@pytest.mark.asyncio
async def test_DecreaseCommitSuffFunds(
        grpc_stub_trd_data, Get_Order_ById,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetPartyAccountBal,
        NewMarket, GetOrdersByParty,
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
    EndOpenAuction(newMarketId, traders, openBook=True)
    CheckMarketData(marketId=newMarketId, sstake='42000')
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=10000, fee='0.03', buyshape=bshape,
                     sellshape=sshape)

    # allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    time.sleep(5)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            response = Get_Order_ById(ordId)
            assert response.get('status') == \
                   conftest.statusDict['Active']['Name']
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '8482'
    assert int(GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted)) >= 89981535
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
        NewMarket, GetOrdersByParty,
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
                 amount=100000)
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
    EndOpenAuction(newMarketId, traders, openBook=True)
    CheckMarketData(marketId=newMarketId, sstake='42000')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '15000'
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict_init = GetLPResponseData(lp)
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=90000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)

    # allevts = EBusGetAllEvents(auct_ebus)
    # # # print(allevts)
    time.sleep(5)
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
    assert int(GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted)) >= 10923
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '74094'
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '15000'
    CheckMarketData(marketId=newMarketId, sstake='42000')
    for bs in bsList:
        for ordId in lpdict_init.get(bs):
            if ordId != '':
                response = Get_Order_ById(ordId)
                assert response.get('status') == \
                       conftest.statusDict['Active']['Name']


@pytest.mark.asyncio
async def test_IncreaseValidCommit(
        grpc_stub_trd_data, Get_Order_ById,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetPartyAccountBal,
        NewMarket, GetOrdersByParty,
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
    EndOpenAuction(newMarketId, traders, openBook=True)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict_init = GetLPResponseData(lp)
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict_init.get(bs):
            if ordId != '':
                response = Get_Order_ById(ordId)
                assert response.get('status') == \
                       conftest.statusDict['Active']['Name']
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=25500, fee='0.03', buyshape=bshape,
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
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '21812'
    assert int(GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted)) >= 89952706
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '25500'
    CheckMarketData(marketId=newMarketId, sstake='51500')
    for bs in bsList:
        for ordId in lpdict_init.get(bs):
            if ordId != '':
                response = Get_Order_ById(ordId)
                assert response.get('status') == \
                       conftest.statusDict['Cancelled']['Name']
    # check Bond account 0
    # check all orders are Cancelled
    # check gen account back to 5000000
    # check allowed to cancel


@pytest.mark.asyncio
async def test_IncreaseInvalidCommitRejected(
        grpc_stub_trd_data, GetPartyAccountBal,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetOrdersByParty,
        NewMarket, GetMarkPrice,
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
        ruser, 'Margin', pytest.AssetID_Enacted) == '106685'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '89743365'
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '150000'
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_OverCommitment(
        grpc_stub_trd_data, GetOrdersByParty,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetPartyAccountBal,
        NewMarket, GetMarkPrice,
        GetLPResponseData, EBusGetAllEvents,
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
        NewMarket, GetMarkPrice,
        EBusGetAllEvents,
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
        NewMarket, GetMarkPrice,
        Get_Order_ById,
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
    time.sleep(5)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '49733684'
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '116336'
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '150000'
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            response = Get_Order_ById(ordId)
            assert response.get('status') == \
                   conftest.statusDict['Active']['Name']


@pytest.mark.asyncio
async def test_GtThanMaxFee(
        grpc_stub_trd_data, GetPartyAccountBal,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, GetLPResponseData,
        NewMarket, GetMarkPrice,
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
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '50000000'
    assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
           lpdict.get('status')


@pytest.mark.asyncio
async def test_MultiTraderLPSameFees(
        grpc_stub_trd_data, Get_Order_ById,
        CheckOrderOnStream, DepositAsset, GetPartyAccountBal,
        Limit_Order_Submit, GetLPResponseData,
        NewMarket, GetMarkPrice, GetMarketData,
        CheckMarketData, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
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
    EndOpenAuction(newMarketId, traders, openBook=True)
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
        EndOpenAuction, wallet_create_auth,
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
    EndOpenAuction(newMarketId, traders, openBook=True)
    # allevts = EBusGetAllEvents(auct_ebus)
    time.sleep(5)
    # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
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
        NewMarket, GetMarkPrice,
        EBusGetAllEvents,
        EndOpenAuction,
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
        NewMarket, wallet_create_auth,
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
        grpc_stub_trd_data, GetLPResponseData,
        NewMarket, GetMarkPrice, EndOpenAuction,
        CheckMarketData,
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
        grpc_stub_trd_data, GetLPResponseData,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EndOpenAuction, GetMarketData,
        CheckMarketData, wallet_create_auth,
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
        NewMarket, GetMarkPrice, EndOpenAuction,
        ProvideLiquidity, GetLiqProvOrders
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
        grpc_stub_trd_data, Get_Order_ById,
        GetLPResponseData, EndOpenAuction,
        Limit_Order_Submit, GetPartyAccountBal, DepositAsset,
        NewMarket, wallet_create_auth, EBusGetAllEvents,
        ProvideLiquidity, GetLiqProvOrders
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
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '524960'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '4275233'
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '200000'
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            response = Get_Order_ById(ordId)
            assert response.get('status') == \
                   conftest.statusDict['Active']['Name']


@pytest.mark.asyncio
async def test_LPValidThenInvalid(
        grpc_stub_trd_data, wallet_create_auth,
        EndOpenAuction, Get_Order_ById,
        Limit_Order_Submit, GetLPResponseData, DepositAsset,
        NewMarket, GetPartyAccountBal,
        EBusGetAllEvents,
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
    lpdict = GetLPResponseData(lp)
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '113986'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '736122'
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '150000'
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            response = Get_Order_ById(ordId)
            assert response.get('status') == \
                   conftest.statusDict['Active']['Name']


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3278")
@pytest.mark.asyncio
async def test_CloseOutLPWithLimitTrades(
        Limit_Order_Submit, GetPartyAccountBal,
        CheckTradesForParty, GetLPResponseData,
        CheckPositionsForParty, ProvideLiquidity,
        grpc_stub_trd_data, EndOpenAuction,
        CheckTraderAcctBal, EBusGetAllEvents,
        AssertLastTrade, wallet_create_auth,
        GetTxfrBalListFromEBus, NewMarket, EndAuction,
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
                 amount=60600)
    ruser_3 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_3, conftest.good_pass)
    conftest.walletsPubKeys[ruser_3] = pubKey
    DepositAsset(partyId=ruser_3,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    # evtBusTypeList = [
    #     conftest.busEventTypeDict.get('Auction')['Val'],
    #     conftest.busEventTypeDict.get('Trade')['Val'],
    #     conftest.busEventTypeDict.get(
    #         'LiqProvision')['Val'],
    #     conftest.busEventTypeDict.get('Txfer')['Val']]
    liqProvDict = dict()
    liqProvDict['provider'] = ruser_2
    liqProvDict['commitment'] = 26000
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
    EndOpenAuction(marketId, traders, openBook=True)
    EndAuction(marketId, traders)
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=25)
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
                           realisedPNL=-8628, averageEntryPrice=0)  # -8615
    # CheckMarketAcctBal(marketId=marketId,
    #                    acctype='Insurance',
    #                    asset=pytest.AssetID_Enacted,
    #                    balance='4396')
    AssertLastTrade(marketId=marketId,
                    price='5000',
                    buyer=ruser_2,
                    seller='network',
                    size='3')
    # allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    # txfrList = GetTxfrBalListFromEBus(
    #     allEvents,
    #     fromAcct=conftest.walletsPubKeys[ruser_2],
    #     toAcct=conftest.walletsPubKeys[ruser_2])
    # assert (conftest.txferTypeDict.get('Confiscated')['Name'], 4396) in \
    #        txfrList
    CheckTraderAcctBal(ruser_2, pytest.AssetID_Enacted,
                       'General', 0)
    CheckTraderAcctBal(ruser_2, pytest.AssetID_Enacted,
                       'Bond', 0)
    CheckTraderAcctBal(ruser_2, pytest.AssetID_Enacted,
                       'Margin', 0)
    lp = GetLiqProvOrders(partyId=ruser_2, marketId=marketId)
    lpdict = GetLPResponseData(lp)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Cancelled')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            response = Get_Order_ById(ordId)
            assert response.get('status') == \
                   conftest.statusDict['Stopped']['Name'] or \
                   response.get('status') == \
                   conftest.statusDict['Filled']['Name']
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
        CheckOrderOnStream,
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
        proposer=traders[2], voter=traders[2],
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


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3278")
@pytest.mark.asyncio
async def test_CloseOutWithLPOrder(
        grpc_stub_trd_data, EndOpenAuction,
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Market_Order_Submit,
        NewMarket, GetMarkPrice, EndLiqMonAuct,
        CheckMarketData, EBusGetAllEvents,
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

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            ]

    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders, openBook=True)
    EndLiqMonAuct(newMarketId, traders)
    ruser_1 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_1, conftest.good_pass)
    conftest.walletsPubKeys[ruser_1] = pubKey
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=2178)
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=5)

    Market_Order_Submit(market=newMarketId,
                        size=2,
                        side='Sell',
                        trader=ruser_1,
                        tforce='FOK')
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
    time.sleep(2)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    # allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)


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
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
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
    accbal = int(GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted))
    i = 0
    while accbal != 47882610:
        time.sleep(2)
        i += 1
        accbal = int(GetPartyAccountBal(
            ruser, 'General', pytest.AssetID_Enacted))
        if i > 15:
            assert False, f"Gen acc bal: {accbal}, Exp: 47882610"
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    time.sleep(3)
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '1917452'
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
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
        NewMarket, GetMarkPrice, EndOpenAuction,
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
        # conftest.busEventTypeDict.get('MarketData')['Val'],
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
    # assert GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted) == '45348028'
    accbal = int(GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted))
    i = 0
    while accbal != 45348078:
        time.sleep(1)
        i += 1
        accbal = int(GetPartyAccountBal(
            ruser, 'General', pytest.AssetID_Enacted,
        ))
        if i > 15:
            assert False, f"Gen acc bal: {accbal}, Exp: 45348078"
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '4451994'


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3199")
@pytest.mark.asyncio
async def test_SellShapesUndeployed(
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
    Only Sell shapes have full prob. of trading
    No LP orders will be deployed.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        # conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('Order')['Val'],
        # conftest.busEventTypeDict.get('RiskFactor')['Val'],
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
        proposer=traders[2], voter=traders[2],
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
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    assert '' in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Undeployed')['Name'] in \
           lpdict.get('status')
    assert '' in lpdict.get('buys')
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
        EndOpenAuction, wallet_create_auth,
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
    EndOpenAuction(newMarketId, traders, openBook=True)
    liqProvDict['commitment'] = 400000
    newMarketId_1 = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId_1, traders, openBook=True)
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


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3279")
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
    # evtBusTypeList = [
    #     conftest.busEventTypeDict.get('Auction')['Val'],
    #     conftest.busEventTypeDict.get('Account')['Val'],
    #     conftest.busEventTypeDict.get('Order')['Val'],
    #     conftest.busEventTypeDict.get(
    #         'LiqProvision')['Val'],
    #     conftest.busEventTypeDict.get('Txfer')['Val']]
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=15)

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
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get('Undeployed')['Name'] in \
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


@pytest.mark.slash
@pytest.mark.asyncio
async def test_BondSlashP(
        grpc_stub_trd_data,
        DepositAsset,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Multiple parties have provided LP.
    One party removes LP.
    """
    # evtBusTypeList = [
    #     # conftest.busEventTypeDict.get('Trade')['Val'],
    #     # conftest.busEventTypeDict.get('Auction')['Val'],
    #     conftest.busEventTypeDict.get(
    #         'LiqProvision')['Val']]
    # conftest.busEventTypeDict.get('Txfer')['Val']]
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
                 amount=50000000)
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    print(pubKey)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=35000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 1000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            ]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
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
    # sshp = [[13, 'bestOfferPrice', 15],
    #         [5, 'midPrice', 5]]
    # print(parties[0])
    # ProvideLiquidity(marketId=newMarketId, trader=parties[0],
    #                  commitment=12000,
    #                  fee='0.01',
    #                  buyshape=bshp,
    #                  sellshape=sshp, ref=parties[0])
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=25)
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
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    print(pubKey)


@pytest.mark.asyncio
async def test_DeployWhenValid(
        grpc_stub_trd_data,
        DepositAsset,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Party provides invalid LP which is not Deployed.
    During Price Mon. auction party provides valid
    LP which gets Deployed.
    Party then completely removes the LP.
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
                 amount=50000000)
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=450000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 1000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', 5],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            ]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8],
        liqProv=liqProvDict)

    bshp = [[2, 'bestBidPrice', -3],
            [7, 'midPrice', -2]]
    sshp = [[13, 'bestOfferPrice', 5],
            [5, 'midPrice', 5]]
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
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=1500,
                     fee='0.02',
                     buyshape=bshp,
                     sellshape=sshp, ref=ruser)
    Limit_Order_Submit(market=newMarketId,
                       size=3,
                       price=1055,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=3,
                       price=1054,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    allevts = EBusGetAllEvents(ebus)
    txfrList = GetTxfrBalListFromEBus(
        allevts,
        fromAcct=pubKey)
    assert ((conftest.txferTypeDict.get('BondLow')['Name'],
             1500) in txfrList)
    # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=25)
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=0,
                     fee='0.00000000001',
                     buyshape=bshp,
                     sellshape=sshp, ref=ruser)
    Limit_Order_Submit(market=newMarketId,
                       size=4,
                       price=1056,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=4,
                       price=1053,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    allevts = EBusGetAllEvents(ebus)
    txfrList = GetTxfrBalListFromEBus(
        allevts,
        fromAcct=pubKey)
    assert ((conftest.txferTypeDict.get('BondHigh')['Name'],
             1500) in txfrList)


@pytest.mark.asyncio
async def test_CancelPeggedDeployLP(
        grpc_stub_trd_data, Cancel_Order,
        DepositAsset, Pegged_Order_Submit,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction,
        wallet_create_auth, EBusGetAllEvents,
        Get_Order_ById, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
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
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Trade')['Val'],
        # conftest.busEventTypeDict.get('Auction')['Val'],
        # conftest.busEventTypeDict.get(
        #     'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -3],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            ]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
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
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=25)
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
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '200000'
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '31126960'
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '18673112'
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            response = Get_Order_ById(ordId)
            assert response.get('status') == \
                   conftest.statusDict['Active']['Name']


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
    # evtBusTypeList = [
    #     conftest.busEventTypeDict.get('Trade')['Val'],
    #     # conftest.busEventTypeDict.get('Auction')['Val'],
    #     # conftest.busEventTypeDict.get(
    #     #     'LiqProvision')['Val'],
    #     conftest.busEventTypeDict.get('Txfer')['Val']]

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
        proposer=traders[2], voter=traders[2],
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
        GetLPResponseData, GetPartyAccountBal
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
        proposer=traders[2], voter=traders[2],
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
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            response = Get_Order_ById(ordId)
            assert response.get('status') == \
                   conftest.statusDict['Active']['Name']
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=5)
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
    assert any(txfrFList)
    bsList = ['buys', 'sells']
    for bs in bsList:
        for ordId in lpdict.get(bs):
            response = Get_Order_ById(ordId)
            assert response.get('status') == \
                   conftest.statusDict['Active']['Name']


@pytest.mark.many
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
        proposer=traders[2], voter=traders[2],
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


@pytest.mark.bond
@pytest.mark.asyncio
async def test_BondSlashSingleParty(
        grpc_stub_trd_data, Get_Order_ById,
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, EBusGetAllEvents,
        NewMarket, GetMarkPrice, GetMarketData, WithdrawAsset,
        CheckMarketData, GetLPResponseData, FindTradeInEventBus,
        EndOpenAuction, wallet_create_auth, GetFeeFactorForMarket,
        ProvideLiquidity, GetLiqProvOrders, GetPartyAccountBal
):
    """
    Party provides liquidity for the market
    during an Opening Auction. Party suffers
    bond slashing as it's unable to meet the
    margin requirements.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=60000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 50000
    liqProvDict['fee'] = '0.0001'
    liqProvDict['bshape'] = [[10, 'bestBidPrice', -5],
                             ]
    liqProvDict['shape'] = [[10, 'bestOfferPrice', 5],
                            ]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders, openBook=True)
    (Mfee, Lfee, Ifee) = GetFeeFactorForMarket(
        newMarketId)
    print(Mfee, Lfee, Ifee)
    mdata = GetMarketData(marketId=newMarketId)
    print(mdata)
    CheckMarketData(marketId=newMarketId, sstake='50000')
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Trade')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=15)
    for i in range(5):
        Limit_Order_Submit(market=newMarketId,
                           size=5,
                           price=1090 + i,
                           side='Buy',
                           trader=ruser,
                           tforce='GTC',
                           )
        Limit_Order_Submit(market=newMarketId,
                           size=5,
                           price=1080 + i,
                           side='Sell',
                           trader=traders[1],
                           tforce='GTC',
                           )
    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)

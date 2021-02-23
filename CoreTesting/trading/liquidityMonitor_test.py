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
                     amount=10000000)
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


# @pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/2933")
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
        CheckOrderOnStream, GetTxfrBalListFromEBus,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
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
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=7500 + order_param[5],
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
                       size=100,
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
                       price=4500,
                       side='Sell',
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
    assert EBusCheckAuctionEnd(ebus, marketId=newMarketId) is True
    assert GetPartyAccountBal(
        traders[2], 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '150000'
    assert GetPartyAccountBal(
        traders[2], 'General', pytest.AssetID_Enacted) == '9850000'
    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')


@pytest.mark.issue(reason="https://github.com/vegaprotocol/vega/issues/3006")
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
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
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
                 amount=500000)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=25)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=7500 + order_param[5],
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
                       size=100,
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
                       price=4500,
                       side='Sell',
                       trader=traders[4],
                       tforce='GTC',
                       )
    assert EBusCheckAuctionEnd(ebus, marketId=newMarketId) is True
    CheckMarketData(marketId=newMarketId, state='Continuous')
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=10)
    bshape = [[10, 'bestBidPrice', -1000]]
    sshape = [[10, 'bestOfferPrice', 2000]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=200000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    # MarketDepthStream(mdstrm)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted) == '200000'
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)


@pytest.mark.issue(reason="https://github.com/vegaprotocol/vega/issues/3006")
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
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed')
    EndOpenAuction(newMarketId, traders)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=25)
    bshape = [[22, 'midPrice', -800],
              [64, 'midPrice', -900]]
    sshape = [[45, 'midPrice', 1200],
              [66, 'midPrice', 1300]]
    ProvideLiquidity(marketId=newMarketId, trader=ruser,
                     commitment=195000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    print(lpdict)
    assert '' not in lpdict.get('sells')
    assert '' not in lpdict.get('buys')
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
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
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
    liqProvDict['commitment'] = 0
    liqProvDict['fee'] = '0.02'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    # allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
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
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=50)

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
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        state='Passed',
        liqProv=liqProvDict)

    bshape = [[2, 'bestBidPrice', -1500],
              [8, 'midPrice', -2500]]
    sshape = [[15, 'bestOfferPrice', 4500],
              [19, 'midPrice', 6500]]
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


@pytest.mark.issue(reason="https://github.com/vegaprotocol/vega/issues/3006")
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
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500],
                             [2, 'midPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500],
                            [13, 'midPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    bshape = [[2, 'bestBidPrice', -1500],
              [8, 'midPrice', -2500]]
    sshape = [[15, 'bestOfferPrice', 4500],
              [19, 'midPrice', 6500]]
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
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=50)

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
        assetId=pytest.AssetID_Enacted, sgm=2.0,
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
    liqProvDict['fee'] = '-0.05'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500],
                             [2, 'midPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500],
                            [13, 'midPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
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
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, Pegged_Order_Submit, MarketDepthStream,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd, GetMarketData,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        EndOpenAuction, wallet_create_auth,
        ProvideLiquidity, GetLiqProvOrders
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
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=50)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 200000
    liqProvDict['fee'] = '0.02'
    liqProvDict['bshape'] = [[10, 'bestBidPrice', -1000],
                             [13, 'midPrice', -1500]]
    liqProvDict['shape'] = [[10, 'bestOfferPrice', 2000],
                            [13, 'midPrice', 1000]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        state='Passed',
        liqProv=liqProvDict)
    bshape = [[10, 'bestBidPrice', -1000],
              [13, 'midPrice', -1500]]
    sshape = [[10, 'bestOfferPrice', 2000],
              [13, 'bestOfferPrice', 1000]]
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
                 amount=100)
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

    evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val']]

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
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    bshape = [[10, 'bestBidPrice', -1000],
              [13, 'midPrice', -1500]]
    sshape = [[10, 'bestOfferPrice', 2000],
              [13, 'bestOfferPrice', 1000]]
    ProvideLiquidity(marketId=newMarketId, trader=traders[2],
                     commitment=200000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    # assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True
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



@pytest.mark.lm
@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -2000, 'bestStaticBidPrice',
     1, 'Sell', traders[-2], 'GTC', 'bestOfferPrice',
     1000, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_LPValidThenInvalid(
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

    evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val']]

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
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500],
                             [2, 'midPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500],
                            [13, 'midPrice', 500]]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    bshape = [[10, 'bestBidPrice', -1000],
              [13, 'midPrice', -1500]]
    sshape = [[10, 'bestOfferPrice', 2000],
              [13, 'bestOfferPrice', 1000]]
    ProvideLiquidity(marketId=newMarketId, trader=traders[2],
                     commitment=200000, fee='0.01', buyshape=bshape,
                     sellshape=sshape)
    # assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True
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

# @pytest.mark.issue(reason="https://github.com/vegaprotocol/vega/issues/2943")
# @pytest.mark.issue(reason="https://github.com/vegaprotocol/vega/issues/3016")
@pytest.mark.asyncio
async def test_CloseOutLPTraderCont(
        Limit_Order_Submit,
        CheckTradesForParty,
        CheckPositionsForParty, ProvideLiquidity,
        grpc_stub_trd_data, EndOpenAuction,
        CheckTraderAcctBal, EBusGetAllEvents,
        AssertLastTrade, wallet_create_auth,
        GetTxfrBalListFromEBus, NewMarket,
        CheckMarketData, CheckMarketAcctBal,
        CheckNetworkOrder, DepositAsset):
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
                 amount=4046)
    DepositAsset(partyId=ruser_5,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=100)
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
    liqProvDict['commitment'] = 150000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500],
                             [2, 'midPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500],
                            [13, 'midPrice', 500]]
    marketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(marketId, traders)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=25)
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=2000,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(
        market=marketId,
        size=5,
        price=2000,
        side='Sell',
        trader=ruser_11,
        tforce='GTT',
        expireInSecs=120)
    for i in range(0, 2):
        Limit_Order_Submit(market=marketId,
                           size=2,
                           price=5000,
                           side='Sell',
                           trader=ruser_10,
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=marketId,
                           size=2,
                           price=2000,
                           side='Sell',
                           trader=ruser_5,
                           tforce='GTC')
        Limit_Order_Submit(market=marketId,
                           size=2,
                           price=2000,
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
                           realisedPNL=-4062, averageEntryPrice=0)
    CheckMarketAcctBal(marketId=marketId,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='1012')
    AssertLastTrade(marketId=marketId,
                    price='5000',
                    buyer=ruser_5,
                    seller='network',
                    size='2')
    allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[ruser_5],
        toAcct=conftest.walletsPubKeys[ruser_5])
    assert (conftest.txferTypeDict.get('Confiscated')['Name'], 1012) in \
           txfrList
    CheckTraderAcctBal(ruser_5, pytest.AssetID_Enacted,
                       'General', 0)


# @pytest.mark.lm
@pytest.mark.issue(reason="https://github.com/vegaprotocol/vega/issues/2946")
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
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -500],
                             [2, 'midPrice', -500]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 500],
                            [13, 'midPrice', 500]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)

    lp = GetLiqProvOrders(partyId=traders[2], marketId=newMarketId)
    print(lp)
    Cancel_Order(market=newMarketId, trader=ruser)
    time.sleep(6)
    jsons = GetOrdersByParty(ruser)
    print(jsons)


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
    evtBusTypeList = [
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
                 amount=1000000)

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
        assetId=pytest.AssetID_Enacted, sgm=2.0,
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
    time.sleep(3)
    order = Get_Order_ById(lpdict.get('sells')[1])
    print(order)
    Verify_Order(order,
                 marketId=newMarketId,
                 partyId=ruser,
                 price='2300',
                 tif='GTC',
                 status='Active',
                 side='Sell',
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
                 amount=955000)
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=22)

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
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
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
async def test_TradeLPAfterUncross(
        grpc_stub_trd_data, order_param,
        CheckOrderOnStream, EndOpenAuctTradeLP,
        Limit_Order_Submit,
        NewMarket, GetOrdersByParty,
        CheckMarketData,
        ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, wallet_create_auth, DepositAsset
):
    """
    Liquidity orders are Traded after Uncrossing
    as Passive trades.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=155000)
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=22)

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
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuctTradeLP(newMarketId, traders)
    # check LP orders not Stopped/Cancelled
    time.sleep(5)
    jsons = GetOrdersByParty(ruser)
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i]['status'] != conftest.statusDict.get(
            'Cancelled')['Name'] and jsons['orders'][i]['status'] \
               != conftest.statusDict.get('Stopped')['Name']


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
                 amount=155000)
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=22)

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
        assetId=pytest.AssetID_Enacted, sgm=2.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    CheckMarketData(marketId=newMarketId, state='Continuous')
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    print(pubKey)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=855000)
    oref = Limit_Order_Submit(market=newMarketId,
                              size=1300,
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

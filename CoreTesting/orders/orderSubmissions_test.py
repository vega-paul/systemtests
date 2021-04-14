import time
import pytest
import asyncio
import math
from CoreTesting import conftest
from concurrent.futures import ThreadPoolExecutor

_executor = ThreadPoolExecutor(2)

traders = []
for n in range(10):
    traders.append(conftest.stringRand(10))


def pytest_configure():
    pytest.AssetID_Declined = None
    pytest.MrktID_Enacted = None


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield loop
    loop.close()


@pytest.mark.asyncio
@pytest.fixture(scope='module', autouse=True)
async def createWallets_topUpAccounts(
        grpc_stub_trd,
        NewAsset,
        NewMarket, EndAuction,
        wallet_create_auth,
        grpc_stub_trd_data, DepositAsset,
        EndOpenAuction):
    tradersDict = {}
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId='VOTE',
                 amount=1000)
    # ENACTED Asset
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
    for trader in traders:
        if trader not in tradersDict:
            pubKey = wallet_create_auth(trader, conftest.good_pass)
            tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)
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
    liqProvDict['commitment'] = 2000000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -10],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 10],
                            ]
    # Enacted Market
    pytest.MrktID_Enacted = await NewMarket(
        proposer=ruser, voter=traders[1],
        assetId=pytest.AssetID_Enacted, ravp=0.01,
        sgm=0.09, mu=0.1, enactTimeOffset=20,
        state='Passed', liqProv=liqProvDict)

    EndOpenAuction(pytest.MrktID_Enacted, traders)
    # EndAuction(pytest.MrktID_Enacted, traders)


@pytest.mark.parametrize(
    'order_param',
    (
            [200, 'Sell', traders[2], 'GTC',
             'bestOfferPrice', 3000, 'bestStaticOfferPrice'],
    ),
    indirect=True
)
@pytest.mark.asyncio
async def test_WithdrawAllUnParkPegged(
        CheckOrderOnStream, Verify_Order, Limit_Order_Submit,
        wallet_create_auth, DepositAsset, Get_Order_ById,
        GetPartyAccountBal, WithdrawAsset, Pegged_Order_Submit,
        grpc_stub_trd_data, GetSubStreamAcc, order_param,
        EBusGetAllEvents, EndAuction, Cancel_Order):
    """
    Trader submits Pegged order and withdraw all the
    funds before order becomes Active. Limit order
    is placed and Pegged order is UnParked.
    Order is Rejected.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    accs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.acc_sub,
                        '!',
                        conftest.walletsPubKeys[ruser],
                        pytest.AssetID_Enacted,
                        'General',
                        grpc_stub_trd_data)

    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=ruser,
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5]
                               )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              size=order_param[0],
                              side=order_param[1],
                              price=0,
                              status='Parked',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              ) is not None
    time.sleep(3)
    bal = GetPartyAccountBal(trader=ruser,
                             accType='General',
                             asset=pytest.AssetID_Enacted)
    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Enacted,
                  amount=int(bal))
    assert GetSubStreamAcc(accs, pytest.AssetID_Enacted, 'General', 0), \
        "General acc bal for asset: {} not set to 0".format(
            pytest.AssetID_Enacted)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=10,
                       price=25000,
                       side='Sell',
                       trader=traders[2],
                       tforce='GTC',
                       )
    time.sleep(3)
    EndAuction(pytest.MrktID_Enacted, traders)
    evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val']]
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList,
        tmout=5)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=10,
                       price=25000,
                       side='Buy',
                       trader=traders[1],
                       tforce='GTC',
                       )
    ordEvts = EBusGetAllEvents(ebus_ord)
    # time.sleep(3)
    # order = Get_Order_ById(ordId)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              size=order_param[0],
                              side=order_param[1],
                              status='Rejected',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              reason='MarginCheckFailed',
                              ebusOrdList=ordEvts
                              ) is not None
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[0])
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[1])
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[2])


@pytest.mark.parametrize(
    'order_param',
    (
            [2, 'Sell', traders[2], 'GTC',
             'bestOfferPrice', 3000, 'bestStaticOfferPrice'],
    ),
    indirect=True
)
@pytest.mark.asyncio
async def test_ParkActiveRefExpirePegged(
        Pegged_Order_Submit, Verify_Order,
        Get_Order_ById, CheckOrderOnStream,
        order_param, GetMarketData, grpc_stub_trd_data,
        EBusGetAllEvents, Limit_Order_Submit, Cancel_Order):
    """
    Check Active Pegged orders gets Parked when reference
    order expires.
    """
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=10,
                       price=24000,
                       side='Buy',
                       trader=traders[1],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=10,
                       price=25000,
                       side='Sell',
                       trader=traders[2],
                       tforce='GTT',
                       expireInSecs=6)
    expectedPrice = 25000 + order_param[5]
    evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val']]
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList,
        tmout=5)
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5]
                               )
    ordEvts = EBusGetAllEvents(ebus_ord)
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=order_param[2],
                               size=order_param[0],
                               side=order_param[1],
                               price=expectedPrice,
                               status='Active',
                               ordRef=oref,
                               tforce=order_param[3],
                               ordtype='Limit',
                               ebusOrdList=ordEvts)
    time.sleep(7)
    order = Get_Order_ById(ordId)
    Verify_Order(order, marketId=pytest.MrktID_Enacted,
                 partyId=order_param[2],
                 size=order_param[0],
                 side=order_param[1],
                 price=0,
                 status='Parked',
                 tif=order_param[3],
                 kind='Limit',
                 )
    Cancel_Order(market=pytest.MrktID_Enacted, trader=order_param[2],
                 orderId=ordId)
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[1])


@pytest.mark.parametrize(
    'order_param',
    (
            [2, 'Sell', traders[1], 'GTT',
             'bestOfferPrice', 3000, 'bestStaticOfferPrice'],
            [5, 'Buy', traders[1], 'GTT',
             'midPrice', -500, 'staticMidPrice', -6]
    ),
    indirect=True
)
@pytest.mark.asyncio
async def test_TimeExpireParkedPeggedOrder(
        Pegged_Order_Submit, EBusGetAllEvents,
        Get_Order_ById, CheckOrderOnStream,
        order_param, GetMarketData,
        Limit_Order_Submit, grpc_stub_trd_data):
    """
    Check Parked Pegged orders expires as per expiresAt timestamp.
    """
    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 6

    evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val']]
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList,
        tmout=10)
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    CheckOrderOnStream(market=pytest.MrktID_Enacted,
                       trader=order_param[2],
                       size=order_param[0],
                       side=order_param[1],
                       price=0,
                       status='Parked',
                       ordRef=oref,
                       tforce=order_param[3],
                       ordtype='Limit',
                       )
    ordEvts = EBusGetAllEvents(ebus_ord)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              price=0,
                              side=order_param[1],
                              status='Expired',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              ebusOrdList=ordEvts) is not None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    'order_param',
    (
            [5, 'Sell', traders[1], 'GTC',
             'midPrice', 500, 'staticMidPrice', -6],
    ),
    indirect=True
)
async def test_ParkUnParkFillPeggedOrder(
        grpc_stub_trd_data, GetOrderslListFromEBus,
        Pegged_Order_Submit, Verify_Order,
        Get_Order_ById, CheckOrderOnStream, EndAuction,
        order_param, EBusGetAllEvents, GetMarketData,
        Limit_Order_Submit, Cancel_Order, MarketDepthStream):
    """
    Check that Pegged orders are getting Parked, Unparked
    and Filled as the reference price changes.
    """
    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 60
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=order_param[2],
                               size=order_param[0],
                               side=order_param[1],
                               price=0,
                               status='Parked',
                               ordRef=oref,
                               tforce=order_param[3],
                               ordtype='Limit',
                               )
    assert ordId is not None, f"No ord id for ref: {oref}"
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get('Order')['Val']],
        tmout=10)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=20,
                       price=1250 + order_param[5],
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=20,
                       price=1100 - order_param[5],
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC',
                       )
    ordEvts = EBusGetAllEvents(ebus_ord)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2], size=order_param[0],
                              price=1675,
                              side=order_param[1],
                              status='Active',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              ebusOrdList=ordEvts) is not None
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=20,
                       price=1150 + order_param[5],
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC',
                       )
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get('Order')['Val']],
        tmout=5)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=40,
                       price=1100 - order_param[5],
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    ordEvts = EBusGetAllEvents(ebus_ord)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2], size=order_param[0],
                              price=0,
                              status='Parked',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              ebusOrdList=ordEvts) is not None
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=40,
                       price=1250 + order_param[5],
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=25,
                       price=1300 + order_param[5],
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=20,
                       price=2000 + order_param[5],
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC',
                       )
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get('Order')['Val']],
        tmout=10)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=25,
                       price=2275,
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC',
                       )

    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=35,
                       price=1750,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    ordEvts = EBusGetAllEvents(ebus_ord)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2], size=order_param[0],
                              price=2275,
                              status='Filled',
                              side=order_param[1],
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              ebusOrdList=ordEvts) is not None
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[1])
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[2])
    # evts = EBusGetAllEvents(ebus)
    # peggedOrdList = GetOrderslListFromEBus(eventsList=evts,
    #                                        orderId=ordId)
    # assert len([x for x in peggedOrdList if (
    #         x[0]['status'] == 'STATUS_PARKED')]) == 2
    # assert len([x for x in peggedOrdList if (
    #         x[0]['status'] == 'STATUS_ACTIVE')]) == 3


@pytest.mark.asyncio
@pytest.mark.parametrize(
    'order_param',
    (
            [5, 'Sell', traders[1], 'GTC',
             'midPrice', 500, 'staticMidPrice', -6],
    ),
    indirect=True
)
async def test_MDepthParkUnParkFillPeggedOrder(
        grpc_stub_trd_data, GetOrderslListFromEBus,
        Pegged_Order_Submit, Verify_Order,
        Get_Order_ById, CheckOrderOnStream,
        order_param, EBusGetAllEvents, GetMarketData,
        Limit_Order_Submit, MarketDepthStream, Cancel_Order):
    """
    Check that Pegged orders are getting Parked, Unparked
    and Filled as the reference price changes and that
    market depth is getting updated.
    """
    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 60

    mdstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.mdepth_sub,
                        pytest.MrktID_Enacted,
                        grpc_stub_trd_data)
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    CheckOrderOnStream(market=pytest.MrktID_Enacted,
                       trader=order_param[2],
                       size=order_param[0],
                       side=order_param[1],
                       price=0,
                       status='Parked',
                       ordRef=oref,
                       tforce=order_param[3],
                       ordtype='Limit',
                       )
    MarketDepthStream(mdstrm)
    mdstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.mdepth_sub,
                        pytest.MrktID_Enacted,
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=20,
                       price=1250 + order_param[5],
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=20,
                       price=1100 - order_param[5],
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC',
                       )
    selldepth = {'price': 1675, 'numberOfOrders': 1,
                 'volume': 5}
    MarketDepthStream(mdstrm, sdepth=selldepth)
    mdstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.mdepth_sub,
                        pytest.MrktID_Enacted,
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=20,
                       price=1150 + order_param[5],
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=40,
                       price=1100 - order_param[5],
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    MarketDepthStream(mdstrm)
    mdstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.mdepth_sub,
                        pytest.MrktID_Enacted,
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=40,
                       price=1250 + order_param[5],
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=25,
                       price=1300 + order_param[5],
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    selldepth = {'price': 2275, 'numberOfOrders': 1,
                 'volume': 5}
    MarketDepthStream(mdstrm, sdepth=selldepth)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=20,
                       price=2000 + order_param[5],
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=25,
                       price=2275,
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=35,
                       price=1750,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[1])
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[2])


def test_ActiveGTCOrder(rp_logger, CheckOrderOnStream,
                        Limit_Order_Submit,
                        AssertMarkPrice, Cancel_Order,
                        GetMarkPrice, EndAuction):
    """
    User can submit a GTC order.
    Order status is set to Active.
    """
    EndAuction(pytest.MrktID_Enacted, traders)
    time.sleep(4)
    rp_logger.info("Step1. Get current markPrice")
    mprice = GetMarkPrice(pytest.MrktID_Enacted)
    rp_logger.info("Step2. Submit Limit Order")
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=22,
                                   side='Buy',
                                   trader=traders[1],
                                   tforce='GTC')
    rp_logger.info("Step3. Check order received on stream")
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[1],
                               size=10,
                               price=22,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert ordId is not None, f"Expected orderId for: {ord_ref_1}"
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[1],
                 orderId=ordId)
    rp_logger.info("Step3. Check markPrice remains the same")
    AssertMarkPrice(pytest.MrktID_Enacted, mprice)


def test_NoPartiallyFilledFOK(
        CheckOrderOnStream, Limit_Order_Submit, EndAuction,
        AssertMarkPrice, Cancel_Order, GetMarkPrice):
    """
    Submitted FOK Limit order cannot be PartiallyFilled.
    Order status is set to Stopped.
    """
    mprice = GetMarkPrice(pytest.MrktID_Enacted)
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=5,
                                 price=100, side='Buy',
                                 trader=traders[5],
                                 tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[5], size=5,
                               price=100,
                               status='Active',
                               ordRef=ord_ref,
                               tforce='GTC',
                               ordtype='Limit')
    assert ordId is not None, f"Expected orderId for: {ord_ref}"
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=100,
                                   side='Sell',
                                   trader=traders[2],
                                   tforce='FOK')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[2],
                              size=10,
                              price=100,
                              status='Stopped',
                              ordRef=ord_ref_1,
                              tforce='FOK',
                              ordtype='Limit') is not None
    time.sleep(4)
    AssertMarkPrice(pytest.MrktID_Enacted, mprice)
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[5],
                 orderId=ordId)


def test_RejectedGTT_InsufficientFees(CheckOrderOnStream, DepositAsset,
                                      GetPartyAccountBal,
                                      wallet_create_auth,
                                      Limit_Order_Submit, Cancel_Order):
    """
    User submits a GTT order but doesn't have
    sufficient funds for the fees.
    Order status is set to Rejected.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=20,
                                   price=100, side='Buy',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=120)
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[1],
                               size=20,
                               price=100,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTT',
                               ordtype='Limit'
                               )
    assert ordId is not None, f"Expected orderId for: {ord_ref_1}"
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=578)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=19,
                                   price=100, side='Sell',
                                   trader=ruser,
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              size=19,
                              price=100,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              reason='InsufficientFeeFunds'
                              ) is not None
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[1],
                 orderId=ordId)


@pytest.mark.parametrize(
    'order_param', [['Buy', 'Sell', 'IOC'], ['Sell', 'Buy', 'GTC']],
    indirect=True)
#
def test_RejectedIOCFOKGTC_InSuffFees(CheckOrderOnStream, DepositAsset,
                                      order_param, GetPartyAccountBal,
                                      wallet_create_auth,
                                      Limit_Order_Submit, Cancel_Order):
    """
    User submits a GTC, FOK, IOC order but doesn't have
    sufficient funds for the fees.
    Order status is set to Rejected.
    Margin acc. goes back to 0.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=100,
                                   price=100,
                                   side=order_param[0],
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[0],
                               size=100,
                               price=100,
                               # status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTT',
                               ordtype='Limit'
                               )
    assert ordId is not None, f"Expected orderId for: {ord_ref_1}"
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=578)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=19,
                                   price=100, side=order_param[1],
                                   trader=ruser,
                                   tforce=order_param[2])
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              size=19,
                              price=100,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce=order_param[2],
                              ordtype='Limit',
                              reason='InsufficientFeeFunds'
                              ) is not None
    time.sleep(3)
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '0'
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[0],
                 orderId=ordId)


@pytest.mark.parametrize(
    'order_param', [['IOC'], ['FOK']],
    indirect=True)
def test_RejectMarketOrd_InsufficientFees(
        CheckOrderOnStream, DepositAsset,
        GetPartyAccountBal,
        Limit_Order_Submit, Market_Order_Submit,
        wallet_create_auth, order_param,
        GetMarkPrice):
    """
    User submits a Market order but doesn't have
    sufficient funds for the fees.
    Order status is set to Rejected.
    Margin acc. goes back to 0.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=300,
                                   price=100, side='Buy',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=300,
                              price=100,
                              # status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit'
                              ) is not None

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=578)
    # bal = GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted)
    ord_ref_1 = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                    size=19,
                                    side='Sell',
                                    trader=ruser,
                                    tforce=order_param[0])
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              size=19,
                              price=0,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce=order_param[0],
                              ordtype='Market',
                              reason='InsufficientFeeFunds'
                              ) is not None
    time.sleep(3)
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '0'
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=300,
                       price=100, side='Sell',
                       trader=traders[2],
                       tforce='GTT',
                       expireInSecs=120)


def test_RejectedGTC_MarginCheckFail(CheckOrderOnStream,
                                     Limit_Order_Submit):
    """
    User submits a GTC order where size and price
    are too big causing Margin Check Failure.
    Order status is set to Rejected.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=500000000000,
                                   price=220000, side='Buy',
                                   trader=traders[1],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted, trader=traders[1],
                              size=500000000000,
                              price=220000,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              reason='MarginCheckFailed'
                              ) is not None


@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'])
def test_RejectedMarket_MarginCheckFail(CheckOrderOnStream, param_req,
                                        Market_Order_Submit):
    """
    User submits Market order where size and price
    are too big causing Margin Check Failure.
    Order status is set to Rejected.
    """
    ord_ref_1 = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                    size=500000000000,
                                    side='Buy',
                                    trader=traders[1],
                                    tforce=param_req)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=500000000000,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce=param_req,
                              ordtype='Market',
                              reason='MarginCheckFailed'
                              ) is not None


def test_FilledGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice):
    """
    Submit GTC order which gets Filled
    by another order. markPrice is updated.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=19,
                                   price=25, side='Buy',
                                   trader=traders[5],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[5], size=19,
                              price=25,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=19, price=25, side='Sell',
                       trader=traders[6],
                       tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[5],
                              size=19,
                              side='Buy',
                              price=25,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    time.sleep(2)
    AssertMarkPrice(pytest.MrktID_Enacted, '25')


def test_PartiallyFilledGTC(CheckOrderOnStream, Limit_Order_Submit,
                            AssertMarkPrice, EndLiqMonAuct):
    """
    Submits a GTC order which get PartiallyFilled(Active).
    markPrice is being updated.
    """
    EndLiqMonAuct(pytest.MrktID_Enacted, traders)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=30, price=33,
                                   side='Buy',
                                   trader=traders[5],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted, trader=traders[5],
                              size=30,
                              price=33,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=20, price=33,
                       side='Sell',
                       trader=traders[6],
                       tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[5],
                              size=30,
                              side='Buy',
                              price=33,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    time.sleep(2)
    AssertMarkPrice(pytest.MrktID_Enacted, '33')
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=10, price=33,
                              side='Sell',
                              trader=traders[6],
                              tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[6],
                              size=10,
                              price=33,
                              status='Filled',
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit') is not None


def test_FilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice):
    """
    Submit GTT order which gets Filled
    by another order. markPrice is updated.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=50, price=38,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted, trader=traders[3],
                              size=50,
                              price=38,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=50, price=38, side='Sell',
                       trader=traders[4],
                       tforce='GTT',
                       expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted, trader=traders[3],
                              size=50,
                              price=38,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    time.sleep(2)
    AssertMarkPrice(pytest.MrktID_Enacted, '38')


def test_ExpiredGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                         AssertMarkPrice, Get_Order_ById, Verify_Order):
    """
    Submit GTT order which Expires without
    being Filled. markPrice is not updated.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=300, price=40,
                                   side='Sell',
                                   trader=traders[5],
                                   tforce='GTT',
                                   expireInSecs=6)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[5],
                                size=300,
                                price=40,
                                status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    time.sleep(7)
    AssertMarkPrice(pytest.MrktID_Enacted, '38')
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[5],
                 size='300',
                 price='40',
                 remaining='300',
                 tif='GTT',
                 status='Expired',
                 side='Sell',
                 kind='Limit')


def test_PartiallyFilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                                 AssertMarkPrice, Get_Order_ById,
                                 Verify_Order, CheckTradeByOrderId):
    """
    Submit GTT order which gets Partially Filled
    by another order. markPrice is updated.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=20, price=220,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[3],
                              size=20,
                              price=220,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=50, price=220, side='Sell',
                              trader=traders[4],
                              tforce='GTT',
                              expireInSecs=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[4],
                                size=50,
                                price=220,
                                status='Active',
                                remaining=30,
                                ordRef=oref,
                                tforce='GTT',
                                ordtype='Limit')
    time.sleep(2)
    AssertMarkPrice(pytest.MrktID_Enacted, '220')
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=30, price=220,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[3],
                              size=30,
                              price=220,
                              side='Buy',
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    assert CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer=traders[3],
        seller=traders[4],
        price='220',
        size='20'
    )


def test_ExpirePartiallyFilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                                       AssertMarkPrice, Get_Order_ById,
                                       Verify_Order, CheckTradeByOrderId):
    """
    Submit GTT order which gets Partially Filled
    and then Expires. markPrice is updated.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=70, price=15,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTT',
                                   expireInSecs=8)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[3],
                                size=70,
                                price=15,
                                status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    assert ord_id is not None
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=50,
                       price=15, side='Sell',
                       trader=traders[4],
                       tforce='GTT',
                       expireInSecs=120)
    time.sleep(9)
    AssertMarkPrice(pytest.MrktID_Enacted, '15')
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[3],
                 size='70',
                 price='15',
                 remaining='20',
                 tif='GTT',
                 status='Expired',
                 side='Buy',
                 kind='Limit')
    assert CheckTradeByOrderId(
        direction='buy',
        orderId=ord_id,
        buyer=traders[3],
        seller=traders[4],
        price='15',
        size='50'
    )


def test_FilledFOKOrder(CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice):
    """
    User can submit a FOK Limit order.
    Order status is set to Filled.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=1,
                                   price=10, side='Buy',
                                   trader=traders[5],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[5], size=1,
                              price=10,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=1,
                                   price=10,
                                   side='Sell',
                                   trader=traders[2],
                                   tforce='FOK')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[2],
                              size=1,
                              price=10,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='FOK',
                              ordtype='Limit') is not None
    time.sleep(4)
    AssertMarkPrice(pytest.MrktID_Enacted, '10')


def test_FilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                        AssertMarkPrice):
    """
    User can submit a IOC Limit order.
    Order status is set to Filled.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=1,
                                   price=9, side='Buy',
                                   trader=traders[5],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[5], size=1,
                              price=9,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=1,
                                   price=9,
                                   side='Sell',
                                   trader=traders[2],
                                   tforce='IOC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[2],
                              size=1,
                              price=9,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='IOC',
                              ordtype='Limit') is not None
    time.sleep(4)
    AssertMarkPrice(pytest.MrktID_Enacted, '9')


def test_PartiallyFilled_IOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                  AssertMarkPrice, Get_Order_ById,
                                  Verify_Order):
    """
    Submit IOC Limit order which can be only Partially Filled
    by another order. IOC order is PartiallyFilled.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=5, price=8,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[3],
                                size=5,
                                price=8,
                                status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    assert ord_id is not None
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=8, price=8, side='Sell',
                              trader=traders[4],
                              tforce='IOC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[4],
                                size=8,
                                price=8,
                                status='PartiallyFilled',
                                remaining=3,
                                ordRef=oref,
                                tforce='IOC',
                                ordtype='Limit')
    assert ord_id is not None
    time.sleep(2)
    AssertMarkPrice(pytest.MrktID_Enacted, '8')
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[4],
                 size='8',
                 price='8',
                 remaining='3',
                 tif='IOC',
                 status='PartiallyFilled',
                 side='Sell',
                 kind='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=3, price=8,
                       side='Buy',
                       trader=traders[3],
                       tforce='GTC')


def test_RejectedGTT_MarginCheckFail(CheckOrderOnStream,
                                     Limit_Order_Submit):
    """
    User submits a GTT order where size and price
    are too big causing Margin Check Failure.
    Order status is set to Rejected.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=500000000000,
                                   price=220000, side='Buy',
                                   trader=traders[2],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[2],
                              size=500000000000,
                              price=220000,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              reason='MarginCheckFailed'
                              ) is not None


@pytest.mark.asyncio
async def test_WithdrawAllFilledGTTOrder(
        CheckOrderOnStream, DepositAsset,
        Limit_Order_Submit, wallet_create_auth,
        WithdrawAsset, GetPartyAccountBal,
        grpc_stub_trd_data, AssertMarkPrice,
        GetSubStreamAcc):
    """
    Submit GTT order which gets Filled
    after party has withdrawn all funds. markPrice is updated.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    accs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.acc_sub,
                        '!',
                        conftest.walletsPubKeys[ruser],
                        pytest.AssetID_Enacted,
                        'General',
                        grpc_stub_trd_data)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10, price=10000,
                                   side='Buy',
                                   trader=ruser,
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              size=10,
                              price=10000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    time.sleep(1)
    bal = GetPartyAccountBal(trader=ruser,
                             accType='General',
                             asset=pytest.AssetID_Enacted)
    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Enacted,
                  amount=int(bal))
    assert GetSubStreamAcc(accs, pytest.AssetID_Enacted, 'General', 0), \
        "General acc bal for asset: {} not set to 0".format(
            pytest.AssetID_Enacted)
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=10,
                       price=10000, side='Sell',
                       trader=traders[4],
                       tforce='GTT',
                       expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              size=10,
                              price=10000,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    time.sleep(3)
    AssertMarkPrice(pytest.MrktID_Enacted, '10000')


@pytest.mark.asyncio
async def test_WithdrawAllRejectGTCOrder(
        CheckOrderOnStream, Limit_Order_Submit,
        wallet_create_auth, DepositAsset,
        GetPartyAccountBal, WithdrawAsset,
        grpc_stub_trd_data, GetSubStreamAcc):
    """
    Submit GTC order when all the funds are withdrawn.
    Order is Rejected.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    accs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.acc_sub,
                        '!',
                        conftest.walletsPubKeys[ruser],
                        pytest.AssetID_Enacted,
                        'General',
                        grpc_stub_trd_data)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=5,
                                   price=10000, side='Buy',
                                   trader=ruser,
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser, size=5,
                              price=10000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    time.sleep(3)
    bal = GetPartyAccountBal(trader=ruser,
                             accType='General',
                             asset=pytest.AssetID_Enacted)
    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Enacted,
                  amount=int(bal))
    assert GetSubStreamAcc(accs, pytest.AssetID_Enacted, 'General', 0), \
        "General acc bal for asset: {} not set to 0".format(
            pytest.AssetID_Enacted)
    ord_ref_2 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=5,
                                   price=50000, side='Buy',
                                   trader=ruser,
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              size=5,
                              price=50000,
                              status='Rejected',
                              ordRef=ord_ref_2,
                              tforce='GTC',
                              ordtype='Limit',
                              reason='MarginCheckFailed'
                              ) is not None
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=10000, side='Sell',
                       trader=traders[2],
                       tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser, size=5,
                              price=10000,
                              side='Buy',
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None


def test_FillGFNToGFNOrder(rp_logger, CheckOrderOnStream, Limit_Order_Submit,
                           AssertMarkPrice, GetMarkPrice):
    """
    User submits Active GFN order.
    Order is Filled with another Active GFN order.
    """
    rp_logger.info("Step1. Get current markPrice")
    mprice = GetMarkPrice(pytest.MrktID_Enacted)
    rp_logger.info("Step2. Submit Limit Order of type GFN")
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader=traders[1],
                                   tforce='GFN')
    rp_logger.info("Step3. Check order received on stream")
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=21,
                              price=22,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GFN',
                              ordtype='Limit') is not None
    time.sleep(4)
    rp_logger.info("Step3. Check markPrice remains the same")
    AssertMarkPrice(pytest.MrktID_Enacted, mprice)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=21,
                       price=22,
                       side='Sell',
                       trader=traders[2],
                       tforce='GFN')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=21,
                              price=22,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='GFN',
                              ordtype='Limit') is not None


@pytest.mark.asyncio
async def test_StopLimitOrderOnCloseout(
        CheckOrderOnStream, Limit_Order_Submit,
        CheckTraderAcctBal, wallet_create_auth,
        Verify_Order, WithdrawAsset, GetPartyAccountBal,
        AssertMarkPrice, DepositAsset, EndAuction,
        grpc_stub_trd_data, GetSubStreamAcc, Get_Order_ById):
    """
    Submit Active GTT order.
    Withdraw all funds.
    Another trade updates markPrice.
    Trader is closed out.
    Trader's Active order is Stopped.
    """
    EndAuction(pytest.MrktID_Enacted, traders)
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=3200)
    accs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.acc_sub,
                        '!',
                        conftest.walletsPubKeys[ruser],
                        pytest.AssetID_Enacted,
                        'General',
                        grpc_stub_trd_data)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=5,
                                   price=20,
                                   side='Buy',
                                   trader=ruser,
                                   tforce='GTC',
                                   )
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=ruser,
                                size=5,
                                price=20,
                                status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    assert ord_id is not None
    time.sleep(3)
    bal = GetPartyAccountBal(trader=ruser,
                             accType='General',
                             asset=pytest.AssetID_Enacted)

    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Enacted,
                  amount=int(bal))
    assert GetSubStreamAcc(accs, pytest.AssetID_Enacted, 'General', 0), \
        "General acc bal for asset: {} not set to 0".format(
            pytest.AssetID_Enacted)
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=100,
                              price=30000, side='Buy',
                              trader=traders[3],
                              tforce='GTT',
                              expireInSecs=240)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[3],
                              size=100,
                              price=30000,
                              status='Active',
                              ordRef=oref,
                              tforce='GTT',
                              ordtype='Limit') is not None
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=100,
                              price=30000, side='Sell',
                              trader=traders[4],
                              tforce='GTT',
                              expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[4],
                              size=100,
                              price=30000,
                              status='Filled',
                              ordRef=oref,
                              tforce='GTT',
                              ordtype='Limit') is not None
    time.sleep(2)
    AssertMarkPrice(pytest.MrktID_Enacted, '30000')
    ruser_a = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_a,
                                conftest.good_pass)
    DepositAsset(partyId=ruser_a,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=45,
                       price=10000,
                       side='Buy',
                       trader=ruser_a,
                       tforce='GTC')

    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=5,
                              price=15000, side='Buy',
                              trader=traders[8],
                              tforce='GTT',
                              expireInSecs=240)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[8],
                              size=5,
                              price=15000,
                              status='Active',
                              ordRef=oref,
                              tforce='GTT',
                              ordtype='Limit') is not None
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=5,
                              price=15000, side='Sell',
                              trader=traders[9],
                              tforce='GTT',
                              expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[9],
                              size=5,
                              price=15000,
                              status='Filled',
                              ordRef=oref,
                              tforce='GTT',
                              ordtype='Limit') is not None
    time.sleep(2)
    AssertMarkPrice(pytest.MrktID_Enacted, '15000')
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order,
                 marketId=pytest.MrktID_Enacted,
                 partyId=ruser,
                 size='5',
                 price='20',
                 remaining='5',
                 tif='GTC',
                 status='Stopped',
                 # reason='null',
                 side='Buy',
                 kind='Limit')


@pytest.mark.parametrize('param_req', [(65000, 7),
                                       (35000, 12),
                                       (15000, 18),
                                       (190000, 2000)],
                         indirect=True)
@pytest.mark.asyncio
def test_EstimateFeesPersistentOrders(
        GetInfraAccountBal, GetFeeFactorForMarket,
        EstimateOrderFees, VegaOrder, param_req):
    """
    User wants to find out the fees on Persistent orders.
    Calling EstimateFee method should calculate the
    correct fees.
    """
    infrBalStart = GetInfraAccountBal(pytest.AssetID_Enacted)
    (Mfee, Lfee, Ifee) = GetFeeFactorForMarket(
        pytest.MrktID_Enacted)
    if not Mfee and not Lfee and not Ifee:
        assert False, "Couldn't get fees for the market: {}".format(
            pytest.MrktID_Enacted
        )
    mkrFee = str(math.ceil((float(Mfee * param_req[0] * param_req[1]))))
    infraFee = str(math.ceil(float(Ifee * param_req[0] * param_req[1])))
    liqFee = str(math.ceil(float(Lfee * param_req[0] * param_req[1])))
    vo = VegaOrder(marketId=pytest.MrktID_Enacted,
                   price=param_req[0],
                   size=param_req[1])
    fees = EstimateOrderFees(vo)
    assert fees['fee']['infrastructureFee'] == infraFee
    assert fees['fee']['liquidityFee'] == liqFee
    assert fees['fee']['makerFee'] == mkrFee
    infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    assert infrBal == infrBalStart, \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infrBalStart, infrBal)


@pytest.mark.parametrize('param_req', [(65000, 7, 'GTC', 'Buy', 'Limit',
                                        436, 480, 524, 611),
                                       (35000, 12, 'IOC', 'Sell', 'Market',
                                        757, 833, 908, 1060),
                                       (15000, 18, 'FOK', 'Buy', 'Market',
                                        1123, 1235, 1348, 1572),
                                       (190000, 2000, 'GFN', 'Buy', 'Limit',
                                        124838, 137322, 149806, 174774),
                                       (250000, 10000, 'GFA', 'Buy', 'Limit',
                                        624193, 686612, 749031, 873870)],
                         indirect=True)
@pytest.mark.asyncio
def test_EstimateMarginsOnOrders(Limit_Order_Submit, CheckOrderOnStream,
                                 EstimateOrderMargins, VegaOrder,
                                 param_req, AssertMarkPrice):
    """
    User wants to find out the Margin levels before submitting
    an order. Calling EstimateMargins method calculates the
    correct margin levels.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=5, price=24500,
                                   side='Buy',
                                   trader=traders[4],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted, trader=traders[4],
                              size=5,
                              price=24500,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5, price=24500, side='Sell',
                       trader=traders[5],
                       tforce='GTT',
                       expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted, trader=traders[4],
                              size=5,
                              price=24500,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    time.sleep(2)
    AssertMarkPrice(pytest.MrktID_Enacted, '24500')
    vo = VegaOrder(marketId=pytest.MrktID_Enacted,
                   price=param_req[0],
                   size=param_req[1],
                   tif=param_req[2],
                   side=param_req[3],
                   ordType=param_req[4])
    margins = EstimateOrderMargins(vo)
    assert margins['marginLevels']['maintenanceMargin'] == str(param_req[5])
    assert margins['marginLevels']['searchLevel'] == str(param_req[6])
    assert margins['marginLevels']['initialMargin'] == str(param_req[7])
    assert margins['marginLevels']['collateralReleaseLevel'] == \
           str(param_req[8])


@pytest.mark.asyncio
async def test_PartiallyFilledGFNOrder(
        rp_logger,
        grpc_stub_trd_data, CheckOrderOnStream,
        Limit_Order_Submit, Market_Order_Submit,
        AssertMarkPrice, GetMarkPrice, EndAuction):
    """
    User submits a GFN order.
    Order is PartiallyFilled with another order.
    """
    rp_logger.info("Step1. Submit Limit Order of type GFN")
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=5,
                                 price=11500,
                                 side='Buy',
                                 trader=traders[1],
                                 tforce='GFN')
    rp_logger.info("Step2. Check order received on stream")
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=5,
                              price=11500,
                              status='Active',
                              ordRef=ord_ref,
                              tforce='GFN',
                              ordtype='Limit') is not None

    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=25,
                                 price=11000,
                                 side='Sell',
                                 trader=traders[3],
                                 tforce='GFN')
    rp_logger.info("Step3. Check order received on stream")
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[3],
                              size=25,
                              price=11000,
                              remaining=20,
                              status='Active',
                              ordRef=ord_ref,
                              tforce='GFN',
                              ordtype='Limit') is not None
    time.sleep(4)
    rp_logger.info("Step4. Check markPrice remains the same")
    AssertMarkPrice(pytest.MrktID_Enacted, '11500')
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=10,
                                 price=10500,
                                 side='Buy',
                                 trader=traders[1],
                                 tforce='GFN')
    Market_Order_Submit(market=pytest.MrktID_Enacted,
                        size=5,
                        side='Sell',
                        trader=traders[4],
                        tforce='IOC')
    rp_logger.info("Step5. Check order received on stream")
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=10500,
                              status='Active',
                              ordRef=ord_ref,
                              tforce='GFN',
                              ordtype='Limit') is not None


@pytest.mark.parametrize(
    'order_param',
    ([35, 'Buy', traders[3], 'GTC', 'midPrice', -500, 'staticMidPrice'],
     # 10250
     [16, 'Buy', traders[4], 'GTC', 'bestBidPrice', -2000,
      'bestStaticBidPrice'],  # 8500
     [19, 'Sell', traders[5], 'GTT', 'bestOfferPrice', 3000,
      'bestStaticOfferPrice'],  # 14000 -> originally GTT
     [45, 'Sell', traders[3], 'GTC', 'midPrice', 500, 'staticMidPrice'],
     ),
    indirect=True
)
def test_SubmitActivePeggedOrders(Pegged_Order_Submit, CheckOrderOnStream,
                                  order_param, GetMarketData,
                                  Limit_Order_Submit):
    """
    Submits Active Pegged orders which will be priced.
    """
    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
    if ref < 20:
        if order_param[4] == 'midPrice' or order_param[4] == 'bestBidPrice':
            Limit_Order_Submit(market=pytest.MrktID_Enacted,
                               size=20,
                               price=5500 + order_param[5],
                               side=order_param[1],
                               trader=traders[1],
                               tforce='GTC',
                               )
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=20,
                           price=6000 - order_param[5],
                           side='Sell',
                           trader=traders[2],
                           tforce='GTC',
                           )
        time.sleep(3)
        ref = int(GetMarketData(pytest.MrktID_Enacted,
                                marketData=order_param[6]))
    expectedPrice = ref + order_param[5]

    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              price=expectedPrice,
                              status='Active',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              pegOrdRef=order_param[4],
                              pegOrdOff=order_param[5]) is not None


@pytest.mark.parametrize(
    'order_param',
    (
            [25, 10250, 'Sell', traders[6], 'GTC', 'Buy', 10000, traders[6]],
            [45, 8500, 'Sell', traders[8], 'GTC', 'Buy', 14000, traders[7]]
    ),
    indirect=True
)
@pytest.mark.asyncio
async def test_FullyFilledPeggedOrder(
        rp_logger, grpc_stub_trd_data, CheckOrderOnStream,
        Limit_Order_Submit, Pegged_Order_Submit,
        AssertMarkPrice, EBusGetAllEvents, GetMarketData,
        order_param):
    """
    Pegged Orders are FullyFilled with normal orders.
    """
    rp_logger.info("Step1. Submit Limit order that Fills with Pegged")
    expireAt = None
    if order_param[4] == 'GTT':
        expireAt = 60
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get('Order')['Val']],
        tmout=10)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[0],
                       price=order_param[6],
                       side=order_param[5],
                       trader=order_param[3],
                       tforce=order_param[4],
                       expireInSecs=expireAt)

    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=order_param[0],
                              price=order_param[1],
                              side=order_param[2],
                              trader=order_param[7],
                              tforce=order_param[4],
                              expireInSecs=expireAt)
    ordEvts = EBusGetAllEvents(ebus_ord)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[7],
                              size=order_param[0],
                              side=order_param[2],
                              price=order_param[1],
                              status='Filled',
                              ordRef=oref,
                              tforce=order_param[4],
                              ordtype='Limit',
                              ebusOrdList=ordEvts
                              ) is not None


@pytest.mark.parametrize(
    'order_param',
    (
            [2, 'Sell', traders[2], 'GTT',
             'bestOfferPrice', 3000, 'bestStaticOfferPrice'],
            [5, 'Buy', traders[2], 'GTT',
             'bestBidPrice', -1500, 'bestStaticBidPrice'],
            [5, 'Buy', traders[2], 'GTT',
             'midPrice', -3000, 'staticMidPrice'],
    ),
    indirect=True
)
def test_TimeExpireActivePeggedOrder(Pegged_Order_Submit, Verify_Order,
                                     Get_Order_ById, CheckOrderOnStream,
                                     order_param, GetMarketData,
                                     Limit_Order_Submit):
    """
    Check Active Pegged orders expires as per expiresAt timestamp.
    """
    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 6
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
    print(ref)
    if ref < 20:
        if order_param[4] == 'midPrice' or order_param[4] == 'bestBidPrice':
            Limit_Order_Submit(market=pytest.MrktID_Enacted,
                               size=20,
                               price=20000 + order_param[5],
                               side=order_param[1],
                               trader=traders[1],
                               tforce='GTC',
                               )
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=20,
                           price=20000 + order_param[5],
                           side='Sell',
                           trader=traders[2],
                           tforce='GTC',
                           )
        time.sleep(2)
        ref = int(GetMarketData(pytest.MrktID_Enacted,
                                marketData=order_param[6]))
    expectedPrice = ref + order_param[5]

    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=order_param[2],
                               size=order_param[0],
                               side=order_param[1],
                               price=expectedPrice,
                               status='Active',
                               ordRef=oref,
                               tforce=order_param[3],
                               ordtype='Limit',
                               )
    time.sleep(expireAt + 3)
    order = Get_Order_ById(ordId)
    Verify_Order(order, marketId=pytest.MrktID_Enacted,
                 partyId=order_param[2],
                 size=order_param[0],
                 side=order_param[1],
                 price=expectedPrice,
                 status='Expired',
                 tif=order_param[3],
                 kind='Limit',
                 )


@pytest.mark.parametrize(
    'order_param',
    (
            [2, 'Sell', traders[2], 'GTT',
             'bestOfferPrice', 500, 'bestStaticOfferPrice', -2],
            [5, 'Buy', traders[3], 'GTC',
             'midPrice', -500, 'staticMidPrice', -6]
    ),
    indirect=True
)
def test_SizeAmendCancelPeggedOrder(Pegged_Order_Submit,
                                    CheckOrderOnStream, Limit_Order_Submit,
                                    order_param, Amend_Order, GetMarketData):
    """
    Check Active Pegged orders Expires due to size amended to <= 0.
    """
    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 15
    ref = GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6])
    if ref < 20:
        if order_param[4] == 'midPrice' or order_param[4] == 'bestBidPrice':
            Limit_Order_Submit(market=pytest.MrktID_Enacted,
                               size=20,
                               price=1000 + order_param[5],
                               side=order_param[1],
                               trader=traders[1],
                               tforce='GTC',
                               )
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=20,
                           price=1000 - order_param[5],
                           side='Sell',
                           trader=traders[2],
                           tforce='GTC',
                           )
        time.sleep(2)
        ref = int(GetMarketData(pytest.MrktID_Enacted,
                                marketData=order_param[6]))
    expectedPrice = int(ref) + order_param[5]

    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=order_param[2],
                               size=order_param[0],
                               side=order_param[1],
                               price=expectedPrice,
                               status='Active',
                               ordRef=oref,
                               tforce=order_param[3],
                               ordtype='Limit',
                               )
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ordId,
                sizeDelta=order_param[7],
                )
    time.sleep(2)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              side=order_param[1],
                              price=expectedPrice,
                              status='Cancelled',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              ) is not None


@pytest.mark.parametrize(
    'order_param',
    (
            [[26, 'Buy', traders[3], 'GTC', 'midPrice', -1, 'staticMidPrice',
              25, 999, 'Sell', traders[6], 'GTC', 'Buy', 1000, traders[6]]]
    ),
    indirect=True
)
@pytest.mark.asyncio
async def test_PartiallyFilledPeggedOrder(
        rp_logger, grpc_stub_trd_data, CheckOrderOnStream,
        Limit_Order_Submit, Pegged_Order_Submit,
        Verify_Order, Get_Order_ById, GetMarketData,
        order_param):
    """
    Pegged Orders are PartiallyFilled with Persistent orders.
    """

    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
    if ref < 20:
        if order_param[4] == 'midPrice' or order_param[4] == 'bestBidPrice':
            Limit_Order_Submit(market=pytest.MrktID_Enacted,
                               size=20,
                               price=1000 + order_param[5],
                               side=order_param[1],
                               trader=traders[1],
                               tforce='GTC',
                               )
            Limit_Order_Submit(market=pytest.MrktID_Enacted,
                               size=20,
                               price=1000 - order_param[5],
                               side='Sell',
                               trader=traders[2],
                               tforce='GTC',
                               )
        time.sleep(2)
        ref = int(GetMarketData(pytest.MrktID_Enacted,
                                marketData=order_param[6]))
    expectedPrice = ref + order_param[5]

    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=order_param[2],
                               size=order_param[0],
                               price=expectedPrice,
                               status='Active',
                               ordRef=oref,
                               tforce=order_param[3],
                               ordtype='Limit',
                               pegOrdRef=order_param[4],
                               pegOrdOff=order_param[5])

    rp_logger.info("Step1. Submit Limit order that PartiallyFills with Pegged")
    expireAt = None
    if order_param[4] == 'GTT':
        expireAt = 60

    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=order_param[7],
                              price=order_param[8],
                              side=order_param[9],
                              trader=order_param[10],
                              tforce=order_param[11],
                              expireInSecs=expireAt)
    time.sleep(2)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[10],
                              size=order_param[7],
                              side=order_param[9],
                              price=order_param[8],
                              status='Filled',
                              ordRef=oref,
                              tforce=order_param[11],
                              ordtype='Limit',
                              ) is not None
    order = Get_Order_ById(ordId)
    Verify_Order(order, marketId=pytest.MrktID_Enacted,
                 partyId=order_param[2],
                 size=order_param[0],
                 side=order_param[1],
                 price=expectedPrice,
                 status='Active',
                 remaining=1,
                 tif=order_param[3],
                 kind='Limit'
                 )

    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[7],
                       price=order_param[13],
                       side=order_param[12],
                       trader=order_param[14],
                       tforce=order_param[11],
                       expireInSecs=expireAt)


@pytest.mark.parametrize(
    'order_param',
    ([45, 'Buy', 'GTC', 'midPrice', -500, 'staticMidPrice'],),
    indirect=True
)
@pytest.mark.asyncio
async def test_StopActivePeggedOnCloseOut(
        Pegged_Order_Submit, CheckOrderOnStream,
        order_param, DepositAsset, GetMarketData,
        GetPartyAccountBal, grpc_stub_trd_data, EBusGetAllEvents,
        WithdrawAsset, GetSubStreamAcc, EndLiqMonAuct,
        wallet_create_auth, AssertMarkPrice, Cancel_Order,
        Verify_Order, Get_Order_ById, Limit_Order_Submit):
    """
    Trader submits Active Pegged order.
    Trader withdraws all the funds from the General acc.
    Trader needs to be closed out due to mark price change.
    Partially Filled Pegged order is Stopped.
    """
    expireAt = None
    if order_param[2] == 'GTT':
        expireAt = 60
    for i in range(len(traders)):
        Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[i])
    time.sleep(2)
    # ref = int(GetMarketData(pytest.MrktID_Enacted,
    # marketData=order_param[5]))
    # print(ref)
    # if ref < 2000:
    if order_param[3] == 'midPrice' or order_param[3] == 'bestBidPrice':
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=20,
                           price=2500 + order_param[4],
                           side=order_param[1],
                           trader=traders[1],
                           tforce='GTC',
                           )
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=55,
                       price=3000 - order_param[4],
                       side='Sell',
                       trader=traders[2],
                       tforce='GTC',
                       )
    time.sleep(2)

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=15800)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=4000 + order_param[4],
                       side=order_param[1],
                       trader=ruser,
                       tforce='GTC',
                       )
    time.sleep(2)
    ref = int(GetMarketData(pytest.MrktID_Enacted,
                            marketData=order_param[5]))
    expectedPrice = ref + order_param[4]
    oref_peg = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=order_param[0],
                                   side=order_param[1],
                                   trader=ruser,
                                   tforce=order_param[2],
                                   pegRef=order_param[3],
                                   pegOffset=order_param[4],
                                   expireInSecs=expireAt)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=ruser,
                                size=order_param[0],
                                side=order_param[1],
                                price=expectedPrice,
                                status='Active',
                                ordRef=oref_peg,
                                tforce=order_param[2],
                                ordtype='Limit',
                                pegOrdRef=order_param[3],
                                pegOrdOff=order_param[4])
    assert ord_id is not None
    time.sleep(3)
    bal = int(GetPartyAccountBal(trader=ruser,
                                 accType='General',
                                 asset=pytest.AssetID_Enacted))
    print(conftest.walletsPubKeys[ruser])
    if bal > 0:
        WithdrawAsset(trader=ruser,
                      assetId=pytest.AssetID_Enacted,
                      amount=int(bal))
        accbal = int(GetPartyAccountBal(
            ruser, 'General', pytest.AssetID_Enacted))
        i = 0
        while accbal != 0:
            time.sleep(1)
            i += 1
            accbal = int(GetPartyAccountBal(
                ruser, 'General', pytest.AssetID_Enacted))
            if i > 15:
                assert False, f"General acc bal: {accbal}, Exp: 0"
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=30,
                       price=2500, side='Buy',
                       trader=traders[3],
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=30,
                       price=2200, side='Sell',
                       trader=traders[1],
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=35,
                       price=500, side='Buy',
                       trader=traders[3],
                       tforce='GTC'
                       )
    evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val']]
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList,
        tmout=5)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=35,
                       price=900, side='Sell',
                       trader=traders[3],
                       tforce='GTC'
                       )
    # oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
    #                           size=30,
    #                           price=1000, side='Sell',
    #                           trader=traders[4],
    #                           tforce='GTT',
    #                           expireInSecs=120)
    # assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
    #                           trader=traders[4],
    #                           size=30,
    #                           price=1000,
    #                           status='Filled',
    #                           ordRef=oref,
    #                           tforce='GTT',
    #                           ordtype='Limit') is not None
    ordEvts = EBusGetAllEvents(ebus_ord)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              size=order_param[0],
                              side=order_param[1],
                              price=expectedPrice,
                              status='Stopped',
                              ordRef=oref_peg,
                              tforce=order_param[2],
                              ordtype='Limit',
                              pegOrdRef=order_param[3],
                              pegOrdOff=order_param[4],
                              ebusOrdList=ordEvts) is not None


@pytest.mark.skip(reason="need revisiting when liq. mon fixed")
@pytest.mark.asyncio
async def test_WithdrawAllCloseOutPeggedOrders(
        Limit_Order_Submit,
        Market_Order_Submit, GetPartyAccountBal,
        DepositAsset, Pegged_Order_Submit,
        CheckTradesForParty, grpc_stub_trd_data,
        CheckPositionsForParty,
        CheckTraderAcctBal, EndAuction,
        AssertMarkPrice, CheckOrderOnStream,
        AssertLastTrade, WithdrawAsset,
        wallet_create_auth, GetSubStreamAcc,
        CheckMarketAcctBal,
        CheckNetworkOrder, Cancel_Order):
    """
    Two traders place orders and withdraw the funds before orders
    are matched.
    Two traders has a Long orders position via Pegged orders.
    Other traders trade and the mark price goes below
    traders orders price. Traders must be closed out.
    """
    for i in range(len(traders)):
        Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[i])
    EndAuction(pytest.MrktID_Enacted, traders)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=90000, side='Buy',
                       trader=traders[0],
                       tforce='GTC'
                       )
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=90000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC'
                       )
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10, price=4500,
                                   side='Buy',
                                   trader=ruser,
                                   tforce='GTC',
                                   )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              size=10,
                              side='Buy',
                              price=4500,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    # time.sleep(1)
    # EndLiqMonAuct(pytest.MrktID_Enacted, traders)
    bal = GetPartyAccountBal(trader=ruser,
                             accType='General',
                             asset=pytest.AssetID_Enacted)
    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Enacted,
                  amount=int(bal))
    accbal = int(GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted))
    i = 0
    while accbal != 0:
        time.sleep(1)
        i += 1
        accbal = int(GetPartyAccountBal(
            ruser, 'General', pytest.AssetID_Enacted,
        ))
        if i > 15:
            assert False, f"Gen acc bal: {accbal}, Exp: 0"

    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=10, price=4000,
                       side='Buy',
                       trader=traders[3],
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=10,
                       price=4500, side='Sell',
                       trader=traders[4],
                       tforce='GTT',
                       expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted, trader=ruser,
                              size=10,
                              price=4500,
                              side='Buy',
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=3200)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=3,
                                   price=300,
                                   side='Buy',
                                   trader=ruser,
                                   tforce='GTC',
                                   )
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=ruser,
                                size=3,
                                side='Buy',
                                price=300,
                                status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    assert ord_id is not None
    time.sleep(3)
    bal = GetPartyAccountBal(trader=ruser,
                             accType='General',
                             asset=pytest.AssetID_Enacted)

    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Enacted,
                  amount=int(bal))
    accbal = int(GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted))
    i = 0
    while accbal != 0:
        time.sleep(1)
        i += 1
        accbal = int(GetPartyAccountBal(
            ruser, 'General', pytest.AssetID_Enacted,
        ))
        if i > 15:
            assert False, f"Gen acc bal: {accbal}, Exp: 0"
    ruser_4 = conftest.stringRand(10)
    print('ruser_4')
    pubKey = wallet_create_auth(ruser_4, conftest.good_pass)
    print(pubKey)
    conftest.walletsPubKeys[ruser_4] = pubKey
    DepositAsset(partyId=ruser_4,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    ruser_5 = conftest.stringRand(10)
    print('ruser_5')
    pubKey = wallet_create_auth(ruser_5, conftest.good_pass)
    print(pubKey)
    conftest.walletsPubKeys[ruser_5] = pubKey
    DepositAsset(partyId=ruser_5,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000)
    ruser_x = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_x, conftest.good_pass)
    conftest.walletsPubKeys[ruser_x] = pubKey
    DepositAsset(partyId=ruser_x,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000)
    ruser_6 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_6, conftest.good_pass)
    conftest.walletsPubKeys[ruser_6] = pubKey
    DepositAsset(partyId=ruser_6,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ruser_y = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_y, conftest.good_pass)
    conftest.walletsPubKeys[ruser_y] = pubKey
    DepositAsset(partyId=ruser_y,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ruser_10 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_10, conftest.good_pass)
    print('ruser_10')
    print(pubKey)
    conftest.walletsPubKeys[ruser_10] = pubKey
    DepositAsset(partyId=ruser_10,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    ruser_11 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_11, conftest.good_pass)
    print('ruser_11')
    print(pubKey)
    conftest.walletsPubKeys[ruser_11] = pubKey
    DepositAsset(partyId=ruser_11,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    EndAuction(pytest.MrktID_Enacted, traders)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=1000,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(
        market=pytest.MrktID_Enacted,
        size=5,
        price=1000,
        side='Sell',
        trader=ruser_11,
        tforce='GTT',
        expireInSecs=120)
    time.sleep(3)
    for i in range(0, 2):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=1500,
                           side='Buy',
                           trader=ruser_4,
                           tforce='GTC')
    for i in range(0, 2):
        Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                            size=2,
                            side='Buy',
                            trader=ruser_5,
                            tforce='GTC',
                            pegRef='bestBidPrice',
                            pegOffset=-1,
                            )
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=1500,
                           side='Buy',
                           trader=ruser_5,
                           tforce='GTC')
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=1500,
                           side='Sell',
                           trader=ruser_6,
                           tforce='GTC')
    for i in range(0, 2):
        Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                            size=2,
                            side='Buy',
                            trader=ruser_x,
                            tforce='GTC',
                            pegRef='bestBidPrice',
                            pegOffset=-1,
                            )
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=2,
                           price=1500,
                           side='Sell',
                           trader=ruser_y,
                           tforce='GTC')
    time.sleep(3)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=8,
                       price=2000,
                       side='Buy',
                       trader=traders[4],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=25,
                       price=1000,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTC')
    Market_Order_Submit(market=pytest.MrktID_Enacted,
                        size=105,
                        side='Sell',
                        trader=ruser_11,
                        tforce='FOK')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=75,
                       price=1000,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTC')
    time.sleep(6)

    assert CheckTradesForParty(partyId=ruser_10,
                               direction='seller',
                               nettradeType='CloseOutGood'
                               ) == 1, "Network good closeout trade" \
                                       " for Seller: {}".format(
        conftest.walletsPubKeys[ruser_10]
    )
    assert CheckTradesForParty(partyId=ruser_5,
                               direction='buyer',
                               nettradeType='CloseOutBad'
                               ) == 1, "Network bad closeout trade" \
                                       " for Buyer: {}".format(
        conftest.walletsPubKeys[ruser_10]
    )
    assert CheckNetworkOrder(partyId=ruser_5, side='Sell') == 1
    assert CheckTradesForParty(partyId=ruser_x,
                               direction='buyer',
                               nettradeType='CloseOutBad'
                               ) == 1
    assert CheckNetworkOrder(partyId=ruser_x, side='Sell') == 1
    CheckPositionsForParty(ruser_5, openVolume=0, unrealisedPNL=0,
                           realisedPNL=1455, averageEntryPrice=0)
    CheckTraderAcctBal(ruser_5, pytest.AssetID_Enacted,
                       'General', 0)
    CheckPositionsForParty(ruser_x, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-1000, averageEntryPrice=0)
    CheckTraderAcctBal(ruser_x, pytest.AssetID_Enacted,
                       'General', 0)
    CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='0')


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-1], 'GTC', 'bestBidPrice',
     -20, 'bestStaticBidPrice',
     1, 'Sell', traders[-1], 'GTC', 'bestOfferPrice',
     10, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_RepriceParkedPeggedOrder(
        Pegged_Order_Submit, Verify_Order,
        Get_Order_ById, CheckOrderOnStream,
        order_param, Limit_Order_Submit, EBusGetAllEvents,
        GetMarketData, GetOrdersByParty, grpc_stub_trd_data):
    """
    Reprice large number of Pegged orders.
    Check that the version number is not updated.
    """
    evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val'],
                      # conftest.busEventTypeDict.get('MarketData')['Val'],
                      conftest.busEventTypeDict.get('Auction')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=320)
    for i in range(0, 50):
        oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=order_param[0],
                                   side=order_param[1],
                                   trader=order_param[2],
                                   tforce=order_param[3],
                                   pegRef=order_param[4],
                                   pegOffset=order_param[5]
                                   )
        CheckOrderOnStream(market=pytest.MrktID_Enacted,
                           trader=order_param[2],
                           size=order_param[0],
                           side=order_param[1],
                           ordRef=oref,
                           tforce=order_param[3],
                           ordtype='Limit',
                           )
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=order_param[0],
                           price=1250 + (i * 10),
                           side=order_param[1],
                           trader=order_param[2],
                           tforce=order_param[3]
                           )
        oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=order_param[7],
                                   side=order_param[8],
                                   trader=order_param[9],
                                   tforce=order_param[10],
                                   pegRef=order_param[11],
                                   pegOffset=order_param[12]
                                   )
        CheckOrderOnStream(market=pytest.MrktID_Enacted,
                           trader=order_param[9],
                           size=order_param[7],
                           side=order_param[8],
                           ordRef=oref,
                           tforce=order_param[10],
                           ordtype='Limit',
                           )
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=order_param[7],
                           price=950 + (i * 10),
                           side=order_param[8],
                           trader=order_param[9],
                           tforce=order_param[10]
                           )
    for i in range(0, 10):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=order_param[0],
                           price=550 + (i * 10),
                           side=order_param[1],
                           trader=order_param[2],
                           tforce=order_param[3]
                           )

    for i in range(0, 20):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=order_param[7],
                           price=450 + (i * 10),
                           side=order_param[8],
                           trader=order_param[9],
                           tforce=order_param[10]
                           )
    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)
    time.sleep(3)
    jsons = GetOrdersByParty(traders[-1])
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i]['version'] == '1'


@pytest.mark.parametrize(
    'order_param',
    [(65000, 7, 'Buy', 'bestBidPrice', -500, 'bestStaticBidPrice'),
     (5000, 12, 'Sell', 'bestOfferPrice', 500, 'bestStaticOfferPrice'),
     ],
    indirect=True)
@pytest.mark.asyncio
def test_PeggedOrdersFeesEstimate(
        GetInfraAccountBal, GetFeeFactorForMarket,
        EstimateOrderFees, GetMarketData,
        VegaOrder, order_param, Limit_Order_Submit):
    """
    User wants to find out the fees on Pegged orders.
    Calling EstimateFee method should calculate the
    correct fees.
    *** As Pegged orders are currently only Passive, they cannot
    incur fees while trading, so will return 0. This might
    change in the future***
    """
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[5]))
    if ref < 1000:
        if order_param[3] == 'midPrice' or order_param[3] == 'bestBidPrice':
            Limit_Order_Submit(market=pytest.MrktID_Enacted,
                               size=20,
                               price=2500 + order_param[4],
                               side=order_param[2],
                               trader=traders[1],
                               tforce='GTC',
                               )
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=20,
                           price=20000 - order_param[4],
                           side='Sell',
                           trader=traders[2],
                           tforce='GTC',
                           )
        time.sleep(2)
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[5]))
    # offset = order_param[4] * -1
    if ref < 1000:
        assert False, f"For {order_param[5]} the value is: {ref}"
    (Mfee, Lfee, Ifee) = GetFeeFactorForMarket(
        pytest.MrktID_Enacted)
    if not Mfee and not Lfee and not Ifee:
        assert False, "Couldn't get fees for the market: {}".format(
            pytest.MrktID_Enacted
        )
    # mkrFee = str(math.ceil((float(Mfee * (ref - offset) * order_param[1]))))
    # infraFee = str(math.ceil(float(Ifee * (ref - offset) * order_param[1])))
    # liqFee = str(math.ceil(float(Lfee * (ref - offset) * order_param[1])))
    vo = VegaOrder(marketId=pytest.MrktID_Enacted,
                   price=0,
                   size=order_param[1],
                   side=order_param[2],
                   pegRef=order_param[3],
                   pegOff=order_param[4])
    fees = EstimateOrderFees(vo)
    assert fees['fee']['infrastructureFee'] == '0'
    assert fees['fee']['liquidityFee'] == '0'
    assert fees['fee']['makerFee'] == '0'

import pytest
import asyncio
import time
import math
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
        EBusMarketAccounts, NewAsset,
        wallet_create_auth,
        CheckMarketData,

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
    liqProvDict['commitment'] = 390500
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    pytest.MarketID_Enacted = await NewMarket(
        proposer=traders[1], voter=traders[2],
        enactTimeOffset=160, state='Passed',
        assetId=pytest.AssetID_Enacted, liqProv=liqProvDict)


@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'
                                       ],
                         indirect=True)
def test_RejectLimitOrdersInAuction(param_req,
                                    Limit_Order_Submit,
                                    CheckOrderOnStream,
                                    GetMarkPrice):
    """
    Submit Limit order types which are not allowed during
    the Auction.
    """
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=5,
                              price=10000,
                              side='Buy',
                              trader=traders[0],
                              tforce=param_req)
    assert CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        price=10000,
        size=5,
        side='Buy',
        status='Rejected',
        tforce=param_req,
        ordtype='Limit') is not None


@pytest.mark.parametrize('param_req', [('IOC', 'IOCDuringAuction'),
                                       ('FOK', 'FOKDuringAuction')],
                         indirect=True)
def test_RejectMarketOrderInAuction(param_req,
                                    Market_Order_Submit,
                                    CheckOrderOnStream):
    """
    Submitting Market order during an
    Auction period sets them to Rejected.
    """
    oref = Market_Order_Submit(market=pytest.MarketID_Enacted,
                               size=25,
                               side='Sell',
                               trader=traders[0],
                               tforce=param_req[0])
    assert CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=25,
        remaining=25,
        side='Sell',
        status='Rejected',
        reason=param_req[1],
        tforce=param_req[0],
        ordtype='Market') is not None


@pytest.mark.asyncio
async def test_RejectGFNOrders(
        CheckOrderOnStream,
        Limit_Order_Submit,
        GetMarkPrice,
):
    """
    Submits GFN orders during Auctions trading.
    Orders are Rejected.
    """
    ord_ref = Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=5, side='Sell',
        price=10000,
        trader=traders[1],
        tforce='GFN')
    assert CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[1],
        ordRef=ord_ref,
        size=5,
        side='Sell',
        status='Rejected',
        reason='GFNDuringAuction',
        tforce='GFN',
        ordtype='Limit') is not None


def test_SubmitNetworkOrderType(PrepSub_Args_Order):
    """
    User submits an order where Type is Network
    Order is rejected.
    """
    PrepSub_Args_Order(marketId=pytest.MarketID_Enacted, size=20,
                       side='Buy',
                       trader=traders[0],
                       tif='GTC',
                       ordType='Network',
                       errMsg='unauthorized order type')


@pytest.mark.asyncio
async def test_Amend_GFA_SizePrice(Amend_Order,
                                   CheckOrderOnStream,
                                   Limit_Order_Submit,
                                   GetMarkPrice):
    """
    Amends size and price of the GFA order.
    """

    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=6,
                              price=12000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    ord_id = CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=6,
        side='Buy',
        status='Active',
        tforce='GFA',
        ordtype='Limit')
    time.sleep(2)
    Amend_Order(market=pytest.MarketID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=5000,
                sizeDelta=-3
                )
    assert CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        price=5000,
        size=3,
        side='Buy',
        status='Active',
        tforce='GFA',
        ordtype='Limit') is not None


@pytest.mark.asyncio
async def test_Amend_GFA_ZeroSize(Amend_Order,
                                  CheckOrderOnStream,
                                  Limit_Order_Submit,
                                  GetMarkPrice):
    """
    Amends size of the GFA order to 0.
    Order should be Cancelled.
    """

    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=5,
                              price=10000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    ord_id = CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=5,
        side='Buy',
        status='Active',
        tforce='GFA',
        ordtype='Limit')
    time.sleep(2)
    Amend_Order(market=pytest.MarketID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                sizeDelta=-5
                )
    assert CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=5,
        side='Buy',
        status='Cancelled',
        tforce='GFA',
        ordtype='Limit') is not None


@pytest.mark.asyncio
async def test_Amend_GFA_NegSize(Amend_Order,
                                 CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 GetMarkPrice):
    """
    Amends size of the GFA order to less than original
    size.
    Order should be Cancelled.
    """

    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=5,
                              price=10000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    ord_id = CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=5,
        side='Buy',
        status='Active',
        tforce='GFA',
        ordtype='Limit')
    time.sleep(2)
    Amend_Order(market=pytest.MarketID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                sizeDelta=-10
                )
    assert CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=5,
        side='Buy',
        status='Cancelled',
        tforce='GFA',
        ordtype='Limit') is not None


@pytest.mark.asyncio
async def test_Amend_GTC_to_GFA(Exception_Amend_Order,
                                CheckOrderOnStream,
                                Verify_Order, Limit_Order_Submit,
                                Get_Order_ById, GetMarkPrice):
    """
    User attempts to amends GTC order to GFA order.
    Order cannot be amended.
    """

    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=5,
                              price=8000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GTC')
    ord_id = CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=5,
        side='Buy',
        status='Active',
        tforce='GTC',
        ordtype='Limit')
    time.sleep(2)
    Exception_Amend_Order(market=pytest.MarketID_Enacted,
                          trader=traders[0],
                          orderId=ord_id,
                          timeInForce='GFA',
                          errMsg="amend order failure"
                          )
    time.sleep(2)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MarketID_Enacted,
                 partyId=traders[0],
                 size='5',
                 price='8000',
                 remaining='5',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')


@pytest.mark.asyncio
async def test_Amend_GTT_to_GFA(Exception_Amend_Order,
                                CheckOrderOnStream,
                                Verify_Order, Limit_Order_Submit,
                                Get_Order_ById, GetMarkPrice):
    """
    User attempts to amends GTT order to GFA order.
    Order cannot be amended.
    """

    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=5,
                              price=9000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GTT',
                              expireInSecs=120)
    ord_id = CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=5,
        side='Buy',
        status='Active',
        tforce='GTT',
        ordtype='Limit')
    time.sleep(2)
    Exception_Amend_Order(market=pytest.MarketID_Enacted,
                          trader=traders[0],
                          orderId=ord_id,
                          timeInForce='GFA',
                          errMsg="amend order failure"
                          )
    time.sleep(2)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MarketID_Enacted,
                 partyId=traders[0],
                 size='5',
                 price='9000',
                 remaining='5',
                 tif='GTT',
                 status='Active',
                 side='Buy',
                 kind='Limit')


@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'])
@pytest.mark.asyncio
async def test_Amend_GFA_to_FOK_IOC(Amend_Order,
                                    CheckOrderOnStream, param_req,
                                    Verify_Order, Limit_Order_Submit,
                                    Get_Order_ById, GetMarkPrice):
    """
    User attempts to amends GFA order to IOC/FOK order
    during an Open Auction.
    Order cannot be amended.
    """

    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=25,
                              price=1500,
                              side='Buy',
                              trader=traders[1],
                              tforce='GFA')
    ord_id = CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[1],
        ordRef=oref,
        size=25,
        side='Buy',
        status='Active',
        tforce='GFA',
        ordtype='Limit')
    time.sleep(2)
    Amend_Order(market=pytest.MarketID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce=param_req
                )
    time.sleep(2)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MarketID_Enacted,
                 partyId=traders[1],
                 size='25',
                 price='1500',
                 remaining='25',
                 tif='GFA',
                 status='Active',
                 side='Buy',
                 kind='Limit')


@pytest.mark.parametrize(
    'order_param',
    ([2, 'Buy', traders[0], 'GTC', 'midPrice', -500],
     [6, 'Buy', traders[1], 'GTC', 'bestBidPrice', -20],
     [2, 'Sell', traders[2], 'GTT', 'bestOfferPrice', 3000]
     ),
    indirect=True
)
@pytest.mark.asyncio
async def test_Amend_Pegged_to_GFA(Exception_Amend_Order,
                                   CheckOrderOnStream, order_param,
                                   Verify_Order, Limit_Order_Submit,
                                   Get_Order_ById, Pegged_Order_Submit):
    """
    User attempts to amends Pegged order to GFA order.
    Order cannot be amended.
    """

    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 60

    oref = Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                               trader=order_param[2],
                               side=order_param[1],
                               size=order_param[0],
                               status='Parked',
                               ordRef=oref,
                               tforce=order_param[3],
                               ordtype='Limit',
                               pegOrdRef=order_param[4],
                               pegOrdOff=order_param[5])
    time.sleep(2)
    Exception_Amend_Order(market=pytest.MarketID_Enacted,
                          trader=order_param[2],
                          orderId=ordId,
                          timeInForce='GFA',
                          errMsg="amend order failure"
                          )
    time.sleep(2)
    order = Get_Order_ById(ordId)
    Verify_Order(order, id=ordId,
                 marketId=pytest.MarketID_Enacted,
                 partyId=order_param[2],
                 side=order_param[1],
                 size=order_param[0],
                 price=0,
                 remaining=str(order_param[0]),
                 tif=order_param[3],
                 status='Parked',
                 kind='Limit')


@pytest.mark.asyncio
async def test_Amend_GFA_Pegged(Amend_Order,
                                CheckOrderOnStream, Verify_Order,
                                Limit_Order_Submit,
                                GetMarkPrice, Get_Order_ById):
    """
    Fails to amend GFA order to Pegged.
    """

    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=6,
                              price=12000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    ord_id = CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=6,
        side='Buy',
        status='Active',
        tforce='GFA',
        ordtype='Limit')
    time.sleep(2)
    Amend_Order(market=pytest.MarketID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                pegRef='bestBidPrice',
                pegOff=500
                )
    time.sleep(2)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MarketID_Enacted,
                 partyId=traders[0],
                 side='Buy',
                 size=6,
                 price=12000,
                 tif='GFA',
                 status='Active',
                 kind='Limit')


@pytest.mark.parametrize("param_req", ['GFA',
                                       'GTC',
                                       'GTT'])
def test_Cancel_LimitInAuction(CheckOrderOnStream,
                               Limit_Order_Submit,
                               param_req,
                               Cancel_Order):
    """
    User Submits a valid Limit order during an Auction.
    Order is Active before being Cancelled by the user.
    Order status is set to Cancelled.
    """
    if param_req != 'GTT':
        ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=10,
                                       price=4000, side='Sell',
                                       trader=traders[0],
                                       tforce=param_req)
    else:
        ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=10,
                                       price=4000, side='Sell',
                                       trader=traders[0],
                                       tforce=param_req,
                                       expireInSecs=120)
    ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                               trader=traders[0],
                               size=10,
                               price=4000, status='Active',
                               ordRef=ord_ref_1,
                               tforce=param_req,
                               ordtype='Limit')
    assert isinstance(ordId, str)
    time.sleep(2)
    Cancel_Order(market=pytest.MarketID_Enacted,
                 trader=traders[0], orderId=ordId)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              size=10,
                              price=4000, status='Cancelled',
                              ordRef=ord_ref_1,
                              tforce=param_req,
                              ordtype='Limit') == ordId


@pytest.mark.parametrize(
    'order_param',
    ([2, 'Buy', traders[0], 'GTC', 'midPrice', -500],
     [6, 'Buy', traders[1], 'GTC', 'bestBidPrice', -20],
     [2, 'Sell', traders[2], 'GTT', 'bestOfferPrice', 3000]
     ),
    indirect=True
)
def test_Cancel_PeggedInAuction(Limit_Order_Submit, Pegged_Order_Submit,
                                CheckOrderOnStream,
                                GetMarketData,
                                Cancel_Order, order_param,
                                ):
    """
    User Submits Pegged order during an Auction.
    Order is Parked before being Cancelled by the user.
    Order status is set to Cancelled.
    """
    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 60

    oref = Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                               trader=order_param[2],
                               size=order_param[0],
                               status='Parked',
                               ordRef=oref,
                               tforce=order_param[3],
                               ordtype='Limit',
                               pegOrdRef=order_param[4],
                               pegOrdOff=order_param[5])
    Cancel_Order(market=pytest.MarketID_Enacted, trader=order_param[2],
                 orderId=ordId)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              status='Cancelled',
                              remaining=order_param[0],
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              ) is not None


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[1], 'GTT', 'bestBidPrice', -10,
     'bestStaticBidPrice')
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Size_Pegged_InAuction(
        grpc_stub_trd_data,
        Amend_Order, order_param,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, FindTradeInEventBus,
        AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    Pegged orders are Parked during the auction.
    User Amends the size of the order.
    Order is successfully amended.
    """
    if order_param[3] == 'GTT':
        expireAt = 60
    oref = Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    ord_id = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                                trader=order_param[2],
                                size=order_param[0],
                                price=0, status='Parked',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    expiresAt = AddSubVegaTime(120)
    Amend_Order(market=pytest.MarketID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                sizeDelta=15,
                timeInForce=order_param[3],
                expireInSecs=expiresAt
                )
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=order_param[2],
                              side=order_param[1],
                              price=0,
                              size=int(order_param[0]) + 15,
                              status='Parked',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              amendVer='2'
                              ) is not None


@pytest.mark.asyncio
async def test_OpenAuction_Trade(grpc_stub_trd_data, EBusGetAllEvents,
                                 CheckOrderOnStream,
                                 Limit_Order_Submit, FindTradeInEventBus,
                                 GetMarkPrice, NewMarket,
                                 CalcAssertTargetStakeForMarket,
                                 CheckMarketAcctBal,
                                 CheckOrdersAfterAuctionEnd,
                                 GetInfraAccountBal):
    """
    Orders during the Opening Auctions that have
    uncrossed generate the trades
    """

    infrabal = GetInfraAccountBal(pytest.AssetID_Enacted)
    evtBusTypeList = [conftest.busEventTypeDict.get('Trade')['Val'],
                      conftest.busEventTypeDict.get('RiskFactor')['Val'],
                      conftest.busEventTypeDict.get('MarketData')['Val']
                      ]
    liqProvDict = dict()
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        enactTimeOffset=40, state='Passed',
        assetId=pytest.AssetID_Enacted,
        liqProv=liqProvDict)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=35)
    oref = Limit_Order_Submit(market=marketId,
                              size=6,
                              price=9000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    ord_id_1 = CheckOrderOnStream(market=marketId,
                                  trader=traders[0],
                                  size=6,
                                  price=9000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit')
    Limit_Order_Submit(
        market=marketId, size=5, side='Sell',
        price=9000,
        trader=traders[1],
        tforce='GFA')

    oref = Limit_Order_Submit(market=marketId,
                              size=4,
                              price=8000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    assert CheckOrderOnStream(market=marketId,
                              trader=traders[0],
                              size=4,
                              price=8000,
                              status='Active',
                              ordRef=oref,
                              tforce='GFA',
                              ordtype='Limit') is not None
    oref_1 = Limit_Order_Submit(
        market=marketId, size=7, side='Sell',
        price=8000,
        trader=traders[1],
        tforce='GFA')
    ord_id_2 = CheckOrderOnStream(market=marketId,
                                  trader=traders[1],
                                  size=7,
                                  price=8000,
                                  status='Active',
                                  ordRef=oref_1,
                                  tforce='GFA',
                                  ordtype='Limit')
    Limit_Order_Submit(market=marketId,
                       size=4, price=3000,
                       side='Buy',
                       trader=traders[2],
                       tforce='GFA',
                       )

    oref = Limit_Order_Submit(market=marketId,
                              size=9,
                              price=3000,
                              side='Sell',
                              trader=traders[1],
                              tforce='GFA')
    ord_id_3 = CheckOrderOnStream(market=marketId,
                                  trader=traders[1],
                                  size=9,
                                  price=3000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit')
    Limit_Order_Submit(
        market=marketId, size=5, side='Sell',
        price=12001,
        trader=traders[1],
        tforce='GTC')
    Limit_Order_Submit(
        market=marketId, size=5, side='Buy',
        price=1001,
        trader=traders[0],
        tforce='GTC')
    tradeEvents = EBusGetAllEvents(ebus)
    CalcAssertTargetStakeForMarket(validate=True,
                                   busEvents=tradeEvents,
                                   marketId=marketId)
    assert FindTradeInEventBus(
        tradeEvents, sOrdId=ord_id_3, buyer=traders[0],
        seller=traders[1],
        price=8000, size=6)
    assert FindTradeInEventBus(
        tradeEvents, sOrdId=ord_id_2, buyer=traders[0],
        seller=traders[1],
        price=8000, size=1)
    assert FindTradeInEventBus(
        tradeEvents, bOrdId=ord_id_1, buyer=traders[0],
        seller=traders[1],
        price=8000, size=6)
    CheckOrdersAfterAuctionEnd(marketId)
    assert GetInfraAccountBal(pytest.AssetID_Enacted) == infrabal
    CheckMarketAcctBal(marketId=marketId,
                       acctype='Liquidity',
                       asset=pytest.AssetID_Enacted,
                       balance='0')
    CheckMarketAcctBal(marketId=marketId,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='0')


@pytest.mark.asyncio
async def test_OpenAuction_ContTrade(
        grpc_stub_trd_data, FindTradeInEventBus,
        CheckOrderOnStream, EBusGetAllEvents,
        Limit_Order_Submit, EBusCheckAuctionEnd,
        NewMarket, GetMarkPrice, EndLiqMonAuct,
        CheckMarketData, GetAccBalListFromEBus,
        GetFeeFactorForMarket,
):
    """
    Orders from OpenAuction are first matched.
    Orders during Cont. trading period are then matched.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=25)
    liqProvDict = dict()
    liqProvDict['provider'] = traders[1]
    liqProvDict['commitment'] = 5000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    newMarketId = await NewMarket(proposer=traders[1], voter=traders[2],
                                  enactTimeOffset=20, state='Passed',
                                  assetId=pytest.AssetID_Enacted,
                                  liqProv=liqProvDict,
                                  )
    (Mfee, Lfee, Ifee) = GetFeeFactorForMarket(
        newMarketId)

    smkrFee = math.ceil(float(Mfee * 1200 * 4))
    sinfraFee = math.ceil(float(Ifee * 1200 * 4))
    sliqFee = math.ceil(float(Lfee * 1200 * 4))
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=2000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GFA')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=2000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GFA')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=1000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=5000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    assert EBusCheckAuctionEnd(ebus, marketId=newMarketId) is True
    EndLiqMonAuct(newMarketId, traders)
    CheckMarketData(marketId=newMarketId, state='Continuous')
    evtBusTypeList = [conftest.busEventTypeDict.get('Account')['Val'],
                      conftest.busEventTypeDict.get('Trade')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=7)
    ord_ref = Limit_Order_Submit(market=newMarketId,
                                 size=4,
                                 price=1200,
                                 side='Buy',
                                 trader=traders[1],
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(
        market=newMarketId,
        trader=traders[1],
        ordRef=ord_ref,
        size=4,
        price=1200,
        side='Buy',
        status='Active',
        tforce='GTC',
        ordtype='Limit')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=1200,
                       side='Sell',
                       trader=traders[0],
                       tforce='GTC')
    assert CheckOrderOnStream(
        market=newMarketId,
        trader=traders[1],
        ordRef=ord_ref,
        size=4,
        price=1200,
        side='Buy',
        status='Filled',
        tforce='GTC',
        ordtype='Limit') is not None
    allEvents = EBusGetAllEvents(ebus)
    assert FindTradeInEventBus(
        allEvents, bOrdId=ord_id, buyer=traders[1],
        seller=traders[0],
        price=1200, size=4, smkrFee=smkrFee,
        sinfraFee=sinfraFee,
        sliqFee=sliqFee)
    # print(allEvents)
    liqaccbalList = GetAccBalListFromEBus(
        allEvents, asset=pytest.AssetID_Enacted,
        marketId=newMarketId,
        accType='Liquidity',
        owner='*')
    assert 1440 in liqaccbalList
    infraaccbalList = GetAccBalListFromEBus(
        allEvents, asset=pytest.AssetID_Enacted,
        accType='Infra',
        owner='*')
    assert 5 in infraaccbalList


@pytest.mark.asyncio
async def test_OpenAuction_SelfTrade(
        CheckOrderOnStream,
        Limit_Order_Submit,
        grpc_stub_trd_data, GetMarkPrice,
        NewMarket, CheckMrktDataStream,
        CheckMarketData,
        CheckMarketAcctBal,
        GetInfraAccountBal, EBusCheckAuctionEnd):
    """
    Self-trade Orders from OpenAuction are matched
    on Uncrossing, but are Rejected in Continuous.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get('MarketData')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    liqProvDict = dict()
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    newMarketId = await NewMarket(proposer=traders[1], voter=traders[2],
                                  assetId=pytest.AssetID_Enacted,
                                  enactTimeOffset=20, state='Passed',
                                  liqProv=liqProvDict)
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=2000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GFA')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=2000,
                       side='Sell',
                       trader=traders[0],
                       tforce='GFA')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=1000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=6000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    assert EBusCheckAuctionEnd(ebus, marketId=newMarketId) is True
    CheckMarketData(marketId=newMarketId, state='Continuous')
    mprice = int(GetMarkPrice(marketId=newMarketId))
    infrabal = GetInfraAccountBal(pytest.AssetID_Enacted)
    ord_ref = Limit_Order_Submit(market=newMarketId,
                                 size=5,
                                 price=mprice * 2,
                                 side='Buy',
                                 trader=traders[0],
                                 tforce='GTC')
    assert CheckOrderOnStream(
        market=newMarketId,
        trader=traders[0],
        ordRef=ord_ref,
        size=5,
        price=4000,
        side='Buy',
        status='Active',
        tforce='GTC',
        ordtype='Limit') is not None
    oref = Limit_Order_Submit(market=newMarketId,
                              size=5,
                              price=mprice * 2,
                              side='Sell',
                              trader=traders[0],
                              tforce='GTC')
    assert CheckOrderOnStream(
        market=newMarketId,
        trader=traders[0],
        ordRef=oref,
        size=5,
        price=4000,
        side='Sell',
        status='Stopped',
        reason='SelfTrading',
        tforce='GTC',
        ordtype='Limit') is not None
    assert GetInfraAccountBal(pytest.AssetID_Enacted) == infrabal
    CheckMarketAcctBal(marketId=newMarketId,
                       acctype='Liquidity',
                       asset=pytest.AssetID_Enacted,
                       balance='0')


@pytest.mark.asyncio
async def test_OpenAuction_MarginCheckFail(
        GetTradesForMarket,
        Limit_Order_Submit, grpc_stub_trd_data,
        NewMarket, GetMarkPrice,
        CheckMarketData, EBusCheckAuctionEnd
):
    """
    Orders from OpenAuction have failed Margin check.
    There are no trades on Uncrossing
    """
    liqProvDict = dict()
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    newMarketId = await NewMarket(proposer=traders[1], voter=traders[2],
                                  assetId=pytest.AssetID_Enacted,
                                  enactTimeOffset=30, state='Passed',
                                  liqProv=liqProvDict
                                  )
    for i in range(5):
        Limit_Order_Submit(market=newMarketId,
                           size=50000000,
                           price=20000000,
                           side='Buy',
                           trader=traders[0],
                           tforce='GFA')
        Limit_Order_Submit(market=newMarketId,
                           size=50000000,
                           price=20000000,
                           side='Sell',
                           trader=traders[1],
                           tforce='GFA')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=1000,
                       side='Buy',
                       trader=traders[3],
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=6000,
                       side='Sell',
                       trader=traders[4],
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=2000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=2000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    assert EBusCheckAuctionEnd(ebus, marketId=newMarketId) is True
    CheckMarketData(marketId=newMarketId, state='Continuous')
    trades = GetTradesForMarket(newMarketId)
    assert len(trades) == 1, \
        "There should be 1 trade for market: {}".format(newMarketId)


@pytest.mark.asyncio
async def test_WithdrawAllFundsDuringAuction(
        grpc_stub_trd_data, CheckTrade,
        CheckOrderOnStream, wallet_create_auth,
        Limit_Order_Submit, DepositAsset, FindTradeInEventBus,
        NewMarket, CheckMarketData, EBusGetAllEvents,
        GetMarkPrice, NewAsset, EBusCheckAuctionEnd,
        CheckMarketAcctBal, WithdrawAsset,
        GetInfraAccountBal, GetPartyAccountBal,
        CheckOrdersAfterAuctionEnd):
    """
    Orders during the Opening Auctions have been placed.
    Before the auction ends, user withdraw all the funds.
    """
    liqProvDict = dict()
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    newAssetId = await NewAsset(traders[0], traders[1])
    for trader in traders[:4]:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=newAssetId,
                     amount=100000)
    infrabalbeg = int(GetInfraAccountBal(pytest.AssetID_Enacted))
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=60)
    newMarketId = await NewMarket(proposer=traders[1], voter=traders[2],
                                  assetId=newAssetId,
                                  enactTimeOffset=55, state='Passed',
                                  liqProv=liqProvDict
                                  )
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=2000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=2000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=10000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GFA')
    ord_ref = Limit_Order_Submit(
        market=newMarketId, size=5, side='Sell',
        price=10000,
        trader=traders[1],
        tforce='GFA')
    ord_id = CheckOrderOnStream(
        market=newMarketId,
        trader=traders[1],
        ordRef=ord_ref,
        size=5,
        side='Sell',
        status='Active',
        tforce='GFA',
        ordtype='Limit')

    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=10000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GFA')
    Limit_Order_Submit(
        market=newMarketId, size=5, side='Sell',
        price=10100,
        trader=traders[1],
        tforce='GFA')
    ord_ref_1 = Limit_Order_Submit(market=newMarketId,
                                   size=4, price=3000,
                                   side='Buy',
                                   trader=traders[2],
                                   tforce='GFA',
                                   )
    assert CheckOrderOnStream(market=newMarketId,
                              trader=traders[2],
                              size=4,
                              price=3000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GFA',
                              ordtype='Limit') is not None
    assert ord_id is not None
    oref = Limit_Order_Submit(market=newMarketId,
                              size=3, price=3000,
                              side='Sell',
                              trader=traders[3],
                              tforce='GFA')
    assert CheckOrderOnStream(market=newMarketId,
                              trader=traders[3],
                              size=3,
                              price=3000,
                              status='Active',
                              remaining=3,
                              ordRef=oref,
                              tforce='GFA',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=1000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=60000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    for trader in traders[:4]:
        accbal = int(GetPartyAccountBal(trader=trader, accType='General',
                                        asset=newAssetId))
        if accbal:
            WithdrawAsset(trader=trader,
                          assetId=newAssetId,
                          amount=accbal)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True
    assert GetInfraAccountBal(pytest.AssetID_Enacted) == infrabalbeg
    CheckMarketAcctBal(marketId=pytest.MarketID_Enacted,
                       acctype='Liquidity',
                       asset=pytest.AssetID_Enacted,
                       balance='0')


@pytest.mark.asyncio
async def test_NoCloseOutInOpenAuction(rp_logger, Limit_Order_Submit,
                                       Market_Order_Submit, EBusGetAllEvents,
                                       DepositAsset, grpc_stub_trd_data,
                                       wallet_create_auth,
                                       CheckMarketData, NewMarket):
    """
    Two traders has a Long orders position.
    Other traders trade and the mark price goes below
    traders positions. Traders will not be
    closed out in the Opening Auction.
    """
    # Setup Auction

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
    DepositAsset(partyId=ruser_5,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100)
    print("5: ", pubKey)
    ruser_x = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_x, conftest.good_pass)
    conftest.walletsPubKeys[ruser_x] = pubKey
    DepositAsset(partyId=ruser_x,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100)
    print("x: ", pubKey)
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
    liqProvDict = dict()
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    newMarketId = await NewMarket(proposer=traders[1], voter=traders[2],
                                  assetId=pytest.AssetID_Enacted,
                                  enactTimeOffset=70, state='Passed',
                                  liqProv=liqProvDict)
    CheckMarketData(marketId=newMarketId, state='OpenAuction')
    evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_TRANSFER_RESPONSES,
                      events.BusEventType.BUS_EVENT_TYPE_SETTLE_POSITION,
                      events.BusEventType.BUS_EVENT_TYPE_SETTLE_DISTRESSED]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=100,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTC')
    Limit_Order_Submit(
        market=newMarketId,
        size=5,
        price=100,
        side='Sell',
        trader=ruser_11,
        tforce='GTC')
    time.sleep(3)
    rp_logger.info("Step1. Trade orders at markPrice 150")
    for i in range(0, 2):
        Limit_Order_Submit(market=newMarketId,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=ruser_4,
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=newMarketId,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=ruser_5,
                           tforce='GTC')
        Limit_Order_Submit(market=newMarketId,
                           size=2,
                           price=150,
                           side='Sell',
                           trader=ruser_6,
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=newMarketId,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=ruser_x,
                           tforce='GTC')
        Limit_Order_Submit(market=newMarketId,
                           size=2,
                           price=150,
                           side='Sell',
                           trader=ruser_y,
                           tforce='GTC')
    time.sleep(3)
    rp_logger.info("Step2. Trade orders at markPrice 120 "
                   "creating volume for traders closeout")
    Limit_Order_Submit(market=newMarketId,
                       size=33,
                       price=120,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTC')
    EBusGetAllEvents(ebus)


@pytest.mark.asyncio
async def test_MultipleOpenAuction(grpc_stub_trd_data, EBusGetAllEvents,
                                   CheckOrderOnStream,
                                   Limit_Order_Submit, FindTradeInEventBus,
                                   GetMarkPrice, NewMarket,
                                   CheckMarketAcctBal, EBusCheckAuctionEnd,
                                   CheckOrdersAfterAuctionEnd,
                                   GetInfraAccountBal):
    """
    Two Opening Auctions are started at a very close time.
    Orders during the Opening Auctions that have
    uncrossed generate the trades in their respective markets.
    """

    infrabal = GetInfraAccountBal(pytest.AssetID_Enacted)
    evtBusTypeList = [conftest.busEventTypeDict.get('Trade')['Val']]
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val']]
    liqProvDict = dict()
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, state='Passed',
        enactTimeOffset=80, liqProv=liqProvDict)
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=90)
    marketId_1 = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, state='Passed',
        enactTimeOffset=60, liqProv=liqProvDict)
    auct_ebus_1 = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=70)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=75)
    oref = Limit_Order_Submit(market=marketId,
                              size=5,
                              price=9000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    ord_id_1 = CheckOrderOnStream(market=marketId,
                                  trader=traders[0],
                                  size=5,
                                  price=9000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit')

    oref = Limit_Order_Submit(market=marketId_1,
                              size=5,
                              price=9000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    ord_id_4 = CheckOrderOnStream(market=marketId_1,
                                  trader=traders[0],
                                  size=5,
                                  price=9000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit')
    Limit_Order_Submit(
        market=marketId, size=5, side='Sell',
        price=9000,
        trader=traders[1],
        tforce='GFA')
    Limit_Order_Submit(
        market=marketId_1, size=5, side='Sell',
        price=9000,
        trader=traders[1],
        tforce='GFA')
    oref = Limit_Order_Submit(market=marketId,
                              size=4,
                              price=8000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    assert CheckOrderOnStream(market=marketId,
                              trader=traders[0],
                              size=4,
                              price=8000,
                              status='Active',
                              ordRef=oref,
                              tforce='GFA',
                              ordtype='Limit') is not None
    oref = Limit_Order_Submit(market=marketId_1,
                              size=4,
                              price=8000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    assert CheckOrderOnStream(market=marketId_1,
                              trader=traders[0],
                              size=4,
                              price=8000,
                              status='Active',
                              ordRef=oref,
                              tforce='GFA',
                              ordtype='Limit') is not None
    oref_1 = Limit_Order_Submit(
        market=marketId, size=4, side='Sell',
        price=8000,
        trader=traders[1],
        tforce='GFA')
    ord_id_2 = CheckOrderOnStream(market=marketId,
                                  trader=traders[1],
                                  size=4,
                                  price=8000,
                                  status='Active',
                                  ordRef=oref_1,
                                  tforce='GFA',
                                  ordtype='Limit')
    oref_1 = Limit_Order_Submit(
        market=marketId_1, size=4, side='Sell',
        price=8000,
        trader=traders[1],
        tforce='GFA')
    ord_id_5 = CheckOrderOnStream(market=marketId_1,
                                  trader=traders[1],
                                  size=4,
                                  price=8000,
                                  status='Active',
                                  ordRef=oref_1,
                                  tforce='GFA',
                                  ordtype='Limit')
    Limit_Order_Submit(market=marketId,
                       size=4, price=3000,
                       side='Buy',
                       trader=traders[2],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=marketId_1,
                       size=4, price=3000,
                       side='Buy',
                       trader=traders[2],
                       tforce='GFA',
                       )
    oref = Limit_Order_Submit(market=marketId,
                              size=3,
                              price=3000,
                              side='Sell',
                              trader=traders[1],
                              tforce='GFA')
    ord_id_3 = CheckOrderOnStream(market=marketId,
                                  trader=traders[1],
                                  size=3,
                                  price=3000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit')
    oref = Limit_Order_Submit(market=marketId_1,
                              size=3,
                              price=3000,
                              side='Sell',
                              trader=traders[1],
                              tforce='GFA')
    ord_id_6 = CheckOrderOnStream(market=marketId_1,
                                  trader=traders[1],
                                  size=3,
                                  price=3000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit')
    Limit_Order_Submit(
        market=marketId, size=5, side='Sell',
        price=10000,
        trader=traders[1],
        tforce='GFA')
    Limit_Order_Submit(
        market=marketId, size=5, side='Buy',
        price=15100,
        trader=traders[0],
        tforce='GFA')
    Limit_Order_Submit(
        market=marketId_1, size=5, side='Sell',
        price=10100,
        trader=traders[1],
        tforce='GFA')
    Limit_Order_Submit(
        market=marketId_1, size=5, side='Buy',
        price=15000,
        trader=traders[0],
        tforce='GFA')
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=2000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=15500,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    Limit_Order_Submit(market=marketId_1,
                       size=5,
                       price=2000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=marketId_1,
                       size=5,
                       price=15500,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    assert EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    # print(auctEvts)
    assert EBusCheckAuctionEnd(auct_ebus_1, marketId=marketId_1) is True
    # print(auctEvts)
    tradeEvents = EBusGetAllEvents(ebus)
    assert FindTradeInEventBus(
        tradeEvents, sOrdId=ord_id_3, buyer=traders[0],
        seller=traders[1],
        price=9000, size=3)
    assert FindTradeInEventBus(
        tradeEvents, sOrdId=ord_id_2, buyer=traders[0],
        seller=traders[1],
        price=9000, size=2)
    assert FindTradeInEventBus(
        tradeEvents, bOrdId=ord_id_1, buyer=traders[0],
        seller=traders[1],
        price=9000, size=2)
    assert FindTradeInEventBus(
        tradeEvents, sOrdId=ord_id_6, buyer=traders[0],
        seller=traders[1],
        price=9000, size=3)
    assert FindTradeInEventBus(
        tradeEvents, sOrdId=ord_id_5, buyer=traders[0],
        seller=traders[1],
        price=9000, size=2)
    assert FindTradeInEventBus(
        tradeEvents, bOrdId=ord_id_4, buyer=traders[0],
        seller=traders[1],
        price=9000, size=2)
    CheckOrdersAfterAuctionEnd(marketId)
    CheckOrdersAfterAuctionEnd(marketId_1)
    assert GetInfraAccountBal(pytest.AssetID_Enacted) == infrabal
    CheckMarketAcctBal(marketId=marketId,
                       acctype='Liquidity',
                       asset=pytest.AssetID_Enacted,
                       balance='0')
    CheckMarketAcctBal(marketId=marketId,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='0')
    CheckMarketAcctBal(marketId=marketId_1,
                       acctype='Liquidity',
                       asset=pytest.AssetID_Enacted,
                       balance='0')
    CheckMarketAcctBal(marketId=marketId_1,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='0')


@pytest.mark.asyncio
async def test_OpenAuction_CancelAllOrders(
        grpc_stub_trd_data, DepositAsset,
        CheckOrderOnStream, wallet_create_auth,
        Limit_Order_Submit, EBusCheckAuctionEnd,
        GetMarkPrice, NewMarket,
        Cancel_Order, EBusGetAllEvents,
        GetOrdersByParty, CalcAssertTargetStakeForMarket
):
    """
    Orders during the Opening Auctions have been
    cancelled before they managed to uncross.
    No trades are generated for the market.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    ruser_1 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_1, conftest.good_pass)
    conftest.walletsPubKeys[ruser_1] = pubKey
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    liqProvDict = dict()
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, state='Passed',
        enactTimeOffset=40, liqProv=liqProvDict)
    evtBusTypeList = [conftest.busEventTypeDict.get('RiskFactor')['Val'],
                      conftest.busEventTypeDict.get('MarketData')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList,
        marketId=marketId,
        tmout=35)
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=32)
    oref = Limit_Order_Submit(market=marketId,
                              size=5,
                              price=9000,
                              side='Buy',
                              trader=ruser,
                              tforce='GFA')
    CheckOrderOnStream(market=marketId,
                       trader=ruser,
                       size=5,
                       price=9000,
                       status='Active',
                       ordRef=oref,
                       tforce='GFA',
                       ordtype='Limit')
    Limit_Order_Submit(
        market=marketId, size=5, side='Sell',
        price=9000,
        trader=ruser_1,
        tforce='GFA')

    oref = Limit_Order_Submit(market=marketId,
                              size=4,
                              price=8000,
                              side='Buy',
                              trader=ruser,
                              tforce='GFA')
    CheckOrderOnStream(market=marketId,
                       trader=ruser,
                       size=4,
                       price=8000,
                       status='Active',
                       ordRef=oref,
                       tforce='GFA',
                       ordtype='Limit')
    oref_1 = Limit_Order_Submit(
        market=marketId, size=4, side='Sell',
        price=8000,
        trader=ruser_1,
        tforce='GFA')
    CheckOrderOnStream(market=marketId,
                       trader=ruser_1,
                       size=4,
                       price=8000,
                       status='Active',
                       ordRef=oref_1,
                       tforce='GFA',
                       ordtype='Limit')
    Limit_Order_Submit(market=marketId,
                       size=4, price=3000,
                       side='Buy',
                       trader=ruser,
                       tforce='GFA',
                       )

    oref = Limit_Order_Submit(market=marketId,
                              size=3,
                              price=3000,
                              side='Sell',
                              trader=ruser_1,
                              tforce='GFA')
    assert CheckOrderOnStream(
        market=marketId,
        trader=ruser_1,
        size=3,
        price=3000,
        status='Active',
        ordRef=oref,
        tforce='GFA',
        ordtype='Limit') is not None
    Limit_Order_Submit(
        market=marketId, size=5, side='Sell',
        price=10001,
        trader=ruser,
        tforce='GFA')
    Limit_Order_Submit(
        market=marketId, size=5, side='Buy',
        price=15001,
        trader=ruser,
        tforce='GFA')
    Cancel_Order(market=marketId, trader=ruser)
    Cancel_Order(market=marketId, trader=ruser_1)
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=2000,
                       side='Buy',
                       trader=traders[1],
                       tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=5500,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=3500,
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=2500,
                       side='Sell',
                       trader=traders[2],
                       tforce='GTC')
    assert EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    allEvents = EBusGetAllEvents(ebus)
    CalcAssertTargetStakeForMarket(validate=True,
                                   busEvents=allEvents,
                                   marketId=marketId)
    jsons = GetOrdersByParty(ruser)
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i]['status'] == conftest.statusDict.get(
            'Cancelled')['Name']
    jsons = GetOrdersByParty(ruser_1)
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i]['status'] == conftest.statusDict.get(
            'Cancelled')['Name']


@pytest.mark.asyncio
async def test_OpenAuction_PeggedOrders(
        grpc_stub_trd_data, DepositAsset,
        CheckOrderOnStream, wallet_create_auth,
        Limit_Order_Submit, EBusCheckAuctionEnd,
        GetMarkPrice, NewMarket, WaitMarkPriceUpdate,
        Pegged_Order_Submit, GetMarketData,
        GetOrdersByParty
):
    """
    All of the Orders during the Opening Auctions
    are Pegged orders.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    ruser_1 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_1, conftest.good_pass)
    conftest.walletsPubKeys[ruser_1] = pubKey
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    liqProvDict = dict()
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, state='Passed',
        enactTimeOffset=30, liqProv=liqProvDict)
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=22)

    for i in range(1, 10):
        Pegged_Order_Submit(market=marketId,
                            size=i,
                            side='Buy',
                            trader=ruser_1,
                            tforce='GTC',
                            pegRef='bestBidPrice',
                            pegOffset=-(15 * i),
                            )
        Pegged_Order_Submit(market=marketId,
                            size=i,
                            side='Sell',
                            trader=ruser_1,
                            tforce='GTC',
                            pegRef='bestOfferPrice',
                            pegOffset=10 * i,
                            )
        Pegged_Order_Submit(market=marketId,
                            size=i,
                            side='Buy',
                            trader=ruser_1,
                            tforce='GTC',
                            pegRef='midPrice',
                            pegOffset=-(5 * i),
                            )
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=6500,
                       side='Buy',
                       trader=ruser,
                       tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=5500,
                       side='Sell',
                       trader=ruser_1,
                       tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=2000,
                       side='Buy',
                       trader=ruser,
                       tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=13500,
                       side='Sell',
                       trader=ruser_1,
                       tforce='GTC')
    assert EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    for i in range(1, 10):
        Limit_Order_Submit(
            market=marketId, size=i, side='Sell',
            price=150 * i,
            trader=ruser,
            tforce='GTC')
    for i in range(1, 20):
        Limit_Order_Submit(
            market=marketId, size=i, side='Buy',
            price=100 * i,
            trader=traders[1],
            tforce='GTC')


@pytest.mark.asyncio
async def test_OpenAuction_AmendOrders(
        grpc_stub_trd_data, DepositAsset,
        CheckOrderOnStream, wallet_create_auth,
        Limit_Order_Submit, EBusCheckAuctionEnd,
        GetMarkPrice, NewMarket, GetMarketData,
        Amend_Order, Pegged_Order_Submit,
        GetOrdersByParty, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket
):
    """
    Orders during the Opening Auctions have been
    amended before the uncrossing.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ruser_1 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_1, conftest.good_pass)
    conftest.walletsPubKeys[ruser_1] = pubKey
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    liqProvDict = dict()
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, state='Passed',
        enactTimeOffset=40, liqProv=liqProvDict)
    evtBusTypeList = [conftest.busEventTypeDict.get('RiskFactor')['Val'],
                      conftest.busEventTypeDict.get('MarketData')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList,
        marketId=marketId,
        tmout=35)
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=32)
    oref = Limit_Order_Submit(market=marketId,
                              size=15,
                              price=7500,
                              side='Buy',
                              trader=ruser,
                              tforce='GTC')
    ordId = CheckOrderOnStream(market=marketId,
                               trader=ruser,
                               size=15,
                               price=7500,
                               status='Active',
                               ordRef=oref,
                               tforce='GTC',
                               ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=marketId,
                trader=ruser,
                orderId=ordId,
                sizeDelta=75,
                timeInForce='GTC'
                )
    oref = Limit_Order_Submit(
        market=marketId, size=8, side='Sell',
        price=7600,
        trader=ruser_1,
        tforce='GTC')
    ordId = CheckOrderOnStream(market=marketId,
                               trader=ruser_1,
                               size=8,
                               price=7600,
                               status='Active',
                               ordRef=oref,
                               tforce='GTC',
                               ordtype='Limit')
    Amend_Order(market=marketId,
                trader=ruser_1,
                orderId=ordId,
                price=7200,
                sizeDelta=92
                )

    oref = Limit_Order_Submit(market=marketId,
                              size=14,
                              price=8000,
                              side='Buy',
                              trader=ruser,
                              tforce='GFA')
    ordId = CheckOrderOnStream(market=marketId,
                               trader=ruser,
                               size=14,
                               price=8000,
                               status='Active',
                               ordRef=oref,
                               tforce='GFA',
                               ordtype='Limit')
    time.sleep(2)
    Amend_Order(market=marketId,
                trader=ruser,
                orderId=ordId,
                sizeDelta=86
                )
    oref_1 = Limit_Order_Submit(
        market=marketId, size=77, side='Sell',
        price=1500,
        trader=ruser_1,
        tforce='GTC')
    ordId = CheckOrderOnStream(market=marketId,
                               trader=ruser_1,
                               size=77,
                               price=1500,
                               status='Active',
                               ordRef=oref_1,
                               tforce='GTC',
                               ordtype='Limit')
    time.sleep(2)
    Amend_Order(market=marketId,
                trader=ruser_1,
                orderId=ordId,
                sizeDelta=23,
                price=2550
                )
    Limit_Order_Submit(market=marketId,
                       size=16, price=7950,
                       side='Buy',
                       trader=ruser,
                       tforce='GTC',
                       )
    oref = Pegged_Order_Submit(market=marketId,
                               size=17,
                               side='Buy',
                               trader=ruser_1,
                               tforce='GTC',
                               pegRef='bestBidPrice',
                               pegOffset=-800,
                               )
    ord_id = CheckOrderOnStream(market=marketId,
                                trader=ruser_1,
                                size=17,
                                price=0, status='Parked',
                                ordRef=oref,
                                tforce='GTC',
                                ordtype='Limit')
    time.sleep(2)
    Amend_Order(market=marketId,
                trader=ruser_1,
                orderId=ord_id,
                sizeDelta=-2,
                pegRef='Unspecified',
                pegOff=-100
                )
    oref = Limit_Order_Submit(market=marketId,
                              size=30,
                              price=6200,
                              side='Sell',
                              trader=ruser_1,
                              tforce='GFA')
    assert CheckOrderOnStream(
        market=marketId,
        trader=ruser_1,
        size=30,
        price=6200,
        status='Active',
        ordRef=oref,
        tforce='GFA',
        ordtype='Limit') is not None
    Limit_Order_Submit(
        market=marketId, size=45, side='Sell',
        price=6000,
        trader=ruser,
        tforce='GFA')
    Limit_Order_Submit(
        market=marketId, size=95, side='Buy',
        price=3970,
        trader=ruser,
        tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=3500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=2500,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=1000,
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=10000,
                       side='Sell',
                       trader=traders[3],
                       tforce='GTC')
    assert EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    allEvents = EBusGetAllEvents(ebus)
    CalcAssertTargetStakeForMarket(
        busEvents=allEvents,
        marketId=marketId)


@pytest.mark.asyncio
async def test_NoFundsPeggedOrdersAuction(
        grpc_stub_trd_data, CheckTrade,
        CheckOrderOnStream, wallet_create_auth,
        Pegged_Order_Submit, DepositAsset, FindTradeInEventBus,
        NewMarket, CheckMarketData, EBusGetAllEvents,
        GetMarkPrice, NewAsset, EBusCheckAuctionEnd,
        CheckMarketAcctBal, WithdrawAsset,
        GetInfraAccountBal, Limit_Order_Submit, GetPartyAccountBal,
        CheckOrdersAfterAuctionEnd, GetOrdersByParty):
    """
    Pegged Orders during the Opening Auctions have been placed.
    with the user who have no funds in General account.
    """

    newAssetId = await NewAsset(traders[0], traders[1])
    for trader in traders[:3]:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=newAssetId,
                     amount=100000000)
    users = []
    for j in range(2):
        users.append(conftest.stringRand(10))
    for trader in users:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=newAssetId,
                     amount=1)
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=45)
    liqProvDict = dict()
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    newMarketId = await NewMarket(proposer=traders[1], voter=traders[2],
                                  assetId=newAssetId, state='Passed',
                                  enactTimeOffset=35, liqProv=liqProvDict)
    for i in range(1, 5):
        Pegged_Order_Submit(market=newMarketId,
                            size=i * 10,
                            side='Buy',
                            trader=users[0],
                            tforce='GTC',
                            pegRef='bestBidPrice',
                            pegOffset=-(15 * i),
                            )
        Pegged_Order_Submit(market=newMarketId,
                            size=i * 10,
                            side='Sell',
                            trader=users[1],
                            tforce='GTC',
                            pegRef='bestOfferPrice',
                            pegOffset=10 * i,
                            )
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=2500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=2500,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=2000,
                       side='Buy',
                       trader=traders[1],
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=9500,
                       side='Sell',
                       trader=traders[0],
                       tforce='GTC')
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True
    Limit_Order_Submit(market=newMarketId,
                       size=10,
                       price=20000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=21000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=10,
                       price=19500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=newMarketId,
                       size=20,
                       price=19000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    time.sleep(3)
    for user in users:
        jsons = GetOrdersByParty(user)
        if not jsons['orders']:
            assert False, "Expected orders but got none"
        for i in range(0, len(jsons['orders'])):
            assert jsons['orders'][i]['status'] == conftest.statusDict.get(
                'Rejected')['Name']


@pytest.mark.asyncio
async def test_OpenAuction_MatchAll(grpc_stub_trd_data, EBusGetAllEvents,
                                    CheckOrderOnStream,
                                    Limit_Order_Submit, FindTradeInEventBus,
                                    GetMarkPrice, NewMarket,
                                    CheckMarketAcctBal,
                                    CheckOrdersAfterAuctionEnd,
                                    GetInfraAccountBal):
    """
    All of the Orders during the Opening Auctions have
    uncrossed generating the trades. There are no
    orders to cancel.
    """
    liqProvDict = dict()
    liqProvDict['commitment'] = 1000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            ]
    infrabal = GetInfraAccountBal(pytest.AssetID_Enacted)
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, state='Passed',
        enactTimeOffset=40, liqProv=liqProvDict)
    for i in range(5):
        oref = Limit_Order_Submit(market=marketId,
                                  size=3 + i,
                                  price=(i + 1) * 5000,
                                  side='Buy',
                                  trader=traders[i],
                                  tforce='GFA')
        assert CheckOrderOnStream(market=marketId,
                                  trader=traders[i],
                                  size=3 + i,
                                  price=(i + 1) * 5000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit') is not None
    for i in range(4, -1, -1):
        oref = Limit_Order_Submit(market=marketId,
                                  size=3 + i,
                                  price=(i + 1) * 1000,
                                  side='Sell',
                                  trader=traders[i],
                                  tforce='GFA')
        assert CheckOrderOnStream(market=marketId,
                                  trader=traders[i],
                                  size=3 + i,
                                  price=(i + 1) * 1000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit') is not None
    CheckOrdersAfterAuctionEnd(marketId)
    assert GetInfraAccountBal(pytest.AssetID_Enacted) == infrabal
    CheckMarketAcctBal(marketId=marketId,
                       acctype='Liquidity',
                       asset=pytest.AssetID_Enacted,
                       balance='0')
    CheckMarketAcctBal(marketId=marketId,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='0')


@pytest.mark.asyncio
async def test_OpenAuct_WithdrawAllPeggedOrders(
        grpc_stub_trd_data, DepositAsset,
        CheckOrderOnStream, wallet_create_auth,
        Limit_Order_Submit, EBusCheckAuctionEnd,
        GetMarkPrice, NewMarket, WaitMarkPriceUpdate,
        Pegged_Order_Submit, GetMarketData,
        GetOrdersByParty, WithdrawAsset, GetPartyAccountBal
):
    """
    All of the Orders during the Opening Auctions
    are Pegged orders. At the end of the auction
    traders with Pegged orders withdraw all of the funds.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    ruser_1 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_1, conftest.good_pass)
    print(pubKey)
    conftest.walletsPubKeys[ruser_1] = pubKey
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    liqProvDict = dict()
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, state='Passed',
        enactTimeOffset=40, liqProv=liqProvDict)
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=42)

    for i in range(1, 2):
        Pegged_Order_Submit(market=marketId,
                            size=i,
                            side='Buy',
                            trader=ruser_1,
                            tforce='GTC',
                            pegRef='bestBidPrice',
                            pegOffset=-(15 * i),
                            )
        Pegged_Order_Submit(market=marketId,
                            size=i,
                            side='Sell',
                            trader=ruser_1,
                            tforce='GTC',
                            pegRef='bestOfferPrice',
                            pegOffset=10 * i,
                            )
        Limit_Order_Submit(market=marketId,
                           size=3 + i,
                           price=(i + 1) * 1000,
                           side='Sell',
                           trader=ruser,
                           tforce='GTC')
    time.sleep(3)
    accbal = int(GetPartyAccountBal(trader=ruser_1, accType='General',
                                    asset=pytest.AssetID_Enacted))
    if accbal:
        WithdrawAsset(trader=ruser_1,
                      assetId=pytest.AssetID_Enacted,
                      amount=accbal)
    Limit_Order_Submit(market=marketId,
                       size=10,
                       price=2500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=marketId,
                       size=20,
                       price=2100,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=marketId,
                       size=10,
                       price=1950,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=marketId,
                       size=20,
                       price=5900,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    assert EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    Limit_Order_Submit(market=marketId,
                       size=100,
                       price=6500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=marketId,
                       size=20,
                       price=7000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )


@pytest.mark.asyncio
async def test_AuctPosCloseNoCollateral(
        wallet_create_auth, grpc_stub_trd_data,
        DepositAsset, CheckOrderOnStream,
        GetPartyPosition, Limit_Order_Submit,
        GetPartyAccountBal, Market_Order_Submit,
        GetSubStreamAcc, NewMarket, EBusCheckAuctionEnd
):
    """
    During an Opening Auction trader places trades
    so that his position ends up 0 on Uncrossing.
    Both General and Margin accounts are as just before
    the auction.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=17000)
    liqProvDict = dict()
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, state='Passed',
        enactTimeOffset=20, liqProv=liqProvDict)
    auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val']]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=22)
    ord_ref_1 = Limit_Order_Submit(market=marketId,
                                   size=10,
                                   price=2500, side='Buy',
                                   trader=ruser,
                                   tforce='GTC')
    assert CheckOrderOnStream(market=marketId,
                              trader=ruser, size=10,
                              price=2500,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    oref = Limit_Order_Submit(market=marketId, size=10,
                              price=2500, side='Sell',
                              trader=traders[1],
                              tforce='GTC')
    assert CheckOrderOnStream(market=marketId,
                              trader=traders[1],
                              size=10,
                              price=2500,
                              status='Active',
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=marketId,
                       size=10,
                       side='Buy',
                       price=2500,
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=10,
                       side='Sell',
                       price=2500,
                       trader=ruser,
                       tforce='GTC')
    Limit_Order_Submit(market=marketId,
                       size=10,
                       price=1950,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=marketId,
                       size=20,
                       price=5900,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    assert EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    time.sleep(5)
    ov = int(GetPartyPosition(trader=ruser, posFld='openVolume'))
    assert ov == 0, f"Expected Open Vol: {ov}"
    assert GetPartyAccountBal(ruser, 'General', pytest.AssetID_Enacted) \
           == '17000'
    assert GetPartyAccountBal(ruser, 'Margin', pytest.AssetID_Enacted) == '0'


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3347")
@pytest.mark.asyncio
async def test_LiqMonAuction_NoUncrossOnGFA(
        grpc_stub_trd_data, DepositAsset,
        CheckOrderOnStream, wallet_create_auth,
        Limit_Order_Submit, EBusCheckAuctionEnd,
        GetMarkPrice, NewMarket, EndOpenAuction,
        Cancel_Order, EBusGetAllEvents, CheckMarketData,
        GetOrdersByParty, CalcAssertTargetStakeForMarket
):
    """
    GFA Orders during the Liq Mon Auctions have been
    placed.
    Market is in Liq Mon auction until bestBid/Ask are set.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    ruser_1 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_1, conftest.good_pass)
    conftest.walletsPubKeys[ruser_1] = pubKey
    DepositAsset(partyId=ruser_1,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    liqProvDict = dict()
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, state='Passed',
        enactTimeOffset=20, liqProv=liqProvDict)
    EndOpenAuction(marketId, traders)
    CheckMarketData(marketId=marketId, state='MonitorAuction')
    # evtBusTypeList = [conftest.busEventTypeDict.get('RiskFactor')['Val'],
    #                   conftest.busEventTypeDict.get('MarketData')['Val']]
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList,
    #     marketId=marketId,
    #     tmout=35)
    # auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val']]
    # auct_ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=32)
    oref = Limit_Order_Submit(market=marketId,
                              size=5,
                              price=9000,
                              side='Buy',
                              trader=ruser,
                              tforce='GFA')
    assert CheckOrderOnStream(market=marketId,
                              trader=ruser,
                              size=5,
                              price=9000,
                              status='Active',
                              ordRef=oref,
                              tforce='GFA',
                              ordtype='Limit') is not None
    Limit_Order_Submit(
        market=marketId, size=5, side='Sell',
        price=9000,
        trader=ruser_1,
        tforce='GFA')

    oref = Limit_Order_Submit(market=marketId,
                              size=4,
                              price=8000,
                              side='Buy',
                              trader=ruser,
                              tforce='GFA')
    assert CheckOrderOnStream(market=marketId,
                              trader=ruser,
                              size=4,
                              price=8000,
                              status='Active',
                              ordRef=oref,
                              tforce='GFA',
                              ordtype='Limit') is not None
    CheckMarketData(marketId=marketId, state='MonitorAuction')
    # oref_1 = Limit_Order_Submit(
    #     market=marketId, size=4, side='Sell',
    #     price=8000,
    #     trader=ruser_1,
    #     tforce='GFA')
    # CheckOrderOnStream(market=marketId,
    #                    trader=ruser_1,
    #                    size=4,
    #                    price=8000,
    #                    status='Active',
    #                    ordRef=oref_1,
    #                    tforce='GFA',
    #                    ordtype='Limit')
    # Limit_Order_Submit(market=marketId,
    #                    size=4, price=3000,
    #                    side='Buy',
    #                    trader=ruser,
    #                    tforce='GFA',
    #                    )
    #
    # oref = Limit_Order_Submit(market=marketId,
    #                           size=3,
    #                           price=3000,
    #                           side='Sell',
    #                           trader=ruser_1,
    #                           tforce='GFA')
    # assert CheckOrderOnStream(
    #     market=marketId,
    #     trader=ruser_1,
    #     size=3,
    #     price=3000,
    #     status='Active',
    #     ordRef=oref,
    #     tforce='GFA',
    #     ordtype='Limit') is not None
    # Limit_Order_Submit(
    #     market=marketId, size=5, side='Sell',
    #     price=10001,
    #     trader=ruser,
    #     tforce='GFA')
    # Limit_Order_Submit(
    #     market=marketId, size=5, side='Buy',
    #     price=15001,
    #     trader=ruser,
    #     tforce='GFA')
    # Cancel_Order(market=marketId, trader=ruser)
    # Cancel_Order(market=marketId, trader=ruser_1)
    # Limit_Order_Submit(market=marketId,
    #                    size=5,
    #                    price=2000,
    #                    side='Buy',
    #                    trader=traders[1],
    #                    tforce='GTC')
    # Limit_Order_Submit(market=marketId,
    #                    size=5,
    #                    price=5500,
    #                    side='Sell',
    #                    trader=traders[1],
    #                    tforce='GTC')
    # Limit_Order_Submit(market=marketId,
    #                    size=5,
    #                    price=3500,
    #                    side='Buy',
    #                    trader=traders[2],
    #                    tforce='GTC')
    # Limit_Order_Submit(market=marketId,
    #                    size=5,
    #                    price=2500,
    #                    side='Sell',
    #                    trader=traders[2],
    #                    tforce='GTC')
    # assert EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    # allEvents = EBusGetAllEvents(ebus)
    # CalcAssertTargetStakeForMarket(validate=True,
    #                                busEvents=allEvents,
    #                                marketId=marketId)
    # jsons = GetOrdersByParty(ruser)
    # if not jsons['orders']:
    #     assert False, "Expected orders but got none"
    # for i in range(0, len(jsons['orders'])):
    #     assert jsons['orders'][i]['status'] == conftest.statusDict.get(
    #         'Cancelled')['Name']
    # jsons = GetOrdersByParty(ruser_1)
    # if not jsons['orders']:
    #     assert False, "Expected orders but got none"
    # for i in range(0, len(jsons['orders'])):
    #     assert jsons['orders'][i]['status'] == conftest.statusDict.get(
    #         'Cancelled')['Name']


@pytest.mark.asyncio
async def test_LiqMonAuction_SelfTrade(
        CheckOrderOnStream, wallet_create_auth,
        Limit_Order_Submit, DepositAsset,
        GetTxfrBalListFromEBus, GetPartyAccountBal,
        NewMarket, GetMarketData, grpc_stub_trd_data,
        CheckMarketData, GetLiqProvOrders,
        CheckLPOrders, EndOpenAuction,
        GetLPResponseData, EBusGetAllEvents):
    """
    Self-trade Orders from Liq Mon Auction are matched
    on Uncrossing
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
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    liqProvDict = dict()
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    newMarketId = await NewMarket(proposer=ruser, voter=traders[2],
                                  assetId=pytest.AssetID_Enacted,
                                  enactTimeOffset=20, state='Passed',
                                  liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    CheckMarketData(marketId=newMarketId, state='MonitorAuction')
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=7)
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=2000,
                       side='Buy',
                       trader=ruser,
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=2000,
                       side='Sell',
                       trader=ruser,
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=1900,
                       side='Buy',
                       trader=ruser,
                       tforce='GTC')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=1950,
                       side='Sell',
                       trader=ruser,
                       tforce='GTC')
    # Limit_Order_Submit(market=newMarketId,
    #                    size=5,
    #                    price=2950,
    #                    side='Sell',
    #                    trader=ruser,
    #                    tforce='GTC')
    # Limit_Order_Submit(market=newMarketId,
    #                    size=5,
    #                    price=2900,
    #                    side='Buy',
    #                    trader=ruser,
    #                    tforce='GTC')
    allevts = EBusGetAllEvents(ebus)
    print(allevts)
    CheckMarketData(marketId=newMarketId, state='Continuous')
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    assert len(lpdict.get('buys')) == len(lpdict.get('sells')) == 1
    CheckLPOrders(lpd=lpdict, status='Active')
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '26000'
    lpPartyList = GetMarketData(newMarketId, 'liqProviderParties')
    assert lpPartyList != [], \
        f"No LP party for market: {newMarketId}"
    txfrList = GetTxfrBalListFromEBus(
        allevts,
        toAcct=lpPartyList[0])
    lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'],
                     2964)]
    if txfrList:
        txfrFList = [x in txfrList for x in lfeedistList]
    else:
        assert False, f"No liq fee txfer for: {pubKey}"
    assert any(txfrFList), f"No liq. fee distrib for party: {lpPartyList[0]}"

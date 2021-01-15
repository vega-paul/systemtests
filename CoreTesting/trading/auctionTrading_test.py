import pytest
import asyncio
import time
import math
from concurrent.futures import ThreadPoolExecutor
from CoreTesting import conftest
from proto.api import trading as trd
from proto import (
    events_pb2 as events
)

global evtsBusStrm
global mdstream
global mdstream_auct_no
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


def trades_subscribe_req(marketId, pubKey, grpc_stub_trd_data):
    trd_sub_req = trd.TradesSubscribeRequest(
        marketID=marketId, partyID=pubKey)
    return grpc_stub_trd_data.TradesSubscribe(
        trd_sub_req, timeout=120)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyVotes(
        votes_sub_req, timeout=10)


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
    global evtsBusStrm
    global mdstream

    # evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_ALL]
    # evtsBusStrm = await asyncio.get_event_loop(). \
    #     run_in_executor(_executor,
    #                     conftest.events_bus_sub,
    #                     grpc_stub_trd_data,
    #                     evtBusTypeList
    #                     )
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
        enactTimeOffset=160, state='Open',
        assetId=pytest.AssetID_Enacted)
    print(pytest.MarketID_Enacted)

    # CheckMarketData(marketId=pytest.MarketID_Enacted, state='OpenAuction')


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
    mprice = GetMarkPrice(marketId=pytest.MarketID_Enacted)
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=5,
                              price=int(mprice) * 10000,
                              side='Buy',
                              trader=traders[0],
                              tforce=param_req)
    assert CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        price=int(mprice) * 10000,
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
    mprice = GetMarkPrice(marketId=pytest.MarketID_Enacted)
    ord_ref = Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=5, side='Sell',
        price=int(mprice) * 10000,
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

    mprice = int(GetMarkPrice(marketId=pytest.MarketID_Enacted))
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=6,
                              price=mprice * 12000,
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
                price=int(mprice) * 5000,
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

    mprice = GetMarkPrice(marketId=pytest.MarketID_Enacted)
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=5,
                              price=int(mprice) * 10000,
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

    mprice = GetMarkPrice(marketId=pytest.MarketID_Enacted)
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=5,
                              price=int(mprice) * 10000,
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

    mprice = GetMarkPrice(marketId=pytest.MarketID_Enacted)
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=5,
                              price=int(mprice) * 8000,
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
                 price=str(int(mprice) * 8000),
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

    mprice = GetMarkPrice(marketId=pytest.MarketID_Enacted)
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=5,
                              price=int(mprice) * 9000,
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
                 price=str(int(mprice) * 9000),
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

    mprice = GetMarkPrice(marketId=pytest.MarketID_Enacted)
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=25,
                              price=int(mprice) * 1500,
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
                 price=str(int(mprice) * 1500),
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

    mprice = int(GetMarkPrice(marketId=pytest.MarketID_Enacted))
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=6,
                              price=mprice * 12000,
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
                 price=mprice * 12000,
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
    CheckOrderOnStream(market=pytest.MarketID_Enacted,
                       trader=order_param[2],
                       size=order_param[0],
                       status='Cancelled',
                       remaining=order_param[0],
                       ordRef=oref,
                       tforce=order_param[3],
                       ordtype='Limit',
                       )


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
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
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


# def test_MarginCheck(CheckOrderOnStream, Limit_Order_Submit,
#                          Cancel_Order):
#     """
#     User Submits a GFA order.
#     Order is Active before being Cancelled.
#     Order status is set to Cancelled.
#     """
#     ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=10,
#                                    price=4000, side='Sell',
#                                    trader=traders[0],
#                                    tforce='GFA')
#     ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
#                                trader=traders[0],
#                                size=10,
#                                price=4000, status='Active',
#                                ordRef=ord_ref_1,
#                                tforce='GFA',
#                                ordtype='Limit')
#     assert isinstance(ordId, str)


@pytest.mark.asyncio
async def test_OpenAuction_Trade(grpc_stub_trd_data, EBusGetAllEvents,
                                 CheckOrderOnStream,
                                 Limit_Order_Submit, FindTradeInEventBus,
                                 GetMarkPrice, NewMarket,
                                 CheckMarketAcctBal,
                                 CheckOrdersAfterAuctionEnd,
                                 GetInfraAccountBal):
    """
    Orders during the Opening Auctions that have
    uncrossed generate the trades
    """

    infrabal = GetInfraAccountBal(pytest.AssetID_Enacted)
    evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_TRADE]
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        enactTimeOffset=40, state='Open',
        assetId=pytest.AssetID_Enacted)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=35)
    mprice = int(GetMarkPrice(marketId=marketId))
    oref = Limit_Order_Submit(market=marketId,
                              size=5,
                              price=mprice * 9000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    ord_id_1 = CheckOrderOnStream(market=marketId,
                                  trader=traders[0],
                                  size=5,
                                  price=mprice * 9000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit')
    Limit_Order_Submit(
        market=marketId, size=5, side='Sell',
        price=mprice * 9000,
        trader=traders[1],
        tforce='GFA')

    oref = Limit_Order_Submit(market=marketId,
                              size=4,
                              price=mprice * 8000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    CheckOrderOnStream(market=marketId,
                       trader=traders[0],
                       size=4,
                       price=mprice * 8000,
                       status='Active',
                       ordRef=oref,
                       tforce='GFA',
                       ordtype='Limit')
    oref_1 = Limit_Order_Submit(
        market=marketId, size=4, side='Sell',
        price=mprice * 8000,
        trader=traders[1],
        tforce='GFA')
    ord_id_2 = CheckOrderOnStream(market=marketId,
                                  trader=traders[1],
                                  size=4,
                                  price=mprice * 8000,
                                  status='Active',
                                  ordRef=oref_1,
                                  tforce='GFA',
                                  ordtype='Limit')
    Limit_Order_Submit(market=marketId,
                       size=4, price=int(mprice) * 3000,
                       side='Buy',
                       trader=traders[2],
                       tforce='GFA',
                       )

    oref = Limit_Order_Submit(market=marketId,
                              size=3,
                              price=mprice * 3000,
                              side='Sell',
                              trader=traders[1],
                              tforce='GFA')
    ord_id_3 = CheckOrderOnStream(market=marketId,
                                  trader=traders[1],
                                  size=3,
                                  price=mprice * 3000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit')
    Limit_Order_Submit(
        market=marketId, size=5, side='Sell',
        price=int(mprice) + 10000,
        trader=traders[1],
        tforce='GFA')
    Limit_Order_Submit(
        market=marketId, size=5, side='Buy',
        price=int(mprice) + 15000,
        trader=traders[0],
        tforce='GFA')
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


#
# @pytest.mark.asyncio
# async def test_OpenAuction_Trade(grpc_stub_trd_data, CheckTrade,
#                                  CheckOrderOnStream,
#                                  Limit_Order_Submit,
#                                  GetMarkPrice,
#                                  CheckMarketAcctBal,
#                                  GetInfraAccountBal,
#                                  CheckOrdersAfterAuctionEnd):
#     """
#     Orders during the Opening Auctions that have
#     uncrossed generate the trades
#     """
#     global mdstream
#     global evtsBusStrm
#     # tstrm = await asyncio.get_event_loop(). \
#     #     run_in_executor(_executor,
#     #                     trades_subscribe_req,
#     #                     pytest.MarketID_Enacted,
#     #                     conftest.walletsPubKeys[traders[0]],
#     #                     grpc_stub_trd_data)
#     #10000
#     mprice = GetMarkPrice(marketId=pytest.MarketID_Enacted)
#     Limit_Order_Submit(market=pytest.MarketID_Enacted,
#                        size=5,
#                        price=int(mprice) * 1000,
#                        side='Buy',
#                        trader=traders[0],
#                        tforce='GFA')
#     ord_ref = Limit_Order_Submit(
#         market=pytest.MarketID_Enacted, size=5, side='Sell',
#         price=int(mprice) * 1000,
#         trader=traders[1],
#         tforce='GFA')
#     # ord_id = CheckOrderOnStream(
#     #     market=pytest.MarketID_Enacted,
#     #     trader=traders[1],
#     #     ordRef=ord_ref,
#     #     size=5,
#     #     side='Sell',
#     #     status='Active',
#     #     tforce='GFA',
#     #     ordtype='Limit')
#
#     Limit_Order_Submit(market=pytest.MarketID_Enacted,
#                        size=5,
#                        price=int(mprice) * 1000,
#                        side='Buy',
#                        trader=traders[0],
#                        tforce='GFA')
#     Limit_Order_Submit(market=pytest.MarketID_Enacted,
#                        size=5,
#                        price=int(mprice) * 1000,
#                        side='Buy',
#                        trader=traders[3],
#                        tforce='GFA')
#     Limit_Order_Submit(market=pytest.MarketID_Enacted,
#                        size=3,
#                        price=int(mprice) * 1000,
#                        side='Sell',
#                        trader=traders[2],
#                        tforce='GFA')
#     Limit_Order_Submit(market=pytest.MarketID_Enacted,
#                        size=4,
#                        price=int(mprice) * 1000,
#                        side='Sell',
#                        trader=traders[4],
#                        tforce='GFA')
#     # Limit_Order_Submit(
#     #     market=pytest.MarketID_Enacted, size=5, side='Sell',
#     #     price=int(mprice) + 10000,
#     #     trader=traders[1],
#     #     tforce='GFA')
#     # 3000
#     ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
#                                    size=4, price=int(mprice) * 1000,
#                                    side='Buy',
#                                    trader=traders[2],
#                                    tforce='GFA',
#                                    )
#     # assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
#     #                           trader=traders[2],
#     #                           size=4,
#     #                           price=int(mprice) * 1000,
#     #                           status='Active',
#     #                           ordRef=ord_ref_1,
#     #                           tforce='GFA',
#     #                           ordtype='Limit') is not None
#     # assert ord_id is not None
#     oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
#                               size=3, price=int(mprice) * 1000,
#                               side='Sell',
#                               trader=traders[3],
#                               tforce='GFA')
#     oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
#                               size=3, price=int(mprice) * 1000,
#                               side='Sell',
#                               trader=traders[6],
#                               tforce='GFA')
#     oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
#                               size=3, price=int(mprice) * 1000,
#                               side='Buy',
#                               trader=traders[7],
#                               tforce='GFA')
#     oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
#                               size=3, price=int(mprice) * 1000,
#                               side='Buy',
#                               trader=traders[8],
#                               tforce='GFA')
#     time.sleep(0.5)
#     assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
#                               trader=traders[3],
#                               size=3,
#                               price=int(mprice) * 3000,
#                               status='Active',
#                               remaining=3,
#                               ordRef=oref,
#                               tforce='GFA',
#                               ordtype='Limit') is not None
#     assert CheckTrade(
#         tstrm, sOrdId=ord_id, buyer=traders[0],
#         seller=traders[1],
#         price=10000, size=2) is True
#     CheckOrdersAfterAuctionEnd(pytest.MarketID_Enacted)
#     CheckMarketAcctBal(marketId=pytest.MarketID_Enacted,
#                        acctype='Insurance',
#                        asset=pytest.AssetID_Enacted,
#                        balance='0')
#     assert GetInfraAccountBal(pytest.AssetID_Enacted) == '0'
#     CheckMarketAcctBal(marketId=pytest.MarketID_Enacted,
#                        acctype='Liquidity',
#                        asset=pytest.AssetID_Enacted,
#                        balance='0')


@pytest.mark.asyncio
async def test_OpenAuction_ContTrade(grpc_stub_trd_data, CheckTrade,
                                     CheckOrderOnStream,
                                     Limit_Order_Submit,
                                     NewMarket, GetMarkPrice,
                                     CheckMarketData, EBusMarketAccounts,
                                     GetFeeFactorForMarket,
                                     ):
    """
    Orders from OpenAuction are first matched.
    Orders during Cont. trading period are then matched.
    """
    newMarketId = await NewMarket(proposer=traders[1], voter=traders[2],
                                  enactTimeOffset=20, state='Open',
                                  assetId=pytest.AssetID_Enacted,
                                  )
    CheckMarketData(marketId=newMarketId, state='OpenAuction')

    (Mfee, Lfee, Ifee) = GetFeeFactorForMarket(
        newMarketId)
    mprice = 1
    # GetMarkPrice(marketId=newMarketId)
    smkrFee = math.ceil(float(Mfee * int(mprice) * 4000 * 5))
    sinfraFee = math.ceil(float(Ifee * int(mprice) * 4000 * 5))
    sliqFee = math.ceil(float(Lfee * int(mprice) * 4000 * 5))
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=int(mprice) * 2000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GFA')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=int(mprice) * 2000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GFA')
    time.sleep(12)
    CheckMarketData(marketId=newMarketId, state='Continuous')
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        newMarketId,
                        conftest.walletsPubKeys[traders[1]],
                        grpc_stub_trd_data)
    evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_ACCOUNT]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    mprice = GetMarkPrice(marketId=newMarketId)
    ord_ref = Limit_Order_Submit(market=newMarketId,
                                 size=5,
                                 price=int(mprice) * 2,
                                 side='Buy',
                                 trader=traders[1],
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(
        market=newMarketId,
        trader=traders[1],
        ordRef=ord_ref,
        size=5,
        price=int(mprice) * 2,
        side='Buy',
        status='Active',
        tforce='GTC',
        ordtype='Limit')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=int(mprice) * 2,
                       side='Sell',
                       trader=traders[0],
                       tforce='GTC')
    assert CheckOrderOnStream(
        market=newMarketId,
        trader=traders[1],
        ordRef=ord_ref,
        size=5,
        price=int(mprice) * 2,
        side='Buy',
        status='Filled',
        tforce='GTC',
        ordtype='Limit') is not None
    assert CheckTrade(
        tstrm, bOrdId=ord_id, buyer=traders[1],
        seller=traders[0],
        price=4000, size=5, smkrFee=smkrFee,
        sinfraFee=sinfraFee,
        sliqFee=sliqFee) is True
    EBusMarketAccounts(ebus, marketId='!',
                       asset=pytest.AssetID_Enacted,
                       accType='Infra',
                       balance=20)
    EBusMarketAccounts(ebus,
                       marketId=newMarketId,
                       accType='Liquidity',
                       asset=pytest.AssetID_Enacted,
                       balance=str(sliqFee))


@pytest.mark.asyncio
async def test_OpenAuction_SelfTrade(
        CheckOrderOnStream,
        Limit_Order_Submit,
        grpc_stub_trd_data, GetMarkPrice,
        NewMarket, CheckMrktDataStream,
        CheckMarketData,
        CheckMarketAcctBal,
        GetInfraAccountBal):
    """
    Self-trade Orders from OpenAuction are matched
    on Uncrossing, but are Rejected in Continuous.
    """
    newMarketId = await NewMarket(proposer=traders[1], voter=traders[2],
                                  assetId=pytest.AssetID_Enacted,
                                  enactTimeOffset=20, state='Open'
                                  )
    evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_MARKET_DATA,
                      events.BusEventType.BUS_EVENT_TYPE_ACCOUNT]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    assert CheckMrktDataStream(ebus, marketId=newMarketId,
                               mrktStatus='OpenAuction') is True
    mprice = int(GetMarkPrice(marketId=newMarketId))
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=mprice * 2000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GFA')
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=mprice * 2000,
                       side='Sell',
                       trader=traders[0],
                       tforce='GFA')
    assert CheckMrktDataStream(ebus, marketId=newMarketId,
                               mrktStatus='Continuous') is True
    time.sleep(3)
    # CheckMarketData(marketId=newMarketId, state='Continuous')
    mprice = int(GetMarkPrice(marketId=newMarketId))
    infrabal = GetInfraAccountBal(pytest.AssetID_Enacted)
    ord_ref = Limit_Order_Submit(market=newMarketId,
                                 size=5,
                                 price=mprice * 2,
                                 side='Buy',
                                 trader=traders[0],
                                 tforce='GTC')
    CheckOrderOnStream(
        market=newMarketId,
        trader=traders[0],
        ordRef=ord_ref,
        size=5,
        price=4000,
        side='Buy',
        status='Active',
        tforce='GTC',
        ordtype='Limit')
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
        Limit_Order_Submit,
        NewMarket, GetMarkPrice,
        CheckMarketData,
):
    """
    Orders from OpenAuction have failed Margin check.
    There are no trades on Uncrossing..
    """
    newMarketId = await NewMarket(proposer=traders[1], voter=traders[2],
                                  assetId=pytest.AssetID_Enacted,
                                  enactTimeOffset=30, state='Open'
                                  )
    CheckMarketData(marketId=newMarketId, state='OpenAuction')

    mprice = GetMarkPrice(marketId=newMarketId)
    for i in range(5):
        Limit_Order_Submit(market=newMarketId,
                           size=500000,
                           price=int(mprice) * 200000,
                           side='Buy',
                           trader=traders[0],
                           tforce='GFA')
        Limit_Order_Submit(market=newMarketId,
                           size=500000,
                           price=int(mprice) * 200000,
                           side='Sell',
                           trader=traders[1],
                           tforce='GFA')
    time.sleep(20)
    CheckMarketData(marketId=newMarketId, state='Continuous')
    trades = GetTradesForMarket(newMarketId)
    assert len(trades) == 0, \
        "There should be no trades for market: {}".format(newMarketId)


# @pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/2671")
# needs checking event bus data once Elias provides permanent fix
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

    newAssetId = await NewAsset(traders[0], traders[1])
    for trader in traders[:4]:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=newAssetId,
                     amount=100000)
    auct_evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_AUCTION]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=80)
    evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_ALL]
    newMarketId = await NewMarket(proposer=traders[1], voter=traders[2],
                                  assetId=newAssetId,
                                  enactTimeOffset=55, state='Passed'
                                  )
    CheckMarketData(marketId=newMarketId, state='OpenAuction')
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=50)
    mprice = int(GetMarkPrice(marketId=newMarketId))
    Limit_Order_Submit(market=newMarketId,
                       size=5,
                       price=mprice * 10000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GFA')
    ord_ref = Limit_Order_Submit(
        market=newMarketId, size=5, side='Sell',
        price=mprice * 10000,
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
                       price=mprice * 10000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GFA')
    Limit_Order_Submit(
        market=newMarketId, size=5, side='Sell',
        price=mprice + 10000,
        trader=traders[1],
        tforce='GFA')
    ord_ref_1 = Limit_Order_Submit(market=newMarketId,
                                   size=4, price=mprice * 3000,
                                   side='Buy',
                                   trader=traders[2],
                                   tforce='GFA',
                                   )
    assert CheckOrderOnStream(market=newMarketId,
                              trader=traders[2],
                              size=4,
                              price=int(mprice) * 3000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GFA',
                              ordtype='Limit') is not None
    assert ord_id is not None
    oref = Limit_Order_Submit(market=newMarketId,
                              size=3, price=int(mprice) * 3000,
                              side='Sell',
                              trader=traders[3],
                              tforce='GFA')
    assert CheckOrderOnStream(market=newMarketId,
                              trader=traders[3],
                              size=3,
                              price=mprice * 3000,
                              status='Active',
                              remaining=3,
                              ordRef=oref,
                              tforce='GFA',
                              ordtype='Limit') is not None
    for trader in traders[:4]:
        accbal = int(GetPartyAccountBal(trader=trader, accType='General',
                                        asset=newAssetId))
        if accbal:
            WithdrawAsset(trader=trader,
                          assetId=newAssetId,
                          amount=accbal)
    # tstrm = await asyncio.get_event_loop(). \
    #     run_in_executor(_executor,
    #                     conftest.trades_subscribe_req,
    #                     pytest.MarketID_Enacted,
    #                     conftest.walletsPubKeys[traders[0]],
    #                     grpc_stub_trd_data)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True

    EBusGetAllEvents(ebus)
    # print(tradeEvents)
    # assert FindTradeInEventBus(
    #     tradeEvents, sOrdId=ord_id, buyer=traders[0],
    #     seller=traders[1],
    #     price=10000, size=2)

    # assert CheckTrade(
    #     tstrm, sOrdId=ord_id, buyer=traders[0],
    #     seller=traders[1],
    #     price=10000, size=2) is True
    #    CheckOrdersAfterAuctionEnd(pytest.MarketID_Enacted)
    # CheckMarketAcctBal(marketId=pytest.MarketID_Enacted,
    #                    acctype='Insurance',
    #                    asset=pytest.AssetID_Enacted,
    #                    balance='1493')
    assert GetInfraAccountBal(pytest.AssetID_Enacted) == '20'
    CheckMarketAcctBal(marketId=pytest.MarketID_Enacted,
                       acctype='Liquidity',
                       asset=pytest.AssetID_Enacted,
                       balance='0')


# @pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/2385")
@pytest.mark.asyncio
async def test_NoCloseOutInOpenAuction(rp_logger, Limit_Order_Submit,
                                       Market_Order_Submit, EBusGetAllEvents,
                                       DepositAsset, grpc_stub_trd_data,
                                       wallet_create_auth,
                                       CheckMarketData, NewMarket):
    """
    Two traders has a Long orders position.
    Other traders trade and the mark price goes below
    traders orders price. Traders will not be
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
    newMarketId = await NewMarket(proposer=traders[1], voter=traders[2],
                                  assetId=pytest.AssetID_Enacted,
                                  enactTimeOffset=70, state='Open')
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
    # Market_Order_Submit(market=newMarketId,
    #                     size=25,
    #                     side='Sell',
    #                     trader=ruser_11,
    #                     tforce='FOK')
    EBusGetAllEvents(ebus)
    # print(allEvents)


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
    evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_TRADE]
    auct_evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_AUCTION]
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, state='Passed',
        enactTimeOffset=80)
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=90)
    marketId_1 = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, state='Passed',
        enactTimeOffset=60)
    auct_ebus_1 = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=70)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=75)
    mprice = int(GetMarkPrice(marketId=marketId))
    oref = Limit_Order_Submit(market=marketId,
                              size=5,
                              price=mprice * 9000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    ord_id_1 = CheckOrderOnStream(market=marketId,
                                  trader=traders[0],
                                  size=5,
                                  price=mprice * 9000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit')

    oref = Limit_Order_Submit(market=marketId_1,
                              size=5,
                              price=mprice * 9000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    ord_id_4 = CheckOrderOnStream(market=marketId_1,
                                  trader=traders[0],
                                  size=5,
                                  price=mprice * 9000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit')
    Limit_Order_Submit(
        market=marketId, size=5, side='Sell',
        price=mprice * 9000,
        trader=traders[1],
        tforce='GFA')
    Limit_Order_Submit(
        market=marketId_1, size=5, side='Sell',
        price=mprice * 9000,
        trader=traders[1],
        tforce='GFA')
    oref = Limit_Order_Submit(market=marketId,
                              size=4,
                              price=mprice * 8000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    CheckOrderOnStream(market=marketId,
                       trader=traders[0],
                       size=4,
                       price=mprice * 8000,
                       status='Active',
                       ordRef=oref,
                       tforce='GFA',
                       ordtype='Limit')
    oref = Limit_Order_Submit(market=marketId_1,
                              size=4,
                              price=mprice * 8000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    CheckOrderOnStream(market=marketId_1,
                       trader=traders[0],
                       size=4,
                       price=mprice * 8000,
                       status='Active',
                       ordRef=oref,
                       tforce='GFA',
                       ordtype='Limit')
    oref_1 = Limit_Order_Submit(
        market=marketId, size=4, side='Sell',
        price=mprice * 8000,
        trader=traders[1],
        tforce='GFA')
    ord_id_2 = CheckOrderOnStream(market=marketId,
                                  trader=traders[1],
                                  size=4,
                                  price=mprice * 8000,
                                  status='Active',
                                  ordRef=oref_1,
                                  tforce='GFA',
                                  ordtype='Limit')
    oref_1 = Limit_Order_Submit(
        market=marketId_1, size=4, side='Sell',
        price=mprice * 8000,
        trader=traders[1],
        tforce='GFA')
    ord_id_5 = CheckOrderOnStream(market=marketId_1,
                                  trader=traders[1],
                                  size=4,
                                  price=mprice * 8000,
                                  status='Active',
                                  ordRef=oref_1,
                                  tforce='GFA',
                                  ordtype='Limit')
    Limit_Order_Submit(market=marketId,
                       size=4, price=int(mprice) * 3000,
                       side='Buy',
                       trader=traders[2],
                       tforce='GFA',
                       )
    Limit_Order_Submit(market=marketId_1,
                       size=4, price=int(mprice) * 3000,
                       side='Buy',
                       trader=traders[2],
                       tforce='GFA',
                       )
    oref = Limit_Order_Submit(market=marketId,
                              size=3,
                              price=mprice * 3000,
                              side='Sell',
                              trader=traders[1],
                              tforce='GFA')
    ord_id_3 = CheckOrderOnStream(market=marketId,
                                  trader=traders[1],
                                  size=3,
                                  price=mprice * 3000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit')
    oref = Limit_Order_Submit(market=marketId_1,
                              size=3,
                              price=mprice * 3000,
                              side='Sell',
                              trader=traders[1],
                              tforce='GFA')
    ord_id_6 = CheckOrderOnStream(market=marketId_1,
                                  trader=traders[1],
                                  size=3,
                                  price=mprice * 3000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit')
    Limit_Order_Submit(
        market=marketId, size=5, side='Sell',
        price=int(mprice) + 10000,
        trader=traders[1],
        tforce='GFA')
    Limit_Order_Submit(
        market=marketId, size=5, side='Buy',
        price=int(mprice) + 15000,
        trader=traders[0],
        tforce='GFA')
    Limit_Order_Submit(
        market=marketId_1, size=5, side='Sell',
        price=int(mprice) + 10000,
        trader=traders[1],
        tforce='GFA')
    Limit_Order_Submit(
        market=marketId_1, size=5, side='Buy',
        price=int(mprice) + 15000,
        trader=traders[0],
        tforce='GFA')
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
        Cancel_Order,
        GetOrdersByParty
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
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, state='Passed',
        enactTimeOffset=40)
    auct_evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_AUCTION]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=32)
    mprice = int(GetMarkPrice(marketId=marketId))
    oref = Limit_Order_Submit(market=marketId,
                              size=5,
                              price=mprice * 9000,
                              side='Buy',
                              trader=ruser,
                              tforce='GFA')
    CheckOrderOnStream(market=marketId,
                       trader=ruser,
                       size=5,
                       price=mprice * 9000,
                       status='Active',
                       ordRef=oref,
                       tforce='GFA',
                       ordtype='Limit')
    Limit_Order_Submit(
        market=marketId, size=5, side='Sell',
        price=mprice * 9000,
        trader=ruser_1,
        tforce='GFA')

    oref = Limit_Order_Submit(market=marketId,
                              size=4,
                              price=mprice * 8000,
                              side='Buy',
                              trader=ruser,
                              tforce='GFA')
    CheckOrderOnStream(market=marketId,
                       trader=ruser,
                       size=4,
                       price=mprice * 8000,
                       status='Active',
                       ordRef=oref,
                       tforce='GFA',
                       ordtype='Limit')
    oref_1 = Limit_Order_Submit(
        market=marketId, size=4, side='Sell',
        price=mprice * 8000,
        trader=ruser_1,
        tforce='GFA')
    CheckOrderOnStream(market=marketId,
                       trader=ruser_1,
                       size=4,
                       price=mprice * 8000,
                       status='Active',
                       ordRef=oref_1,
                       tforce='GFA',
                       ordtype='Limit')
    Limit_Order_Submit(market=marketId,
                       size=4, price=int(mprice) * 3000,
                       side='Buy',
                       trader=ruser,
                       tforce='GFA',
                       )

    oref = Limit_Order_Submit(market=marketId,
                              size=3,
                              price=mprice * 3000,
                              side='Sell',
                              trader=ruser_1,
                              tforce='GFA')
    CheckOrderOnStream(
        market=marketId,
        trader=ruser_1,
        size=3,
        price=mprice * 3000,
        status='Active',
        ordRef=oref,
        tforce='GFA',
        ordtype='Limit')
    Limit_Order_Submit(
        market=marketId, size=5, side='Sell',
        price=int(mprice) + 10000,
        trader=ruser,
        tforce='GFA')
    Limit_Order_Submit(
        market=marketId, size=5, side='Buy',
        price=int(mprice) + 15000,
        trader=ruser,
        tforce='GFA')
    Cancel_Order(market=marketId, trader=ruser)
    Cancel_Order(market=marketId, trader=ruser_1)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    jsons = GetOrdersByParty(ruser)
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i]['status'] == conftest.statusStrD.get(
            'Cancelled')
    jsons = GetOrdersByParty(ruser_1)
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i]['status'] == conftest.statusStrD.get(
            'Cancelled')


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
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, state='Passed',
        enactTimeOffset=30)
    auct_evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_AUCTION]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=22)

    # mprice = int(GetMarkPrice(marketId=marketId))
    # oref = Limit_Order_Submit(market=marketId,
    #                           size=5,
    #                           price=mprice * 9000,
    #                           side='Buy',
    #                           trader=ruser,
    #                           tforce='GFA')
    # CheckOrderOnStream(market=marketId,
    #                    trader=ruser,
    #                    size=5,
    #                    price=mprice * 9000,
    #                    status='Active',
    #                    ordRef=oref,
    #                    tforce='GFA',
    #                    ordtype='Limit')
    # Limit_Order_Submit(
    #     market=marketId, size=5, side='Sell',
    #     price=mprice * 9000,
    #     trader=ruser_1,
    #     tforce='GFA')
    #
    # oref = Limit_Order_Submit(market=marketId,
    #                           size=4,
    #                           price=mprice * 8000,
    #                           side='Buy',
    #                           trader=ruser,
    #                           tforce='GFA')
    # CheckOrderOnStream(market=marketId,
    #                    trader=ruser,
    #                    size=4,
    #                    price=mprice * 8000,
    #                    status='Active',
    #                    ordRef=oref,
    #                    tforce='GFA',
    #                    ordtype='Limit')
    # oref_1 = Limit_Order_Submit(
    #     market=marketId, size=4, side='Sell',
    #     price=mprice * 8000,
    #     trader=ruser_1,
    #     tforce='GFA')
    # CheckOrderOnStream(market=marketId,
    #                    trader=ruser_1,
    #                    size=4,
    #                    price=mprice * 8000,
    #                    status='Active',
    #                    ordRef=oref_1,
    #                    tforce='GFA',
    #                    ordtype='Limit')
    # Limit_Order_Submit(market=marketId,
    #                    size=4, price=int(mprice) * 3000,
    #                    side='Buy',
    #                    trader=ruser,
    #                    tforce='GFA',
    #                    )
    #
    # oref = Limit_Order_Submit(market=marketId,
    #                           size=3,
    #                           price=mprice * 3000,
    #                           side='Sell',
    #                           trader=ruser_1,
    #                           tforce='GFA')
    # CheckOrderOnStream(
    #     market=marketId,
    #     trader=ruser_1,
    #     size=3,
    #     price=mprice * 3000,
    #     status='Active',
    #     ordRef=oref,
    #     tforce='GFA',
    #     ordtype='Limit')
    # GetMarketData(marketId)

    # Limit_Order_Submit(
    #     market=marketId, size=5, side='Sell',
    #     price=mprice + 10000,
    #     trader=ruser,
    #     tforce='GFA')
    # Limit_Order_Submit(
    #     market=marketId, size=5, side='Buy',
    #     price=mprice + 15000,
    #     trader=ruser,
    #     tforce='GFA')
    # GetMarketData(marketId)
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
    # CheckOrderOnStream(market=marketId,
    #                    trader=ruser,
    #                    size=10,
    #                    status='Parked',
    #                    ordRef=oref,
    #                    tforce='GTC',
    #                    ordtype='Limit',
    #                    pegOrdRef='bestOfferPrice',
    #                    pegOrdOff=10)
    # oref =
    # CheckOrderOnStream(market=marketId,
    #                    trader=ruser_1,
    #                    size=10,
    #                    status='Parked',
    #                    ordRef=oref,
    #                    tforce='GTC',
    #                    ordtype='Limit',
    #                    pegOrdRef='bestBidPrice',
    #                    pegOrdOff=-1)
    GetMarketData(marketId)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    assert WaitMarkPriceUpdate(marketId, 1) is True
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
    # Limit_Order_Submit(
    #     market=marketId, size=22, side='Sell',
    #     price=9023,
    #     trader=ruser,
    #     tforce='GTC')
    # Limit_Order_Submit(
    #     market=marketId, size=23, side='Buy',
    #     price=11119,
    #     trader=traders[1],
    #     tforce='GTC')
    # Limit_Order_Submit(
    #     market=marketId, size=34, side='Buy',
    #     price=11513,
    #     trader=traders[0],
    #     tforce='GTC')
    # Limit_Order_Submit(
    #     market=marketId, size=11, side='Sell',
    #     price=10122,
    #     trader=ruser,
    #     tforce='GTC')
    # oref = Pegged_Order_Submit(market=marketId,
    #                            size=10,
    #                            side='Sell',
    #                            trader=ruser,
    #                            tforce='GTC',
    #                            pegRef='midPrice',
    #                            pegOffset=10,
    #                            )
    # CheckOrderOnStream(market=marketId,
    #                            trader=ruser,
    #                            size=10,
    #                            status='Parked',
    #                            ordRef=oref,
    #                            tforce='GTC',
    #                            ordtype='Limit',
    #                            pegOrdRef='midPrice',
    #                            pegOrdOff=10)


@pytest.mark.asyncio
async def test_OpenAuction_AmendAllOrders(
        grpc_stub_trd_data, DepositAsset,
        CheckOrderOnStream, wallet_create_auth,
        Limit_Order_Submit, EBusCheckAuctionEnd,
        GetMarkPrice, NewMarket, GetMarketData,
        Amend_Order, Pegged_Order_Submit,
        GetOrdersByParty
):
    """
    Orders during the Opening Auctions have been
    amended before the uncrossing.
    Trader with the insufficient margin will be
    closed out.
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
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, state='Passed',
        enactTimeOffset=40)
    auct_evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_AUCTION]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=32)
    mprice = int(GetMarkPrice(marketId=marketId))
    oref = Limit_Order_Submit(market=marketId,
                              size=5,
                              price=mprice * 9000,
                              side='Buy',
                              trader=ruser,
                              tforce='GTC')
    ordId = CheckOrderOnStream(market=marketId,
                               trader=ruser,
                               size=5,
                               price=mprice * 9000,
                               status='Active',
                               ordRef=oref,
                               tforce='GTC',
                               ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=marketId,
                trader=ruser,
                orderId=ordId,
                sizeDelta=1000,
                timeInForce='GTC'
                )
    oref = Limit_Order_Submit(
        market=marketId, size=5, side='Sell',
        price=mprice * 9000,
        trader=ruser_1,
        tforce='GFA')
    ordId = CheckOrderOnStream(market=marketId,
                               trader=ruser_1,
                               size=5,
                               price=mprice * 9000,
                               status='Active',
                               ordRef=oref,
                               tforce='GFA',
                               ordtype='Limit')
    Amend_Order(market=marketId,
                trader=ruser_1,
                orderId=ordId,
                sizeDelta=2000
                )

    oref = Limit_Order_Submit(market=marketId,
                              size=4,
                              price=mprice * 8000,
                              side='Buy',
                              trader=ruser,
                              tforce='GFA')
    ordId = CheckOrderOnStream(market=marketId,
                               trader=ruser,
                               size=4,
                               price=mprice * 8000,
                               status='Active',
                               ordRef=oref,
                               tforce='GFA',
                               ordtype='Limit')
    Amend_Order(market=marketId,
                trader=ruser,
                orderId=ordId,
                sizeDelta=1000
                )
    oref_1 = Limit_Order_Submit(
        market=marketId, size=4, side='Sell',
        price=mprice * 8000,
        trader=ruser_1,
        tforce='GFA')
    ordId = CheckOrderOnStream(market=marketId,
                               trader=ruser_1,
                               size=4,
                               price=mprice * 8000,
                               status='Active',
                               ordRef=oref_1,
                               tforce='GFA',
                               ordtype='Limit')
    Amend_Order(market=marketId,
                trader=ruser_1,
                orderId=ordId,
                sizeDelta=2000
                )
    Limit_Order_Submit(market=marketId,
                       size=4, price=int(mprice) * 3000,
                       side='Buy',
                       trader=ruser,
                       tforce='GFA',
                       )
    oref = Pegged_Order_Submit(market=marketId,
                               size=20,
                               side='Buy',
                               trader=ruser_1,
                               tforce='GTC',
                               pegRef='midPrice',
                               pegOffset=-200,
                               )
    ord_id = CheckOrderOnStream(market=marketId,
                                trader=ruser_1,
                                size=20,
                                price=0, status='Parked',
                                ordRef=oref,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=marketId,
                trader=ruser_1,
                orderId=ord_id,
                sizeDelta=5,
                pegRef='Unspecified',
                pegOff=-300
                )
    oref = Limit_Order_Submit(market=marketId,
                              size=3,
                              price=mprice * 3000,
                              side='Sell',
                              trader=ruser_1,
                              tforce='GFA')
    CheckOrderOnStream(
        market=marketId,
        trader=ruser_1,
        size=3,
        price=mprice * 3000,
        status='Active',
        ordRef=oref,
        tforce='GFA',
        ordtype='Limit')
    Limit_Order_Submit(
        market=marketId, size=5, side='Sell',
        price=int(mprice) + 10000,
        trader=ruser,
        tforce='GFA')
    Limit_Order_Submit(
        market=marketId, size=5, side='Buy',
        price=int(mprice) + 15000,
        trader=ruser,
        tforce='GFA')
    GetMarketData(marketId)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True


@pytest.mark.asyncio
async def test_NoFundsPeggedOrdersAuction(
        grpc_stub_trd_data, CheckTrade,
        CheckOrderOnStream, wallet_create_auth,
        Pegged_Order_Submit, DepositAsset, FindTradeInEventBus,
        NewMarket, CheckMarketData, EBusGetAllEvents,
        GetMarkPrice, NewAsset, EBusCheckAuctionEnd,
        CheckMarketAcctBal, WithdrawAsset,
        GetInfraAccountBal, Limit_Order_Submit, GetPartyAccountBal,
        CheckOrdersAfterAuctionEnd):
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
    auct_evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_AUCTION]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=45)
    # evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_ALL]
    newMarketId = await NewMarket(proposer=traders[1], voter=traders[2],
                                  assetId=newAssetId, state='Passed',
                                  enactTimeOffset=35)
    CheckMarketData(marketId=newMarketId, state='OpenAuction')
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=30)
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
        # Pegged_Order_Submit(market=newMarketId,
        #                     size=i,
        #                     side='Buy',
        #                     trader=users[0],
        #                     tforce='GTC',
        #                     pegRef='midPrice',
        #                     pegOffset=-(5 * i),
        #                     )
    assert EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True
    # Pegged_Order_Submit(market=newMarketId,
    #                     size=10,
    #                     side='Buy',
    #                     trader=traders[2],
    #                     tforce='GTC',
    #                     pegRef='bestBidPrice',
    #                     pegOffset=-150,
    #                     )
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

    # EBusGetAllEvents(ebus)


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

    infrabal = GetInfraAccountBal(pytest.AssetID_Enacted)
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, state='Open',
        enactTimeOffset=40)
    mprice = int(GetMarkPrice(marketId=marketId))
    for i in range(5):
        oref = Limit_Order_Submit(market=marketId,
                                  size=3 + i,
                                  price=(i + 1) * mprice * 5000,
                                  side='Buy',
                                  trader=traders[i],
                                  tforce='GFA')
        assert CheckOrderOnStream(market=marketId,
                                  trader=traders[i],
                                  size=3 + i,
                                  price=(i + 1) * mprice * 5000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit') is not None
    for i in range(4, -1, -1):
        oref = Limit_Order_Submit(market=marketId,
                                  size=3 + i,
                                  price=(i + 1) * mprice * 1000,
                                  side='Sell',
                                  trader=traders[i],
                                  tforce='GFA')
        assert CheckOrderOnStream(market=marketId,
                                  trader=traders[i],
                                  size=3 + i,
                                  price=(i + 1) * mprice * 1000,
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


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/2772")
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
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, state='Passed',
        enactTimeOffset=40)
    auct_evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_AUCTION]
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
    GetMarketData(marketId)
    assert EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    assert WaitMarkPriceUpdate(marketId, 1) is True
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

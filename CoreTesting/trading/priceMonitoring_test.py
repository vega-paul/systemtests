import pytest
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from CoreTesting import conftest
from proto.api import trading as trd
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
        EBusMarketAccounts, NewAsset, Limit_Order_Submit,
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
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=100000000)
    pytest.MarketID_Enacted = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0, openAuctDur=10,
        horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8])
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
    time.sleep(11)
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')
    # # to be removed once #2664 fixed
    # Limit_Order_Submit(market=pytest.MarketID_Enacted,
    #                    size=1,
    #                    price=100000,
    #                    side='Buy',
    #                    trader=traders[0],
    #                    tforce='GTC')
    # Limit_Order_Submit(
    #     market=pytest.MarketID_Enacted, size=1, side='Sell',
    #     price=100000,
    #     trader=traders[1],
    #     tforce='GTC')


@pytest.mark.asyncio
async def test_TriggerBreachNonPersistentOrder(
        grpc_stub_trd_data,
        CheckOrderOnStream,
        Limit_Order_Submit, Cancel_Order,
        NewMarket, GetMarkPrice, EBusCheckAuctionEnd,
        CheckMarketData, EBusMarketAccounts, EBusGetAllEvents,
        WaitMarkPriceUpdate
):
    """
    Auction is extended as the trigger has been hit.
    """
    time.sleep(1)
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
    auct_evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_AUCTION]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=2)
    allevts = EBusGetAllEvents(auct_ebus)
    a = [x for x in allevts if hasattr(x, 'auction') and
         x.auction.marketID == pytest.MarketID_Enacted
         and x.auction.trigger == conftest.auctionTriggerDict.get('Price')]
    assert len(a) > 0
    time.sleep(4)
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


@pytest.mark.asyncio
async def test_TriggerBreachPersistentOrder(
        grpc_stub_trd_data,
        CheckOrderOnStream, EBusCheckAuctionEnd,
        Limit_Order_Submit, Cancel_Order,
        NewMarket, GetMarkPrice, EBusGetAllEvents,
        CheckMarketData,
        WaitMarkPriceUpdate,
):
    """
    Auction is extended as the new trigger has been hit.
    """

    auct_evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_AUCTION,
                           events.BusEventType.BUS_EVENT_TYPE_MARKET_DATA]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList,
        marketId=pytest.MarketID_Enacted,
    )
    assert EBusCheckAuctionEnd(auct_ebus,
                               marketId=pytest.MarketID_Enacted) is True
    assert WaitMarkPriceUpdate(pytest.MarketID_Enacted, 100291) is True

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


# @pytest.mark.skip
@pytest.mark.asyncio
async def test_TriggerWithMarketOrder(
        grpc_stub_trd_data,
        CheckOrderOnStream, EBusCheckAuctionEnd,
        Limit_Order_Submit, Cancel_Order,
        NewMarket, GetMarkPrice, EBusGetAllEvents,
        CheckMarketData, EBusMarketAccounts,
        GetFeeFactorForMarket, Market_Order_Submit
):
    """
    Auction is extended as the new trigger has been hit
    using Market Order.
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
    auct_evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_AUCTION]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList)
    assert EBusCheckAuctionEnd(auct_ebus,
                               marketId=pytest.MarketID_Enacted) is True
    time.sleep(2)


@pytest.mark.asyncio
async def test_TriggerWithLowerBounds(
        grpc_stub_trd_data,
        CheckOrderOnStream, EBusCheckAuctionEnd,
        Limit_Order_Submit, Cancel_Order, WaitMarkPriceUpdate,
        NewMarket, GetMarkPrice, EBusGetAllEvents,
        CheckMarketData, EBusMarketAccounts,
        GetFeeFactorForMarket, Market_Order_Submit
):
    """
    Auction is extended as the new trigger has been hit
    using Market Order.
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
        price=100213,
        trader=traders[1],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=100213,
        trader=traders[0],
        tforce='GTC')
    auct_evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_AUCTION]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList)
    assert EBusCheckAuctionEnd(auct_ebus,
                               marketId=pytest.MarketID_Enacted) is True
    assert WaitMarkPriceUpdate(pytest.MarketID_Enacted, 100213) is True
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')


@pytest.mark.asyncio
async def test_TriggerWithGFN(
        grpc_stub_trd_data, Pegged_Order_Submit,
        CheckOrderOnStream, EBusCheckAuctionEnd,
        Limit_Order_Submit, WaitMarkPriceUpdate,
        GetMarkPrice, EBusGetAllEvents,
        CheckMarketData,
):
    """
    Auction is extended as the new trigger has been hit
    using GFN Order.
    """
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=100507,
        trader=traders[1],
        tforce='GFN')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=100507,
        trader=traders[0],
        tforce='GTC')
    auct_evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_AUCTION]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=4)
    allevts = EBusGetAllEvents(auct_ebus)
    print(allevts)
    a = [x for x in allevts if hasattr(x, 'auction') and
         x.auction.marketID == pytest.MarketID_Enacted
         and x.auction.trigger == conftest.auctionTriggerDict.get('Price')]
    assert len(a) > 0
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
    assert WaitMarkPriceUpdate(pytest.MarketID_Enacted, 100031) is True
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')


@pytest.mark.asyncio
async def test_TriggerWithPeggedBestBid(
        grpc_stub_trd_data, Pegged_Order_Submit,
        CheckOrderOnStream, EBusCheckAuctionEnd,
        Limit_Order_Submit, WaitMarkPriceUpdate,
        GetMarkPrice, EBusGetAllEvents,
        CheckMarketData,
):
    """
    Auction is extended as the new trigger has been hit
    using Best Bid Pegged Order.
    """

    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=100707,
        trader=traders[1],
        tforce='GTC')
    Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                        size=1,
                        side='Buy',
                        trader=traders[1],
                        tforce='GTC',
                        pegRef='bestBidPrice',
                        pegOffset=-1000,
                        )
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=100507,
        trader=traders[0],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=2, side='Sell',
        price=99457,
        trader=traders[2],
        tforce='GTC')
    auct_evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_AUCTION]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=4)
    allevts = EBusGetAllEvents(auct_ebus)
    print(allevts)
    a = [x for x in allevts if hasattr(x, 'auction') and
         x.auction.marketID == pytest.MarketID_Enacted
         and x.auction.trigger == conftest.auctionTriggerDict.get('Price')]
    assert len(a) > 0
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
    assert WaitMarkPriceUpdate(pytest.MarketID_Enacted, 99475) is True
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/2709")
@pytest.mark.asyncio
async def test_TriggerWithPeggedBestOffer(
        grpc_stub_trd_data, Pegged_Order_Submit,
        CheckOrderOnStream, EBusCheckAuctionEnd,
        Limit_Order_Submit, WaitMarkPriceUpdate,
        GetMarkPrice, EBusGetAllEvents,
        CheckMarketData,
):
    """
    Auction is extended as the new trigger has been hit
    using Best Offer Pegged Order.
    """
    Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                        size=3,
                        side='Sell',
                        trader=traders[1],
                        tforce='GTC',
                        pegRef='bestOfferPrice',
                        pegOffset=1000,
                        )
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=99707,
        trader=traders[1],
        tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=2, side='Buy',
        price=101000,
        trader=traders[3],
        tforce='GTC')
    auct_evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_AUCTION]
    auct_ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=4)
    allevts = EBusGetAllEvents(auct_ebus)
    # print(allevts)
    a = [x for x in allevts if hasattr(x, 'auction') and
         x.auction.marketID == pytest.MarketID_Enacted
         and x.auction.trigger == conftest.auctionTriggerDict.get('Price')]
    assert len(a) > 0
    time.sleep(15)
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')


# @pytest.mark.skip
# @pytest.mark.asyncio
# async def test_2688(
#         rp_logger, NewMarket,
#         DepositAsset, grpc_stub_trd_data,
#         NewAsset, Limit_Order_Submit,
#         wallet_create_auth, CheckOrderOnStream,
#         CheckMarketData, EBusGetAllEvents
#
# ):
#     assetId = await NewAsset(traders[0], traders[1])
#     for trader in traders:
#         pubKey = wallet_create_auth(trader, conftest.good_pass)
#         DepositAsset(partyId=trader,
#                      pubKey=pubKey,
#                      assetId=assetId,
#                      amount=100000000)
#     newMarketId = await NewMarket(
#         proposer=traders[1], voter=traders[2],
#         assetId=assetId, sgm=0.8, ravp=0.01, openAuctDur=1,
#         horizon=[43200], probability=[0.9999999], auctExt=[15])
#     time.sleep(2)
#     CheckMarketData(marketId=newMarketId, state='Continuous')
#     Limit_Order_Submit(market=newMarketId,
#                        size=1,
#                        price=5670000,
#                        side='Sell',
#                        trader=traders[0],
#                        tforce='GTC')
#     Limit_Order_Submit(
#         market=newMarketId, size=1, side='Buy',
#         price=5670000,
#         trader=traders[1],
#         tforce='FOK')
#     Limit_Order_Submit(market=newMarketId,
#                        size=1,
#                        price=4850000,
#                        side='Sell',
#                        trader=traders[0],
#                        tforce='GTC')
#     Limit_Order_Submit(
#         market=newMarketId, size=1, side='Buy',
#         price=4850000,
#         trader=traders[1],
#         tforce='GTC')
#     Limit_Order_Submit(market=newMarketId,
#                        size=1,
#                        price=6630000,
#                        side='Sell',
#                        trader=traders[0],
#                        tforce='GTC')
#     Limit_Order_Submit(
#         market=newMarketId, size=1, side='Buy',
#         price=6630000,
#         trader=traders[1],
#         tforce='GTC')
#     Limit_Order_Submit(market=newMarketId,
#                        size=1,
#                        price=6640000,
#                        side='Sell',
#                        trader=traders[0],
#                        tforce='GTC')
#     Limit_Order_Submit(
#         market=newMarketId, size=1, side='Buy',
#         price=6640000,
#         trader=traders[1],
#         tforce='FOK')
#     auct_evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_AUCTION]
#     auct_ebus = await conftest.events_bus_sub(
#         grpc_stub_trd_data, auct_evtBusTypeList, tmout=4)
#     allevts = EBusGetAllEvents(auct_ebus)
#     print(allevts)
#     a = [x for x in allevts if hasattr(x, 'auction') and
#          x.auction.marketID == newMarketId
#          and x.auction.trigger == conftest.auctionTriggerDict.get('Price')]
#     # print(a)
#     assert len(a) > 0

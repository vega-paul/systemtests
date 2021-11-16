import binascii
import json
import os
import pytest
import time
import asyncio
import logging
from google.protobuf.json_format import MessageToJson
from concurrent.futures import ThreadPoolExecutor

from CoreTesting import conftest
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd

LOGGER = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(20)

tradersBTCBal = {}


def pytest_configure(context):
    context["AssetID_Enacted"] = (None,)
    context["MrktID_Enacted"] = (None,)
    context["MrktID_1_Enacted"] = (None,)
    pytest.ProposalID_Enacted = None


@pytest.fixture(scope="module")
def event_loop():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield loop
    loop.close()


@pytest.fixture(scope="module", autouse=True)
@pytest.mark.asyncio
async def createWallets_topUpAccounts(

    grpc_stub_trd_data,
    grpc_stub_trd,
    EndLiqMonAuct,
    wallet_create_auth,
    NewAsset,
    NewMarket,
    DepositAsset,
    CheckMarketData,
    NewBuiltInAsset_Proposal_Chain_Submission,
    SubmitVoteForProposal,
    EndAuction,
    FindProposalVoteOnStream,
    EndOpenAuction,
    NewMarket_Proposal_Chain_Submission,
    CheckFinalProposalState,
    Limit_Order_Submit,
        context
):

    liqProvDict = dict()
    liqProvDict["provider"] = context["traders"][0]
    liqProvDict["commitment"] = 2400000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", -10],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", 10],
    ]
    # Enacted Market
    context["MrktID_Enacted"] = await NewMarket(
        proposer=context["stake_holders"][0],
        voter=context["stake_holders"][1],
        assetId=context["AssetID_Enacted"],
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    EndOpenAuction(context["MrktID_Enacted"])
    EndAuction(context["MrktID_Enacted"])
    # Enacted Market 1
    context["MrktID_1_Enacted"] = await NewMarket(
        proposer=context["stake_holders"][0],
        voter=context["stake_holders"][1],
        assetId=context["AssetID_Enacted"],
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    EndOpenAuction(context["MrktID_1_Enacted"])
    EndAuction(context["MrktID_1_Enacted"])
    context["walletsPubKeys"][context["traders"][6]] = binascii.hexlify(os.urandom(32)).decode(
        "utf-8"
    )


@pytest.mark.parametrize(
    "order_param",
    [
        ("Sell", 0, "IOC"),
        ("Buy", 1, "FOK"),
    ],
    indirect=True,
)
def test_CancelOrderWashedTrade(
    CheckOrderOnStream, Market_Order_Submit, Cancel_Order, Get_Order_ById, order_param, context
):
    """
    User Submits a order that doesn't get matched due to Wash Trade.
    Order is Stopped and party is unable to Cancel Stopped order.
    """
    ord_ref = Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=1,
        side=order_param[0],
        trader=context["traders"][order_param[1]],
        tforce=order_param[2],
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][order_param[1]],
        side=order_param[0],
        ordRef=ord_ref,
        size=1,
        status="Stopped",
        tforce=order_param[2],
        reason="SelfTrading",
        ordtype="Market",
    )
    time.sleep(2)
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][order_param[1]], orderId=ordId)
    response = Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Stopped"]["Name"]


@pytest.mark.parametrize(
    "order_param",
    ([28, "Buy", 2, "GTC", "bestBidPrice", -100, "bestStaticBidPrice"],),
    indirect=True,
)
@pytest.mark.asyncio
async def test_CancelFullyFilledPeggedOrder(

    grpc_stub_trd_data,
    CheckOrderOnStream,
    Limit_Order_Submit,
    Pegged_Order_Submit,
    AssertMarkPrice,
    EndLiqMonAuct,
    GetMarketData,
    order_param,
    Cancel_Order,
    Get_Order_ById,
        context,
):
    """
    Pegged Orders are FullyFilled with normal orders.
    Attempt to cancel Pegged Orders fails.
    """
    LOGGER.info("Step1. Submit Limit order that PartiallyFills with Pegged")
    expireAt = None
    if order_param[4] == "GTT":
        expireAt = 60
    ref = GetMarketData(context["MrktID_Enacted"], marketData=order_param[6])
    print(ref)
    if ref < 1000:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            Limit_Order_Submit(
                market=context["MrktID_Enacted"],
                size=10,
                price=1100,
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
        # Limit_Order_Submit(market=context["MrktID_Enacted"],
        #                    size=1,
        #                    price=6000 - order_param[5],
        #                    side='Sell',
        #                    trader=context["traders"][2],
        #                    tforce='GTC',
        #                    )
        time.sleep(2)
    EndLiqMonAuct(context["MrktID_Enacted"])
    oref = Pegged_Order_Submit(
        market=context["MrktID_Enacted"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
        pegOrdRef=order_param[4],
        pegOrdOff=order_param[5],
    )
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=10,
        price=900,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTC",
    )
    oref = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=48,
        price=800,
        side="Sell",
        trader=context["traders"][3],
        tforce="GTC",
    )

    time.sleep(2)
    assert (
        CheckOrderOnStream(
            market=context["MrktID_Enacted"],
            trader=context["traders"][3],
            size=48,
            side="Sell",
            price=800,
            status="Filled",
            ordRef=oref,
            tforce="GTC",
            ordtype="Limit",
        )
        is not None
    )
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][order_param[2]], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Filled"]["Name"]


def test_CancelPartiallyFilledGTTOrder(
    CheckOrderOnStream, Limit_Order_Submit, Cancel_Order, EndLiqMonAuct, context
):
    """
    User Submits a GTT order.
    Order is Partially Filled by another order.
    User successfully cancels the order.
    """
    ord_ref = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=10,
        price=10000,
        side="Buy",
        trader=context["traders"][3],
        tforce="GTT",
        expireInSecs=120,
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][3],
        size=10,
        price=10000,
        status="Active",
        ordRef=ord_ref,
        tforce="GTT",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=5,
        price=10000,
        side="Sell",
        trader=context["traders"][4],
        tforce="GTT",
        expireInSecs=120,
    )
    CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][3],
        size=10,
        price=10000,
        status="Active",
        remaining=5,
        ordRef=ord_ref,
        tforce="GTT",
        ordtype="Limit",
    )
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][3], orderId=ordId)
    CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][3],
        size=10,
        price=10000,
        status="Cancelled",
        remaining=5,
        ordRef=ord_ref,
        tforce="GTT",
        ordtype="Limit",
    )


def test_CancelPartiallyFilledIOCOrder(
    CheckOrderOnStream,
    Limit_Order_Submit,
    Market_Order_Submit,
    Cancel_Order,
    Get_Order_ById,
    EndLiqMonAuct,
        context,
):
    """
    User Submits IOC order that is PartiallyFilled.
    User attempts to Cancel IOC order and it fails.
    """
    EndLiqMonAuct(context["MrktID_Enacted"])
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=5,
        price=41,
        side="Sell",
        trader=context["traders"][2],
        tforce="GTC",
    )

    ord_ref = Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=7,
        side="Buy",
        trader=context["traders"][3],
        tforce="IOC",
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][3],
        ordRef=ord_ref,
        size=7,
        status="PartiallyFilled",
        tforce="IOC",
        ordtype="Market",
    )
    time.sleep(2)
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][3], orderId=ordId)
    time.sleep(1)
    response = Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["PartiallyFilled"]["Name"]


def test_CancelPartiallyFilledGFNOrder(

    CheckOrderOnStream,
    Limit_Order_Submit,
    Cancel_Order,
    AssertMarkPrice,
    EndLiqMonAuct,
    GetMarkPrice,
    Market_Order_Submit,
        context
):
    """
    User submits a GFN order.
    Order is PartiallyFilled with another order and then
    Cancelled.
    """
    EndLiqMonAuct(context["MrktID_Enacted"])
    LOGGER.info("Step1. Submit Limit Order of type GFN")
    ord_ref = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=5,
        price=11500,
        side="Buy",
        trader=context["traders"][1],
        tforce="GFN",
    )
    LOGGER.info("Step2. Check order received on stream")
    assert (
        CheckOrderOnStream(
            market=context["MrktID_Enacted"],
            trader=context["traders"][1],
            size=5,
            price=11500,
            status="Active",
            ordRef=ord_ref,
            tforce="GFN",
            ordtype="Limit",
        )
        is not None
    )

    ord_ref = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=25,
        price=11000,
        side="Sell",
        trader=context["traders"][2],
        tforce="GFN",
    )
    LOGGER.info("Step3. Check order received on stream")
    ord_id = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][2],
        size=25,
        price=11000,
        remaining=20,
        status="Active",
        ordRef=ord_ref,
        tforce="GFN",
        ordtype="Limit",
    )
    LOGGER.info("Step4. Cancel the order")
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][2], orderId=ord_id)
    LOGGER.info("Step5. Check order is cancelled")
    CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][2],
        size=25,
        status="Cancelled",
        remaining=20,
        ordRef=ord_ref,
        tforce="GFN",
        ordtype="Limit",
    )
    LOGGER.info("Step4. Check markPrice has changed")
    AssertMarkPrice(context["MrktID_Enacted"], "11500")
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=5,
        price=11000,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
    )
    Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=5,
        # price=11001,
        side="Sell",
        trader=context["traders"][2],
        tforce="FOK",
    )


@pytest.mark.parametrize(
    "order_param",
    ([2, "Sell", 0, "GTC", "bestOfferPrice", 3000, "bestStaticOfferPrice"],),
    indirect=True,
)
def test_ParkActivePeggedRefCancelled(
    Pegged_Order_Submit,
    Verify_Order,
    Get_Order_ById,
    CheckOrderOnStream,
    order_param,
    GetMarketData,
    EndLiqMonAuct,
    Limit_Order_Submit,
    Cancel_Order,
        context
):
    """
    Check Active Pegged orders gets Parked when reference
    order is Cancelled.
    """
    # Limit_Order_Submit(market=context["MrktID_Enacted"],
    #                    size=25,
    #                    price=11000 + order_param[5],
    #                    side='Buy',
    #                    trader=context["traders"][1],
    #                    tforce='GTC',
    #                    )
    oref = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=3,
        price=199000,
        side="Sell",
        trader=order_param[context["traders"][2]],
        tforce="GTT",
        expireInSecs=60,
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=order_param[context["traders"][2]],
        size=3,
        side="Sell",
        status="Active",
        ordRef=oref,
        tforce="GTT",
        ordtype="Limit",
    )
    expectedPrice = 199000 + order_param[5]
    #
    oref = Pegged_Order_Submit(
        market=context["MrktID_Enacted"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
    )
    ordId_1 = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        side=order_param[1],
        price=expectedPrice,
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )

    time.sleep(3)
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][2], orderId=ordId)
    time.sleep(3)
    order = Get_Order_ById(ordId_1)
    Verify_Order(
        order,
        marketId=context["MrktID_Enacted"],
        partyId=order_param[2],
        size=order_param[0],
        side=order_param[1],
        price=203000,
        status="Active",
        tif=order_param[3],
        kind="Limit",
    )
    EndLiqMonAuct(context["MrktID_Enacted"])
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=25,
        price=14000,
        side="Sell",
        trader=context["traders"][2],
        tforce="GTT",
        expireInSecs=60,
    )
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][order_param[2]], orderId=ordId_1)
    time.sleep(3)


def test_CancelGTCOrder(Limit_Order_Submit, CheckOrderOnStream, Cancel_Order, context):
    """
    User Submits a GTC order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    """
    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=context["traders"][5],
        tforce="GTC",
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][5],
        size=19,
        price=25,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][5], orderId=ordId)
    assert (
        CheckOrderOnStream(
            market=context["MrktID_Enacted"],
            trader=context["traders"][5],
            size=19,
            price=25,
            status="Cancelled",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
        )
        == ordId
    )


def test_CancelGTTOrder(
    CheckOrderOnStream, Limit_Order_Submit, Cancel_Order, EndLiqMonAuct, context
):
    """
    User Submits a GTT order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    """
    EndLiqMonAuct(context["MrktID_Enacted"])
    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=10,
        price=400000,
        side="Sell",
        trader=context["traders"][5],
        tforce="GTT",
        expireInSecs=120,
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][5],
        size=10,
        price=400000,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    time.sleep(2)
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][5], orderId=ordId)
    assert (
        CheckOrderOnStream(
            market=context["MrktID_Enacted"],
            trader=context["traders"][5],
            size=10,
            price=400000,
            status="Cancelled",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
        )
        == ordId
    )


def test_CancelCancelledOrder(
    CheckOrderOnStream,
    Limit_Order_Submit,
    Cancel_Order,
    Get_Order_ById,
        context
):
    """
    User Submits a GTT order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    User Cancels the order for the second time.
    """
    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=10,
        price=400000,
        side="Sell",
        trader=context["traders"][5],
        tforce="GTT",
        expireInSecs=120,
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][5],
        size=10,
        price=400000,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    time.sleep(2)
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][5], orderId=ordId)
    assert (
        CheckOrderOnStream(
            market=context["MrktID_Enacted"],
            trader=context["traders"][5],
            size=10,
            price=400000,
            status="Cancelled",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
        )
        == ordId
    )
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][5], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Cancelled"]["Name"]


def test_CancelPartiallyFilledGTCOrder(
    Limit_Order_Submit,
    CheckOrderOnStream,
    Cancel_Order,
    Market_Order_Submit,
        context
):
    """
    User Submits a GTC order.
    Order is PartiallyFilled by another order.
    User successfully cancels GTC order.
    """
    ord_ref = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=30,
        price=25,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=20,
        side="Sell",
        trader=context["traders"][1],
        tforce="IOC",
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][0],
        size=30,
        price=25,
        status="Active",
        ordRef=ord_ref,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][0], orderId=ordId)
    assert (
        CheckOrderOnStream(
            market=context["MrktID_Enacted"],
            trader=context["traders"][0],
            size=30,
            price=25,
            status="Cancelled",
            ordRef=ord_ref,
            tforce="GTC",
            ordtype="Limit",
        )
        == ordId
    )
    # time.sleep(2)
    # response = Get_Order_ById(ordId)
    # assert response.get('status') == conftest.statusDict['Cancelled']


def test_CancelFilledGTCOrder(
    CheckOrderOnStream, Limit_Order_Submit, Cancel_Order, EndLiqMonAuct, Get_Order_ById, context
):
    """
    User Submits a GTC order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    EndLiqMonAuct(context["MrktID_Enacted"])
    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=10,
        price=40,
        side="Buy",
        trader=context["traders"][3],
        tforce="GTC",
    )
    assert (
        CheckOrderOnStream(
            market=context["MrktID_Enacted"],
            trader=context["traders"][3],
            size=10,
            price=40,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
        )
        is not None
    )
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=21,
        price=40,
        side="Sell",
        trader=context["traders"][4],
        tforce="GTC",
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][3],
        size=10,
        price=40,
        status="Filled",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][3], orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Filled"]["Name"]


def test_CancelFilledGTTOrder(
    CheckOrderOnStream, Limit_Order_Submit, Cancel_Order, Get_Order_ById, context
):
    """
    User Submits a GTT order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=41,
        price=25,
        side="Buy",
        trader=context["traders"][3],
        tforce="GTT",
        expireInSecs=120,
    )
    assert (
        CheckOrderOnStream(
            market=context["MrktID_Enacted"],
            trader=context["traders"][3],
            size=41,
            price=25,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
        )
        is not None
    )
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=41,
        price=25,
        side="Sell",
        trader=context["traders"][4],
        tforce="GTT",
        expireInSecs=120,
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][3],
        size=41,
        price=25,
        status="Filled",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][3], orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Filled"]["Name"]


def test_CancelFilledIOC(
    CheckOrderOnStream,
    Limit_Order_Submit,
    Market_Order_Submit,
    Cancel_Order,
    Get_Order_ById,
        context
):
    """
    User Submits an IOC order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=5,
        price=41,
        side="Sell",
        trader=context["traders"][2],
        tforce="GTC",
    )

    ord_ref = Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=5,
        side="Buy",
        trader=context["traders"][3],
        tforce="IOC",
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][3],
        ordRef=ord_ref,
        size=5,
        status="Filled",
        tforce="IOC",
        ordtype="Market",
    )
    assert isinstance(ordId, str)
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][3], orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Filled"]["Name"]


def test_CancelFilledFOKOrder(
    Market_Order_Submit,
    Limit_Order_Submit,
    CheckOrderOnStream,
    EndLiqMonAuct,
    Cancel_Order,
    Get_Order_ById,
        context
):
    """
    User Submits a FOK order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    EndLiqMonAuct(context["MrktID_Enacted"])
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=50,
        price=42,
        side="Buy",
        trader=context["traders"][3],
        tforce="GTC",
    )
    ord_ref = Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=15,
        side="Sell",
        trader=context["traders"][4],
        tforce="FOK",
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][4],
        ordRef=ord_ref,
        size=15,
        status="Filled",
        tforce="FOK",
        ordtype="Market",
    )
    assert isinstance(ordId, str)
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][4], orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Filled"]["Name"]


def test_CancelExpiredGTTOrder(
    CheckOrderOnStream, Limit_Order_Submit, Cancel_Order, Get_Order_ById, context
):
    """
    User Submits a GTT order that expires.
    User is unable to Cancel Expired order.
    """
    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=300,
        price=40,
        side="Sell",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=5,
    )
    assert (
        CheckOrderOnStream(
            market=context["MrktID_Enacted"],
            trader=context["traders"][0],
            size=300,
            price=40,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
        )
        is not None
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][0],
        size=300,
        price=40,
        status="Expired",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
    )
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][0], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Expired"]["Name"]


def test_CancelInvalidOrderId(Cancel_Order, Get_Order_ById, context):
    """
    User is unable to Cancel order with Invalid Id.
    """
    Cancel_Order(
        market=context["MrktID_Enacted"],
        trader=context["traders"][4],
        orderId="V1234001877-0000000118",
    )
    time.sleep(3)
    response = Get_Order_ById("V1234001877-0000000118")
    assert "order not found" in str(response)


@pytest.mark.asyncio
async def test_CancelAllParamsInvalid(Cancel_Order, Get_Order_ById, context):
    """
    User is unable to Cancel order with Invalid Id and Party Id.
    """
    print(context["traders"][6])
    Cancel_Order(
        market=await conftest.stringRand(10),
        trader=context["traders"][6],
        orderId="V1234001877-0000000118",
    )
    time.sleep(3)
    response = Get_Order_ById("V1234001877-0000000118")
    assert "order not found" in str(response)


def test_CancelIncorrectMarketId(
    Limit_Order_Submit, CheckOrderOnStream, Cancel_Order, Get_Order_ById, context
):
    """
    User is unable to Cancel order using wrong Market ID.
    """
    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][0],
        size=19,
        price=25,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    Cancel_Order(market=context["MrktID_1_Enacted"], trader=context["traders"][0], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Active"]["Name"]


def test_CancelIncorrectPartyId(
    Limit_Order_Submit, CheckOrderOnStream, Cancel_Order, Get_Order_ById, context
):
    """
    User is unable to Cancel order using different Party ID.
    """
    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][0],
        size=19,
        price=25,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][1], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Active"]["Name"]


@pytest.mark.skip
def test_CheckPositionsAccountsForCancelledOrders(grpc_stub_trd_data, context):
    """
    Checks that the positions and
    """
    request = trd.PositionsByPartyRequest(party_id=context["walletsPubKeys"][context["traders"][5]])
    response = grpc_stub_trd_data.PositionsByParty(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    # print(jsons)
    assert abs(int(jsons["positions"][0]["openVolume"])) == 0
    assert abs(int(jsons["positions"][0]["unrealisedPnl"])) == 0
    assert abs(int(jsons["positions"][0]["realisedPnl"])) == 0
    assert int(jsons["positions"][0]["averageEntryPrice"]) == 0
    request = trd.PartyAccountsRequest(party_id=context["walletsPubKeys"][context["traders"][5]])
    response = grpc_stub_trd_data.PartyAccounts(request)
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        i = 0
        # print(jsons['accounts'])
        for i in range(0, len(jsons["accounts"])):
            if "type" in jsons["accounts"][i]:
                if jsons["accounts"][i]["type"] == "GENERAL" and (
                    jsons["accounts"][i]["asset"] == context["AssetID_Enacted"]
                ):
                    assert tradersBTCBal[context["traders"][5]] == int(
                        jsons["accounts"][i]["balance"]
                    )
                elif jsons["accounts"][i]["type"] == "MARGIN":
                    assert 0 == int(
                        jsons["accounts"][i]["balance"]
                    ), "Margin not set to 0"
    else:
        assert False


def test_CancelNoMarketId(
    Limit_Order_Submit, CheckOrderOnStream, Exception_Order_Cancellation, context
):
    """
    Unable to Cancel order if Market ID not specified.
    """
    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][0],
        size=19,
        price=25,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    Exception_Order_Cancellation(
        market=None, trader=context["traders"][0], orderId=ordId, errMsg="cancel order failure"
    )

@pytest.mark.asyncio
async def test_CancelOrderIdExtra(
    Limit_Order_Submit, CheckOrderOnStream, Cancel_Order, Get_Order_ById, Verify_Order, context
):
    """
    User submits GTC order.
    User submits order Cancellation
    for OrderID that has extra characters.
    Order is not Cancelled.
    """
    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][0],
        size=19,
        price=25,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    rn = await conftest.stringRand(10)
    Cancel_Order(
        market=context["MrktID_Enacted"],
        trader=context["traders"][0],
        orderId=ordId + rn,
    )
    time.sleep(3)
    order = Get_Order_ById(ordId)
    Verify_Order(
        order,
        id=ordId,
        marketId=context["MrktID_Enacted"],
        partyId=context["traders"][0],
        size="19",
        price="25",
        remaining="19",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )


def test_CancelNewPubKey(
    Limit_Order_Submit,
    CheckOrderOnStream,
    Exception_Order_Cancellation,
    Get_Order_ById,
    GenNewWalletKey,
    DepositAsset,
    Verify_Order,
        context
):
    """
    User submits GTC order.
    User generates new key and attempts to Cancel
    the order. Order is still Active.
    """
    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][0],
        size=19,
        price=25,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    pubKey = context["walletsPubKeys"][context["traders"][0]]
    newpubKey = GenNewWalletKey(context["traders"][0])
    DepositAsset(
        partyId=context["traders"][0],
        pubKey=newpubKey,
        assetId=context["AssetID_Enacted"],
        amount=1000000,
    )

    Exception_Order_Cancellation(
        market=None, trader=context["traders"][0], orderId=ordId, errMsg="cancel order failure"
    )
    order = Get_Order_ById(ordId)
    Verify_Order(
        order,
        id=ordId,
        marketId=context["MrktID_Enacted"],
        partyId=pubKey,
        size="19",
        price="25",
        remaining="19",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )


def test_AmendCancelGTCOrder(
    Limit_Order_Submit,
    CheckOrderOnStream,
    Cancel_Order,
    Get_Order_ById,
    Amend_Order,
    Verify_Order,
        context
):
    """
    User Submits a GTC order.
    User Amends order size.
    User Cancels the order.
    Order status is set to Cancelled.
    """
    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=context["traders"][5],
        tforce="GTC",
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][5],
        size=19,
        price=25,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    Amend_Order(
        market=context["MrktID_Enacted"], trader=context["traders"][5], orderId=ordId, sizeDelta=2
    )
    assert CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][5],
        size=21,
        price=25,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][5], orderId=ordId)
    assert (
        CheckOrderOnStream(
            market=context["MrktID_Enacted"],
            trader=context["traders"][5],
            size=21,
            price=25,
            status="Cancelled",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
        )
        is not None
    )


@pytest.mark.parametrize(
    "order_param",
    (
        [
            [
                19,
                10,
                "Buy",
                -1,
                "GTC",
                19,
                10,
                "Buy",
                -1,
                "GTC",
                19,
                12,
                "Buy",
                -1,
                "GTC",
                19,
                12,
                "Buy",
                -1,
                "GTC",
                19,
                13,
                "Buy",
                -1,
                "GFN",
                19,
                13,
                "Buy",
                -1,
                "GTT",
            ]
        ]
    ),
    indirect=True,
)
def test_CancelAllForPartyMarket(
    Limit_Order_Submit, GetOrdersByParty, order_param, Cancel_Order, EndLiqMonAuct, context
):
    """
    Party submits number of Active orders.
    Party cancels all of the orders for the Market.
    """
    EndLiqMonAuct(context["MrktID_Enacted"])
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=order_param[0],
        price=order_param[1],
        side=order_param[2],
        trader=context["traders"][order_param[3]],
        tforce=order_param[4],
    )
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=order_param[5],
        price=order_param[6],
        side=order_param[7],
        trader=context["traders"][order_param[8]],
        tforce=order_param[9],
    )
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=order_param[10],
        price=order_param[11],
        side=order_param[12],
        trader=context["traders"][order_param[13]],
        tforce=order_param[14],
    )
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=order_param[15],
        price=order_param[16],
        side=order_param[17],
        trader=context["traders"][order_param[18]],
        tforce=order_param[19],
    )
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=order_param[20],
        price=order_param[21],
        side=order_param[22],
        trader=context["traders"][order_param[23]],
        tforce=order_param[24],
    )
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=order_param[25],
        price=order_param[26],
        side=order_param[27],
        trader=context["traders"][order_param[28]],
        tforce=order_param[29],
        expireInSecs=120,
    )
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][-1])
    time.sleep(6)
    jsons = GetOrdersByParty(context["traders"][-1])
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert (
            jsons["orders"][i]["status"] == conftest.statusDict.get("Cancelled")["Name"]
        ), "Order Id not Cancelled: {}".format(jsons["orders"][i]["id"])


@pytest.mark.parametrize(
    "order_param",
    (
        [
            [
                20,
                10,
                "Buy",
                -3,
                "GFN",
                25,
                10,
                "Buy",
                -3,
                "GTC",
                30,
                12,
                "Buy",
                -3,
                "GTC",
                35,
                12,
                "Buy",
                -3,
                "GFN",
                2,
                "Buy",
                -3,
                "GTC",
                "bestBidPrice",
                -5,
            ]
        ]
    ),
    indirect=True,
)
def test_CancelAllPartyMultiMarkets(
    Limit_Order_Submit,
    EndLiqMonAuct,
    GetOrdersByParty,
    order_param,
    Cancel_Order,
    Pegged_Order_Submit,
        context
):
    """
    Parties submits number of Active orders.
    Party cancels all of the orders for the Market.
    """
    EndLiqMonAuct(context["MrktID_Enacted"])
    EndLiqMonAuct(context["MrktID_1_Enacted"])
    Limit_Order_Submit(
        market=context["MrktID_1_Enacted"],
        size=order_param[0],
        price=order_param[1],
        side=order_param[2],
        trader=context["traders"][order_param[3]],
        tforce=order_param[4],
    )
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=order_param[5],
        price=order_param[6],
        side=order_param[7],
        trader=context["traders"][order_param[8]],
        tforce=order_param[9],
    )
    # EndLiqMonAuct(context["MrktID_Enacted"])
    # EndLiqMonAuct(context["MrktID_1_Enacted"], traders)
    Limit_Order_Submit(
        market=context["MrktID_1_Enacted"],
        size=order_param[10],
        price=order_param[11],
        side=order_param[12],
        trader=context["traders"][order_param[13]],
        tforce=order_param[14],
    )
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=order_param[15],
        price=order_param[16],
        side=order_param[17],
        trader=context["traders"][order_param[18]],
        tforce=order_param[19],
    )
    Pegged_Order_Submit(
        market=context["MrktID_Enacted"],
        size=order_param[20],
        side=order_param[21],
        trader=context["traders"][order_param[22]],
        tforce=order_param[23],
        pegRef=order_param[24],
        pegOffset=order_param[25],
    )
    Cancel_Order(trader=context["traders"][-3])
    time.sleep(6)
    jsons = GetOrdersByParty(context["traders"][-3])
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert (
            jsons["orders"][i]["status"] == conftest.statusDict.get("Cancelled")["Name"]
        ), jsons["orders"][i]["id"]


@pytest.mark.parametrize(
    "order_param",
    (
        [2, "Buy", 3, "GTC", "midPrice", -500, "staticMidPrice"],
        [6, "Buy", 4, "GTC", "bestBidPrice", -20, "bestStaticBidPrice"],
        [2, "Sell", 5, "GTT", "bestOfferPrice", 3000, "bestStaticOfferPrice"],
    ),
    indirect=True,
)
def test_CancelActivePeggedOrder(
    Limit_Order_Submit,
    Pegged_Order_Submit,
    CheckOrderOnStream,
    GetMarketData,
    Get_Order_ByRef,
    Cancel_Order,
    order_param,
    Verify_Order,
        context
):
    """
    Trader submits Pegged order.
    Orders are Active.
    Trader cancels all the orders.
    """

    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(GetMarketData(context["MrktID_Enacted"], marketData=order_param[6]))
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            Limit_Order_Submit(
                market=context["MrktID_Enacted"],
                size=20,
                price=1000 + order_param[5],
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
        Limit_Order_Submit(
            market=context["MrktID_Enacted"],
            size=20,
            price=1000 - order_param[5],
            side="Sell",
            trader=context["traders"][2],
            tforce="GTC",
        )
        time.sleep(2)
    oref = Pegged_Order_Submit(
        market=context["MrktID_Enacted"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
        pegOrdRef=order_param[4],
        pegOrdOff=order_param[5],
    )
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][order_param[2]], orderId=ordId)
    CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        status="Cancelled",
        remaining=order_param[0],
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )


@pytest.mark.parametrize(
    "order_param",
    (
        [2, "Buy", 3, "GTC", "midPrice", -250000],
        [6, "Buy", 4, "GTC", "bestBidPrice", -20000],
    ),
    indirect=True,
)
def test_CancelParkedPeggedOrder(
    Limit_Order_Submit,
    Pegged_Order_Submit,
    CheckOrderOnStream,
    order_param,
    GetMarketData,
    Get_Order_ByRef,
    Cancel_Order,
    Verify_Order,
        context
):
    """
    Trader submits bestBid/Offer/mid Price Pegged orders.
    Orders are Parked.
    Trader cancels the orders
    """

    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60

    oref = Pegged_Order_Submit(
        market=context["MrktID_Enacted"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=0,
        side=order_param[1],
        status="Parked",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
        pegOrdRef=order_param[4],
        pegOrdOff=order_param[5],
    )
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][order_param[2]], orderId=ordId)
    CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        side=order_param[1],
        price=0,
        status="Cancelled",
        remaining=order_param[0],
        ordRef=oref,
        tforce="GTC",
        ordtype="Limit",
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("order_param", [["IOC"], ["FOK"]], indirect=True)
async def test_CancelRejectMarketOrd_InsufficientFees(
    CheckOrderOnStream,
    DepositAsset,
    GetPartyAccountBal,
    Get_Order_ById,
    Limit_Order_Submit,
    Cancel_Order,
    wallet_create_auth,
    order_param,
    EndLiqMonAuct,
    GetMarkPrice,
    Verify_Order,
    Market_Order_Submit,
        context

):
    """
    User submits a Market order but doesn't have
    sufficient funds for the fees.
    Order status is set to Rejected.
    User tries to cancel the Rejected order and fails.
    """
    EndLiqMonAuct(context["MrktID_Enacted"])
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=5,
        price=10,
        side="Buy",
        trader=context["traders"][1],
        tforce="GFN",
    )
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=200,
        price=10,
        side="Sell",
        trader=context["traders"][2],
        tforce="GFN",
    )
    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=300,
        price=100,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=120,
    )
    assert (
        CheckOrderOnStream(
            market=context["MrktID_Enacted"],
            trader=context["traders"][0],
            size=300,
            price=100,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
        )
        is not None
    )

    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=578
    )
    ord_ref_1 = Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=19,
        side="Sell",
        trader=ruser,
        tforce=order_param[0],
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=ruser,
        size=19,
        price=0,
        side="Sell",
        status="Rejected",
        ordRef=ord_ref_1,
        tforce=order_param[0],
        ordtype="Market",
        reason="InsufficientFeeFunds",
    )
    time.sleep(3)
    Cancel_Order(market=context["MrktID_Enacted"], trader=ruser, orderId=ordId)
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=20,
        price=100,
        side="Sell",
        trader=context["traders"][2],
        tforce="GTT",
        expireInSecs=120,
    )
    order = Get_Order_ById(ordId)
    Verify_Order(
        order,
        id=ordId,
        marketId=context["MrktID_Enacted"],
        partyId=pubKey,
        size="19",
        price="0",
        remaining="19",
        tif=order_param[0],
        status="Rejected",
        side="Sell",
        kind="Market",
    )


@pytest.mark.parametrize(
    "order_param",
    [
        (
            1,
            "Buy",
            -3,
            "GTC",
            "bestBidPrice",
            -20,
            "bestStaticBidPrice",
            1,
            "Sell",
            -3,
            "GTC",
            "bestOfferPrice",
            10,
            "bestStaticOfferPrice",
        ),
    ],
    indirect=True,
)
def test_CancelMultiParkedPeggedForTrader(
    Pegged_Order_Submit,
    Verify_Order,
    Get_Order_ById,
    CheckOrderOnStream,
    order_param,
    Limit_Order_Submit,
    EndLiqMonAuct,
    GetMarketData,
    Cancel_Order,
    GetOrdersByParty,
        context
):
    """
    Cancel large number of Pegged Parked orders
    for a specific trader on a single market.
    """
    EndLiqMonAuct(context["MrktID_Enacted"])
    for i in range(0, 10):
        oref = Pegged_Order_Submit(
            market=context["MrktID_Enacted"],
            size=order_param[7],
            side=order_param[8],
            trader=context["traders"][order_param[9]],
            tforce=order_param[10],
            pegRef=order_param[11],
            pegOffset=order_param[12],
        )
        assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=context["traders"][order_param[9]],
                size=order_param[7],
                side=order_param[8],
                ordRef=oref,
                tforce=order_param[10],
                ordtype="Limit",
            )
            is not None
        )
    Cancel_Order(trader=context["traders"][-3])
    time.sleep(6)
    jsons = GetOrdersByParty(context["traders"][-3])
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert (
            jsons["orders"][i]["status"] == conftest.statusDict.get("Cancelled")["Name"]
            or jsons["orders"][i]["status"]
            == conftest.statusDict.get("Stopped")["Name"]
        ), f"Order: {jsons['orders'][i]}"  # noqa E131


@pytest.mark.parametrize(
    "order_param",
    [
        (
            1,
            "Buy",
            -3,
            "GTC",
            "bestBidPrice",
            -20,
            "bestStaticBidPrice",
            1,
            "Sell",
            -3,
            "GTC",
            "bestOfferPrice",
            10,
            "bestStaticOfferPrice",
        ),
    ],
    indirect=True,
)
def test_CancelMultiActivePeggedForTrader(
    Pegged_Order_Submit,
    Verify_Order,
    Get_Order_ById,
    CheckOrderOnStream,
    order_param,
    Limit_Order_Submit,
    EndLiqMonAuct,
    GetMarketData,
    Cancel_Order,
    GetOrdersByParty,
        context
):
    """
    Cancel large number of Active Pegged orders for a
    specific trader.
    """
    EndLiqMonAuct(context["MrktID_Enacted"])
    ref = int(GetMarketData(context["MrktID_Enacted"], marketData=order_param[6]))
    print(ref)
    if ref < 200:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            Limit_Order_Submit(
                market=context["MrktID_Enacted"],
                size=20,
                price=1000 + order_param[5],
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
        Limit_Order_Submit(
            market=context["MrktID_Enacted"],
            size=20,
            price=1000 - order_param[5],
            side="Sell",
            trader=context["traders"][2],
            tforce="GTC",
        )
        time.sleep(2)
    for i in range(0, 2):
        oref = Pegged_Order_Submit(
            market=context["MrktID_Enacted"],
            size=order_param[0],
            side=order_param[1],
            trader=context["traders"][order_param[2]],
            tforce=order_param[3],
            pegRef=order_param[4],
            pegOffset=order_param[5],
        )
        CheckOrderOnStream(
            market=context["MrktID_Enacted"],
            trader=context["traders"][order_param[2]],
            size=order_param[0],
            side=order_param[1],
            status="Active",
            ordRef=oref,
            tforce=order_param[3],
            ordtype="Limit",
        )
        oref = Pegged_Order_Submit(
            market=context["MrktID_Enacted"],
            size=order_param[7],
            side=order_param[8],
            trader=context["traders"][order_param[9]],
            tforce=order_param[10],
            pegRef=order_param[11],
            pegOffset=order_param[12],
        )
        CheckOrderOnStream(
            market=context["MrktID_Enacted"],
            trader=context["traders"][order_param[9]],
            size=order_param[7],
            side=order_param[8],
            status="Active",
            ordRef=oref,
            tforce=order_param[10],
            ordtype="Limit",
        )
    Cancel_Order(trader=context["traders"][-3])
    time.sleep(6)
    jsons = GetOrdersByParty(context["traders"][-3])
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert (
            jsons["orders"][i]["status"] == conftest.statusDict.get("Cancelled")["Name"]
            or jsons["orders"][i]["status"]
            == conftest.statusDict.get("Stopped")["Name"]
        ), jsons["orders"][i]


@pytest.mark.parametrize(
    "order_param",
    (
        [
            20,
            "Sell",
            0,
            "GTC",
            "bestOfferPrice",
            3000,
            "bestStaticOfferPrice",
            "Active",
        ],
        [
            20,
            "Buy",
            1,
            "GTC",
            "bestBidPrice",
            -980,
            "bestStaticBidPrice",
            "Parked",
        ],
    ),
    indirect=True,
)
def test_CancelCancelledPegged(
    CheckOrderOnStream,
    Pegged_Order_Submit,
    Cancel_Order,
    Get_Order_ById,
    order_param,
    GetMarketData,
    Limit_Order_Submit,
        context
):
    """
    Cancelled Active/Parked Pegged order is cancelled for the second time.
    """
    ref = GetMarketData(context["MrktID_Enacted"], marketData=order_param[6])
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            Limit_Order_Submit(
                market=context["MrktID_Enacted"],
                size=20,
                price=1000 + order_param[5],
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
        Limit_Order_Submit(
            market=context["MrktID_Enacted"],
            size=20,
            price=6000 - order_param[5],
            side="Sell",
            trader=context["traders"][2],
            tforce="GTC",
        )
        time.sleep(2)
        # ref = int(GetMarketData(context["MrktID_Enacted"],
        #                         marketData=order_param[6]))
    # expectedPrice = int(ref) + order_param[5]
    oref = Pegged_Order_Submit(
        market=context["MrktID_Enacted"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
    )
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        side=order_param[1],
        # price=expectedPrice,
        status=order_param[7],
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(2)
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][order_param[2]], orderId=ordId)
    assert CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        status="Cancelled",
        remaining=order_param[0],
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][order_param[2]], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Cancelled"]["Name"]


def test_CancelPartyMarketNoOrders(
    Limit_Order_Submit, GetOrdersByParty, Cancel_Order, GetOrdersByMarket, context
):
    """
    Party cancels all of the orders for the Market
    on which it doesn't have any orders.
    """

    Cancel_Order(market=context["MrktID_1_Enacted"], trader=context["traders"][-1])
    time.sleep(4)
    morders = GetOrdersByMarket(context["MrktID_1_Enacted"])
    keys = context["walletsPubKeys"]
    for i in range(len(morders["orders"])):
        t = context["traders"][-1]
        assert (
            not morders["orders"][i]["partyId"] == context["walletsPubKeys"][context["traders"][-1]]
        ), (
            f"Not expected but "
            f"found order:"
            f"{morders['orders'][i]} "
            f"for party:"
            f" {keys[t]}"
        )  # noqa E131

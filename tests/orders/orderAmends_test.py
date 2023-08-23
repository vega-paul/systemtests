import base64
import math
import time

import pytest

from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.walletMod import walletsMod
from modules.walletMod import walletsMod as Wallet
from settings import *
from tests import conftest
from modules.apiMod.apiMod import get_api

from google.protobuf.json_format import MessageToDict
from modules.orderMod.ordersMod import WaitOrderFilled
from vega.commands.v1 import commands_pb2 as cmd

api = get_api()


@pytest.fixture(autouse=True, scope="function")
def setup(context):
    marketsTrading.traders(context, count=1, deposit=True, new_trader_set=True, trader_type="whales")
    marketsTrading.traders(context, count=5, deposit=True, new_trader_set=True)
    governMod.market(context, create_new=True)


@pytest.fixture(scope="function")
def traders(context):
    return marketsTrading.traders(context, count=5)


@pytest.mark.parametrize(
    "order_param",
    [
        (
            100,
            "Buy",
            3,
            "GTT",
            "bestBidPrice",
            -300,
            "bestStaticBidPrice",
            "midPrice",
            -400,
            "staticMidPrice",
        ),
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_AmendNonOwnerParkedPegged(context, order_param):
    """
    Trader submits Parked Pegged order.
    Different Trader tries to amends order price.
    Result: Order is not amended
    """
    if order_param[3] == "GTT":
        expireAt = 60
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        side=order_param[1],
        price=0,
        status="Parked",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    ordersMod.amend_order(
        context, market=context["MarketID"], trader=context["traders"][1], orderId=ord_id, sizeDelta=10
    )
    time.sleep(3)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        marketId=context["MarketID"],
        partyId=order_param[2],
        size=order_param[0],
        side=order_param[1],
        price="0",
        status="Parked",
        tif=order_param[3],
        kind="Limit",
    )
    ordersMod.cancel_order(
        context, market=context["MarketID"], trader=context["traders"][order_param[2]], orderId=ord_id
    )


@pytest.mark.skip(reason="ignore allow bvt run")
@pytest.mark.parametrize(
    "order_param",
    [
        (100, "Buy", 1, "GTT", "bestBidPrice", 10, "bestStaticBidPrice"),
        (120, "Buy", 1, "GTT", "midPrice", 10, "midPrice"),
        (120, "Sell", 1, "GTT", "bestOfferPrice", 10, "bestStaticOfferPrice"),
    ],
    indirect=True,
)
def test_AmendSize_Pegged_Parked(order_param, context):
    """
    Pegged orders are Parked.
    User Amends the size of the order.
    Order is successfully amended.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["trader"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=0,
        status="Parked",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    expiresAt = utils.AddSubVegaTime(120)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ord_id,
        sizeDelta=15,
        timeInForce=order_param[3],
        expireInSecs=expiresAt,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0] + 15,
            status="Parked",
            ordRef=oref,
            tforce=order_param[3],
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    ordersMod.cancel_order(
        context, market=context["MarketID"], trader=context["traders"][order_param[2]], orderId=ord_id
    )


@pytest.mark.skip(reason="ignore allow bvt run")
@pytest.mark.parametrize(
    "order_param",
    [
        (100, "Buy", 1, "GTT", "bestBidPrice", 10, "bestStaticBidPrice"),
        (120, "Sell", 1, "GTT", "bestOfferPrice", 10, "bestStaticOfferPrice"),
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_AmendSizeToZero_Pegged_Parked(
    context,
    order_param,
):
    """
    Pegged orders are Parked.
    User Amends the size of the orders so that the
    order size is 0.
    Order is Cancelled.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=0,
        status="Parked",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    expiresAt = utils.AddSubVegaTime(120)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ord_id,
        sizeDelta=-order_param[0],
        timeInForce=order_param[3],
        expireInSecs=expiresAt,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0],
            remaining=order_param[0],
            price=0,
            status="Cancelled",
            ordRef=oref,
            tforce=order_param[3],
            ordtype="Limit",
        )
        is not None
    )


@pytest.mark.skip(reason="ignore allow bvt run")
@pytest.mark.parametrize(
    "order_param",
    [
        (100, "Buy", 1, "GTT", "bestBidPrice", 10, "bestStaticBidPrice"),
        (120, "Buy", 1, "GTT", "midPrice", 10, "midPrice"),
        (120, "Sell", 1, "GTT", "bestOfferPrice", 10, "bestStaticOfferPrice"),
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_AmendPrice_Pegged_Parked(
    context,
    order_param,
):
    """
    Pegged orders are Parked.
    User fails to Amend the price of the orders.
    """

    if order_param[3] == "GTT":
        expireAt = 60
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=0,
        status="Parked",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    ordersMod.amend_order(
        context, market=context["MarketID"], trader=context["traders"][order_param[2]], orderId=ord_id, price=2000
    )
    time.sleep(3)
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0],
            side=order_param[1],
            price="0",
            status="Parked",
            ordRef=oref,
            tforce=order_param[3],
            ordtype="Limit",
            amendVer="1",
        )
        is not None
    )
    ordersMod.cancel_order(
        context, market=context["MarketID"], trader=context["traders"][order_param[2]], orderId=ord_id
    )


@pytest.mark.skip(reason="ignore allow bvt run")
@pytest.mark.parametrize(
    "order_param",
    [
        (100, "Buy", 1, "GTT", "bestBidPrice", 10, "bestStaticBidPrice"),
        (120, "Buy", 1, "GTT", "midPrice", 10, "midPrice"),
        (120, "Sell", 1, "GTT", "bestOfferPrice", 10, "bestStaticOfferPrice"),
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_AmendPriceSize_Reject_Pegged_Parked(context, order_param):
    """
    Pegged orders are Parked.
    User Amends the size and the price of the order.
    The order is not amended.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=0,
        status="Parked",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    expiresAt = utils.AddSubVegaTime(120)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ord_id,
        sizeDelta=15,
        price=10000,
        timeInForce=order_param[3],
        expireInSecs=expiresAt,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            side=order_param[1],
            price="0",
            size=order_param[0],
            status="Parked",
            ordRef=oref,
            tforce=order_param[3],
            ordtype="Limit",
        )
        is not None
    )
    ordersMod.cancel_order(
        context, market=context["MarketID"], trader=context["traders"][order_param[2]], orderId=ord_id
    )


@pytest.mark.skip(reason="ignore allow bvt run")
@pytest.mark.parametrize(
    "order_param",
    [
        (
            100,
            "Buy",
            1,
            "GTT",
            "bestBidPrice",
            -10,
            "bestStaticBidPrice",
            "GTC",
        ),
        (
            100,
            "Sell",
            2,
            "GTT",
            "bestOfferPrice",
            10,
            "bestStaticOfferPrice",
            "GTC",
        ),
        (100, "Buy", 3, "GTT", "midPrice", 15, "staticMidPrice", "GTC"),
    ],
    indirect=True,
)
def test_Amend_Pegged_TForce_Parked(context, order_param):
    """
    Pegged orders is Parked.
    User Amends the timeInForce from GTT->GTC.
    """
    if order_param[3] == "GTT":
        expireAt = 15
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    if ref != 0:
        assert False, " {} must be 0".format(order_param[6])
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        side=order_param[1],
        price=0,
        status="Parked",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ord_id,
        timeInForce=order_param[7],
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0],
            side=order_param[1],
            price=0,
            status="Parked",
            ordRef=oref,
            tforce=order_param[7],
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    time.sleep(6)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        marketId=context["MarketID"],
        partyId=order_param[2],
        size=order_param[0],
        side=order_param[1],
        price=0,
        status="Parked",
        tif=order_param[7],
        kind="Limit",
    )
    ordersMod.cancel_order(
        context, market=context["MarketID"], trader=context["traders"][order_param[2]], orderId=ord_id
    )


@pytest.mark.parametrize(
    "order_param",
    [
        (
            100,
            "Buy",
            3,
            "GTT",
            "bestBidPrice",
            1000,
            "bestStaticBidPrice",
            "midPrice",
            1100,
            "staticMidPrice",
        ),
        (
            90,
            "Buy",
            3,
            "GTT",
            "midPrice",
            1205,
            "staticMidPrice",
            "bestBidPrice",
            1305,
            "bestStaticBidPrice",
        ),
    ],
    indirect=True,
)
@pytest.mark.order_amend
@pytest.mark.full
def test_Amend_Pegged_RefOffset_Parked(context, order_param):
    """
    0037-OPEG-014
    Pegged order is Parked.
    User Amends the reference and offset with the valid values.
    Order is amended with the new reference/offset.
    """
    if order_param[3] == "GTT":
        expireAt = 60
        oref, oid = ordersMod.pegged_order_submit(
            context,
            market=context["MarketID"],
            size=order_param[0],
            side=order_param[1],
            trader=context["traders"][order_param[2]],
            tforce=order_param[3],
            pegRef=order_param[4],
            pegOffset=order_param[5],
            expireInSecs=expireAt,
            confirm_status="Parked",
        )
    assert ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=0,
        status="Parked",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=oid,
        pegRef=order_param[7],
        pegOff=order_param[8],
        status="Parked",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0],
            side=order_param[1],
            price=0,
            status="Parked",
            ordRef=oref,
            tforce=order_param[3],
            pegOrdRef=order_param[7],
            pegOrdOff=order_param[8],
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][order_param[2]], orderId=oid)


@pytest.mark.skip(reason="ignore allow bvt run")
@pytest.mark.parametrize(
    "order_param",
    [
        (
            100,
            "Buy",
            3,
            "GTT",
            "bestBidPrice",
            -300,
            "bestStaticBidPrice",
            "bestOfferPrice",
            400,
        ),
        (
            90,
            "Buy",
            3,
            "GTT",
            "midPrice",
            -250,
            "staticMidPrice",
            "bestOfferPrice",
            -500,
        ),
    ],
    indirect=True,
)
def test_Amend_Pegged_InvalidRefOffset_Parked(
    context,
    order_param,
):
    """
    Pegged order is Parked.
    User Amends the reference and offset with the invalid values.
    Order is not amended with the invalid reference/offset.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=0,
        status="Parked",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ord_id,
        pegRef=order_param[7],
        pegOff=order_param[8],
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0],
            side=order_param[1],
            price="0",
            status="Parked",
            ordRef=oref,
            tforce=order_param[3],
            pegOrdRef=order_param[4],
            pegOrdOff=order_param[5],
            ordtype="Limit",
        )
        is not None
    )
    ordersMod.cancel_order(
        context, market=context["MarketID"], trader=context["traders"][order_param[2]], orderId=ord_id
    )


@pytest.mark.skip(reason="ignore allow bvt run")
@pytest.mark.parametrize(
    "order_param",
    [
        (105, "Sell", 1, "GTC", "bestOfferPrice", 100, "bestStaticOfferPrice"),
    ],
    indirect=True,
)
def test_AmendExpPeristParkPeggedOrder(
    context,
    order_param,
):
    """
    Trader submits a Limit order.
    Trader submits a Pegged order that references Limit.
    Trader updates size of the persistent order so that it's 0.
    Limit Order is Cancelled and Pegged order is Parked.
    """
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        price=1,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=4550,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=10,
        price=4550,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
    )
    ordId_1 = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        side=order_param[1],
        price=4550 + order_param[5],
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
        pegOrdRef=order_param[4],
        pegOrdOff=order_param[5],
    )
    time.sleep(5)
    # expireAt = utils.AddSubVegaTime(-3)
    ordersMod.amend_order(
        context, market=context["MarketID"], trader=context["traders"][1], orderId=ord_id, sizeDelta=-10
    )
    # timeInForce='GTT',
    # expireInSecs=expireAt)
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=10,
            side="Sell",
            price=4550,
            status="Cancelled",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
            amendVer="1",
        )
        is not None
    )
    time.sleep(3)
    order = ordersMod.get_order_by_id(ordId_1)
    ordersMod.Verify_Order(
        context,
        order,
        id=ordId_1,
        marketId=context["MarketID"],
        partyId=order_param[2],
        size=order_param[0],
        price="0",
        remaining=order_param[0],
        tif=order_param[3],
        status="Parked",
        side=order_param[1],
        kind="Limit",
        version="1",
    )
    ordersMod.cancel_order(
        context, market=context["MarketID"], trader=context["traders"][order_param[2]], orderId=ordId_1
    )


@pytest.mark.skip(reason="ignore allow bvt run")
@pytest.mark.parametrize("param_req", [("GTC", 10, 5000, 50), ("GTT", 10, 6000, 110)], indirect=True)
def test_Amend_Persistent_CheckFees(
    context,
    param_req,
):
    """
    GTC order is amended so that it trades.
    Correct Fees are generated on the trade.
    """
    ordersMod.EndAuctionBidAsk(context, context["MarketID"], traders)
    expireAt = None
    if param_req[0] == "GTT":
        expireAt = 60
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Trade")["Val"],
        conftest.busEventTypeDict.get("Account")["Val"],
    ]
    ebus = utils.scan_events(evtBusTypeList, tmout=25)
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=param_req[1],
        price=param_req[2],
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    mprice = int(marketsTrading.GetMarkPrice(marketId=context["MarketID"]))
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=param_req[1],
        price=mprice,
        side="Buy",
        trader=context["traders"][2],
        tforce=param_req[0],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][2],
        size=param_req[1],
        price=mprice,
        status="Active",
        ordRef=ord_ref_1,
        tforce=param_req[0],
        ordtype="Limit",
    )
    time.sleep(3)
    ebus_ord = utils.scan_events(conftest.busEventTypeDict.get("Order")["Val"], tmout=5)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][2],
        orderId=ord_id,
        price=param_req[2],
        timeInForce="Unspecified",
    )
    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][2],
            size=param_req[1],
            price=param_req[2],
            status="Filled",
            remaining=0,
            ordRef=ord_ref_1,
            tforce=param_req[0],
            ordtype="Limit",
            amendVer="2",
            ebusOrdList=ordEvts,
        )
        is not None
    )
    tradeEvents = marketsTrading.EBusGetAllEvents(ebus)
    # print(tradeEvents)
    (_Mfee, _Lfee, _Ifee) = marketsTrading.GetFeeFactorForMarket(context["MarketID"])
    bmkrFee = math.ceil(float(_Mfee * param_req[1] * param_req[2]))
    binfraFee = math.ceil(float(_Ifee * param_req[1] * param_req[2]))
    bliqFee = math.ceil(float(_Lfee * param_req[1] * param_req[2]))
    assert marketsTrading.FindTradeInEventBus(
        context,
        tradeEvents,
        bOrdId=ord_id,
        buyer=context["traders"][2],
        seller=context["traders"][1],
        price=param_req[2],
        size=param_req[1],
        bmkrFee=bmkrFee,
        binfraFee=binfraFee,
        bliqFee=bliqFee,
    )
    balList = marketsTrading.GetAccBalListFromEBus(tradeEvents, asset=context["AssetID"], accType="Infra")
    assert param_req[3] in balList
    marketsTrading.CheckMarketData(marketId=context["MarketID"], markPrice=param_req[2])


@pytest.mark.skip(reason="allow bvt to run")
def test_AmendInsuffFees(context):
    """
    User places an Active order.
    User Amends the order which if traded will
    fail due to Insufficient fees.
    """
    oref, oid = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=100,
        side="Sell",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=120,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][0],
            side="Sell",
            size=10,
            price=100,
            status="Active",
            ordRef=oref,
            tforce="GTT",
            ordtype="Limit",
        )
        is not None
    )
    oref, oid = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=100,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=120,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            side="Buy",
            size=10,
            price=100,
            status="Filled",
            ordRef=oref,
            tforce="GTT",
            ordtype="Limit",
        )
        is not None
    )
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=578)
    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=20,
        price=100,
        side="Buy",
        trader=context["traders"][1],
        expireInSecs=600,
        tforce="GTT",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            side="Buy",
            size=20,
            price=100,
            status="Active",
            ordRef=ord_ref,
            tforce="GTT",
            ordtype="Limit",
        )
        is not None
    )
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=120,
        side="Sell",
        trader=ruser,
        tforce="GTT",
        expireInSecs=120,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=ruser,
        side="Sell",
        size=10,
        price=120,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=ruser,
        orderId=ord_id,
        sizeDelta=9,
        price=100,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=ruser,
            size=19,
            price=100,
            status="Rejected",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
            reason="InsufficientFeeFunds",
            amendVer="2",
        )
        is not None
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=20,
        price=100,
        side="Sell",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=120,
    )


def test_AmendPricePartiallyFilledGTCOrder(context):
    """
    Limit GTC order has been submitted.
    Order is PartiallyFilled by a Limit Order.
    User amends the price of the PartiallyFilled
    order. Order is successfully amended.
    """

    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=15,
        price=20,
        side="Buy",
        trader=context["traders"][4],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][4],
        size=15,
        price=20,
        status="Active",
        ordRef=ord_ref,
        tforce="GTC",
        ordtype="Limit",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=20,
        side="Sell",
        trader=context["traders"][5],
        tforce="GTC",
    )
    # time.sleep(3)
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][4],
            size=15,
            price=20,
            status="Active",
            remaining=5,
            ordRef=ord_ref,
            tforce="GTC",
            ordtype="Limit",
        )
        is not None
    )
    ordersMod.amend_order(context, market=context["MarketID"], trader=context["traders"][4], orderId=ord_id, price=21)
    assert ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][4],
        size=15,
        price=21,
        status="Active",
        remaining=5,
        ordRef=ord_ref,
        tforce="GTC",
        ordtype="Limit",
    )
    order = ordersMod.get_order_by_id(ord_id)
    print(order)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][4],
        size="15",
        price=21,
        remaining="5",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=5,
        price=21,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    assert ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][4],
        size=15,
        price=21,
        status="Filled",
        remaining=0,
        ordRef=ord_ref,
        tforce="GTC",
        ordtype="Limit",
    )


def test_AmendPartFillMarketGTCGTT(context):
    """
    Limit GTC Buy order has been submitted.
    Order is PartiallyFilled by a Market Order.
    User amends the price of the PartiallyFilled
    order and tforce to GTT. Order is successfully amended.
    Sell order for the remaining size is placed
    which Fills with the Buy order.
    """

    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=100,
        price=500,
        side="Buy",
        trader=context["traders"][4],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][4],
        size=100,
        price=500,
        status="Active",
        ordRef=ord_ref,
        tforce="GTC",
        ordtype="Limit",
    )
    ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=50,
        side="Sell",
        trader=context["traders"][5],
        tforce="IOC",
    )
    time.sleep(3)
    expiresAt = utils.AddSubVegaTime(120)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][4],
        orderId=ord_id,
        price=550,
        timeInForce="GTT",
        expireInSecs=expiresAt,
    )
    time.sleep(5)
    order = ordersMod.get_order_by_id(ord_id)
    print(order)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][4],
        size="100",
        price=550,
        remaining="50",
        tif="GTT",
        status="Active",
        side="Buy",
        kind="Limit",
    )
    ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=50,
        side="Sell",
        trader=context["traders"][5],
        tforce="IOC",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][4],
            size=100,
            side="Buy",
            price=550,
            status="Filled",
            ordRef=ord_ref,
            tforce="GTT",
            ordtype="Limit",
        )
        is not None
    )
    # time.sleep(3)
    # order = ordersMod.get_order_by_id(ord_id)
    # print(order)
    # ordersMod.Verify_Order(context,order, id=ord_id,
    #              marketId=context["MarketID"],
    #              partyId=context["traders"][4],
    #              size='100',
    #              price=550,
    #              remaining='0',
    #              tif='GTC',
    #              status='Filled',
    #              side='Buy',
    #              kind='Limit')


def test_AmendMarketOrderFail(context):
    """
    Trader has submitted Market Order.
    Trader attempts to Amend the order and it fails.
    Order remains the same.
    """
    ord_ref, ord_id = ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=15,
        side="Buy",
        trader=context["traders"][1],
        tforce="IOC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        ordRef=ord_ref,
        size=15,
        status="Stopped",
        tforce="IOC",
        ordtype="Market",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][6],
        orderId=ord_id,
        sizeDelta=10,
        price=5,
    )
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][1],
        size="15",
        price="0",
        remaining="15",
        tif="IOC",
        status="Stopped",
        side="Buy",
        kind="Market",
    )


@pytest.mark.parametrize("param_req", [60, 90])
def test_AmendSubExpireTimeGTTOrder(
    context,
    param_req,
):
    """
    Submit Limit GTT order.
    Amend expiresAt field.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=3000,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=120,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=10,
        price=3000,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
    )
    newExpireTime = utils.AddSubVegaTime(param_req)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        timeInForce="GTT",
        expireInSecs=newExpireTime,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=10,
            price=3000,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
            expiresAt=newExpireTime,
            amendVer="2",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][1],
        size="10",
        price="3000",
        remaining="10",
        tif="GTT",
        status="Active",
        side="Sell",
        kind="Limit",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=3000,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTT",
        expireInSecs=120,
    )


def test_AmendPastExpireNoTIFGTTOrder(context):
    """
    Amends a GTT order setting the expiresAt to current
    time - 5 seconds:
    Result: Order Status will be set to Expired
    """

    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=15,
        price=3500,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=600,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=15,
        price=3500,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
    )
    time.sleep(8)
    expireAt = utils.AddSubVegaTime(-5)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        expireInSecs=expireAt,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=15,
            price=3500,
            status="Expired",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][1],
        size="15",
        price="3500",
        remaining="15",
        tif="GTT",
        status="Expired",
        side="Sell",
        kind="Limit",
    )


@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.order_amend
def test_AmendPriceGTCOrder(
    context,
    traders,
):
    """
    0004-AMND-009, 0004-AMND-011, 0004-AMND-027
    Trader submits Buy GTC order.
    The order's price is being amended.
    Result: Order has a new Price
    Order can be amended multiple times
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=21,
        price=22,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        size=21,
        price=22,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    # amend the price of the order on v2
    ordersMod.amend_order(context, market=context["MarketID"], trader=context["traders"][0], orderId=ord_id, price=1000)
    # amend the size of the order on v3
    ordersMod.amend_order(
        context, market=context["MarketID"], trader=context["traders"][0], orderId=ord_id, sizeDelta=5
    )
    # check v2
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][0],
            size=21,
            price=1000,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id, ver=2)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=traders[0],
        size="21",
        price="1000",
        remaining="21",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )
    # check v3
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][0],
            size=26,
            price=1000,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
            amendVer="3",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id, ver=3)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=traders[0],
        size="26",
        price="1000",
        remaining="26",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )


@pytest.mark.full
@pytest.mark.smoke
def test_AmendSizeIncreaseGTCOrder(
    context,
):
    """
    Trader submits Buy GTC order.
    Trader amends order by increasing its size.
    Result: Order has a new bigger Size
    """
    logging.info("Step1. Trader submits Buy Order 21@22")
    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=21,
        price=22,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
        confirm_order=True,
    )

    logging.info(f"Step2. Trader amends the order {ord_id} by increasing" "the order size by 5")
    ordersMod.amend_order(
        context, market=context["MarketID"], trader=context["traders"][0], orderId=ord_id, sizeDelta=5
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][0],
            size=26,
            price=22,
            status="Active",
            ordRef=ord_ref,
            tforce="GTC",
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    logging.info("Step3. Order is stored with the new size")
    order = ordersMod.get_order_by_id(ord_id, ver=2)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][0],
        size="26",
        price="22",
        remaining="26",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_AmendSizeReduceGTCOrder(context):
    """
    Trader submits Buy GTC order.
    Trader amends order by decreasing its size.
    Result: Order has a new smaller Size
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=3400,
        side="Sell",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        size=10,
        price=3400,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        orderId=ord_id,
        timeInForce="GTC",
        sizeDelta=-5,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][0],
            size=5,
            price=3400,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=traders[0],
        size="5",
        price="3400",
        remaining="5",
        tif="GTC",
        status="Active",
        side="Sell",
        kind="Limit",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=5,
        price=3400,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=120,
    )


def test_AmendInvSizeGTCOrder(context):
    """
    Trader submits Buy GTC order.
    Trader amends order by decreasing its size
    below the original size.
    Result: Order is Cancelled
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=3100,
        side="Sell",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        size=10,
        price=3100,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        orderId=ord_id,
        timeInForce="GTC",
        sizeDelta=-15,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][0],
            size=10,
            price=3100,
            status="Cancelled",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
            amendVer="1",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=traders[0],
        size="10",
        price="3100",
        remaining="10",
        tif="GTC",
        status="Cancelled",
        side="Sell",
        kind="Limit",
    )


def test_AmendSizeToZeroOrder(context):
    """
    Trader submits Buy GTC order.
    Trader amends order by decreasing its size to 0.
    Result: Order is Cancelled
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=3600,
        side="Sell",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        size=10,
        price=3600,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        orderId=ord_id,
        price=3750,
        timeInForce="GTC",
        sizeDelta=-10,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][0],
            size=10,
            price=3600,
            status="Cancelled",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
            amendVer="1",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=traders[0],
        size="10",
        price="3600",
        remaining="10",
        tif="GTC",
        status="Cancelled",
        side="Sell",
        kind="Limit",
    )


def test_AmendNonOwnerLimit(context):
    """
    Trader submits Sell GTC order.
    Different Trader tries to amends order price.
    Result: Order is not amended
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=3350,
        side="Sell",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        size=10,
        price=3350,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    ordersMod.amend_order(context, market=context["MarketID"], trader=context["traders"][1], orderId=ord_id, price=3150)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=traders[0],
        size="10",
        price="3350",
        remaining="10",
        tif="GTC",
        status="Active",
        side="Sell",
        kind="Limit",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=3350,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=120,
    )


def test_AmendGTCToGTTOrder(context):
    """
    Trader submits Sell GTC order.
    Trader amends order to GTT.
    Result: Order becomes GTT order
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=3800,
        side="Sell",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        size=10,
        price=3800,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    expireAt = utils.AddSubVegaTime(60)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        orderId=ord_id,
        timeInForce="GTT",
        expireInSecs=expireAt,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][0],
            size=10,
            price=3800,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=traders[0],
        size="10",
        price="3800",
        remaining="10",
        tif="GTT",
        status="Active",
        side="Sell",
        kind="Limit",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=3800,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=120,
    )


def test_AmendPriceDifferentPubKey(context):
    """
    Trader submits Limit GTC order.
    Trader generates new key and add funds.
    Attempt to amend GTC order fails.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=17,
        price=2200,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        size=17,
        price=2200,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    pubkey = context["pubkeys"]["traders"][0]
    newpubKey = walletsMod.GenNewWalletKey(context, traders[0])
    astsMod.deposit_asset(
        context,
        trader_id=traders[0],
        pubKey=newpubKey,
        asset_id=context["AssetID"],
        amount=100000000,
    )
    ordersMod.amend_order(context, market=context["MarketID"], trader=context["traders"][0], orderId=ord_id, price=3000)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=pubkey,
        size="17",
        price="2200",
        remaining="17",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=17,
        price=2200,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=120,
    )


def test_AmendPriceTaintedKey(context):
    """
    After submitting an order,
    the trader's public key is tainted.
    Trader attempts to amend the order
    and fails.
    """
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    wcli.login(traders[0], good_wallet_pass())
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=21,
        price=22,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        size=21,
        price=22,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ord_id, str)
    wcli.taintkey(context["pubkeys"]["traders"][0], good_wallet_pass())
    request = trd.PrepareAmendOrderRequest(
        amendment=cmd.OrderAmendment(
            market_id=context["MarketID"],
            order_id=ord_id,
        )
    )
    request.amendment.price.value = 15
    response = api.grpc_stub_trd_data_v2.PrepareAmendOrder(request)
    r = wcli.signtx(
        base64.b64encode(response.blob).decode("ascii"),
        context["pubkeys"]["traders"][0],
    )
    assert r.status_code == 403
    assert r.text == '{"error":"the public key is tainted","details":null}'
    # response = ordersMod.get_order_by_id(ord_id)
    # print(response)


def test_AmendGTCMarginCheckFail(context):
    """
    Limit GTC order is submitted.
    User amends order with new price and size that causes
    margin check to fail.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=5,
        price=1500,
        side="Buy",
        trader=context["traders"][7],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][7],
        size=5,
        price=1500,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][7],
        orderId=ord_id,
        sizeDelta=32000000,
    )
    # price=500000)
    time.sleep(3)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][7],
        size="5",
        price="1500",
        remaining="5",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=5,
        price=1500,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=120,
    )


# Can fail due to bug: https://github.com/vegaprotocol/vega/issues/1811


def test_AmendPastExpireTIFGTTOrder(context):
    """
    Amends a GTT order setting the expiresAt to current
    time - 60 seconds and setting the TiF to GTT during
    the amend request:
    Result: Order Status will be set to Expired
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=40000,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=600,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=10,
        price=40000,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
    )
    time.sleep(10)
    expireAt = utils.AddSubVegaTime(-7)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        timeInForce="GTT",
        expireInSecs=expireAt,
    )
    assert ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=10,
        price=40000,
        status="Expired",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
        amendVer="2",
    )
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][1],
        size="10",
        price="40000",
        remaining="10",
        tif="GTT",
        status="Expired",
        side="Sell",
        kind="Limit",
        version="2",
    )


def test_AmendOrderGTT_ToGTC(context):
    """
    Amends a GTT order setting it TiF to GTC:
    Result: Order Status will be set to GTC
    """
    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=4500,
        side="Sell",
        trader=context["traders"][1],
        expireInSecs=600,
        tforce="GTT",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=10,
        price=4500,
        status="Active",
        ordRef=ord_ref,
        tforce="GTT",
        ordtype="Limit",
    )
    time.sleep(5)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        timeInForce="GTC",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=10,
            price=4500,
            status="Active",
            ordRef=ord_ref,
            tforce="GTC",
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][1],
        size="10",
        price="4500",
        remaining="10",
        tif="GTC",
        status="Active",
        side="Sell",
        kind="Limit",
        version="2",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=4500,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTT",
        expireInSecs=120,
    )


def test_AmendGTCToGTTExpireOrder(context):
    """
    Trader submits a GTC order.
    Trader updates order to a GTT and expiresAt in the past.
    Order is Expired.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=4550,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=10,
        price=4550,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    time.sleep(5)
    expireAt = utils.AddSubVegaTime(-3)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        timeInForce="GTT",
        expireInSecs=expireAt,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=10,
            price=4550,
            status="Expired",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][1],
        size="10",
        price="4550",
        remaining="10",
        tif="GTT",
        status="Expired",
        side="Sell",
        kind="Limit",
        version="2",
    )


def test_AmendSizeGTTOrder(context):
    """
    Original GTT order has been submitted.
    sizeDelta has been modified.
    """
    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=5000,
        side="Sell",
        trader=context["traders"][1],
        expireInSecs=600,
        tforce="GTT",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=10,
        price=5000,
        status="Active",
        ordRef=ord_ref,
        tforce="GTT",
        ordtype="Limit",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        timeInForce="Unspecified",
        sizeDelta=-9,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=1,
            price=5000,
            status="Active",
            ordRef=ord_ref,
            tforce="GTT",
            remaining=1,
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][1],
        size="1",
        price="5000",
        remaining="1",
        tif="GTT",
        status="Active",
        side="Sell",
        kind="Limit",
        version="2",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        price=5000,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTT",
        expireInSecs=120,
    )


def test_AmendGTTOrderToZero(context):
    """
    Amend GTT order size to 0.
    Order is Cancelled.
    """
    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=5500,
        side="Sell",
        trader=context["traders"][1],
        expireInSecs=600,
        tforce="GTT",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=10,
        price=5500,
        status="Active",
        ordRef=ord_ref,
        tforce="GTT",
        ordtype="Limit",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        timeInForce="Unspecified",
        sizeDelta=-10,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=10,
            price=5500,
            status="Cancelled",
            ordRef=ord_ref,
            tforce="GTT",
            remaining=10,
            ordtype="Limit",
            amendVer="1",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][1],
        size="10",
        price="5500",
        remaining="10",
        tif="GTT",
        status="Cancelled",
        side="Sell",
        kind="Limit",
        version="1",
    )


def test_AmendPriceThenSizeGTTOrder(context):
    """
    Submit Limit GTT order.
    Amend order price as first amend.
    Amend order size as the second amend.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=6000,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=120,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=10,
        price=6000,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        price=6100,
        timeInForce="Unspecified",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=10,
            price=6100,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )

    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        sizeDelta=10,
        timeInForce="Unspecified",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=20,
            price=6100,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
            amendVer="3",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id)
    print(order)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][1],
        size="20",
        price="6100",
        remaining="20",
        tif="GTT",
        status="Active",
        side="Sell",
        kind="Limit",
        version="3",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=20,
        price=6100,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTT",
        expireInSecs=120,
    )


def test_AmendBothPriceSizeGTTOrder(context):
    """
    Submit Limit GTT order.
    Amend order price and sizeDelta.
    Amend order size as the second amend.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=6200,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=120,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=10,
        price=6200,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        price=6200,
        sizeDelta=-5,
        timeInForce="Unspecified",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=5,
            price=6200,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id)
    print(order)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][1],
        size="5",
        price="6200",
        remaining="5",
        tif="GTT",
        status="Active",
        side="Sell",
        kind="Limit",
        version="2",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=6200,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTT",
        expireInSecs=120,
    )


def test_AmendFilledGTTOrder(context):
    """
    Submit Limit GTT order.
    Order gets Filled immediately.
    Amend order price.
    Amend order fails.
    """
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        price=5050,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=120,
    )
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        price=5050,
        side="Buy",
        trader=context["traders"][3],
        tforce="GTT",
        expireInSecs=120,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][3],
        size=1,
        price=5050,
        status="Filled",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
        amendVer="1",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][3],
        orderId=ord_id,
        sizeDelta=2,
        timeInForce="Unspecified",
    )
    order = ordersMod.get_order_by_id(ord_id)
    print(order)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][3],
        size="1",
        price="5050",
        remaining="0",
        tif="GTT",
        status="Filled",
        side="Buy",
        kind="Limit",
        version="1",
    )


def test_AmendFilledGTC(context):
    """
    Limit GTC order is submitted.
    Order is immediately Filled.
    User attempts to amend order
    and it fails.
    """
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=5,
        price=6250,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=120,
    )
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=5,
        price=6250,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][2],
        size=5,
        price=6250,
        status="Filled",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
        amendVer="1",
    )
    # market_order_submit(market=context["MarketID"],
    #                     size=5,
    #                     side='Sell',
    #                     trader=context["traders"][1],
    #                     tforce='IOC')

    ordersMod.amend_order(
        context, market=context["MarketID"], trader=context["traders"][2], orderId=ord_id, sizeDelta=2
    )
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][2],
        size="5",
        price="6250",
        remaining="0",
        tif="GTC",
        status="Filled",
        side="Buy",
        kind="Limit",
    )


def test_AmendCancelledGTCOrder(context):
    """
    Trader submits Buy GTC order.
    Trader Cancels the order.
    Trader tries to amend the size delta of the order.
    Result: Order is not amended and stays as is.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=21,
        price=2250,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][2],
        size=21,
        price=2250,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][2], orderId=ord_id)
    time.sleep(4)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][2],
        orderId=ord_id,
        price=2220,
        sizeDelta=5,
    )
    time.sleep(5)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][2],
        size="21",
        price="2250",
        remaining="21",
        tif="GTC",
        status="Cancelled",
        side="Buy",
        kind="Limit",
    )


def test_AmendCancelledGTTOrder(context):
    """
    User submits GTT order.
    User Cancels the order.
    User attempts to Amend the order and fails.
    """
    mprice = marketsTrading.GetMarkPrice(context["MarketID"])
    print(mprice)
    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=200,
        price=20,
        side="Buy",
        trader=context["traders"][1],
        expireInSecs=600,
        tforce="GTT",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=200,
        price=20,
        status="Active",
        ordRef=ord_ref,
        tforce="GTT",
        ordtype="Limit",
    )
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][1], orderId=ord_id)
    time.sleep(3)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        timeInForce="Unspecified",
        sizeDelta=-9,
    )
    time.sleep(5)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][1],
        size="200",
        price="20",
        remaining="200",
        tif="GTT",
        status="Cancelled",
        side="Buy",
        kind="Limit",
        version="1",
    )


@pytest.mark.parametrize(
    "order_param",
    [
        (20, "Expired", 1049),
        (40, "Active", 898),
    ],
    indirect=True,
)
@pytest.mark.full
@pytest.mark.order_amend
def test_amend_all_fields_on_pegged_order(context, traders, market, order_param):
    """
    0004-AMND-012
    All amendable fields can be amended in the same amend message
    """
    oref_1, oid_1 = ordersMod.pegged_order_submit(
        context,
        market=market,
        size=1,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
        pegRef="midPrice",
        pegOffset=1,
    )
    # Now amend all fields at once.
    ordersMod.amend_order(
        context,
        market,
        traders[0],
        orderId=oid_1,
        sizeDelta=1,
        pegOff=2,
        pegRef="bestBidPrice",
        timeInForce="GTT",
        expireInSecs=order_param[0],
        status=order_param[1],
    )
    logging.info(f"Found this order at: {ordersMod.get_order_by_id(orderId=oid_1)}")
    ordersMod.find_and_verify_order_event(
        context,
        market=market,
        trader=traders[0],
        ordRef=oref_1,
        size=2,
        side="Buy",
        status=order_param[1],
        pegOrdOff=2,
        pegOrdRef="bestBidPrice",
        price=order_param[2],
        amendVer=2,
    )


@pytest.mark.full
@pytest.mark.order_amend
def test_AmendGTT_GTC_PriceSize(context):
    """
    0004-AMND-012
    Submit Limit GTT order.
    Amend all available fields
    at once (sizeDelta,price,TiF).
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=1000,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=120,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=10,
        price=1000,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        price=1100,
        sizeDelta=5,
        timeInForce="GTC",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=15,
            price=1100,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id, ver=2)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][1],
        size="15",
        price="1100",
        remaining="15",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
        version="2",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=15,
        price=1100,
        side="Sell",
        trader=context["traders"][2],
        tforce="GTT",
        expireInSecs=120,
    )


def test_AmendGTTMarginCheckFail(context):
    """
    Limit GTT order is submitted.
    User amends order with new price and size that causes
    margin check to fail.
    """
    mprice = marketsTrading.GetMarkPrice(context["MarketID"])
    print(mprice)
    # mlevs = asyncio.get_event_loop(). \
    #     run_in_executor(_executor,
    #                     marginlevs_sub,
    #                     context["MarketID"],
    #                     context["pubkeys"][context["traders"][7]],
    #                     grpc_stub_trd_data)
    oref, oid = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=2,
        price=10,
        side="Buy",
        trader=context["traders"][7],
        tforce="GTT",
        expireInSecs=120,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][7],
        size=2,
        price=10,
        status="Active",
        ordRef=oref,
        tforce="GTT",
        ordtype="Limit",
    )
    # CheckSubMarginLevels(mlevs, asset=context["AssetID"], maintMargin=7,
    #                      initMargin=8, searchLev=7, collRelLev=9)

    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][7],
        orderId=ord_id,
        sizeDelta=1500000,
        price=5000,
    )
    # CheckSubMarginLevels(mlevs, asset='VUSD', maintMargin=48951,
    #                     initMargin=58741, searchLev=53846, collRelLev=68531)
    time.sleep(5)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][7],
        size="2",
        price="10",
        remaining="2",
        tif="GTT",
        status="Active",
        side="Buy",
        kind="Limit",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=2,
        price=10,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=120,
    )


def test_AmendGTC_GTTAllFields(context):
    """
    Trader submits a GTC order.
    Trader updates order to a GTT with price,sizeDelta,
    expiresAt in the past.
    Order is Amended.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=2500,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=10,
        price=2500,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    time.sleep(5)
    expireAt = utils.AddSubVegaTime(120)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        price=1500,
        timeInForce="GTT",
        sizeDelta=-5,
        expireInSecs=expireAt,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=5,
            price=1500,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][1],
        size="5",
        price="1500",
        remaining="5",
        tif="GTT",
        status="Active",
        side="Buy",
        kind="Limit",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=5,
        price=1500,
        side="Sell",
        trader=context["traders"][2],
        tforce="GTT",
        expireInSecs=120,
    )


orders_batch_1 = [
    [2, 20000, "Sell", 3, "GTC"],
    [6, 2, "Buy", 1, "GTC"],
    [2, 20000, "Sell", 2, "GTC"],
    [8, 4, "Buy", 3, "GTC"],
    [6, 20000, "Sell", 5, "GTC"],
    [4, 2, "Buy", 1, "GTC"],
    [3, 20000, "Sell", 5, "GTC"],
    [1, 3, "Buy", 1, "GTC"],
]


def test_AmendMultiGTCtoGTT(context):
    """
    Amends multiple GTC orders to GTT
    """
    order_batch = orders_batch_1
    expireAt = utils.AddSubVegaTime(150)
    for i in range(len(order_batch)):
        ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=order_batch[i][0],
            price=order_batch[i][1],
            side=order_batch[i][2],
            trader=context["traders"][order_batch[i][3]],
            tforce=order_batch[i][4],
        )
        ord_id = ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_batch[i][3]],
            size=order_batch[i][0],
            price=order_batch[i][1],
            status="Active",
            ordRef=ord_ref_1,
            tforce=order_batch[i][4],
            ordtype="Limit",
        )
        ordersMod.amend_order(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_batch[i][3]],
            orderId=ord_id,
            sizeDelta=2,
            timeInForce="GTT",
            expireInSecs=expireAt,
        )
        assert (
            ordersMod.find_and_verify_order_event(
                context,
                market=context["MarketID"],
                trader=context["traders"][order_batch[i][3]],
                size=order_batch[i][0] + 2,
                price=order_batch[i][1],
                remaining=order_batch[i][0] + 2,
                status="Active",
                ordRef=ord_ref_1,
                tforce="GTT",
                ordtype="Limit",
            )
            is not None
        )
        # time.sleep(5)
        # order = ordersMod.get_order_by_id(ord_id)
        # ordersMod.Verify_Order(context,order, id=ord_id,
        #              marketId=context["MarketID"],
        #              partyId=order_batch[i][3],
        #              size=str(order_batch[i][0] + 2),
        #              price=str(order_batch[i][1]),
        #              remaining=str(order_batch[i][0] + 2),
        #              tif='GTT',
        #              status='Active',
        #              side=order_batch[i][2],
        #              kind='Limit')
    ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=19,
        side="Sell",
        trader=context["traders"][4],
        tforce="IOC",
    )
    ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=13,
        side="Sell",
        trader=context["traders"][4],
        tforce="IOC",
    )


def test_NoAmendGTT_to_GFA(context):
    """
    Original GTT order has been submitted.
    Order cannot be modified with invalid TiF - GFA
    as market trading period is not in Auction.
    """
    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=5000,
        side="Sell",
        trader=context["traders"][4],
        expireInSecs=600,
        tforce="GTT",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][4],
        size=10,
        price=5000,
        status="Active",
        ordRef=ord_ref,
        tforce="GTT",
        ordtype="Limit",
    )
    time.sleep(2)
    ordersMod.Exception_Amend_Order(
        context,
        market=context["MarketID"],
        trader=context["traders"][4],
        orderId=ord_id,
        sizeDelta=-5,
        timeInForce="GFA",
        errMsg="cannot amend to time in force GFA",
    )
    time.sleep(3)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][4],
        size="10",
        price="5000",
        remaining="10",
        tif="GTT",
        status="Active",
        side="Sell",
        kind="Limit",
        version="1",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=20,
        price=5000,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTC",
    )


def test_NoAmendGTT_to_GFN(context):
    """
    Original GTT order cannot be amended to GFN.
    """
    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=5055,
        side="Sell",
        trader=context["traders"][2],
        expireInSecs=600,
        tforce="GTT",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][2],
        size=10,
        price=5055,
        status="Active",
        ordRef=ord_ref,
        tforce="GTT",
        ordtype="Limit",
    )
    time.sleep(2)
    expireAt = utils.AddSubVegaTime(60)
    ordersMod.Exception_Amend_Order(
        context,
        market=context["MarketID"],
        trader=context["traders"][2],
        orderId=ord_id,
        sizeDelta=-5,
        timeInForce="GFN",
        errMsg="cannot amend to time in force GFN",
        expireInSecs=expireAt,
    )
    time.sleep(3)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][2],
        size="10",
        price="5055",
        remaining="10",
        tif="GTT",
        status="Active",
        side="Sell",
        kind="Limit",
        version="1",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=5055,
        side="Buy",
        trader=context["traders"][3],
        tforce="GTC",
    )


def test_NoAmendGTC_to_GFN(context):
    """
    Trader submits a GTC order.
    The order cannot be amended
    to the GFN order.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=6,
        price=1010,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][2],
        size=6,
        price=1010,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    ordersMod.Exception_Amend_Order(
        context,
        market=context["MarketID"],
        trader=context["traders"][2],
        orderId=ord_id,
        price=100,
        errMsg="cannot amend to time in force GFN",
        timeInForce="GFN",
    )
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][2],
        size="6",
        price="1010",
        remaining="6",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=6,
        price=1010,
        side="Sell",
        trader=context["traders"][4],
        tforce="GTC",
    )


def test_NoAmendGFN_to_GTT(context):
    """
    Original GFN order cannot be amended to GTT.
    """
    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=5,
        side="Buy",
        trader=context["traders"][1],
        tforce="GFN",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=10,
        price=5,
        status="Active",
        ordRef=ord_ref,
        tforce="GFN",
        ordtype="Limit",
    )
    time.sleep(2)
    expireAt = utils.AddSubVegaTime(60)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        sizeDelta=-5,
        timeInForce="GTT",
        expireInSecs=expireAt,
    )
    time.sleep(3)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][1],
        size="10",
        price="5",
        remaining="10",
        tif="GFN",
        status="Active",
        side="Buy",
        kind="Limit",
        version="1",
    )


def test_NoAmendGFN_to_GTC(context):
    """
    Trader submits a GFN order.
    The order cannot be amended
    to the GTC order.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=6,
        price=10,
        side="Buy",
        trader=context["traders"][2],
        tforce="GFN",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][2],
        size=6,
        price=10,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GFN",
        ordtype="Limit",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][2],
        orderId=ord_id,
        price=100,
        timeInForce="GTC",
    )
    time.sleep(3)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][2],
        size="6",
        price="10",
        remaining="6",
        tif="GFN",
        status="Active",
        side="Buy",
        kind="Limit",
    )


def test_AmendLimitManyTimes(context):
    """
    Submit Limit GTT order.
    Amend order price and sizeDelta.
    Amend order size as the second amend.
    """
    mprice = marketsTrading.GetMarkPrice(context["MarketID"])
    print(mprice)
    newPrice = int(mprice) + int("1".ljust(len(mprice), "0"))
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=newPrice,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=30,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=10,
        price=newPrice,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        price=newPrice,
        sizeDelta=-5,
        timeInForce="Unspecified",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=5,
            price=newPrice,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )

    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        price=newPrice,
        sizeDelta=5,
        timeInForce="Unspecified",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=10,
            price=newPrice,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
            amendVer="3",
        )
        is not None
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        price=newPrice,
        sizeDelta=5,
        timeInForce="Unspecified",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=15,
            price=newPrice,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
            amendVer="4",
        )
        is not None
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ord_id,
        timeInForce="GTC",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=15,
            price=newPrice,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
            amendVer="5",
        )
        is not None
    )
    assert len(ordersMod.OrderVersions_ById(ord_id)["orders"]) == 5
    time.sleep(8)
    order = ordersMod.get_order_by_id(ord_id)
    print(order)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=context["traders"][1],
        size="15",
        price=str(newPrice),
        remaining="15",
        tif="GTC",
        status="Active",
        side="Sell",
        kind="Limit",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=15,
        price=newPrice,
        side="Buy",
        trader=context["traders"][3],
        tforce="GTC",
    )


@pytest.mark.full
@pytest.mark.order_amend
def test_CheckAmendsUpdatedAt(context):
    """
    0004-AMND-008
    Checks that all of the amended trades have
    field updatedAt value set.
    """
    orders = marketsTrading.GetOrdersByMarket(context["MarketID"])
    if not orders:
        assert False, "No orders for market: {}".format(context["MarketID"])
    for order in orders:
        if order["version"] != "1":
            assert order["updatedAt"] != "", "updatedAt not set for order: %s" % order["id"]


@pytest.mark.full
@pytest.mark.order_amend
def test_check_amends_updated_at_updated_when_no_change(context, market, traders):
    """
    0004-AMND-014
    Amnd UpdatedAt still updated when no other values change.
    """
    oref_1, oid_1 = ordersMod.limit_order_submit(
        context,
        market=market,
        size=1,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
        price=950,
    )
    order = ordersMod.get_order_by_id(orderId=oid_1)
    updated_at = int(order["updatedAt"])
    logging.info(f"Found {order}")
    ordersMod.amend_order(context, market, traders[0], orderId=oid_1, sizeDelta=0, timeInForce="GTC", price=950)
    order = ordersMod.get_order_by_id(orderId=oid_1, ver=2)
    assert int(order["updatedAt"]) > updated_at


@pytest.mark.parametrize(
    "order_param",
    [
        (100, "Buy", 1, "GTT", "bestBidPrice", 10, "bestStaticBidPrice"),
        (110, "Sell", 2, "GTT", "bestOfferPrice", 10, "bestStaticOfferPrice"),
        (120, "Buy", 3, "GTT", "midPrice", 15, "staticMidPrice"),
    ],
    indirect=True,
)
def test_AmendGTTSize_Pegged_Active(
    context,
    order_param,
):
    """
    Pegged GTT orders are Active.
    User Amends the size of the orders.
    """
    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    if ref < 20:
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=20,
            price=1000 + order_param[5],
            side=order_param[1],
            trader=context["traders"][1],
            tforce="GTC",
        )
        time.sleep(2)
        ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=expectedPrice,
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    expiresAt = utils.AddSubVegaTime(120)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ord_id,
        sizeDelta=-5,
        timeInForce=order_param[3],
        expireInSecs=expiresAt,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0] - 5,
            price=expectedPrice,
            status="Active",
            ordRef=oref,
            tforce=order_param[3],
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )


# def test_Fill_GFN_To_GFN(
#         grpc_stub_trd_data,
#         CheckTrade, find_and_verify_order_event,
#         limit_order_submit,
#         GetMarkPrice
# ):
#     """
#     GFN order is submitted and it trades
#     with another GFN order.
#     Correct Fees are generated on the trade.
#     """
#     ordersMod.limit_order_submit(context,market=context["MarketID"],
#                        size=1,
#                        price=6000,
#                        side='Buy',
#                        trader=context["traders"][1],
#                        tforce='GFN')
#     ordersMod.limit_order_submit(context,market=context["MarketID"],
#                        size=1,
#                        price=6000,
#                        side='Sell',
#                        trader=context["traders"][2],
#                        tforce='GFN')
#     ordersMod.limit_order_submit(context,market=context["MarketID"],
#                        size=4,
#                        price=6000,
#                        side='Buy',
#                        trader=context["traders"][1],
#                        tforce='GFN')
#     ordersMod.limit_order_submit(context,market=context["MarketID"],
#                        size=15,
#                        price=7000,
#                        side='Sell',
#                        trader=context["traders"][2],
#                        tforce='GFN')
#     time.sleep(3)\


@pytest.mark.parametrize(
    "order_param",
    [
        (100, "Buy", 1, "GTT", "bestBidPrice", 10, "bestStaticBidPrice", 5),
        (
            100,
            "Sell",
            2,
            "GTT",
            "bestOfferPrice",
            10,
            "bestStaticOfferPrice",
            5,
        ),
        (100, "Buy", 3, "GTT", "midPrice", 15, "staticMidPrice", 5),
    ],
    indirect=True,
)
def test_Amend_Pegged_Offset_Active(
    context,
    order_param,
):
    """
    Pegged orders is Active.
    User Amends the reference price offset.
    Order is repriced using new offset.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    if ref < 20:
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=20,
            price=1000 + order_param[5],
            side=order_param[1],
            trader=context["traders"][1],
            tforce="GTC",
        )
        time.sleep(2)
        ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=expectedPrice,
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ord_id,
        pegOff=order_param[7],
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0],
            price=ref + order_param[7],
            status="Active",
            ordRef=oref,
            tforce=order_param[3],
            pegOrdOff=order_param[7],
            ordtype="Limit",
        )
        is not None
    )


@pytest.mark.skip(reason="ignore allow bvt run")
@pytest.mark.parametrize(
    "order_param",
    [
        (
            100,
            "Buy",
            1,
            "GTT",
            "bestBidPrice",
            -10,
            "bestStaticBidPrice",
            "bestOfferPrice",
            30,
            "bestStaticOfferPrice",
        ),
        (
            100,
            "Sell",
            2,
            "GTT",
            "bestOfferPrice",
            10,
            "bestStaticOfferPrice",
            "bestBidPrice",
            -30,
            "bestStaticBidPrice",
        ),
        (
            100,
            "Buy",
            3,
            "GTT",
            "midPrice",
            -15,
            "staticMidPrice",
            "bestOfferPrice",
            20,
            "bestStaticOfferPrice",
        ),
    ],
    indirect=True,
)
def test_Amend_Pegged_InvalidRefOffset_Active(
    context,
    order_param,
):
    """
    Pegged orders is Active.
    User Amends the reference and offset with the invalid values.
    Order is not amended with the new reference/offset.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 + order_param[5],
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 - order_param[5],
                side="Sell",
                trader=context["traders"][2],
                tforce="GTC",
            )
        time.sleep(2)
        ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=expectedPrice,
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ord_id,
        pegRef=order_param[7],
        pegOff=order_param[8],
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0],
            side=order_param[1],
            price=expectedPrice,
            status="Active",
            ordRef=oref,
            tforce=order_param[3],
            pegOrdRef=order_param[4],
            pegOrdOff=order_param[5],
            ordtype="Limit",
            amendVer="1",
        )
        is not None
    )


@pytest.mark.parametrize(
    "order_param",
    [
        (100, "Buy", 1, "GTT", "bestBidPrice", 10, "bestStaticBidPrice"),
        (100, "Buy", 3, "GTT", "midPrice", 15, "staticMidPrice"),
    ],
    indirect=True,
)
def test_Amend_Pegged_OffsetZero_Active(
    context,
    order_param,
):
    """
    Pegged orders is Active.
    User Amends the reference price offset so that
    order price is Zero.
    Order is Parked and price is 0.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 + order_param[5],
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 - order_param[5],
                side="Sell",
                trader=context["traders"][2],
                tforce="GTC",
            )
        time.sleep(2)
        ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    if order_param[6] == "staticMidPrice":
        amendPrice = -ref
    elif order_param[6] == "bestStaticBidPrice":
        amendPrice = ref * -1
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=expectedPrice,
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ord_id,
        pegOff=amendPrice,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0],
            side=order_param[1],
            price=0,
            remaining=order_param[0],
            status="Parked",
            ordRef=oref,
            tforce=order_param[3],
            pegOrdOff=amendPrice,
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )


@pytest.mark.parametrize(
    "order_param",
    [
        (100, "Buy", "GTT", "bestBidPrice", 100, "bestStaticBidPrice"),
        (100, "Sell", "GTT", "bestOfferPrice", 100, "bestStaticOfferPrice", 5),
        (100, "Buy", "GTT", "midPrice", 150, "staticMidPrice", 5),
    ],
    indirect=True,
)
def test_AmendMarginCheckFail_Pegged_Active(
    context,
    order_param,
):
    """
    Pegged orders are Active.
    User Amends the size of the orders causing margin check fail.
    User Amends the size of the order so that margin is not
    breached.
    """
    if order_param[2] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[5]))
    print(ref)
    if ref < 20:
        if order_param[3] == "midPrice" or order_param[3] == "bestBidPrice":
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 + order_param[4],
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=20,
            price=1000 - order_param[4],
            side="Sell",
            trader=context["traders"][2],
            tforce="GTC",
        )
        time.sleep(2)
        ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[5]))
    expectedPrice = ref + order_param[4]
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][7],
        tforce=order_param[2],
        pegRef=order_param[3],
        pegOffset=order_param[4],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][7],
        side=order_param[1],
        size=order_param[0],
        price=expectedPrice,
        status="Active",
        ordRef=oref,
        tforce=order_param[2],
        ordtype="Limit",
    )
    time.sleep(3)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][7],
        orderId=ord_id,
        sizeDelta=1000000000,
        timeInForce="GTC",
    )
    time.sleep(3)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        marketId=context["MarketID"],
        partyId=context["traders"][7],
        size=order_param[0],
        side=order_param[1],
        price=expectedPrice,
        status="Active",
        tif=order_param[2],
        kind="Limit",
    )
    time.sleep(3)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][7],
        orderId=ord_id,
        sizeDelta=20,
        timeInForce="GTC",
    )
    time.sleep(5)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        marketId=context["MarketID"],
        partyId=context["traders"][7],
        size=order_param[0] + 20,
        side=order_param[1],
        price=expectedPrice,
        status="Active",
        tif="GTC",
        kind="Limit",
        version="2",
    )


@pytest.mark.parametrize(
    "order_param",
    [
        (
            100,
            "Buy",
            1,
            "GTT",
            "bestBidPrice",
            -10,
            "bestStaticBidPrice",
            "GTC",
        ),
        (
            100,
            "Sell",
            2,
            "GTT",
            "bestOfferPrice",
            10,
            "bestStaticOfferPrice",
            "GTC",
        ),
        (100, "Buy", 3, "GTT", "midPrice", 15, "staticMidPrice", "GTC"),
    ],
    indirect=True,
)
def test_Amend_Pegged_TForce_Active(
    context,
    order_param,
):
    """
    Pegged orders is Active.
    User Amends the timeInForce from GTT->GTC.
    """
    if order_param[3] == "GTT":
        expireAt = 25
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    if ref < 20:
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=20,
            price=1000 + order_param[5],
            side=order_param[1],
            trader=context["traders"][1],
            tforce="GTC",
        )
        time.sleep(2)
        ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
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
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ord_id,
        timeInForce=order_param[7],
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0],
            side=order_param[1],
            price=expectedPrice,
            status="Active",
            ordRef=oref,
            tforce=order_param[7],
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    time.sleep(6)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        marketId=context["MarketID"],
        partyId=order_param[2],
        size=order_param[0],
        side=order_param[1],
        price=expectedPrice,
        status="Active",
        tif=order_param[7],
        kind="Limit",
    )


@pytest.mark.parametrize(
    "order_param",
    [
        (
            100,
            "Buy",
            3,
            "GTT",
            "bestBidPrice",
            -300,
            "bestStaticBidPrice",
            "midPrice",
            -400,
            "staticMidPrice",
        ),
        (
            90,
            "Buy",
            3,
            "GTT",
            "midPrice",
            -250,
            "staticMidPrice",
            "bestBidPrice",
            -500,
            "bestStaticBidPrice",
        ),
    ],
    indirect=True,
)
def test_Amend_Pegged_RefOffset_Active(
    context,
    order_param,
):
    """
    Pegged orders is Active.
    User Amends the reference and offset with the valid values.
    Order is amended with the new reference/offset.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    print(ref)
    if ref < 20:
        if order_param[7] == "midPrice" or order_param[7] == "bestBidPrice":
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 + order_param[5],
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 - order_param[5],
                side="Sell",
                trader=context["traders"][2],
                tforce="GTC",
            )
        time.sleep(2)
        ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=expectedPrice,
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ord_id,
        pegRef=order_param[7],
        pegOff=order_param[8],
    )
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[9]))
    expectedPrice = ref + int(order_param[8])
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0],
            side=order_param[1],
            price=expectedPrice,
            status="Active",
            ordRef=oref,
            tforce=order_param[3],
            pegOrdRef=order_param[7],
            pegOrdOff=order_param[8],
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )


@pytest.mark.parametrize(
    "order_param",
    [
        (100, "Buy", 1, "GTT", "bestBidPrice", 10, "bestStaticBidPrice", 30),
        (
            100,
            "Sell",
            2,
            "GTT",
            "bestOfferPrice",
            10,
            "bestStaticOfferPrice",
            -30,
        ),
        (100, "Buy", 3, "GTT", "midPrice", 15, "staticMidPrice", 20),
    ],
    indirect=True,
)
def test_Amend_Pegged_InvalidOffset_Active(
    context,
    order_param,
):
    """
    Pegged orders is Active.
    User Amends the offset with the invalid values.
    Order is not amended with the invalid offset.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 + order_param[5],
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 - order_param[5],
                side="Sell",
                trader=context["traders"][2],
                tforce="GTC",
            )
        time.sleep(2)
        ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=expectedPrice,
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ord_id,
        pegOff=order_param[7],
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0],
            side=order_param[1],
            price=expectedPrice,
            status="Active",
            ordRef=oref,
            tforce=order_param[3],
            pegOrdRef=order_param[4],
            pegOrdOff=order_param[5],
            ordtype="Limit",
            amendVer="1",
        )
        is not None
    )


@pytest.mark.parametrize(
    "order_param",
    [
        (100, "Buy", 1, "GTT", "bestBidPrice", 10, "bestStaticBidPrice"),
        (100, "Buy", 3, "GTT", "midPrice", 15, "staticMidPrice"),
    ],
    indirect=True,
)
def test_Amend_Pegged_SizeRefUnspecified_Active(
    context,
    order_param,
):
    """
    Amend Pegged order to new size and reference to Unspecified.
    Order is successfully amended.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 + order_param[5],
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 - order_param[5],
                side="Sell",
                trader=context["traders"][2],
                tforce="GTC",
            )
        time.sleep(2)
        ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    if order_param[6] == "staticMidPrice" or order_param[6] == "bestStaticBidPrice":
        amendPrice = -ref + 500

    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=expectedPrice,
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ord_id,
        sizeDelta=5,
        pegRef="Unspecified",
        pegOff=amendPrice,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0] + 5,
            side=order_param[1],
            price=ref + amendPrice,
            remaining=order_param[0] + 5,
            status="Active",
            ordRef=oref,
            tforce=order_param[3],
            pegOrdRef=order_param[4],
            pegOrdOff=amendPrice,
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )


@pytest.mark.parametrize(
    "order_param",
    [
        (
            105,
            "Buy",
            1,
            "GTT",
            "bestBidPrice",
            -10,
            "bestStaticBidPrice",
            "midPrice",
            -100,
            "staticMidPrice",
            30,
        ),
        (
            110,
            "Sell",
            2,
            "GTT",
            "bestOfferPrice",
            10,
            "bestStaticOfferPrice",
            "bestOfferPrice",
            30,
            "bestStaticOfferPrice",
            45,
        ),
    ],
    indirect=True,
)
def test_Amend_Pegged_Expiry_Active(
    context,
    order_param,
):
    """
    Pegged orders is Active.
    User Amends reference/offset and the expiresAt with the new values.
    Order is successfully amended.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 + order_param[5],
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 - order_param[5],
                side="Sell",
                trader=context["traders"][2],
                tforce="GTC",
            )
        time.sleep(2)
        ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=expectedPrice,
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[9]))
    expectedPrice = ref + order_param[8]
    newExpireTime = utils.AddSubVegaTime(order_param[10])
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ord_id,
        pegRef=order_param[7],
        pegOff=order_param[8],
        expireInSecs=newExpireTime,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0],
            side=order_param[1],
            price=expectedPrice,
            status="Active",
            ordRef=oref,
            expiresAt=newExpireTime,
            tforce=order_param[3],
            pegOrdRef=order_param[7],
            pegOrdOff=order_param[8],
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )


def test_Amend_RetryMarginCheckFail(context):
    """
    User submits a GTC order where size and price
    are too big causing Margin Check Failure.
    Order status is set to Rejected.
    User tries to amend the order with the valid margin.
    and fails.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=500000000000,
        price=220000,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordId = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=500000000000,
        price=220000,
        status="Rejected",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
        reason="MarginCheckFailed",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        orderId=ordId,
        sizeDelta=-499999999999,
    )
    time.sleep(3)
    order = ordersMod.get_order_by_id(ordId)
    ordersMod.Verify_Order(
        context,
        order,
        marketId=context["MarketID"],
        partyId=context["traders"][1],
        size=500000000000,
        side="Buy",
        price=220000,
        status="Rejected",
        tif="GTC",
        kind="Limit",
    )


@pytest.mark.parametrize(
    "order_param",
    (
        [
            [
                55,
                "Buy",
                3,
                "GTC",
                "midPrice",
                -1,
                "staticMidPrice",
                45,
                999,
                "Sell",
                5,
                "GTC",
                "Buy",
                1000,
                5,
            ]
        ]
    ),
    indirect=True,
)
def test_AmendPartiallyFilledPeggedOrder(context, order_param):
    """
    Pegged Orders are (Active) PartiallyFilled with Persistent orders.
    User amends the size of the Pegged order.
    """

    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 + order_param[5],
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 - order_param[5],
                side="Sell",
                trader=context["traders"][2],
                tforce="GTC",
            )
        time.sleep(2)
        ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    print(expectedPrice)
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ordId = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=expectedPrice,
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
        pegOrdRef=order_param[4],
        pegOrdOff=order_param[5],
    )

    logging.info("Step1. Submit Limit order that PartiallyFills with Pegged")
    expireAt = None
    if order_param[4] == "GTT":
        expireAt = 60

    oref, oid = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[7],
        price=order_param[8],
        side=order_param[9],
        trader=context["traders"][order_param[10]],
        tforce=order_param[11],
        expireInSecs=expireAt,
    )
    time.sleep(2)
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[10]],
            size=order_param[7],
            side=order_param[9],
            price=order_param[8],
            status="Filled",
            ordRef=oref,
            tforce=order_param[11],
            ordtype="Limit",
        )
        is not None
    )

    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[7],
        price=order_param[13],
        side=order_param[12],
        trader=context["traders"][order_param[14]],
        tforce=order_param[11],
        expireInSecs=expireAt,
    )
    ordersMod.amend_order(
        context, market=context["MarketID"], trader=context["traders"][order_param[2]], orderId=ordId, sizeDelta=5
    )
    time.sleep(4)
    order = ordersMod.get_order_by_id(ordId)
    ordersMod.Verify_Order(
        context,
        order,
        marketId=context["MarketID"],
        partyId=order_param[2],
        size=order_param[0] + 5,
        side="Buy",
        remaining="15",
        price=expectedPrice,
        status="Active",
        tif="GTC",
        kind="Limit",
        version="2",
    )


@pytest.mark.parametrize(
    "order_param",
    (
        [
            [
                55,
                "Buy",
                3,
                "GTC",
                "midPrice",
                -1,
                "staticMidPrice",
                45,
                999,
                "Sell",
                5,
                "GTC",
                "Buy",
                1000,
                5,
                "bestBidPrice",
                -2,
                "bestStaticBidPrice",
            ]
        ]
    ),
    indirect=True,
)
def test_AmendPartFilledRefOffsetPeggedOrder(context, order_param):
    """
    Pegged Orders are (Active) PartiallyFilled with Persistent orders.
    User amends size reference and offset of the Pegged order.
    Order is successfully amended.
    """

    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 + order_param[5],
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 - order_param[5],
                side="Sell",
                trader=context["traders"][2],
                tforce="GTC",
            )
        time.sleep(2)
        ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]

    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ordId = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=expectedPrice,
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
        pegOrdRef=order_param[4],
        pegOrdOff=order_param[5],
    )

    logging.info("Step1. Submit Limit order that PartiallyFills with Pegged")
    expireAt = None
    if order_param[4] == "GTT":
        expireAt = 60

    oref, oid = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[7],
        price=order_param[8],
        side=order_param[9],
        trader=context["traders"][order_param[10]],
        tforce=order_param[11],
        expireInSecs=expireAt,
    )
    time.sleep(2)
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[10]],
            size=order_param[7],
            side=order_param[9],
            price=order_param[8],
            status="Filled",
            ordRef=oref,
            tforce=order_param[11],
            ordtype="Limit",
        )
        is not None
    )

    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[7],
        price=order_param[13],
        side=order_param[12],
        trader=context["traders"][order_param[14]],
        tforce=order_param[11],
        expireInSecs=expireAt,
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ordId,
        sizeDelta=5,
        pegRef=order_param[15],
        pegOff=order_param[16],
    )
    time.sleep(3)
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[17]))
    order = ordersMod.get_order_by_id(ordId)
    ordersMod.Verify_Order(
        context,
        order,
        marketId=context["MarketID"],
        partyId=order_param[2],
        size=order_param[0] + 5,
        side="Buy",
        remaining="30",
        price=ref + order_param[16],
        status="Active",
        tif="GTC",
        kind="Limit",
        version="2",
    )


def test_AmendAfterWithdraw(context):
    """
    User places an Active order.
    User withdraws all the funds immediately after.
    User attempts to Amend the order and it fails.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=1000000)
    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=6000,
        side="Sell",
        trader=ruser,
        expireInSecs=600,
        tforce="GTT",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=ruser,
        side="Sell",
        size=10,
        price=6000,
        status="Active",
        ordRef=ord_ref,
        tforce="GTT",
        ordtype="Limit",
    )
    accbal = int(accountsMod.GetPartyAccountBal(trader=ruser, accType="General", asset=context["AssetID"]))
    if accbal > 0:
        astsMod.WithdrawAsset(context, trader=ruser, assetId=context["AssetID"], amount=accbal)
    time.sleep(3)
    ordersMod.amend_order(context, market=context["MarketID"], trader=ruser, orderId=ord_id, sizeDelta=10000)
    time.sleep(3)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=ruser,
        size="10",
        price="6000",
        remaining="10",
        tif="GTT",
        status="Active",
        side="Sell",
        kind="Limit",
        version="1",
    )
    ordersMod.cancel_order(context, market=context["MarketID"], trader=ruser, orderId=ord_id)
    # limit_order_submit(market=context["MarketID"],
    #                    size=10,
    #                    price=6000,
    #                    side='Buy',
    #                    trader=context["traders"][5],
    #                    tforce='GTT',
    #                    expireInSecs=120)
    # ord_ref, ord_id = ordersMod.limit_order_submit(context,market=context["MarketID"],
    #                              size=10,
    #                              price=6000,
    #                              side='Sell',
    #                              trader=context["traders"][4],
    #                              expireInSecs=600,
    #                              tforce='GTT')
    # assert ordersMod.find_and_verify_order_event(context,
    #     market=context["MarketID"],
    #     trader=context["traders"][4],
    #     side='Sell',
    #     size=10,
    #     price=6000,
    #     status='Active',
    #     ordRef=ord_ref,
    #     tforce='GTT',
    #     ordtype='Limit') is not None


@pytest.mark.parametrize(
    "order_param",
    [
        (
            100,
            "Buy",
            3,
            "GTT",
            "bestBidPrice",
            -300,
            "bestStaticBidPrice",
            "midPrice",
            -400,
            "staticMidPrice",
        ),
        (
            90,
            "Buy",
            3,
            "GTT",
            "midPrice",
            -250,
            "staticMidPrice",
            "bestBidPrice",
            -500,
            "bestStaticBidPrice",
        ),
    ],
    indirect=True,
)
def test_Amend_ActivePegged_ManyTimes(
    context,
    order_param,
):
    """
    Pegged Active order is amended mutliple times.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    print(ref)
    if ref < 20:
        if order_param[7] == "midPrice" or order_param[7] == "bestBidPrice":
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 + order_param[5],
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=20,
            price=1000 - order_param[5],
            side="Sell",
            trader=context["traders"][2],
            tforce="GTC",
        )
        time.sleep(2)
        ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        side=order_param[1],
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    # amend offset and reference
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ord_id,
        pegRef=order_param[7],
        pegOff=order_param[8],
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0],
            side=order_param[1],
            status="Active",
            ordRef=oref,
            tforce=order_param[3],
            pegOrdRef=order_param[7],
            pegOrdOff=order_param[8],
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    time.sleep(3)
    # amend size
    ordersMod.amend_order(
        context, market=context["MarketID"], trader=context["traders"][order_param[2]], orderId=ord_id, sizeDelta=5
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0] + 5,
            side=order_param[1],
            status="Active",
            ordRef=oref,
            tforce=order_param[3],
            pegOrdRef=order_param[7],
            pegOrdOff=order_param[8],
            ordtype="Limit",
            amendVer="3",
        )
        is not None
    )
    # amend timeInForce
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        orderId=ord_id,
        timeInForce="GTC",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][order_param[2]],
            size=order_param[0] + 5,
            side=order_param[1],
            status="Active",
            ordRef=oref,
            tforce="GTC",
            pegOrdRef=order_param[7],
            pegOrdOff=order_param[8],
            ordtype="Limit",
            amendVer="4",
        )
        is not None
    )
    assert len(ordersMod.OrderVersions_ById(ord_id)["orders"]) == 4


@pytest.mark.skip(reason="ignore allow bvt run")
@pytest.mark.parametrize(
    "order_param",
    [
        (
            100,
            "Buy",
            3,
            "GTT",
            "bestBidPrice",
            -300,
            "bestStaticBidPrice",
            "midPrice",
            -400,
            "staticMidPrice",
        ),
    ],
    indirect=True,
)
def test_AmendNonOwnerActivePegged(
    context,
    order_param,
):
    """
    Trader submits Active Pegged order.
    Different Trader tries to amends order size.
    Result: Order is not amended
    """
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    print(ref)
    if ref < 20:
        if order_param[7] == "midPrice" or order_param[7] == "bestBidPrice":
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=1000 + order_param[5],
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=20,
            price=1000 - order_param[5],
            side="Sell",
            trader=context["traders"][2],
            tforce="GTC",
        )
        time.sleep(2)
        ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=expectedPrice,
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    ordersMod.amend_order(
        context, market=context["MarketID"], trader=context["traders"][1], orderId=ord_id, sizeDelta=10
    )
    time.sleep(3)
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        marketId=context["MarketID"],
        partyId=order_param[2],
        size=order_param[0],
        side=order_param[1],
        price=expectedPrice,
        status="Active",
        tif=order_param[3],
        kind="Limit",
    )


@pytest.mark.full
@pytest.mark.order_amend
def test_amend_pegged_fields_on_non_pegged_order(
    context,
    market,
    trader,
):
    """
    0004-AMND-016
    Attempting to alter pegged details on a non pegged or will cause the amend to be rejected.
    """
    oref_1, oid_1 = ordersMod.limit_order_submit(
        context, market=market, size=1, side="Buy", trader=trader, tforce="GTC", price=950
    )
    assert ordersMod.find_and_verify_order_event(
        context, market, trader, ordRef=oref_1, status="Active", price=950, size=1
    )
    ordersMod.amend_order(
        context,
        market,
        trader,
        orderId=oid_1,
        pegRef="midPrice",
        error_msg="OrderError: cannot amend pegged details on a non pegged order",
    )

    oref_2, oid_2 = ordersMod.limit_order_submit(
        context, market=market, size=1, side="Buy", trader=trader, tforce="GTC", price=950
    )
    assert ordersMod.find_and_verify_order_event(
        context, market, trader, ordRef=oref_2, status="Active", price=950, size=1
    )
    ordersMod.amend_order(
        context,
        market,
        trader,
        orderId=oid_2,
        pegOff=5,
        error_msg="OrderError: cannot amend pegged details on a non pegged order",
    )


@pytest.mark.full
@pytest.mark.order_amend
def test_amended_price_order_inserted_at_back_of_book(
    context,
    market,
    traders,
):
    """
    0004-AMND-002
    Price change amends remove the order from the book and insert the order at the back of the queue at the new price
    level.
    """
    # Place an order to buy at 900. Place another order to buy at 950.
    # Amend order 1 to buy at 950.
    # Sell at 950. Should prioritise the second (non-amended order). First order placed at the back of the book.
    oref_1, oid_1 = ordersMod.limit_order_submit(
        context,
        market=market,
        size=1,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
        price=900,
    )
    oref_2, oid_2 = ordersMod.limit_order_submit(
        context, market=market, size=1, side="Buy", trader=traders[1], tforce="GTC", price=950
    )
    ordersMod.amend_order(context, market, traders[0], orderId=oid_1, price=950)
    oref_3, oid_3 = ordersMod.limit_order_submit(
        context, market=market, size=1, side="Sell", trader=traders[2], tforce="GTC", price=950
    )
    assert ordersMod.find_and_verify_order_event(
        context, market, traders[1], ordRef=oref_2, status="Filled", price=950, size=1
    )
    assert ordersMod.find_and_verify_order_event(
        context, market, traders[2], ordRef=oref_3, status="Filled", price=950, size=1
    )
    # Finally place another and check that the amended order can still be filled.
    oref_4, oid_4 = ordersMod.limit_order_submit(
        context, market=market, size=1, side="Sell", trader=traders[2], tforce="GTC", price=950
    )
    assert ordersMod.find_and_verify_order_event(
        context, market, traders[0], ordRef=oref_1, status="Filled", price=950, size=1
    )


@pytest.mark.full
@pytest.mark.order_amend
def test_amended_reduce_size_keeps_place_in_book(
    context,
    market,
    traders,
):
    """
    0004-AMND-003
    Reducing the quantity leaves the order in its current spot but reduces the remaining amount accordingly.
    """
    # Place an order to buy 2 at 950. Place another order to buy at 950.
    # Amend order 1 to buy 1 at 950.
    # Sell at 950. Should prioritise the first (amended order).
    oref_1, oid_1 = ordersMod.limit_order_submit(
        context,
        market=market,
        size=2,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
        price=950,
    )
    oref_2, oid_2 = ordersMod.limit_order_submit(
        context, market=market, size=1, side="Buy", trader=traders[1], tforce="GTC", price=950
    )
    ordersMod.amend_order(context, market, traders[0], orderId=oid_1, sizeDelta=-1)
    oref_3, oid_3 = ordersMod.limit_order_submit(
        context, market=market, size=1, side="Sell", trader=traders[2], tforce="GTC", price=950
    )
    assert ordersMod.find_and_verify_order_event(
        context,
        market,
        traders[0],
        ordRef=oref_1,
        status="Filled",
        price=950,
        size=1,
    )
    assert ordersMod.find_and_verify_order_event(
        context, market, traders[2], ordRef=oref_3, status="Filled", price=950, size=1
    )
    # Finally place another and check that the other order can still be filled.
    oref_4, oid_4 = ordersMod.limit_order_submit(
        context, market=market, size=1, side="Sell", trader=traders[2], tforce="GTC", price=950
    )
    assert ordersMod.find_and_verify_order_event(
        context, market, traders[1], ordRef=oref_2, status="Filled", price=950, size=1
    )


@pytest.mark.full
@pytest.mark.order_amend
def test_amended_increase_size_loses_place_in_book(
    context,
    market,
    traders,
):
    """
    0004-AMND-005
    Increasing the quantity causes the order to be removed from the book and inserted at the back of the price level
    queue with the updated quantity
    """
    # Place an order to buy 1 at 950. Place another order to buy at 950.
    # Amend order 1 to buy 2 at 950.
    # Sell at 950. Should prioritise the second order.
    oref_1, oid_1 = ordersMod.limit_order_submit(
        context,
        market=market,
        size=1,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
        price=950,
    )
    assert ordersMod.find_and_verify_order_event(
        context, market, traders[0], ordRef=oref_1, status="Active", price=950, size=1
    )
    oref_2, oid_2 = ordersMod.limit_order_submit(
        context, market=market, size=1, side="Buy", trader=traders[1], tforce="GTC", price=950
    )
    ordersMod.amend_order(context, market, traders[0], orderId=oid_1, sizeDelta=1)
    oref_3, oid_3 = ordersMod.limit_order_submit(
        context, market=market, size=1, side="Sell", trader=traders[2], tforce="GTC", price=950
    )
    assert ordersMod.find_and_verify_order_event(
        context,
        market,
        traders[0],
        ordRef=oref_1,
        status="Active",
        price=950,
        size=1,
    )
    assert ordersMod.find_and_verify_order_event(
        context, market, traders[1], ordRef=oref_2, status="Filled", price=950, size=1
    )
    assert ordersMod.find_and_verify_order_event(
        context, market, traders[2], ordRef=oref_3, status="Filled", price=950, size=1
    )
    # Finally place another and check that the other order can still be filled.
    oref_4, oid_4 = ordersMod.limit_order_submit(
        context, market=market, size=2, side="Sell", trader=traders[2], tforce="GTC", price=950
    )
    assert ordersMod.find_and_verify_order_event(
        context, market, traders[0], ordRef=oref_1, status="Filled", price=950, size=2
    )


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2532")
@pytest.mark.full
@pytest.mark.order_amend
def test_amended_in_auction(
    context,
    traders,
):
    """
    0004-AMND-010
    Amend order in auction.
    """
    auction_market = governMod.market(context, state="Enacted", continuous=False, prefix="OpAuc", create_new=True)
    marketsTrading.market_check(auction_market, "TRADING_MODE_OPENING_AUCTION")
    oref_1, oid_1 = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        size=2,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
        price=900,
    )
    oref_2, oid_2 = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        size=1,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
        price=950,
    )
    oref_3, oid_3 = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        size=1,
        side="Sell",
        trader=traders[2],
        tforce="GTC",
        price=1000,
    )
    ordersMod.amend_order(context, auction_market, traders[0], orderId=oid_1, price=950)
    marketsTrading.market_check(auction_market)
    assert ordersMod.find_and_verify_order_event(
        context,
        auction_market,
        traders[1],
        ordRef=oref_2,
        status="Active",
        price=950,
        size=1,
    )


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2532")
@pytest.mark.full
@pytest.mark.order_amend
def test_amend_size_bad_increment(
    context,
    market,
    traders,
):
    """
    0004-AMND-004
    Quantity after amendment must be a multiple of the smallest increment possible given the Position Decimal Places
    (PDP) specified in the Market Framework, i.e. is PDP = 2 then quantity must be a whole multiple of 0.01.
    """
    # Default market allows 5dp
    oref_1, oid_1 = ordersMod.limit_order_submit(
        context,
        market=market,
        size=1,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
        price=950,
    )
    # add a digit extra to the allowed precision and make sure it is rounded correctly
    ordersMod.amend_order(context, market, traders[0], orderId=oid_1, sizeDelta=1.123451)
    oref_2, oid_2 = ordersMod.limit_order_submit(
        context,
        market=market,
        size=1,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
        price=950,
    )
    ordersMod.WaitOrderFilled(oref_2)

    assert ordersMod.find_and_verify_order_event(
        context,
        market,
        traders[1],
        ordRef=oref_2,
        status="Filled",
        price=950,
        size=1,
    )
    order_data = ordersMod.get_latest_order_version(oid_1)
    assert order_data["id"] == oid_1
    assert order_data["size"] == "212345"
    assert order_data["remaining"] == "112345"


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2532")
@pytest.mark.full
@pytest.mark.order_amend
def test_amended_increase_volume_increases_margin_account_balance(context, market, traders, proposer):
    """
    0004-AMND-021
    Amending an order in a way that increases the volume sufficiently leads to margin account balance increasing
    """
    # Place an order to buy 1 at 950. With size 1
    # Check margin account balance
    # Amend order to have size of 2.
    # Check margin account balance again. It should have increased
    _market = governMod.Market(context, proposer)
    _market.propose(proposer)
    market = _market.id
    ordersMod.reset_market(context, market, keep_orders=True)
    oref_1, oid_1 = ordersMod.limit_order_submit(
        context,
        market=market,
        size=1,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
        price=950,
    )

    accountsMod.wait_for_balance_not(0, traders[0], type="Margin", asset=context["AssetID"], market=market, wait=10)
    margin_before = accountsMod.GetPartyAccountBal(context, traders[0], "Margin", context["AssetID"], market)

    ordersMod.amend_order(context, market, traders[0], orderId=oid_1, sizeDelta=20)
    accountsMod.wait_for_balance_not(
        margin_before, traders[0], type="Margin", asset=context["AssetID"], market=market, wait=10
    )

    margin_after = accountsMod.GetPartyAccountBal(context, traders[0], "Margin", context["AssetID"], market)

    assert margin_after > margin_before


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2532")
@pytest.mark.full
@pytest.mark.order_amend
def test_amended_decrease_volume_decreases_margin_account_balance(context, market, traders, proposer):
    """
    0004-AMND-022
    Amending an order in a way that decreases the volume sufficiently leads to margin account balance decreasing
    """
    # Place an order to buy at 950. With size 2
    # Check margin account balance
    # Amend order to have size of 1.
    # Check margin account balance again. It should have decreased
    _market = governMod.Market(context, proposer)
    _market.propose(proposer)
    market = _market.id
    ordersMod.reset_market(context, market, keep_orders=True)

    oref_1, oid_1 = ordersMod.limit_order_submit(
        context,
        market=market,
        size=20,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
        price=950,
    )

    accountsMod.wait_for_balance_not(0, traders[0], type="Margin", asset=context["AssetID"], market=market, wait=10)
    margin_before = accountsMod.GetPartyAccountBal(context, traders[0], "Margin", context["AssetID"], market)
    ordersMod.amend_order(context, market, traders[0], orderId=oid_1, sizeDelta=-19)
    accountsMod.wait_for_balance_not(
        margin_before, traders[0], type="Margin", asset=context["AssetID"], market=market, wait=10
    )

    margin_after = accountsMod.GetPartyAccountBal(context, traders[0], "Margin", context["AssetID"], market)

    assert margin_after < margin_before


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2532")
@pytest.mark.full
@pytest.mark.order_amend
def test_amend_fractional_order(
    context,
    traders,
    market,
):
    """
    0004-AMND-025
    It is possible to amend a fractional size order
    """
    trader = context["traders"][0]
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=5.13577,
        price=1100.12345,
        side="Buy",
        trader=trader,
        tforce="GTC",
    )
    ord_id1 = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=trader,
        size=5.13577,
        price=1100.12345,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    # increase the price and size of the fractional order. use fractional values
    ordersMod.amend_order(
        context, market=context["MarketID"], trader=trader, orderId=ord_id1, price=1105.45678, sizeDelta=5.00001
    )
    # make sure the changes are reflected in event bus and api
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=trader,
            size=10.13578,
            remaining=10.13578,
            price=1105.45678,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id1, ver=2)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id1,
        marketId=context["MarketID"],
        partyId=traders[0],
        size="10.13578",
        price="1105.45678",
        remaining="10.13578",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )
    # decrease the price and size of the fractional order. use fractional values
    ordersMod.amend_order(
        context, market=context["MarketID"], trader=trader, orderId=ord_id1, price=1099.21711, sizeDelta=-4.13578
    )
    # make sure the changes are reflected in event bus and api
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=trader,
            size=6,
            remaining=6,
            price=1099.21711,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
            amendVer="3",
        )
        is not None
    )


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2532")
@pytest.mark.full
@pytest.mark.order_amend
def test_amend_partially_filled_order(context, traders, market):
    """
    0004-AMND-026
    It is possible to amend a partially filled limit order
    """
    # place a couple of matching orders with different size to partially fill one of them
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=5,
        price=1100,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_ref_2, ord_id_2 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        price=1100,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    WaitOrderFilled(ord_ref_2)
    # check statuses of both orders
    ord_id1 = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        size=5,
        price=1100,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )

    ord_id2 = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        size=1,
        price=1100,
        status="Filled",
        ordRef=ord_ref_2,
        tforce="GTC",
        ordtype="Limit",
    )
    # change the price of the partially filled order
    ordersMod.amend_order(
        context, market=context["MarketID"], trader=context["traders"][0], orderId=ord_id1, price=1105
    )
    # make sure the changes are reflected in event bus and api
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][0],
            size=5,
            remaining=4,
            price=1105,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id1, ver=2)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id1,
        marketId=context["MarketID"],
        partyId=traders[0],
        size="5",
        price="1105",
        remaining="4",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2532")
@pytest.mark.full
@pytest.mark.order_amend
def test_non_amendable_fields(
    context,
    trader,
    market,
):
    """
    0004-AMND-028
    Attempts to amend order fields not in scope are rejected
    """
    trader1 = trader
    market = context["MarketID"]

    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=market,
        size=5.1,
        price=1100.123,
        side="Buy",
        trader=trader1,
        tforce="GTC",
    )
    amendment = cmd.OrderAmendment(market_id=market, order_id=ord_id_1)

    for non_amendable_order_field in [
        "remaining",
        "party",
        "createdAt",
        "status",
        "reference",
        "tradesConnection",
        "type",
        "rejectionReason",
        "version",
        "updatedAt",
        "peggedOrder",
        "liquidityProvision",
    ]:
        # check field is not in the amendable fields in the existing GRPC interface
        with pytest.raises(AttributeError):
            getattr(amendment, non_amendable_order_field)
        # check that wallet returns an error for each non amendable field
        req = {"orderAmendment": MessageToDict(amendment, including_default_value_fields=True)}
        req["orderAmendment"][non_amendable_order_field] = "some_value"
        wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
        assert f'unknown field "{non_amendable_order_field}"' in wallet_response

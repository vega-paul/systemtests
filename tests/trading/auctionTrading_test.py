import calendar
import math

import grpc
import json
import pytest
import time
import requests
import pytz
import datetime
import logging
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from modules.walletMod import walletsMod
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.smartContractsMod import contractMod
from modules.marketTrad import marketsTrading
from modules import *
from tests import conftest
from settings import *
from modules import exceptionHandler
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
import vegaapiclient.generated.vega.events.v1 as events
from modules.utils import utils
from managers.layer import Prep_data

prep_data = Prep_data()

traders = []
for n in range(5):
    traders.append(utils.stringRand(10))


def get_test_asset_id(context, state):
    if state == "Declined":
        return context["AssetID_Declined"]
    if state == "Open":
        return context["AssetID_Open"]
    if state == "Passed":
        return context["AssetID_Passed"]
    if state == "Rejected":
        return context["AssetID_Rejected"]
    return None


@pytest.fixture(autouse=True)
def setup_BuiltIn_Asset_AuctionMarkets(
        context
):
    prep_data.traders(context, count=5, deposit=True, trader_type='traders')
    prep_data.market(context, prefix='MarketID_Auction', create_new=True, continuous=False)
    return


@pytest.mark.parametrize("param_req", ["IOC", "FOK"], indirect=True)
def test_RejectLimitOrdersInAuction(
        param_req, context
):
    """
    Submit Limit order types which are not allowed during
    the Auction.
    """
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=5,
                                        price=10000,
                                        side="Buy",
                                        trader=context["traders"][0],
                                        tforce=param_req,
                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][0],
                                         ordRef=oref,
                                         price=10000,
                                         size=5,
                                         side="Buy",
                                         status="Rejected",
                                         tforce=param_req,
                                         ordtype="Limit",
                                         )
            is not None
    )


@pytest.mark.parametrize(
    "param_req",
    [("IOC", "IOCDuringAuction"), ("FOK", "FOKDuringAuction")],
    indirect=True,
)
def test_RejectMarketOrderInAuction(param_req, context):
    """
    Submitting Market order during an
    Auction period sets them to Rejected.
    """
    oref = ordersMod.Market_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=25,
                                         side="Sell",
                                         trader=context["traders"][0],
                                         tforce=param_req[0],
                                         )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][0],
                                         ordRef=oref,
                                         size=25,
                                         remaining=25,
                                         side="Sell",
                                         status="Rejected",
                                         reason=param_req[1],
                                         tforce=param_req[0],
                                         ordtype="Market",
                                         )
            is not None
    )


def test_RejectGFNOrders(
        context
):
    """
    Submits GFN orders during Auctions trading.
    Orders are Rejected.
    """
    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=5,
                                           side="Sell",
                                           price=10000,
                                           trader=context["traders"][1],
                                           tforce="GFN",
                                           )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][1],
                                         ordRef=ord_ref,
                                         size=5,
                                         side="Sell",
                                         status="Rejected",
                                         reason="GFNDuringAuction",
                                         tforce="GFN",
                                         ordtype="Limit",
                                         )
            is not None
    )


def test_SubmitNetworkOrderType(context):
    """
    User submits an order where Type is Network
    Order is rejected.
    """
    ordersMod.Sub_Args_Order(
        context,
        marketId=context["MarketID_Enacted"],
        size=20,
        side="Buy",
        tif="GTC",
        ordType="Network",
        errMsg="unauthorized order type",
    )


def test_Amend_GFA_SizePrice(
        context
):
    """
    Amends size and price of the GFA order.
    """

    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=6,
                                        price=12000,
                                        side="Buy",
                                        trader=context["traders"][0],
                                        tforce="GFA",
                                        )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][0],
                                          ordRef=oref,
                                          size=6,
                                          side="Buy",
                                          status="Active",
                                          tforce="GFA",
                                          ordtype="Limit",
                                          )

    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"],
                          trader=context["traders"][0],
                          orderId=ord_id,
                          price=5000,
                          sizeDelta=-3,
                          )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][0],
                                         ordRef=oref,
                                         price=5000,
                                         size=3,
                                         side="Buy",
                                         status="Active",
                                         tforce="GFA",
                                         ordtype="Limit",
                                         )
            is not None
    )


def test_Amend_GFA_ZeroSize(
        context
):
    """
    Amends size of the GFA order to 0.
    Order should be Cancelled.
    """

    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=5,
                                        price=10000,
                                        side="Buy",
                                        trader=context["traders"][0],
                                        tforce="GFA",
                                        )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][0],
                                          ordRef=oref,
                                          size=5,
                                          side="Buy",
                                          status="Active",
                                          tforce="GFA",
                                          ordtype="Limit",
                                          )

    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=ord_id, sizeDelta=-5
                          )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][0],
                                         ordRef=oref,
                                         size=5,
                                         side="Buy",
                                         status="Cancelled",
                                         tforce="GFA",
                                         ordtype="Limit",
                                         )
            is not None
    )


def test_Amend_GFA_NegSize(
        context
):
    """
    Amends size of the GFA order to less than original
    size.
    Order should be Cancelled.
    """

    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=5,
                                        price=10000,
                                        side="Buy",
                                        trader=context["traders"][0],
                                        tforce="GFA",
                                        )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][0],
                                          ordRef=oref,
                                          size=5,
                                          side="Buy",
                                          status="Active",
                                          tforce="GFA",
                                          ordtype="Limit",
                                          )

    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=ord_id,
                          sizeDelta=-10
                          )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][0],
                                         ordRef=oref,
                                         size=5,
                                         side="Buy",
                                         status="Cancelled",
                                         tforce="GFA",
                                         ordtype="Limit",
                                         )
            is not None
    )


def test_Amend_GTC_to_GFA(
        context
):
    """
    User attempts to amends GTC order to GFA order.
    Order cannot be amended.
    """

    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=5,
                                        price=8000,
                                        side="Buy",
                                        trader=context["traders"][0],
                                        tforce="GTC",
                                        )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][0],
                                          ordRef=oref,
                                          size=5,
                                          side="Buy",
                                          status="Active",
                                          tforce="GTC",
                                          ordtype="Limit",
                                          )

    ordersMod.Exception_Amend_Order(context,
                                    market=context["MarketID_Enacted"],
                                    trader=context["traders"][0],
                                    orderId=ord_id,
                                    timeInForce="GFA",
                                    errMsg="amend order failure",
                                    )

    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id,
                           marketId=context["MarketID_Enacted"],
                           partyId=traders[0],
                           size="5",
                           price="8000",
                           remaining="5",
                           tif="GTC",
                           status="Active",
                           side="Buy",
                           kind="Limit",
                           )


def test_Amend_GTT_to_GFA(
        context
):
    """
    User attempts to amends GTT order to GFA order.
    Order cannot be amended.
    """

    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=5,
                                        price=9000,
                                        side="Buy",
                                        trader=context["traders"][0],
                                        tforce="GTT",
                                        expireInSecs=120,
                                        )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][0],
                                          ordRef=oref,
                                          size=5,
                                          side="Buy",
                                          status="Active",
                                          tforce="GTT",
                                          ordtype="Limit",
                                          )

    ordersMod.Exception_Amend_Order(context,
                                    market=context["MarketID_Enacted"],
                                    trader=context["traders"][0],
                                    orderId=ord_id,
                                    timeInForce="GFA",
                                    errMsg="amend order failure",
                                    )

    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id,
                           marketId=context["MarketID_Enacted"],
                           partyId=traders[0],
                           size="5",
                           price="9000",
                           remaining="5",
                           tif="GTT",
                           status="Active",
                           side="Buy",
                           kind="Limit",
                           )


@pytest.mark.parametrize("param_req", ["IOC", "FOK"])
def test_Amend_GFA_to_FOK_IOC(
        param_req,
        context
):
    """
    User attempts to amends GFA order to IOC/FOK order
    during an Open Auction.
    Order cannot be amended.
    """

    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=25,
                                        price=1500,
                                        side="Buy",
                                        trader=context["traders"][1],
                                        tforce="GFA",
                                        )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][1],
                                          ordRef=oref,
                                          size=25,
                                          side="Buy",
                                          status="Active",
                                          tforce="GFA",
                                          ordtype="Limit",
                                          )

    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"],
                          trader=context["traders"][1],
                          orderId=ord_id,
                          timeInForce=param_req,
                          )

    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id,
                           marketId=context["MarketID_Enacted"],
                           partyId=traders[1],
                           size="25",
                           price="1500",
                           remaining="25",
                           tif="GFA",
                           status="Active",
                           side="Buy",
                           kind="Limit",
                           )


@pytest.mark.parametrize(
    "order_param",
    (
            [2, "Buy", traders[0], "GTC", "midPrice", -500],
            [6, "Buy", traders[1], "GTC", "bestBidPrice", -20],
            [2, "Sell", traders[2], "GTT", "bestOfferPrice", 3000],
    ),
    indirect=True,
)
def test_Amend_Pegged_to_GFA(
        context,
        order_param
):
    """
    User attempts to amends Pegged order to GFA order.
    Order cannot be amended.
    """

    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60

    oref, oid = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=order_param[0],
                                         side=order_param[1],
                                         trader=order_param[2],
                                         tforce=order_param[3],
                                         pegRef=order_param[4],
                                         pegOffset=order_param[5],
                                         expireInSecs=expireAt,
                                         )
    ordId = ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[2],
                                         side=order_param[1],
                                         size=order_param[0],
                                         status="Parked",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         pegOrdRef=order_param[4],
                                         pegOrdOff=order_param[5],
                                         )
    ordersMod.Exception_Amend_Order(context,
                                    market=context["MarketID_Enacted"],
                                    trader=order_param[2],
                                    orderId=ordId,
                                    timeInForce="GFA",
                                    errMsg="amend order failure",
                                    )

    order = ordersMod.Get_Order_ById(ordId)
    ordersMod.Verify_Order(context,
                           order,
                           id=ordId,
                           marketId=context["MarketID_Enacted"],
                           partyId=order_param[2],
                           side=order_param[1],
                           size=order_param[0],
                           price=0,
                           remaining=str(order_param[0]),
                           tif=order_param[3],
                           status="Parked",
                           kind="Limit",
                           )


def test_Amend_GFA_Pegged(
        context
):
    """
    Fails to amend GFA order to Pegged.
    """

    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=6,
                                        price=12000,
                                        side="Buy",
                                        trader=context["traders"][0],
                                        tforce="GFA",
                                        )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][0],
                                          ordRef=oref,
                                          size=6,
                                          side="Buy",
                                          status="Active",
                                          tforce="GFA",
                                          ordtype="Limit",
                                          )

    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"],
                          trader=context["traders"][0],
                          orderId=ord_id,
                          pegRef="bestBidPrice",
                          pegOff=500,
                          )

    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id,
                           marketId=context["MarketID_Enacted"],
                           partyId=traders[0],
                           side="Buy",
                           size=6,
                           price=12000,
                           tif="GFA",
                           status="Active",
                           kind="Limit",
                           )


@pytest.mark.parametrize("param_req", ["GFA", "GTC", "GTT"])
def test_Cancel_LimitInAuction(
        context, param_req
):
    """
    User Submits a valid Limit order during an Auction.
    Order is Active before being Cancelled by the user.
    Order status is set to Cancelled.
    """
    if param_req != "GTT":
        ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                                 market=context["MarketID_Enacted"],
                                                 size=10,
                                                 price=4000,
                                                 side="Sell",
                                                 trader=context["traders"][0],
                                                 tforce=param_req,
                                                 )
    else:
        ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                                 market=context["MarketID_Enacted"],
                                                 size=10,
                                                 price=4000,
                                                 side="Sell",
                                                 trader=context["traders"][0],
                                                 tforce=param_req,
                                                 expireInSecs=120,
                                                 )
    ordId = ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][0],
                                         size=10,
                                         price=4000,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce=param_req,
                                         ordtype="Limit",
                                         )
    assert isinstance(ordId, str)

    ordersMod.Cancel_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=ordId)
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][0],
                                         size=10,
                                         price=4000,
                                         status="Cancelled",
                                         ordRef=ord_ref_1,
                                         tforce=param_req,
                                         ordtype="Limit",
                                         )
            == ordId
    )


@pytest.mark.parametrize(
    "order_param",
    (
            [2, "Buy", traders[0], "GTC", "midPrice", -500],
            [6, "Buy", traders[1], "GTC", "bestBidPrice", -20],
            [2, "Sell", traders[2], "GTT", "bestOfferPrice", 3000],
    ),
    indirect=True,
)
def test_Cancel_PeggedInAuction(
        context,
        order_param,
):
    """
    User Submits Pegged order during an Auction.
    Order is Parked before being Cancelled by the user.
    Order status is set to Cancelled.
    """
    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60

    oref, oid = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=order_param[0],
                                         side=order_param[1],
                                         trader=order_param[2],
                                         tforce=order_param[3],
                                         pegRef=order_param[4],
                                         pegOffset=order_param[5],
                                         expireInSecs=expireAt,
                                         )
    ordId = ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[2],
                                         size=order_param[0],
                                         status="Parked",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         pegOrdRef=order_param[4],
                                         pegOrdOff=order_param[5],
                                         )
    ordersMod.Cancel_Order(context, market=context["MarketID_Enacted"], trader=order_param[2], orderId=ordId)
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[2],
                                         size=order_param[0],
                                         status="Cancelled",
                                         remaining=order_param[0],
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         )
            is not None
    )


@pytest.mark.parametrize(
    "order_param",
    [(100, "Buy", traders[1], "GTT", "bestBidPrice", 10, "bestStaticBidPrice")],
    indirect=True,
)
def test_Amend_Size_Pegged_InAuction(
        order_param,
        context
):
    """
    Pegged orders are Parked during the auction.
    User Amends the size of the order.
    Order is successfully amended.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    oref, oid = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=order_param[0],
                                         side=order_param[1],
                                         trader=order_param[2],
                                         tforce=order_param[3],
                                         pegRef=order_param[4],
                                         pegOffset=order_param[5],
                                         expireInSecs=expireAt,
                                         )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=order_param[2],
                                          size=order_param[0],
                                          price=0,
                                          status="Parked",
                                          ordRef=oref,
                                          tforce=order_param[3],
                                          ordtype="Limit",
                                          )
    time.sleep(3)
    expiresAt = utils.AddSubVegaTime(120)
    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"],
                          trader=order_param[2],
                          orderId=ord_id,
                          sizeDelta=15,
                          timeInForce=order_param[3],
                          expireInSecs=expiresAt,
                          )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[2],
                                         side=order_param[1],
                                         price=0,
                                         size=int(order_param[0]) + 15,
                                         status="Parked",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         amendVer="2",
                                         )
            is not None
    )


#
# @pytest.mark.full
# @pytest.mark.smoke
# def test_OpenAuction_Trade(
#         context
# ):
#     """
#     Orders during the Opening Auctions that have
#     uncrossed generate the trades
#     """
#     test_asset = context["AssetID_Enacted"]
#     infrabal = accountsMod.GetInfraAccountBal(test_asset)
#     auction_market = prep_data.market(context, continuous=False)
#     oref, oid = ordersMod.Limit_Order_Submit(context,
#                                         market=auction_market,
#                                         size=5,
#                                         price=9000,
#                                         side="Buy",
#                                         trader=context["traders"][2],
#                                         tforce="GFA"
#                                         )
#     assert ordersMod.CheckOrderOnStream(context,
#                                          market=auction_market,
#                                          trader=context["traders"][2],
#                                          size=5,
#                                          side='Buy',
#                                          price=9000,
#                                          status="Active",
#                                          ordRef=oref,
#                                          tforce="GFA",
#                                          ordtype="Limit",
#                                          )
#
#     ordersMod.Limit_Order_Submit(
#         context,
#         market=auction_market,
#         size=5,
#         side="Sell",
#         price=9000,
#         trader=context["traders"][3],
#         tforce="GFA",
#     )
#
#     oref, oid = ordersMod.Limit_Order_Submit(context,
#                                         market=auction_market,
#                                         size=4,
#                                         price=8000,
#                                         side="Buy",
#                                         trader=context["traders"][2],
#                                         tforce="GFA"
#                                         )
#
#     ord_id_1 = ordersMod.CheckOrderOnStream(context,
#                                             market=auction_market,
#                                             trader=context["traders"][2],
#                                             size=4,
#                                             side='Buy',
#                                             price=8000,
#                                             status="Active",
#                                             ordRef=oref,
#                                             tforce="GFA",
#                                             ordtype="Limit",
#                                             )
#     oref_1 = ordersMod.Limit_Order_Submit(context,
#                                           market=auction_market,
#                                           size=4,
#                                           side="Sell",
#                                           price=8000,
#                                           trader=context["traders"][3],
#                                           tforce="GFA",
#                                           )
#     ord_id_2 = ordersMod.CheckOrderOnStream(context,
#                                             market=auction_market,
#                                             trader=context["traders"][3],
#                                             size=4,
#                                             side='Sell',
#                                             price=8000,
#                                             status="Active",
#                                             ordRef=oref_1,
#                                             tforce="GFA",
#                                             ordtype="Limit",
#                                             )
#
#     ordersMod.Limit_Order_Submit(
#         context,
#         market=auction_market,
#         size=4,
#         price=3000,
#         side="Buy",
#         trader=context["traders"][4],
#         tforce="GFA",
#     )
#
#     oref, oid = ordersMod.Limit_Order_Submit(context,
#                                         market=auction_market,
#                                         size=3,
#                                         price=3000,
#                                         side="Sell",
#                                         trader=context["traders"][3],
#                                         tforce="GFA",
#                                         )
#     ord_id_3 = ordersMod.CheckOrderOnStream(context,
#                                             market=auction_market,
#                                             trader=context["traders"][3],
#                                             size=3,
#                                             price=3000,
#                                             side='Sell',
#                                             status="Active",
#                                             ordRef=oref,
#                                             tforce="GFA",
#                                             ordtype="Limit",
#                                             )
#
#     ordersMod.Limit_Order_Submit(
#         context,
#         market=auction_market,
#         size=10,
#         price=1950,
#         side="Buy",
#         trader=context["traders"][2],
#         tforce="GTC",
#     )
#     ordersMod.Limit_Order_Submit(
#         context,
#         market=auction_market,
#         size=20,
#         price=15900,
#         side="Sell",
#         trader=context["traders"][3],
#         tforce="GTC",
#     )
#
#     trade_events = utils.scan_events(busEventTypeDict.get("Trade")["Name"],
#                                         context=[],
#                                         tmout=time.time() + 10,
#                                         marketId=auction_market)
#
#     market_events = utils.scan_events(busEventTypeDict.get("MarketData")["Name"],
#                                          context=["TRADING_MODE_CONTINUOUS"],
#                                          tmout=time.time() + 10,
#                                          marketId=auction_market,
#                                          rows_reqd=1)
#
#     assert marketsTrading.FindTradeInEventBus(
#         context,
#         trade_events,
#         sOrdId=ord_id_3,
#         buyer=context["traders"][2],
#         seller=context["traders"][3],
#         price=8000,
#         size=3,
#     )
#     assert marketsTrading.FindTradeInEventBus(
#         context,
#         trade_events,
#         sOrdId=ord_id_2,
#         buyer=context["traders"][2],
#         seller=context["traders"][3],
#         price=8000,
#         size=2,
#     )
#     assert marketsTrading.FindTradeInEventBus(
#         context,
#         trade_events,
#         bOrdId=ord_id_1,
#         buyer=context["traders"][2],
#         seller=context["traders"][3],
#         price=8000,
#         size=2,
#     )
#     ordersMod.CheckOrdersAfterAuctionEnd(auction_market)
#     assert accountsMod.GetInfraAccountBal(test_asset) == infrabal
#     accountsMod.CheckMarketAcctBal(
#         marketId=auction_market,
#         acctype="Liquidity",
#         asset=test_asset,
#         balance="0",
#     )
#     accountsMod.CheckMarketAcctBal(
#         marketId=auction_market,
#         acctype="Insurance",
#         asset=test_asset,
#         balance="0",
#     )
#     marketsTrading.CalcAssertTargetStakeForMarket(validate=False,
#                                                   market_events=market_events,
#                                                   marketId=auction_market
#                                                   )
#

def test_OpenAuction_ContTrade(
        context
):
    """
    Orders from OpenAuction are first matched.
    Orders during Cont. trading period are then matched.
    """
    liqProvDict = dict()
    liqProvDict["provider"] = traders[1]
    liqProvDict["commitment"] = 5000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "1"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "1"],
    ]
    newMarketId = governMod.propose_new_market(context,
                                      proposer=traders[1],
                                      voter=traders[2],
                                      enactTimeOffset=20,
                                      state="Passed",
                                      assetId=context["AssetID_Enacted"],
                                      liqProv=liqProvDict,
                                      )
    (Mfee, Lfee, Ifee) = marketsTrading.GetFeeFactorForMarket(newMarketId)

    smkrFee = math.ceil(float(Mfee * 1200 * 4))
    sinfraFee = math.ceil(float(Ifee * 1200 * 4))
    sliqFee = math.ceil(float(Lfee * 1200 * 4))
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=2000,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GFA",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=2000,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GFA",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=1000,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=5000,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ebus = utils.scan_events(conftest.busEventTypeDict.get("Auction")["Val"],
                                marketId=newMarketId,
                                rows_reqd=1
                                )
    assert marketsTrading.EBusCheckAuctionEnd(ebus, marketId=newMarketId) is True
    marketsTrading.EndLiqMonAuct(context, newMarketId, traders)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Account")["Val"],
        conftest.busEventTypeDict.get("Trade")["Val"],
    ]
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=7)
    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                           market=newMarketId,
                                           size=4,
                                           price=1200,
                                           side="Buy",
                                           trader=context["traders"][1],
                                           tforce="GTC",
                                           )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=newMarketId,
                                          trader=context["traders"][1],
                                          ordRef=ord_ref,
                                          size=4,
                                          price=1200,
                                          side="Buy",
                                          status="Active",
                                          tforce="GTC",
                                          ordtype="Limit",
                                          )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=1200,
                                 side="Sell",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=newMarketId,
                                         trader=context["traders"][1],
                                         ordRef=ord_ref,
                                         size=4,
                                         price=1200,
                                         side="Buy",
                                         status="Filled",
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )

    trade_events = utils.scan_events(busEventTypeDict.get("Trade")["Name"],
                                        tmout=time.time() + 10,
                                        marketId=newMarketId)

    assert marketsTrading.FindTradeInEventBus(context,
                                              trade_events,
                                              bOrdId=ord_id,
                                              buyer=traders[1],
                                              seller=traders[0],
                                              price=1200,
                                              size=4,
                                              smkrFee=smkrFee,
                                              sinfraFee=sinfraFee,
                                              sliqFee=sliqFee,
                                              )

    account_events = utils.scan_events(busEventTypeDict.get("Account")["Name"],
                                          tmout=time.time() + 10,
                                          marketId=newMarketId)

    liqaccbalList = marketsTrading.GetAccBalListFromEBus(
        account_events,
        asset=context["AssetID_Enacted"],
        marketId=newMarketId,
        accType="Liquidity",
        owner="*",
    )
    assert 1440 in liqaccbalList
    infraaccbalList = marketsTrading.GetAccBalListFromEBus(
        account_events, asset=context["AssetID_Enacted"], accType="Infra", owner="*"
    )
    assert 5 in infraaccbalList


def test_OpenAuction_SelfTrade(
        context
):
    """
    Self-trade Orders from OpenAuction are matched
    on Uncrossing, but are Rejected in Continuous.
    """
    liqProvDict = dict()
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "1"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "1"],
    ]
    newMarketId = governMod.propose_new_market(context,
                                      proposer=traders[1],
                                      voter=traders[2],
                                      assetId=context["AssetID_Enacted"],
                                      enactTimeOffset=20,
                                      state="Passed",
                                      liqProv=liqProvDict,
                                      )
    r, i = ordersMod.Limit_Order_Submit(context,
                                        market=newMarketId,
                                        size=5,
                                        price=2000,
                                        side="Buy",
                                        trader=context["traders"][0],
                                        tforce="GFA",
                                        confirm_order=True
                                        )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=2000,
                                 side="Sell",
                                 trader=context["traders"][0],
                                 tforce="GFA",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=1000,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=6000,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )

    ebus = utils.scan_events(conftest.busEventTypeDict.get("Auction")["Val"],
                                marketId=newMarketId,
                                rows_reqd=1
                                )

    assert marketsTrading.EBusCheckAuctionEnd(ebus, marketId=newMarketId) is True
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    mprice = int(marketsTrading.GetMarkPrice(marketId=newMarketId))
    infrabal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=newMarketId,
                                               size=5,
                                               price=mprice * 2,
                                               side="Buy",
                                               trader=context["traders"][0],
                                               tforce="GTC",
                                               confirm_order=True
                                               )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=newMarketId,
                                         trader=context["traders"][0],
                                         ordRef=ord_ref,
                                         size=5,
                                         price=4000,
                                         side="Buy",
                                         status="Active",
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=newMarketId,
                                        size=5,
                                        price=mprice * 2,
                                        side="Sell",
                                        trader=context["traders"][0],
                                        tforce="GTC",
                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=newMarketId,
                                         trader=context["traders"][0],
                                         ordRef=oref,
                                         size=5,
                                         price=4000,
                                         side="Sell",
                                         status="Stopped",
                                         reason="SelfTrading",
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )
    assert accountsMod.GetInfraAccountBal(context["AssetID_Enacted"]) == infrabal
    accountsMod.CheckMarketAcctBal(
        marketId=newMarketId,
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
        balance="0",
    )


def test_OpenAuction_MarginCheckFail(
        context
):
    """
    Orders from OpenAuction have failed Margin check.
    There are no trades on Uncrossing
    """
    liqProvDict = dict()
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "1"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "1"],
    ]
    newMarketId = governMod.propose_new_market(context,
                                      proposer=traders[1],
                                      voter=traders[2],
                                      assetId=context["AssetID_Enacted"],
                                      enactTimeOffset=30,
                                      state="Passed",
                                      liqProv=liqProvDict,
                                      )
    for i in range(5):
        ordersMod.Limit_Order_Submit(context,
                                     market=newMarketId,
                                     size=50000000,
                                     price=20000000,
                                     side="Buy",
                                     trader=context["traders"][0],
                                     tforce="GFA",
                                     )
        ordersMod.Limit_Order_Submit(context,
                                     market=newMarketId,
                                     size=50000000,
                                     price=20000000,
                                     side="Sell",
                                     trader=context["traders"][1],
                                     tforce="GFA",
                                     )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=1000,
                                 side="Buy",
                                 trader=context["traders"][3],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=6000,
                                 side="Sell",
                                 trader=context["traders"][4],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=2000,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=2000,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ebus = utils.scan_events(conftest.busEventTypeDict.get("Auction")["Val"],
                                marketId=newMarketId,
                                rows_reqd=1
                                )
    assert marketsTrading.EBusCheckAuctionEnd(ebus, marketId=newMarketId) is True
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    trades = marketsTrading.GetTradesForMarket(newMarketId)
    assert len(trades) == 1, "There should be 1 trade for market: {}".format(
        newMarketId
    )


def test_WithdrawAllFundsDuringAuction(
        context
):
    """
    Orders during the Opening Auctions have been placed.
    Before the auction ends, user withdraw all the funds.
    """
    liqProvDict = dict()
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "1"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "1"],
    ]
    newAssetId = governMod.NewAsset(context, traders[0], traders[1])
    for trader in traders[:4]:
        pubKey = walletsMod.wallet_create_auth(trader, good_pass)
        astsMod.DepositAsset(context, partyId=trader, pubKey=pubKey, assetId=newAssetId, amount=100000)
    infrabalbeg = int(accountsMod.GetInfraAccountBal(context["AssetID_Enacted"]))

    newMarketId = governMod.propose_new_market(context,
                                      proposer=traders[1],
                                      voter=traders[2],
                                      assetId=newAssetId,
                                      enactTimeOffset=55,
                                      state="Passed",
                                      liqProv=liqProvDict,
                                      )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=2000,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=2000,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=10000,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GFA",
                                 )
    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                           market=newMarketId,
                                           size=5,
                                           side="Sell",
                                           price=10000,
                                           trader=context["traders"][1],
                                           tforce="GFA",
                                           )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=newMarketId,
                                          trader=context["traders"][1],
                                          ordRef=ord_ref,
                                          size=5,
                                          side="Sell",
                                          status="Active",
                                          tforce="GFA",
                                          ordtype="Limit",
                                          )

    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=10000,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GFA",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 side="Sell",
                                 price=10100,
                                 trader=context["traders"][1],
                                 tforce="GFA",
                                 )
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=newMarketId,
                                             size=4,
                                             price=3000,
                                             side="Buy",
                                             trader=context["traders"][2],
                                             tforce="GFA",
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=newMarketId,
                                         trader=context["traders"][2],
                                         size=4,
                                         price=3000,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GFA",
                                         ordtype="Limit",
                                         )
            is not None
    )
    assert ord_id is not None
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=newMarketId,
                                        size=3,
                                        price=3000,
                                        side="Sell",
                                        trader=context["traders"][3],
                                        tforce="GFA",
                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=newMarketId,
                                         trader=context["traders"][3],
                                         size=3,
                                         price=3000,
                                         status="Active",
                                         remaining=3,
                                         ordRef=oref,
                                         tforce="GFA",
                                         ordtype="Limit",
                                         )
            is not None
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=1000,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=60000,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    for trader in traders[:4]:
        accbal = int(
            accountsMod.GetPartyAccountBal(context, trader=trader, accType="General", asset=newAssetId)
        )
        if accbal:
            astsMod.WithdrawAsset(context, trader=trader, assetId=newAssetId, amount=accbal)
    auct_ebus = utils.scan_events(conftest.busEventTypeDict.get("Auction")["Val"],
                                     marketId=newMarketId,
                                     rows_reqd=1
                                     )
    assert marketsTrading.EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True
    assert accountsMod.GetInfraAccountBal(context["AssetID_Enacted"]) == infrabalbeg
    accountsMod.CheckMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
        balance="0",
    )


def test_NoCloseOutInOpenAuction(
        context
):
    """
    Two traders has a Long orders position.
    Other traders trade and the mark price goes below
    traders positions. Traders will not be
    closed out in the Opening Auction.
    """
    # Setup Auction

    ruser_4 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_4, good_pass)
    context["pubkeys"][ruser_4] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_4, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=500000
                         )
    ruser_5 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_5, good_pass)
    context["pubkeys"][ruser_5] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_5, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100
                         )
    print("5: ", pubKey)
    ruser_x = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_x, good_pass)
    context["pubkeys"][ruser_x] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_x, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100
                         )
    print("x: ", pubKey)
    ruser_6 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_6, good_pass)
    context["pubkeys"][ruser_6] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_6, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
                         )
    ruser_y = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_y, good_pass)
    context["pubkeys"][ruser_y] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_y, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
                         )
    ruser_10 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_10, good_pass)
    context["pubkeys"][ruser_10] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_10, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
                         )
    ruser_11 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_11, good_pass)
    context["pubkeys"][ruser_11] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_11, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
                         )
    liqProvDict = dict()
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "1"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "1"],
    ]
    newMarketId = governMod.propose_new_market(context,
                                      proposer=traders[1],
                                      voter=traders[2],
                                      assetId=context["AssetID_Enacted"],
                                      enactTimeOffset=70,
                                      state="Passed",
                                      liqProv=liqProvDict,
                                      )
    marketsTrading.CheckMarketData(marketId=newMarketId, state="OpenAuction")

    evtBusTypeList = [
        events.events.BusEventType.BUS_EVENT_TYPE_TRANSFER_RESPONSES,
        events.events.BusEventType.BUS_EVENT_TYPE_SETTLE_POSITION,
        events.events.BusEventType.BUS_EVENT_TYPE_SETTLE_DISTRESSED,
    ]
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList)
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId, size=5, price=100, side="Buy", trader=ruser_10, tforce="GTC"
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=100,
                                 side="Sell",
                                 trader=ruser_11,
                                 tforce="GTC",
                                 )
    time.sleep(3)
    logging.info("Step1. Trade orders at markPrice 150")
    for i in range(0, 2):
        ordersMod.Limit_Order_Submit(context,
                                     market=newMarketId,
                                     size=2,
                                     price=150,
                                     side="Buy",
                                     trader=ruser_4,
                                     tforce="GTC",
                                     )
    for i in range(0, 2):
        ordersMod.Limit_Order_Submit(context,
                                     market=newMarketId,
                                     size=2,
                                     price=150,
                                     side="Buy",
                                     trader=ruser_5,
                                     tforce="GTC",
                                     )
        ordersMod.Limit_Order_Submit(context,
                                     market=newMarketId,
                                     size=2,
                                     price=150,
                                     side="Sell",
                                     trader=ruser_6,
                                     tforce="GTC",
                                     )
    for i in range(0, 2):
        ordersMod.Limit_Order_Submit(context,
                                     market=newMarketId,
                                     size=2,
                                     price=150,
                                     side="Buy",
                                     trader=ruser_x,
                                     tforce="GTC",
                                     )
        ordersMod.Limit_Order_Submit(context,
                                     market=newMarketId,
                                     size=2,
                                     price=150,
                                     side="Sell",
                                     trader=ruser_y,
                                     tforce="GTC",
                                     )
    time.sleep(3)
    logging.info(
        "Step2. Trade orders at markPrice 120 " "creating volume for traders closeout"
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=33,
                                 price=120,
                                 side="Buy",
                                 trader=ruser_10,
                                 tforce="GTC",
                                 )
    marketsTrading.EBusGetAllEvents(ebus)


def test_MultipleOpenAuction(
        context
):
    """
    Two Opening Auctions are started at a very close time.
    Orders during the Opening Auctions that have
    uncrossed generate the trades in their respective markets.
    """
    infrabal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    evtBusTypeList = utils.scan_events(busEventTypeDict.get("Trade")["Name"],
                                          tmout=time.time() + 10,
                                          marketId=newMarketId)

    liqProvDict = dict()
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "1"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "1"],
    ]
    marketId = governMod.propose_new_market(context,
                                   proposer=traders[1],
                                   voter=traders[2],
                                   assetId=context["AssetID_Enacted"],
                                   state="Passed",
                                   enactTimeOffset=80,
                                   liqProv=liqProvDict,
                                   )
    auct_ebus = utils.scan_events(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=90
    )
    marketId_1 = governMod.propose_new_market(context,
                                     proposer=traders[1],
                                     voter=traders[2],
                                     assetId=context["AssetID_Enacted"],
                                     state="Passed",
                                     enactTimeOffset=60,
                                     liqProv=liqProvDict,
                                     )
    auct_ebus_1 = utils.scan_events(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=70
    )
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=75)
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=marketId, size=5, price=9000, side="Buy", trader=context["traders"][0],
                                        tforce="GFA"
                                        )
    ord_id_1 = ordersMod.CheckOrderOnStream(context,
                                            market=marketId,
                                            trader=context["traders"][0],
                                            size=5,
                                            price=9000,
                                            status="Active",
                                            ordRef=oref,
                                            tforce="GFA",
                                            ordtype="Limit",
                                            )

    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=marketId_1,
                                        size=5,
                                        price=9000,
                                        side="Buy",
                                        trader=context["traders"][0],
                                        tforce="GFA",
                                        )
    ord_id_4 = ordersMod.CheckOrderOnStream(context,
                                            market=marketId_1,
                                            trader=context["traders"][0],
                                            size=5,
                                            price=9000,
                                            status="Active",
                                            ordRef=oref,
                                            tforce="GFA",
                                            ordtype="Limit",
                                            )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=5,
                                 side="Sell",
                                 price=9000,
                                 trader=context["traders"][1],
                                 tforce="GFA",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId_1,
                                 size=5,
                                 side="Sell",
                                 price=9000,
                                 trader=context["traders"][1],
                                 tforce="GFA",
                                 )
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=marketId, size=4, price=8000, side="Buy", trader=context["traders"][0],
                                        tforce="GFA"
                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=marketId,
                                         trader=context["traders"][0],
                                         size=4,
                                         price=8000,
                                         status="Active",
                                         ordRef=oref,
                                         tforce="GFA",
                                         ordtype="Limit",
                                         )
            is not None
    )
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=marketId_1,
                                        size=4,
                                        price=8000,
                                        side="Buy",
                                        trader=context["traders"][0],
                                        tforce="GFA",
                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=marketId_1,
                                         trader=context["traders"][0],
                                         size=4,
                                         price=8000,
                                         status="Active",
                                         ordRef=oref,
                                         tforce="GFA",
                                         ordtype="Limit",
                                         )
            is not None
    )
    oref_1 = ordersMod.Limit_Order_Submit(context,
                                          market=marketId,
                                          size=4,
                                          side="Sell",
                                          price=8000,
                                          trader=context["traders"][1],
                                          tforce="GFA",
                                          )
    ord_id_2 = ordersMod.CheckOrderOnStream(context,
                                            market=marketId,
                                            trader=context["traders"][1],
                                            size=4,
                                            price=8000,
                                            status="Active",
                                            ordRef=oref_1,
                                            tforce="GFA",
                                            ordtype="Limit",
                                            )
    oref_1 = ordersMod.Limit_Order_Submit(context,
                                          market=marketId_1,
                                          size=4,
                                          side="Sell",
                                          price=8000,
                                          trader=context["traders"][1],
                                          tforce="GFA",
                                          )
    ord_id_5 = ordersMod.CheckOrderOnStream(context,
                                            market=marketId_1,
                                            trader=context["traders"][1],
                                            size=4,
                                            price=8000,
                                            status="Active",
                                            ordRef=oref_1,
                                            tforce="GFA",
                                            ordtype="Limit",
                                            )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=4,
                                 price=3000,
                                 side="Buy",
                                 trader=context["traders"][2],
                                 tforce="GFA",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId_1,
                                 size=4,
                                 price=3000,
                                 side="Buy",
                                 trader=context["traders"][2],
                                 tforce="GFA",
                                 )
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=marketId,
                                        size=3,
                                        price=3000,
                                        side="Sell",
                                        trader=context["traders"][1],
                                        tforce="GFA",
                                        )
    ord_id_3 = ordersMod.CheckOrderOnStream(context,
                                            market=marketId,
                                            trader=context["traders"][1],
                                            size=3,
                                            price=3000,
                                            status="Active",
                                            ordRef=oref,
                                            tforce="GFA",
                                            ordtype="Limit",
                                            )
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=marketId_1,
                                        size=3,
                                        price=3000,
                                        side="Sell",
                                        trader=context["traders"][1],
                                        tforce="GFA",
                                        )
    ord_id_6 = ordersMod.CheckOrderOnStream(context,
                                            market=marketId_1,
                                            trader=context["traders"][1],
                                            size=3,
                                            price=3000,
                                            status="Active",
                                            ordRef=oref,
                                            tforce="GFA",
                                            ordtype="Limit",
                                            )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=5,
                                 side="Sell",
                                 price=10000,
                                 trader=context["traders"][1],
                                 tforce="GFA",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=5,
                                 side="Buy",
                                 price=15100,
                                 trader=context["traders"][0],
                                 tforce="GFA",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId_1,
                                 size=5,
                                 side="Sell",
                                 price=10100,
                                 trader=context["traders"][1],
                                 tforce="GFA",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId_1,
                                 size=5,
                                 side="Buy",
                                 price=15000,
                                 trader=context["traders"][0],
                                 tforce="GFA",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId, size=5, price=2000, side="Buy", trader=context["traders"][0],
                                 tforce="GTC"
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=5,
                                 price=15500,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId_1,
                                 size=5,
                                 price=2000,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId_1,
                                 size=5,
                                 price=15500,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    assert marketsTrading.EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    # print(auctEvts)
    assert marketsTrading.EBusCheckAuctionEnd(auct_ebus_1, marketId=marketId_1) is True
    # print(auctEvts)
    tradeEvents = marketsTrading.EBusGetAllEvents(ebus)
    assert marketsTrading.FindTradeInEventBus(context,
                                              tradeEvents,
                                              sOrdId=ord_id_3,
                                              buyer=traders[0],
                                              seller=traders[1],
                                              price=9000,
                                              size=3,
                                              )
    assert marketsTrading.FindTradeInEventBus(context,
                                              tradeEvents,
                                              sOrdId=ord_id_2,
                                              buyer=traders[0],
                                              seller=traders[1],
                                              price=9000,
                                              size=2,
                                              )
    assert marketsTrading.FindTradeInEventBus(context,
                                              tradeEvents,
                                              bOrdId=ord_id_1,
                                              buyer=traders[0],
                                              seller=traders[1],
                                              price=9000,
                                              size=2,
                                              )
    assert marketsTrading.FindTradeInEventBus(context,
                                              tradeEvents,
                                              sOrdId=ord_id_6,
                                              buyer=traders[0],
                                              seller=traders[1],
                                              price=9000,
                                              size=3,
                                              )
    assert marketsTrading.FindTradeInEventBus(context,
                                              tradeEvents,
                                              sOrdId=ord_id_5,
                                              buyer=traders[0],
                                              seller=traders[1],
                                              price=9000,
                                              size=2,
                                              )
    assert marketsTrading.FindTradeInEventBus(context,
                                              tradeEvents,
                                              bOrdId=ord_id_4,
                                              buyer=traders[0],
                                              seller=traders[1],
                                              price=9000,
                                              size=2,
                                              )
    ordersMod.CheckOrdersAfterAuctionEnd(marketId)
    ordersMod.CheckOrdersAfterAuctionEnd(marketId_1)
    assert accountsMod.GetInfraAccountBal(context["AssetID_Enacted"]) == infrabal
    accountsMod.CheckMarketAcctBal(
        marketId=marketId,
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
        balance="0",
    )
    accountsMod.CheckMarketAcctBal(
        marketId=marketId,
        acctype="Insurance",
        asset=context["AssetID_Enacted"],
        balance="0",
    )
    accountsMod.CheckMarketAcctBal(
        marketId=marketId_1,
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
        balance="0",
    )
    accountsMod.CheckMarketAcctBal(
        marketId=marketId_1,
        acctype="Insurance",
        asset=context["AssetID_Enacted"],
        balance="0",
    )


def test_OpenAuction_CancelAllOrders(
        context
):
    """
    Orders during the Opening Auctions have been
    cancelled before they managed to uncross.
    No trades are generated for the market.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000000
                         )
    ruser_1 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000000
                         )
    liqProvDict = dict()
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "1"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "1"],
    ]
    marketId = governMod.propose_new_market(context,
                                   proposer=traders[1],
                                   voter=traders[2],
                                   assetId=context["AssetID_Enacted"],
                                   state="Passed",
                                   enactTimeOffset=40,
                                   liqProv=liqProvDict,
                                   )
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=marketId, size=5, price=9000, side="Buy", trader=ruser, tforce="GFA"
                                        )
    ordersMod.CheckOrderOnStream(context,
                                 market=marketId,
                                 trader=ruser,
                                 size=5,
                                 price=9000,
                                 status="Active",
                                 ordRef=oref,
                                 tforce="GFA",
                                 ordtype="Limit",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId, size=5, side="Sell", price=9000, trader=ruser_1, tforce="GFA"
                                 )

    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=marketId, size=4, price=8000, side="Buy", trader=ruser, tforce="GFA"
                                        )
    ordersMod.CheckOrderOnStream(context,
                                 market=marketId,
                                 trader=ruser,
                                 size=4,
                                 price=8000,
                                 status="Active",
                                 ordRef=oref,
                                 tforce="GFA",
                                 ordtype="Limit",
                                 )
    oref_1 = ordersMod.Limit_Order_Submit(context,
                                          market=marketId, size=4, side="Sell", price=8000, trader=ruser_1, tforce="GFA"
                                          )
    ordersMod.CheckOrderOnStream(context,
                                 market=marketId,
                                 trader=ruser_1,
                                 size=4,
                                 price=8000,
                                 status="Active",
                                 ordRef=oref_1,
                                 tforce="GFA",
                                 ordtype="Limit",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=4,
                                 price=3000,
                                 side="Buy",
                                 trader=ruser,
                                 tforce="GFA",
                                 )

    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=marketId, size=3, price=3000, side="Sell", trader=ruser_1, tforce="GFA"
                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=marketId,
                                         trader=ruser_1,
                                         size=3,
                                         price=3000,
                                         status="Active",
                                         ordRef=oref,
                                         tforce="GFA",
                                         ordtype="Limit",
                                         )
            is not None
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId, size=5, side="Sell", price=10001, trader=ruser, tforce="GFA"
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId, size=5, side="Buy", price=15001, trader=ruser, tforce="GFA"
                                 )
    ordersMod.Cancel_Order(context, market=marketId, trader=ruser)
    ordersMod.Cancel_Order(context, market=marketId, trader=ruser_1)
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId, size=5, price=2000, side="Buy", trader=context["traders"][1],
                                 tforce="GTC"
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=5,
                                 price=5500,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId, size=5, price=3500, side="Buy", trader=context["traders"][2],
                                 tforce="GTC"
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=5,
                                 price=2500,
                                 side="Sell",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )
    assert marketsTrading.EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    allEvents = marketsTrading.EBusGetAllEvents(ebus)
    marketsTrading.CalcAssertTargetStakeForMarket(
        validate=True, market_events=allEvents, marketId=marketId
    )
    jsons = ordersMod.GetOrdersByParty(context, ruser)
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert (
                jsons["orders"][i]["status"] == conftest.statusDict.get("Cancelled")["Name"]
        )
    jsons = ordersMod.GetOrdersByParty(context, ruser_1)
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert (
                jsons["orders"][i]["status"] == conftest.statusDict.get("Cancelled")["Name"]
        )


def test_OpenAuction_PeggedOrders(
        context
):
    """
    All of the Orders during the Opening Auctions
    are Pegged orders.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000000
                         )
    ruser_1 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000000
                         )
    liqProvDict = dict()
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "1"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "1"],
    ]
    marketId = governMod.propose_new_market(context,
                                   proposer=traders[1],
                                   voter=traders[2],
                                   assetId=context["AssetID_Enacted"],
                                   state="Passed",
                                   enactTimeOffset=30,
                                   liqProv=liqProvDict,
                                   )
    auct_evtBusTypeList = [conftest.busEventTypeDict.get("Auction")["Val"]]
    auct_ebus = utils.scan_events(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=22
    )

    for i in range(1, 10):
        ordersMod.Pegged_Order_Submit(context,
                                      market=marketId,
                                      size=i,
                                      side="Buy",
                                      trader=ruser_1,
                                      tforce="GTC",
                                      pegRef="bestBidPrice",
                                      pegOffset=-(15 * i),
                                      )
        ordersMod.Pegged_Order_Submit(context,
                                      market=marketId,
                                      size=i,
                                      side="Sell",
                                      trader=ruser_1,
                                      tforce="GTC",
                                      pegRef="bestOfferPrice",
                                      pegOffset=10 * i,
                                      )
        ordersMod.Pegged_Order_Submit(context,
                                      market=marketId,
                                      size=i,
                                      side="Buy",
                                      trader=ruser_1,
                                      tforce="GTC",
                                      pegRef="midPrice",
                                      pegOffset=-(5 * i),
                                      )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId, size=5, price=6500, side="Buy", trader=ruser, tforce="GTC"
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId, size=5, price=5500, side="Sell", trader=ruser_1, tforce="GTC"
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId, size=5, price=2000, side="Buy", trader=ruser, tforce="GTC"
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId, size=5, price=13500, side="Sell", trader=ruser_1, tforce="GTC"
                                 )
    assert marketsTrading.EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    for i in range(1, 10):
        ordersMod.Limit_Order_Submit(context,
                                     market=marketId,
                                     size=i,
                                     side="Sell",
                                     price=150 * i,
                                     trader=ruser,
                                     tforce="GTC",
                                     )
    for i in range(1, 20):
        ordersMod.Limit_Order_Submit(context,
                                     market=marketId,
                                     size=i,
                                     side="Buy",
                                     price=100 * i,
                                     trader=context["traders"][1],
                                     tforce="GTC",
                                     )


def test_OpenAuction_AmendOrders(
        context
):
    """
    Orders during the Opening Auctions have been
    amended before the uncrossing.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
                         )
    ruser_1 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
                         )
    liqProvDict = dict()
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "1"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "1"],
    ]
    marketId = governMod.propose_new_market(context,
                                   proposer=traders[1],
                                   voter=traders[2],
                                   assetId=context["AssetID_Enacted"],
                                   state="Passed",
                                   enactTimeOffset=40,
                                   liqProv=liqProvDict,
                                   )
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=marketId, size=15, price=7500, side="Buy", trader=ruser, tforce="GTC"
                                        )
    ordId = ordersMod.CheckOrderOnStream(context,
                                         market=marketId,
                                         trader=ruser,
                                         size=15,
                                         price=7500,
                                         status="Active",
                                         ordRef=oref,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
    time.sleep(3)
    ordersMod.Amend_Order(context,
                          market=marketId, trader=ruser, orderId=ordId, sizeDelta=75, timeInForce="GTC"
                          )
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=marketId, size=8, side="Sell", price=7600, trader=ruser_1, tforce="GTC"
                                        )
    ordId = ordersMod.CheckOrderOnStream(context,
                                         market=marketId,
                                         trader=ruser_1,
                                         size=8,
                                         price=7600,
                                         status="Active",
                                         ordRef=oref,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
    ordersMod.Amend_Order(context,
                          market=marketId, trader=ruser_1, orderId=ordId, price=7200, sizeDelta=92
                          )

    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=marketId, size=14, price=8000, side="Buy", trader=ruser, tforce="GFA"
                                        )
    ordId = ordersMod.CheckOrderOnStream(context,
                                         market=marketId,
                                         trader=ruser,
                                         size=14,
                                         price=8000,
                                         status="Active",
                                         ordRef=oref,
                                         tforce="GFA",
                                         ordtype="Limit",
                                         )

    ordersMod.Amend_Order(context, market=marketId, trader=ruser, orderId=ordId, sizeDelta=86)
    oref_1 = ordersMod.Limit_Order_Submit(context,
                                          market=marketId, size=77, side="Sell", price=1500, trader=ruser_1,
                                          tforce="GTC"
                                          )
    ordId = ordersMod.CheckOrderOnStream(context,
                                         market=marketId,
                                         trader=ruser_1,
                                         size=77,
                                         price=1500,
                                         status="Active",
                                         ordRef=oref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )

    ordersMod.Amend_Order(context,
                          market=marketId, trader=ruser_1, orderId=ordId, sizeDelta=23, price=2550
                          )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=16,
                                 price=7950,
                                 side="Buy",
                                 trader=ruser,
                                 tforce="GTC",
                                 )
    oref, oid = ordersMod.Pegged_Order_Submit(context,
                                         market=marketId,
                                         size=17,
                                         side="Buy",
                                         trader=ruser_1,
                                         tforce="GTC",
                                         pegRef="bestBidPrice",
                                         pegOffset=-800,
                                         )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=marketId,
                                          trader=ruser_1,
                                          size=17,
                                          price=0,
                                          status="Parked",
                                          ordRef=oref,
                                          tforce="GTC",
                                          ordtype="Limit",
                                          )

    ordersMod.Amend_Order(context,
                          market=marketId,
                          trader=ruser_1,
                          orderId=ord_id,
                          sizeDelta=-2,
                          pegRef="Unspecified",
                          pegOff=-100,
                          )
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=marketId, size=30, price=6200, side="Sell", trader=ruser_1, tforce="GFA"
                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=marketId,
                                         trader=ruser_1,
                                         size=30,
                                         price=6200,
                                         status="Active",
                                         ordRef=oref,
                                         tforce="GFA",
                                         ordtype="Limit",
                                         )
            is not None
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId, size=45, side="Sell", price=6000, trader=ruser, tforce="GFA"
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId, size=95, side="Buy", price=3970, trader=ruser, tforce="GTC"
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId, size=5, price=3500, side="Buy", trader=context["traders"][0],
                                 tforce="GTC"
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=5,
                                 price=2500,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId, size=5, price=1000, side="Buy", trader=context["traders"][2],
                                 tforce="GTC"
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=5,
                                 price=10000,
                                 side="Sell",
                                 trader=context["traders"][3],
                                 tforce="GTC",
                                 )

    auct_ebus = utils.scan_events(conftest.busEventTypeDict.get("Auction")["Val"],
                                     marketId=newMarketId,
                                     rows_reqd=1
                                     )
    market_events = utils.scan_events(busEventTypeDict.get("MarketData")["Name"],
                                         search_list=["TRADING_MODE_CONTINUOUS"],
                                         tmout=time.time() + 10,
                                         marketId=marketId,
                                         rows_reqd=1)
    risk_events = utils.scan_events(busEventTypeDict.get("RiskFactor")["Name"],
                                       search_list=["TRADING_MODE_CONTINUOUS"],
                                       tmout=time.time() + 10,
                                       marketId=marketId,
                                       rows_reqd=1)

    assert marketsTrading.EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    allEvents = marketsTrading.EBusGetAllEvents(market_events + risk_events)
    marketsTrading.CalcAssertTargetStakeForMarket(market_events=allEvents, marketId=marketId)


def test_NoFundsPeggedOrdersAuction(
        context
):
    """
    Pegged Orders during the Opening Auctions have been placed.
    with the user who have no funds in General account.
    """

    newAssetId = governMod.NewAsset(context, traders[0], traders[1])
    for trader in traders[:3]:
        pubKey = walletsMod.wallet_create_auth(trader, good_pass)
        astsMod.DepositAsset(context,
                             partyId=trader, pubKey=pubKey, assetId=newAssetId, amount=100000000
                             )
    users = []
    for j in range(2):
        users.append(utils.stringRand(10))
    for trader in users:
        pubKey = walletsMod.wallet_create_auth(trader, good_pass)
        astsMod.DepositAsset(context, partyId=trader, pubKey=pubKey, assetId=newAssetId, amount=1)
    auct_evtBusTypeList = [conftest.busEventTypeDict.get("Auction")["Val"]]
    auct_ebus = utils.scan_events(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=45
    )
    liqProvDict = dict()
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "1"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "1"],
    ]
    newMarketId = governMod.propose_new_market(context,
                                      proposer=traders[1],
                                      voter=traders[2],
                                      assetId=newAssetId,
                                      state="Passed",
                                      enactTimeOffset=35,
                                      liqProv=liqProvDict,
                                      )
    for i in range(1, 5):
        ordersMod.Pegged_Order_Submit(context,
                                      market=newMarketId,
                                      size=i * 10,
                                      side="Buy",
                                      trader=users[0],
                                      tforce="GTC",
                                      pegRef="bestBidPrice",
                                      pegOffset=-(15 * i),
                                      )
        ordersMod.Pegged_Order_Submit(context,
                                      market=newMarketId,
                                      size=i * 10,
                                      side="Sell",
                                      trader=users[1],
                                      tforce="GTC",
                                      pegRef="bestOfferPrice",
                                      pegOffset=10 * i,
                                      )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=2500,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=2500,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=2000,
                                 side="Buy",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=5,
                                 price=9500,
                                 side="Sell",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    assert marketsTrading.EBusCheckAuctionEnd(auct_ebus, marketId=newMarketId) is True
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=10,
                                 price=20000,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=20,
                                 price=21000,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=10,
                                 price=19500,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId,
                                 size=20,
                                 price=19000,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    time.sleep(3)
    for user in users:
        jsons = ordersMod.GetOrdersByParty(context, user)
        if not jsons["orders"]:
            assert False, "Expected orders but got none"
        for i in range(0, len(jsons["orders"])):
            assert (
                    jsons["orders"][i]["status"]
                    == conftest.statusDict.get("Rejected")["Name"]
            )


def test_OpenAuction_MatchAll(
        context
):
    """
    All of the Orders during the Opening Auctions have
    uncrossed generating the trades. There are no
    orders to cancel.
    """
    liqProvDict = dict()
    liqProvDict["commitment"] = 1000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "5"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "5"],
    ]
    infrabal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    marketId = governMod.propose_new_market(context,
                                   proposer=traders[1],
                                   voter=traders[2],
                                   assetId=context["AssetID_Enacted"],
                                   state="Passed",
                                   enactTimeOffset=40,
                                   liqProv=liqProvDict,
                                   )
    for i in range(5):
        oref, oid = ordersMod.Limit_Order_Submit(context,
                                            market=marketId,
                                            size=3 + i,
                                            price=(i + 1) * 5000,
                                            side="Buy",
                                            trader=traders[i],
                                            tforce="GFA",
                                            )
        assert (
                ordersMod.CheckOrderOnStream(context,
                                             market=marketId,
                                             trader=traders[i],
                                             size=3 + i,
                                             price=(i + 1) * 5000,
                                             status="Active",
                                             ordRef=oref,
                                             tforce="GFA",
                                             ordtype="Limit",
                                             )
                is not None
        )
    for i in range(4, -1, -1):
        oref, oid = ordersMod.Limit_Order_Submit(context,
                                            market=marketId,
                                            size=3 + i,
                                            price=(i + 1) * 1000,
                                            side="Sell",
                                            trader=traders[i],
                                            tforce="GFA",
                                            )
        assert (
                ordersMod.CheckOrderOnStream(context,
                                             market=marketId,
                                             trader=traders[i],
                                             size=3 + i,
                                             price=(i + 1) * 1000,
                                             status="Active",
                                             ordRef=oref,
                                             tforce="GFA",
                                             ordtype="Limit",
                                             )
                is not None
        )
    ordersMod.CheckOrdersAfterAuctionEnd(marketId)
    assert accountsMod.GetInfraAccountBal(context["AssetID_Enacted"]) == infrabal
    accountsMod.CheckMarketAcctBal(
        marketId=marketId,
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
        balance="0",
    )
    accountsMod.CheckMarketAcctBal(
        marketId=marketId,
        acctype="Insurance",
        asset=context["AssetID_Enacted"],
        balance="0",
    )


def test_OpenAuct_WithdrawAllPeggedOrders(
        context
):
    """
    All of the Orders during the Opening Auctions
    are Pegged orders. At the end of the auction
    traders with Pegged orders withdraw all of the funds.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000000
                         )
    ruser_1 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_1, good_pass)
    print(pubKey)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000000
                         )
    liqProvDict = dict()
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "1"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "1"],
    ]
    marketId = governMod.propose_new_market(context,
                                   proposer=traders[1],
                                   voter=traders[2],
                                   assetId=context["AssetID_Enacted"],
                                   state="Passed",
                                   enactTimeOffset=40,
                                   liqProv=liqProvDict,
                                   )
    for i in range(1, 2):
        ordersMod.Pegged_Order_Submit(context,
                                      market=marketId,
                                      size=i,
                                      side="Buy",
                                      trader=ruser_1,
                                      tforce="GTC",
                                      pegRef="bestBidPrice",
                                      pegOffset=-(15 * i),
                                      )
        ordersMod.Pegged_Order_Submit(context,
                                      market=marketId,
                                      size=i,
                                      side="Sell",
                                      trader=ruser_1,
                                      tforce="GTC",
                                      pegRef="bestOfferPrice",
                                      pegOffset=10 * i,
                                      )
        ordersMod.Limit_Order_Submit(context,
                                     market=marketId,
                                     size=3 + i,
                                     price=(i + 1) * 1000,
                                     side="Sell",
                                     trader=ruser,
                                     tforce="GTC",
                                     )
    time.sleep(3)
    accbal = int(
        accountsMod.GetPartyAccountBal(
            trader=ruser_1, accType="General", asset=context["AssetID_Enacted"]
        )
    )
    if accbal:
        astsMod.WithdrawAsset(context, trader=ruser_1, assetId=context["AssetID_Enacted"], amount=accbal)
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=10,
                                 price=2500,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=20,
                                 price=2100,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=10,
                                 price=1950,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=20,
                                 price=5900,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    auct_ebus = utils.scan_events(conftest.busEventTypeDict.get("Auction")["Val"],
                                     marketId=newMarketId,
                                     rows_reqd=1
                                     )
    assert marketsTrading.EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=100,
                                 price=6500,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=20,
                                 price=7000,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )


def test_AuctPosCloseNoCollateral(
        context
):
    """
    During an Opening Auction trader places trades
    so that his position ends up 0 on Uncrossing.
    Both General and Margin accounts are as just before
    the auction.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=17000
                         )
    liqProvDict = dict()
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "1"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "1"],
    ]
    marketId = governMod.propose_new_market(context,
                                   proposer=traders[1],
                                   voter=traders[2],
                                   assetId=context["AssetID_Enacted"],
                                   state="Passed",
                                   enactTimeOffset=20,
                                   liqProv=liqProvDict,
                                   )

    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=marketId, size=10, price=2500, side="Buy", trader=ruser,
                                             tforce="GTC"
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=marketId,
                                         trader=ruser,
                                         size=10,
                                         price=2500,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=marketId,
                                        size=10,
                                        price=2500,
                                        side="Sell",
                                        trader=context["traders"][1],
                                        tforce="GTC",
                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=marketId,
                                         trader=context["traders"][1],
                                         size=10,
                                         price=2500,
                                         status="Active",
                                         ordRef=oref,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=10,
                                 side="Buy",
                                 price=2500,
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId, size=10, side="Sell", price=2500, trader=ruser, tforce="GTC"
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=10,
                                 price=1950,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=20,
                                 price=5900,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    auct_ebus = utils.scan_events(conftest.busEventTypeDict.get("Auction")["Val"],
                                     marketId=newMarketId,
                                     rows_reqd=1
                                     )
    assert marketsTrading.EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    time.sleep(5)
    ov = int(marketsTrading.GetPartyPosition(context, trader=ruser, posFld="openVolume"))
    assert ov == 0, f"Expected Open Vol: {ov}"
    assert accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID_Enacted"]) == "17000"
    assert accountsMod.GetPartyAccountBal(context, ruser, "Margin", context["AssetID_Enacted"]) == "0"


def test_LiqMonAuction_NoUncrossOnGFA(
        context
):
    """
    GFA Orders during the Liq Mon Auctions have been
    placed.
    Market is in Liq Mon auction until bestBid/Ask are set.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000000
                         )
    ruser_1 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000000
                         )
    liqProvDict = dict()
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "1"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "1"],
    ]
    marketId = governMod.propose_new_market(context,
                                   proposer=traders[1],
                                   voter=traders[2],
                                   assetId=context["AssetID_Enacted"],
                                   state="Passed",
                                   enactTimeOffset=20,
                                   liqProv=liqProvDict,
                                   )
    ordersMod.EndAuctionPriceAndLiquidity(context, marketId, traders)
    marketsTrading.CheckMarketData(marketId=marketId, state="MonitorAuction")
    # evtBusTypeList = [conftest.busEventTypeDict.get('RiskFactor')['Val'],
    #                   conftest.busEventTypeDict.get('MarketData')['Val']]
    # ebus = utils.scan_events(
    #     grpc_stub_trd_data, evtBusTypeList,
    #     marketId=marketId,
    #     tmout=35)
    # auct_evtBusTypeList = [conftest.busEventTypeDict.get('Auction')['Val']]
    # auct_ebus = utils.scan_events(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=32)
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=marketId, size=5, price=9000, side="Buy", trader=ruser, tforce="GFA"
                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=marketId,
                                         trader=ruser,
                                         size=5,
                                         price=9000,
                                         status="Active",
                                         ordRef=oref,
                                         tforce="GFA",
                                         ordtype="Limit",
                                         )
            is not None
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId, size=5, side="Sell", price=9000, trader=ruser_1, tforce="GFA"
                                 )

    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=marketId, size=4, price=8000, side="Buy", trader=ruser, tforce="GFA"
                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=marketId,
                                         trader=ruser,
                                         size=4,
                                         price=8000,
                                         status="Active",
                                         ordRef=oref,
                                         tforce="GFA",
                                         ordtype="Limit",
                                         )
            is not None
    )
    marketsTrading.CheckMarketData(marketId=marketId, state="MonitorAuction")
    # oref_1 = ordersMod.Limit_Order_Submit(context,
    #     market=marketId, size=4, side='Sell',
    #     price=8000,
    #     trader=ruser_1,
    #     tforce='GFA')
    # ordersMod.CheckOrderOnStream(context,market=marketId,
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
    # oref, oid = ordersMod.Limit_Order_Submit(context,market=marketId,
    #                           size=3,
    #                           price=3000,
    #                           side='Sell',
    #                           trader=ruser_1,
    #                           tforce='GFA')
    # assert ordersMod.CheckOrderOnStream(context,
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
    #                    trader=context["traders"][1],
    #                    tforce='GTC')
    # Limit_Order_Submit(market=marketId,
    #                    size=5,
    #                    price=5500,
    #                    side='Sell',
    #                    trader=context["traders"][1],
    #                    tforce='GTC')
    # Limit_Order_Submit(market=marketId,
    #                    size=5,
    #                    price=3500,
    #                    side='Buy',
    #                    trader=context["traders"][2],
    #                    tforce='GTC')
    # Limit_Order_Submit(market=marketId,
    #                    size=5,
    #                    price=2500,
    #                    side='Sell',
    #                    trader=context["traders"][2],
    #                    tforce='GTC')
    # assert marketsTrading.EBusCheckAuctionEnd(auct_ebus, marketId=marketId) is True
    # allEvents = marketsTrading.EBusGetAllEvents(ebus)
    # marketsTrading.CalcAssertTargetStakeForMarket(validate=True,
    #                                busEvents=allEvents,
    #                                marketId=marketId)
    # jsons = ordersMod.GetOrdersByParty(context,ruser)
    # if not jsons['orders']:
    #     assert False, "Expected orders but got none"
    # for i in range(0, len(jsons['orders'])):
    #     assert jsons['orders'][i]['status'] == conftest.statusDict.get(
    #         'Cancelled')['Name']
    # jsons = ordersMod.GetOrdersByParty(context,ruser_1)
    # if not jsons['orders']:
    #     assert False, "Expected orders but got none"
    # for i in range(0, len(jsons['orders'])):
    #     assert jsons['orders'][i]['status'] == conftest.statusDict.get(
    #         'Cancelled')['Name']


def test_LiqMonAuction_SelfTrade(
        context
):
    """
    Self-trade Orders from Liq Mon Auction are matched
    on Uncrossing
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=5000000
                         )
    astsMod.DepositAsset(context, partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Auction")["Val"],
        conftest.busEventTypeDict.get("Txfer")["Val"],
    ]
    liqProvDict = dict()
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "1"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "1"],
    ]
    newMarketId = governMod.propose_new_market(context,
                                      proposer=ruser,
                                      voter=traders[2],
                                      assetId=context["AssetID_Enacted"],
                                      enactTimeOffset=20,
                                      state="Passed",
                                      liqProv=liqProvDict,
                                      )
    ordersMod.EndAuctionPriceAndLiquidity(context, newMarketId, traders)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="MonitorAuction")
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=7)
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId, size=5, price=2000, side="Buy", trader=ruser, tforce="GTC"
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId, size=5, price=2000, side="Sell", trader=ruser, tforce="GTC"
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId, size=5, price=1900, side="Buy", trader=ruser, tforce="GTC"
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=newMarketId, size=5, price=1950, side="Sell", trader=ruser, tforce="GTC"
                                 )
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
    allevts = marketsTrading.EBusGetAllEvents(ebus)
    print(allevts)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    lp = marketsTrading.GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert len(lpdict.get("buys")) == len(lpdict.get("sells")) == 1
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    assert (
            accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
            == "26000"
    )
    lpPartyList = marketsTrading.GetMarketData(newMarketId, "liqProviderParties")
    assert lpPartyList != [], f"No LP party for market: {newMarketId}"
    txfrList = marketsTrading.GetTxfrBalListFromEBus(allevts, toAcct=lpPartyList[0])
    lfeedistList = [(conftest.txferTypeDict.get("LiqDistFee")["Name"], 2964)]
    if txfrList:
        txfrFList = [x in txfrList for x in lfeedistList]
    else:
        assert False, f"No liq fee txfer for: {pubKey}"
    assert any(txfrFList), f"No liq. fee distrib for party: {lpPartyList[0]}"

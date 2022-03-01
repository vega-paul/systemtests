import math
import time

import pytest

from managers import layer
from modules import grpc_stub_trd_data
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.walletMod import walletsMod
from settings import *
from tests import conftest

prep_data = layer.Prep_data()


@pytest.fixture(autouse=True, scope='module')
def setup(context):
    prep_data.traders(context, count=1, deposit=True, new_trader_set=True, trader_type='whales')
    prep_data.traders(context, count=5, deposit=True, new_trader_set=True)
    prep_data.market(context, create_new=True)
    return


@pytest.fixture(scope='module')
def traders(context,
            setup):
    return prep_data.traders(context, count=5)


@pytest.fixture(scope='module')
def trader(traders):
    return traders[0]


@pytest.fixture(scope='function')
def market(context):
    return prep_data.market(context, reset=True)


@pytest.fixture(scope='function')
def auction_market(context):
    return prep_data.market(context, prefix="MarketAuction", continuous=False, reset=True)


# @pytest.mark.parametrize(
#     "order_param",
#     ([200, "Sell", traders[2], "GTC", "bestOfferPrice", 3000, "bestStaticOfferPrice"],),
#     indirect=True,
# )
@pytest.mark.skip(reason="allow bvt to run")
def test_WithdrawAllUnParkPegged(
        context,
        order_param,
):
    """
    Trader submits Pegged order and withdraw all the
    funds before order becomes Active. Limit order
    is placed and Pegged order is UnParked.
    Order is Rejected.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
                         )
    accs = conftest.acc_sub(
        "!",
        context["pubkeys"][ruser],
        context["AssetID_Enacted"],
        "General")

    oref, oid = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=order_param[0],
                                         side=order_param[1],
                                         trader=ruser,
                                         tforce=order_param[3],
                                         pegRef=order_param[4],
                                         pegOffset=order_param[5],
                                         )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=ruser,
                                         size=order_param[0],
                                         side=order_param[1],
                                         price=0,
                                         status="Parked",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         )
            is not None
    )
    time.sleep(3)
    bal = accountsMod.GetPartyAccountBal(
        context,
        trader=ruser, accType="General", asset=context["AssetID_Enacted"]
    )
    astsMod.WithdrawAsset(context, trader=ruser, assetId=context["AssetID_Enacted"], amount=int(bal))
    assert accountsMod.GetSubStreamAcc(
        accs, context["AssetID_Enacted"], "General", 0
    ), "General acc bal for asset: {} not set to 0".format(context["AssetID_Enacted"])
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=10,
                                 price=25000,
                                 side="Sell",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )
    evtBusTypeList = [conftest.busEventTypeDict.get("Order")["Val"]]
    ebus_ord = utils.scan_events(
        grpc_stub_trd_data, evtBusTypeList, tmout=15
    )
    ordersMod.EndAuctionBidAsk(context, context["MarketID_Enacted"], traders)
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=10,
                                 price=25000,
                                 side="Buy",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)
    # time.sleep(3)
    # order = ordersMod.Get_Order_ById(ordId)
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=ruser,
                                         size=order_param[0],
                                         side=order_param[1],
                                         status="Rejected",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         reason="MarginCheckFailed",
                                         ebusOrdList=ordEvts,
                                         )
            is not None
    )
    ordersMod.Cancel_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0])
    ordersMod.Cancel_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][1])
    ordersMod.Cancel_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][2])
    time.sleep(3)


@pytest.mark.full
@pytest.mark.parametrize(
    "order_param",
    (
            {
                "size": 2,
                "side": "Sell",
                "tif": "GTC",
                "peg_ref": "bestOfferPrice",
                "peg_off": 3000,
                # "bestStaticOfferPrice",
            },
    )
)
def test_ParkActiveRefExpirePegged(
        context,
        order_param,
        traders,
        auction_market,
):
    """
    Check Active Pegged orders gets Parked when reference
    order expires.
    """
    ordersMod.Limit_Order_Submit(context,
                                 market=auction_market,
                                 size=10,
                                 price=24000,
                                 side="Buy",
                                 trader=traders[1],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=auction_market,
                                 size=10,
                                 price=25000,
                                 side="Sell",
                                 trader=traders[2],
                                 tforce="GTT",
                                 expireInSecs=6,
                                 )

    oref, oid = ordersMod.Pegged_Order_Submit(context,
                                         market=auction_market,
                                         size=order_param["size"],
                                         side=order_param["side"],
                                         trader=traders[2],
                                         tforce=order_param["tif"],
                                         pegRef=order_param["peg_ref"],
                                         pegOffset=order_param["peg_off"],
                                         )
    assert ordersMod.CheckOrderOnStream(context,
                                        market=auction_market,
                                        trader=traders[2],
                                        size=order_param["size"],
                                        side=order_param["side"],
                                        price=0,
                                        status="Parked",
                                        ordRef=oref,
                                        tforce=order_param["tif"],
                                        ordtype="Limit",
                                        )

@pytest.mark.pegged
@pytest.mark.full
@pytest.mark.parametrize(
    "order_param",
    (
            {
                "size": 2,
                "side": "Sell",
                "tif": "GTT",
                "peg_ref": "bestOfferPrice",
                "peg_off": 3000,
                # "bestStaticOfferPrice",
            },
            {
                "size": 5,
                "side": "Buy",
                "tif": "GTT",
                "peg_ref": "midPrice",
                "peg_off": 500,
                # "staticMidPrice"
            },
    ),
    indirect=True,
)
def test_TimeExpireParkedPeggedOrder(
        context,
        order_param,
        trader,
        auction_market,
):
    """
    0037-OPEG-008
    Check Parked Pegged orders expires as per expiresAt timestamp.
    """

    expireAt = None
    if order_param["tif"] == "GTT":
        expireAt = 6
    oref, oid = ordersMod.Pegged_Order_Submit(context,
                                         market=auction_market,
                                         size=order_param["size"],
                                         side=order_param["side"],
                                         trader=trader,
                                         tforce=order_param["tif"],
                                         pegRef=order_param["peg_ref"],
                                         pegOffset=order_param["peg_off"],
                                         expireInSecs=expireAt,
                                         )
    order = ordersMod.Get_Order_ByRef(oref)
    logging.info(f"Order is in state: {order}")
    assert ordersMod.CheckOrderOnStream(context,
                                        market=auction_market,
                                        trader=trader,
                                        size=order_param["size"],
                                        side=order_param["side"],
                                        price=0,
                                        status="Parked",
                                        ordRef=oref,
                                        tforce=order_param["tif"],
                                        ordtype="Limit",
                                        )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=auction_market,
                                        trader=trader,
                                        size=order_param["size"],
                                        price=0,
                                        side=order_param["side"],
                                        status="Expired",
                                        ordRef=oref,
                                        tforce=order_param["tif"],
                                        ordtype="Limit",
                                        )


@pytest.mark.pegged
@pytest.mark.full
@pytest.mark.parametrize(
    "order_param",
    (
            {
                "size": 2,
                "side": "Sell",
                "tif": "GTT",
                "peg_ref": "bestOfferPrice",
                "peg_off": 3000,
                # "bestStaticOfferPrice",
            },
            {
                "size": 5,
                "side": "Buy",
                "tif": "GTT",
                "peg_ref": "midPrice",
                "peg_off": 500,
                # "staticMidPrice"
            },
    ),
    indirect=True,
)
def test_TimeExpireActivePeggedOrder(
        context,
        order_param,
        trader,
):
    """
    0037-OPEG-008
    Check Parked Pegged orders expires as per expiresAt timestamp.
    """

    expireAt = None
    if order_param["tif"] == "GTT":
        expireAt = 6
    oref, oid = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=order_param["size"],
                                         side=order_param["side"],
                                         trader=trader,
                                         tforce=order_param["tif"],
                                         pegRef=order_param["peg_ref"],
                                         pegOffset=order_param["peg_off"],
                                         expireInSecs=expireAt,
                                         )
    order = ordersMod.Get_Order_ByRef(oref)
    logging.info(f"Order is in state: {order}")
    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=trader,
                                        size=order_param["size"],
                                        side=order_param["side"],
                                        price=0,
                                        status="Active",
                                        ordRef=oref,
                                        tforce=order_param["tif"],
                                        ordtype="Limit",
                                        )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=trader,
                                        size=order_param["size"],
                                        price=0,
                                        side=order_param["side"],
                                        status="Expired",
                                        ordRef=oref,
                                        tforce=order_param["tif"],
                                        ordtype="Limit",
                                        )


@pytest.mark.pegged
@pytest.mark.full
def test_pegged_order_position_maintained_when_other_refs_change(
        context,
        traders,
        market,
):
    """
    0037-OPEG-009, 0037-OPEG-010
    Pegged orders are not repriced and do not lose time priority when their specific reference price is unchanged,
    even if other peg reference prices move.
    """
    # Create new reference bestOfferPrice order. Size 1.
    # Create a pegged order at that reference, which should be behind that. Size 1.
    # Create another order at the same price, which should be behind both. Size 1.
    # Order book has depth 3 at this price.
    o1_ref, o1_id = ordersMod.Limit_Order_Submit(context,
                                                 market=market,
                                                 size=1,
                                                 price=1000,
                                                 side="Buy",
                                                 trader=traders[1],
                                                 tforce="GTC",
                                                 confirm_order=True,
                                                 )
    peg_ref, peg_id = ordersMod.Pegged_Order_Submit(context,
                                                    market=market,
                                                    size=1,
                                                    side="Buy",
                                                    trader=traders[2],
                                                    pegRef="bestBidPrice",
                                                    pegOffset=0,
                                                    tforce="GTC",
                                                    confirm_order=True,
                                                    confirm_status="Active"
                                                    )
    o2_ref, o2_id = ordersMod.Limit_Order_Submit(context,
                                                 market=market,
                                                 size=1,
                                                 price=1000,
                                                 side="Buy",
                                                 trader=traders[3],
                                                 tforce="GTC",
                                                 confirm_order=True,
                                                 )
    marketsTrading.CheckMarketData(market, bestBid=1000, bestBidVolume=3, bestOffer=1200, wait=5)
    # Now place an order which will move both mid
    o3_ref, o3_id = ordersMod.Limit_Order_Submit(context,
                                                 market=market,
                                                 size=1,
                                                 price=1100,
                                                 side="Sell",
                                                 trader=traders[4],
                                                 tforce="GTC",
                                                 confirm_order=True,
                                                 )
    marketsTrading.CheckMarketData(market, bestBid=1000, bestBidVolume=3, bestOffer=1100, wait=5)
    o4_ref, o4_id = ordersMod.Limit_Order_Submit(context,
                                                 market=market,
                                                 size=2,
                                                 price=1000,
                                                 side="Sell",
                                                 trader=traders[3],
                                                 tforce="GTC",
                                                 confirm_order=True,
                                                 )
    # Check the 2 buys and 1 sell matched, and that the 3rd buy is still active.
    assert ordersMod.CheckOrderOnStream(context,
                                        market,
                                        trader=traders[1],
                                        status="Filled",
                                        price="1000",
                                        size=1,
                                        ordRef=o1_ref,
                                        )
    assert ordersMod.CheckOrderOnStream(context,
                                        market,
                                        trader=traders[2],
                                        status="Filled",
                                        price="1000",
                                        size=1,
                                        ordRef=peg_ref,
                                        ), "Pegged order not filled. This order should have been filled if it maintained position in the book."
    ordersMod.CheckOrderStatus(order_ref=o2_ref,
                               status="STATUS_ACTIVE")


@pytest.mark.pegged
@pytest.mark.full
def test_pegged_orders_round_mid_price(
        context,
        traders,
        market,
):
    """
    0037-OPEG-011, 0037-OPEG-013
    If the midprice is calculated to be a fraction (e.g. 102.5), it should be rounded up for a buy and rounded down for
    a sell.
    """
    o1_ref, o1_id = ordersMod.Limit_Order_Submit(context,
                                                 market=market,
                                                 size=1,
                                                 price=1000,
                                                 side="Buy",
                                                 trader=traders[1],
                                                 tforce="GTC",
                                                 confirm_order=True,
                                                 )
    o2_ref, o2_id = ordersMod.Limit_Order_Submit(context,
                                                 market=market,
                                                 size=1,
                                                 price=1009,
                                                 side="Sell",
                                                 trader=traders[2],
                                                 tforce="GTC",
                                                 confirm_order=True,
                                                 )
    # Mid is always reported as rounded down.
    marketsTrading.CheckMarketData(market, bestBid=1000, mid=1004, bestOffer=1009, wait=5)
    peg1_ref, peg1_id = ordersMod.Pegged_Order_Submit(context,
                                                    market=market,
                                                    size=1,
                                                    side="Buy",
                                                    trader=traders[3],
                                                    pegRef="midPrice",
                                                    pegOffset=3,
                                                    tforce="GTC",
                                                    confirm_order=True,
                                                    confirm_status="Active"
                                                    )
    peg2_ref, peg2_id = ordersMod.Pegged_Order_Submit(context,
                                                    market=market,
                                                    size=1,
                                                    side="Sell",
                                                    trader=traders[4],
                                                    pegRef="midPrice",
                                                    pegOffset=1,
                                                    tforce="GTC",
                                                    confirm_order=True,
                                                    confirm_status="Active"
                                                    )
    assert ordersMod.Get_Order_ByRef(peg1_ref)["price"] == "1002"
    assert ordersMod.Get_Order_ByRef(peg2_ref)["price"] == "1005"
    # Check that the pegged orders didn't change any of the market data prices.
    marketsTrading.CheckMarketData(market, bestBid=1002, mid=1003, bestOffer=1005,
                                   bestStaticBid=1000, midStatic=1004, bestStaticOffer=1009, wait=5)



# @pytest.mark.parametrize(
#     "order_param",
#     ([5, "Sell", traders[1], "GTC", "midPrice", 500, "staticMidPrice", 6],),
#     indirect=True,
# )
@pytest.mark.skip(reason="allow bvt to run")
def test_ParkUnParkFillPeggedOrder(
        context,
        order_param,
):
    """
    Check that Pegged orders are getting Parked, Unparked
    and Filled as the reference price changes.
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
                                         side=order_param[1],
                                         price=0,
                                         status="Parked",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         )
    assert ordId is not None, f"No ord id for ref: {oref}"
    ebus_ord = utils.scan_events(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=10
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=20,
                                 price=1250 + order_param[5],
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=20,
                                 price=1100 - order_param[5],
                                 side="Buy",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )
    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[2],
                                         size=order_param[0],
                                         price=1675,
                                         side=order_param[1],
                                         status="Active",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         ebusOrdList=ordEvts,
                                         )
            is not None
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=20,
                                 price=1150 + order_param[5],
                                 side="Buy",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )
    ebus_ord = utils.scan_events(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=5
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=40,
                                 price=1100 - order_param[5],
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[2],
                                         size=order_param[0],
                                         price=0,
                                         status="Parked",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         ebusOrdList=ordEvts,
                                         )
            is not None
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=40,
                                 price=1250 + order_param[5],
                                 side="Buy",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=25,
                                 price=1300 + order_param[5],
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=20,
                                 price=2000 + order_param[5],
                                 side="Buy",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )
    ebus_ord = utils.scan_events(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=10
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=25,
                                 price=2275,
                                 side="Buy",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )

    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=35,
                                 price=1750,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[2],
                                         size=order_param[0],
                                         price=2275,
                                         status="Filled",
                                         side=order_param[1],
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         ebusOrdList=ordEvts,
                                         )
            is not None
    )
    ordersMod.Cancel_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][1])
    ordersMod.Cancel_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][2])
    time.sleep(2)
    # evts = marketsTrading.EBusGetAllEvents(ebus)
    # peggedOrdList = GetOrderslListFromEBus(eventsList=evts,
    #                                        orderId=ordId)
    # assert len([x for x in peggedOrdList if (
    #         x[0]['status'] == 'STATUS_PARKED')]) == 2
    # assert len([x for x in peggedOrdList if (
    #         x[0]['status'] == 'STATUS_ACTIVE')]) == 3


# @pytest.mark.parametrize(
#     "order_param",
#     ([5, "Sell", traders[1], "GTC", "midPrice", 500, "staticMidPrice", 6],),
#     indirect=True,
# )
@pytest.mark.skip(reason="allow bvt to run")
def test_MDepthParkUnParkFillPeggedOrder(
        context,
        order_param,
):
    """
    Check that Pegged orders are getting Parked, Unparked
    and Filled as the reference price changes and that
    market depth is getting updated.
    """
    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60

    mdstrm = conftest.mdepth_sub(context["MarketID_Enacted"])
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
    ordersMod.CheckOrderOnStream(context,
                                 market=context["MarketID_Enacted"],
                                 trader=order_param[2],
                                 size=order_param[0],
                                 side=order_param[1],
                                 price=0,
                                 status="Parked",
                                 ordRef=oref,
                                 tforce=order_param[3],
                                 ordtype="Limit",
                                 )
    marketsTrading.MarketDepthStream(mdstrm)
    mdstrm = conftest.mdepth_sub(context["MarketID_Enacted"])
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=20,
                                 price=1250 + order_param[5],
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=20,
                                 price=1100 - order_param[5],
                                 side="Buy",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )
    selldepth = {"price": 1675, "numberOfOrders": 1, "volume": 5}
    marketsTrading.MarketDepthStream(mdstrm, sdepth=selldepth)
    mdstrm = conftest.mdepth_sub(context["MarketID_Enacted"])
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=20,
                                 price=1150 + order_param[5],
                                 side="Buy",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=40,
                                 price=1100 - order_param[5],
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    marketsTrading.MarketDepthStream(mdstrm)
    mdstrm = conftest.mdepth_sub(context["MarketID_Enacted"])
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=40,
                                 price=1250 + order_param[5],
                                 side="Buy",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=25,
                                 price=1300 + order_param[5],
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    selldepth = {"price": 2275, "numberOfOrders": 1, "volume": 5}
    marketsTrading.MarketDepthStream(mdstrm, sdepth=selldepth)
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=20,
                                 price=2000 + order_param[5],
                                 side="Buy",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=25,
                                 price=2275,
                                 side="Buy",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=35,
                                 price=1750,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ordersMod.Cancel_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][1])
    ordersMod.Cancel_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][2])


@pytest.mark.skip(reason="allow bvt to run")
def test_ActiveGTCOrder(
        context
):
    """
    User can submit a GTC order.
    Order status is set to Active.
    """
    ordersMod.EndAuctionBidAsk(context, context["MarketID_Enacted"], traders)
    time.sleep(4)
    logging.info("Step1. Get current markPrice")
    mprice = marketsTrading.GetMarkPrice(context["MarketID_Enacted"])
    logging.info("Step2. Submit Limit Order")
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=10,
                                             price=22,
                                             side="Buy",
                                             trader=context["traders"][1],
                                             tforce="GTC",
                                             )
    logging.info("Step3. Check order received on stream")
    ordId = ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][1],
                                         size=10,
                                         price=22,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
    assert ordId is not None, f"Expected orderId for: {ord_ref_1}"
    ordersMod.Cancel_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][1], orderId=ordId)
    logging.info("Step3. Check markPrice remains the same")
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', mprice)


@pytest.mark.skip(reason="allow bvt to run")
def test_NoPartiallyFilledFOK(
        context
):
    """
    Submitted FOK Limit order cannot be PartiallyFilled.
    Order status is set to Stopped.
    """
    mprice = marketsTrading.GetMarkPrice(context["MarketID_Enacted"])
    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=5,
                                           price=100,
                                           side="Buy",
                                           trader=context["traders"][5],
                                           tforce="GTC",
                                           )
    ordId = ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][5],
                                         size=5,
                                         price=100,
                                         status="Active",
                                         ordRef=ord_ref,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
    assert ordId is not None, f"Expected orderId for: {ord_ref}"
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=10,
                                             price=100,
                                             side="Sell",
                                             trader=context["traders"][2],
                                             tforce="FOK",
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][2],
                                         size=10,
                                         price=100,
                                         status="Stopped",
                                         ordRef=ord_ref_1,
                                         tforce="FOK",
                                         ordtype="Limit",
                                         )
            is not None
    )
    time.sleep(4)
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', mprice)
    ordersMod.Cancel_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][5], orderId=ordId)
    time.sleep(2)


@pytest.mark.skip(reason="allow bvt to run")
def test_RejectedGTT_InsufficientFees(
        context
):
    """
      User submits a GTT order but doesn't have
      sufficient funds for the fees.
      Order status is set to Rejected.
      """

    ruser_a = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_a, good_pass)
    astsMod.DepositAsset(context,
                         partyId=ruser_a, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000
                         )
    # bal = GetPartyAccountBal(
    #     ruser_a, 'General',
    #     context["AssetID_Enacted"])
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=20,
                                             price=100,
                                             side="Buy",
                                             trader=ruser_a,
                                             tforce="GTT",
                                             expireInSecs=120,
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=ruser_a,
                                         size=20,
                                         price=100,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )

    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=578
                         )
    # bal = GetPartyAccountBal(
    #     ruser, 'General', context["AssetID_Enacted"])
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=19,
                                             price=100,
                                             side="Sell",
                                             trader=ruser,
                                             tforce="GTT",
                                             expireInSecs=120,
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=ruser,
                                         size=19,
                                         price=100,
                                         status="Rejected",
                                         ordRef=ord_ref_1,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         reason="InsufficientFeeFunds",
                                         )
            is not None
    )


# @pytest.mark.parametrize(
#     "order_param", [["Buy", "Sell", "IOC"], ["Sell", "Buy", "GTC"]], indirect=True
# )
#
@pytest.mark.skip(reason="allow bvt to run")
def test_RejectedIOCFOKGTC_InSuffFees(
        context,
        order_param,

):
    """
    User submits a GTC, FOK, IOC order but doesn't have
    sufficient funds for the fees.
    Order status is set to Rejected.
    Margin acc. goes back to 0.
    """
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=100,
                                             price=100,
                                             side=order_param[0],
                                             trader=context["traders"][0],
                                             tforce="GTT",
                                             expireInSecs=120,
                                             )
    ordId = ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][0],
                                         size=100,
                                         price=100,
                                         # status='Active',
                                         ordRef=ord_ref_1,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
    assert ordId is not None, f"Expected orderId for: {ord_ref_1}"
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=578
                         )
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=19,
                                             price=100,
                                             side=order_param[1],
                                             trader=ruser,
                                             tforce=order_param[2],
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=ruser,
                                         size=19,
                                         price=100,
                                         status="Rejected",
                                         ordRef=ord_ref_1,
                                         tforce=order_param[2],
                                         ordtype="Limit",
                                         reason="InsufficientFeeFunds",
                                         )
            is not None
    )
    time.sleep(3)
    assert accountsMod.GetPartyAccountBal(context, ruser, "Margin", context["AssetID_Enacted"]) == "0"
    ordersMod.Cancel_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=ordId)
    time.sleep(2)


@pytest.mark.parametrize("order_param", [["IOC"], ["FOK"]], indirect=True)
@pytest.mark.skip(reason="allow bvt to run")
def test_RejectMarketOrd_InsufficientFees(
        context,
        order_param,

):
    """
    User submits a Market order but doesn't have
    sufficient funds for the fees.
    Order status is set to Rejected.
    Margin acc. goes back to 0.
    """
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=300,
                                             price=100,
                                             side="Buy",
                                             trader=context["traders"][0],
                                             tforce="GTT",
                                             expireInSecs=120,
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][0],
                                         size=300,
                                         price=100,
                                         # status='Active',
                                         ordRef=ord_ref_1,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )

    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=578
                         )
    # bal = accountsMod.GetPartyAccountBal(
    #     ruser, 'General', context["AssetID_Enacted"])
    ord_ref_1 = ordersMod.Market_Order_Submit(context,
                                              market=context["MarketID_Enacted"],
                                              size=19,
                                              side="Sell",
                                              trader=ruser,
                                              tforce=order_param[0],
                                              )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=ruser,
                                         size=19,
                                         price=0,
                                         status="Rejected",
                                         ordRef=ord_ref_1,
                                         tforce=order_param[0],
                                         ordtype="Market",
                                         reason="InsufficientFeeFunds",
                                         )
            is not None
    )
    time.sleep(3)
    assert accountsMod.GetPartyAccountBal(context, ruser, "Margin", context["AssetID_Enacted"]) == "0"
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=300,
                                 price=100,
                                 side="Sell",
                                 trader=context["traders"][2],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )


@pytest.mark.skip(reason="allow bvt to run")
def test_RejectedGTC_MarginCheckFail(context):
    """
    User submits a GTC order where size and price
    are too big causing Margin Check Failure.
    Order status is set to Rejected.
    """
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=500000000000,
                                             price=220000,
                                             side="Buy",
                                             trader=context["traders"][1],
                                             tforce="GTC",
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][1],
                                         size=500000000000,
                                         price=220000,
                                         status="Rejected",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         reason="MarginCheckFailed",
                                         )
            is not None
    )


@pytest.mark.parametrize("param_req", ["IOC", "FOK"])
@pytest.mark.skip(reason="allow bvt to run")
def test_RejectedMarket_MarginCheckFail(
        context, param_req
):
    """
    User submits Market order where size and price
    are too big causing Margin Check Failure.
    Order status is set to Rejected.
    """
    ord_ref_1 = ordersMod.Market_Order_Submit(context,
                                              market=context["MarketID_Enacted"],
                                              size=500000000000,
                                              side="Buy",
                                              trader=context["traders"][1],
                                              tforce=param_req,
                                              )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][1],
                                         size=500000000000,
                                         status="Rejected",
                                         ordRef=ord_ref_1,
                                         tforce=param_req,
                                         ordtype="Market",
                                         reason="MarginCheckFailed",
                                         )
            is not None
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_FilledGTCOrder(context):
    """
    Submit GTC order which gets Filled
    by another order. markPrice is updated.
    """
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=19,
                                             price=25,
                                             side="Buy",
                                             trader=context["traders"][5],
                                             tforce="GTC",
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][5],
                                         size=19,
                                         price=25,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=19,
                                 price=25,
                                 side="Sell",
                                 trader=context["traders"][6],
                                 tforce="GTC",
                                 )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][5],
                                         size=19,
                                         side="Buy",
                                         price=25,
                                         status="Filled",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )
    time.sleep(2)
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', "25")


@pytest.mark.skip(reason="allow bvt to run")
def test_PartiallyFilledGTC(
        context
):
    """
    Submits a GTC order which get PartiallyFilled(Active).
    markPrice is being updated.
    """
    marketsTrading.EndLiqMonAuct(context["MarketID_Enacted"], traders)
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=30,
                                             price=33,
                                             side="Buy",
                                             trader=context["traders"][5],
                                             tforce="GTC",
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][5],
                                         size=30,
                                         price=33,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=20,
                                 price=33,
                                 side="Sell",
                                 trader=context["traders"][6],
                                 tforce="GTC",
                                 )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][5],
                                         size=30,
                                         side="Buy",
                                         price=33,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )
    time.sleep(2)
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', "33")
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=10,
                                        price=33,
                                        side="Sell",
                                        trader=context["traders"][6],
                                        tforce="GTC",
                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][6],
                                         size=10,
                                         price=33,
                                         status="Filled",
                                         ordRef=oref,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_FilledGTTOrder(context):
    """
    Submit GTT order which gets Filled
    by another order. markPrice is updated.
    """
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=50,
                                             price=38,
                                             side="Buy",
                                             trader=context["traders"][3],
                                             tforce="GTT",
                                             expireInSecs=120,
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][3],
                                         size=50,
                                         price=38,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=50,
                                 price=38,
                                 side="Sell",
                                 trader=context["traders"][4],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][3],
                                         size=50,
                                         price=38,
                                         status="Filled",
                                         ordRef=ord_ref_1,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    time.sleep(2)
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', "38")


@pytest.mark.skip(reason="allow bvt to run")
def test_ExpiredGTTOrder(
        context
):
    """
    Submit GTT order which Expires without
    being Filled. markPrice is not updated.
    """
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=300,
                                             price=40,
                                             side="Sell",
                                             trader=context["traders"][5],
                                             tforce="GTT",
                                             expireInSecs=6,
                                             )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][5],
                                          size=300,
                                          price=40,
                                          status="Active",
                                          ordRef=ord_ref_1,
                                          tforce="GTT",
                                          ordtype="Limit",
                                          )
    time.sleep(7)
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', "38")
    order = ordersMod.Get_Order_ById(ord_id)
    print(order)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id,
                           marketId=context["MarketID_Enacted"],
                           partyId=traders[5],
                           size="300",
                           price="40",
                           remaining="300",
                           tif="GTT",
                           status="Expired",
                           side="Sell",
                           kind="Limit",
                           )


@pytest.mark.skip(reason="allow bvt to run")
def test_PartiallyFilledGTTOrder(
        context
):
    """
    Submit GTT order which gets Partially Filled
    by another order. markPrice is updated.
    """
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=20,
                                             price=220,
                                             side="Buy",
                                             trader=context["traders"][3],
                                             tforce="GTT",
                                             expireInSecs=120,
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][3],
                                         size=20,
                                         price=220,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=50,
                                        price=220,
                                        side="Sell",
                                        trader=context["traders"][4],
                                        tforce="GTT",
                                        expireInSecs=120,
                                        )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][4],
                                          size=50,
                                          price=220,
                                          status="Active",
                                          remaining=30,
                                          ordRef=oref,
                                          tforce="GTT",
                                          ordtype="Limit",
                                          )
    time.sleep(2)
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', "220")
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=30,
                                             price=220,
                                             side="Buy",
                                             trader=context["traders"][3],
                                             tforce="GTT",
                                             expireInSecs=120,
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][3],
                                         size=30,
                                         price=220,
                                         side="Buy",
                                         status="Filled",
                                         ordRef=ord_ref_1,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    assert marketsTrading.CheckTradeByOrderId(
        context,
        direction="sell",
        orderId=ord_id,
        buyer=traders[3],
        seller=traders[4],
        price="220",
        size="20",
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_ExpirePartiallyFilledGTTOrder(
        context
):
    """
    Submit GTT order which gets Partially Filled
    and then Expires. markPrice is updated.
    """
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=70,
                                             price=15,
                                             side="Buy",
                                             trader=context["traders"][3],
                                             tforce="GTT",
                                             expireInSecs=8,
                                             )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][3],
                                          size=70,
                                          price=15,
                                          status="Active",
                                          ordRef=ord_ref_1,
                                          tforce="GTT",
                                          ordtype="Limit",
                                          )
    assert ord_id is not None
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=50,
                                 price=15,
                                 side="Sell",
                                 trader=context["traders"][4],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    time.sleep(9)
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', "15")
    order = ordersMod.Get_Order_ById(ord_id)
    print(order)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id,
                           marketId=context["MarketID_Enacted"],
                           partyId=traders[3],
                           size="70",
                           price="15",
                           remaining="20",
                           tif="GTT",
                           status="Expired",
                           side="Buy",
                           kind="Limit",
                           )
    assert marketsTrading.CheckTradeByOrderId(
        context,
        direction="buy",
        orderId=ord_id,
        buyer=traders[3],
        seller=traders[4],
        price="15",
        size="50",
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_FilledFOKOrder(context):
    """
    User can submit a FOK Limit order.
    Order status is set to Filled.
    """
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=1,
                                             price=10,
                                             side="Buy",
                                             trader=context["traders"][5],
                                             tforce="GTC",
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][5],
                                         size=1,
                                         price=10,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=1,
                                             price=10,
                                             side="Sell",
                                             trader=context["traders"][2],
                                             tforce="FOK",
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][2],
                                         size=1,
                                         price=10,
                                         status="Filled",
                                         ordRef=ord_ref_1,
                                         tforce="FOK",
                                         ordtype="Limit",
                                         )
            is not None
    )
    time.sleep(4)
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', "10")



@pytest.mark.skip(reason="allow bvt to run")
def test_PartiallyFilled_IOCOrder(
        context
):
    """
    Submit IOC Limit order which can be only Partially Filled
    by another order. IOC order is PartiallyFilled.
    """
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=5,
                                             price=8,
                                             side="Buy",
                                             trader=context["traders"][3],
                                             tforce="GTC",
                                             )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][3],
                                          size=5,
                                          price=8,
                                          status="Active",
                                          ordRef=ord_ref_1,
                                          tforce="GTC",
                                          ordtype="Limit",
                                          )
    assert ord_id is not None
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=8,
                                        price=8,
                                        side="Sell",
                                        trader=context["traders"][4],
                                        tforce="IOC",
                                        )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][4],
                                          size=8,
                                          price=8,
                                          status="PartiallyFilled",
                                          remaining=3,
                                          ordRef=oref,
                                          tforce="IOC",
                                          ordtype="Limit",
                                          )
    assert ord_id is not None
    time.sleep(2)
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', "8")
    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id,
                           marketId=context["MarketID_Enacted"],
                           partyId=traders[4],
                           size="8",
                           price="8",
                           remaining="3",
                           tif="IOC",
                           status="PartiallyFilled",
                           side="Sell",
                           kind="Limit",
                           )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=3,
                                 price=8,
                                 side="Buy",
                                 trader=context["traders"][3],
                                 tforce="GTC",
                                 )


@pytest.mark.full
@pytest.mark.smoke
def test_RejectedGTT_MarginCheckFail(context):
    """
    User submits a GTT order where size and price
    are too big causing Margin Check Failure.
    Order status is set to Rejected.
    """

    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    logging.info("Step1. Submit Order with huge price and size")
    ord_ref_1, o_id_1 = ordersMod.Limit_Order_Submit(
        context,
        market=context["MarketID_Enacted"],
        size=500000000000,
        price=220000,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTT",
        expireInSecs=120,
    )
    logging.info("Step2. Check Order is Rejected" " with Margin Check Failure")
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][2],
                                         size=500000000000,
                                         price=220000,
                                         status="Rejected",
                                         ordRef=ord_ref_1,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         reason="ORDER_ERROR_MARGIN_CHECK_FAILED",
                                         )
            is not None
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_WithdrawAllFilledGTTOrder(
        context
):
    """
    Submit GTT order which gets Filled
    after party has withdrawn all funds. markPrice is updated.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
                         )

    accs = conftest.acc_sub(
        "!",
        context["pubkeys"][ruser],
        context["AssetID_Enacted"],
        "General")

    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=10,
                                             price=10000,
                                             side="Buy",
                                             trader=ruser,
                                             tforce="GTT",
                                             expireInSecs=120,
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=ruser,
                                         size=10,
                                         price=10000,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    time.sleep(1)
    bal = accountsMod.GetPartyAccountBal(
        context,
        trader=ruser, accType="General", asset=context["AssetID_Enacted"]
    )
    astsMod.WithdrawAsset(context, trader=ruser, assetId=context["AssetID_Enacted"], amount=int(bal))
    assert accountsMod.GetSubStreamAcc(
        accs, context["AssetID_Enacted"], "General", 0
    ), "General acc bal for asset: {} not set to 0".format(context["AssetID_Enacted"])
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=10,
                                 price=10000,
                                 side="Sell",
                                 trader=context["traders"][4],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=ruser,
                                         size=10,
                                         price=10000,
                                         status="Filled",
                                         ordRef=ord_ref_1,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    time.sleep(3)
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', "10000")


@pytest.mark.skip(reason="allow bvt to run")
def test_WithdrawAllRejectGTCOrder(
        context
):
    """
    Submit GTC order when all the funds are withdrawn.
    Order is Rejected.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
                         )
    accs = conftest.acc_sub(
        "!",
        context["pubkeys"][ruser],
        context["AssetID_Enacted"],
        "General")

    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=5,
                                             price=10000,
                                             side="Buy",
                                             trader=ruser,
                                             tforce="GTC",
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=ruser,
                                         size=5,
                                         price=10000,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )
    time.sleep(3)
    bal = accountsMod.GetPartyAccountBal(
        context,
        trader=ruser, accType="General", asset=context["AssetID_Enacted"]
    )
    astsMod.WithdrawAsset(context, trader=ruser, assetId=context["AssetID_Enacted"], amount=int(bal))
    assert accountsMod.GetSubStreamAcc(
        accs, context["AssetID_Enacted"], "General", 0
    ), "General acc bal for asset: {} not set to 0".format(context["AssetID_Enacted"])
    ord_ref_2 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=5,
                                             price=50000,
                                             side="Buy",
                                             trader=ruser,
                                             tforce="GTC",
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=ruser,
                                         size=5,
                                         price=50000,
                                         status="Rejected",
                                         ordRef=ord_ref_2,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         reason="MarginCheckFailed",
                                         )
            is not None
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=5,
                                 price=10000,
                                 side="Sell",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=ruser,
                                         size=5,
                                         price=10000,
                                         side="Buy",
                                         status="Filled",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_FillGFNToGFNOrder(
        context
):
    """
    User submits Active GFN order.
    Order is Filled with another Active GFN order.
    """
    logging.info("Step1. Get current markPrice")
    mprice = marketsTrading.GetMarkPrice(context["MarketID_Enacted"])
    logging.info("Step2. Submit Limit Order of type GFN")
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=21,
                                             price=22,
                                             side="Buy",
                                             trader=context["traders"][1],
                                             tforce="GFN",
                                             )
    logging.info("Step3. Check order received on stream")
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][1],
                                         size=21,
                                         price=22,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GFN",
                                         ordtype="Limit",
                                         )
            is not None
    )
    time.sleep(4)
    logging.info("Step3. Check markPrice remains the same")
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', mprice)
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=21,
                                 price=22,
                                 side="Sell",
                                 trader=context["traders"][2],
                                 tforce="GFN",
                                 )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][1],
                                         size=21,
                                         price=22,
                                         status="Filled",
                                         ordRef=ord_ref_1,
                                         tforce="GFN",
                                         ordtype="Limit",
                                         )
            is not None
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_StopLimitOrderOnCloseout(
        context
):
    """
    Submit Active GTT order.
    Withdraw all funds.
    Another trade updates markPrice.
    Trader is closed out.
    Trader's Active order is Stopped.
    """
    ordersMod.EndAuctionBidAsk(context, context["MarketID_Enacted"], traders)
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=3200
                         )
    accs = conftest.acc_sub(
        "!",
        context["pubkeys"][ruser],
        context["AssetID_Enacted"],
        "General")
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=5,
                                             price=20,
                                             side="Buy",
                                             trader=ruser,
                                             tforce="GTC",
                                             )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=ruser,
                                          size=5,
                                          price=20,
                                          status="Active",
                                          ordRef=ord_ref_1,
                                          tforce="GTC",
                                          ordtype="Limit",
                                          )
    assert ord_id is not None
    time.sleep(3)
    bal = accountsMod.GetPartyAccountBal(
        context,
        trader=ruser, accType="General", asset=context["AssetID_Enacted"]
    )

    astsMod.WithdrawAsset(context, trader=ruser, assetId=context["AssetID_Enacted"], amount=int(bal))
    assert accountsMod.GetSubStreamAcc(
        accs, context["AssetID_Enacted"], "General", 0
    ), "General acc bal for asset: {} not set to 0".format(context["AssetID_Enacted"])
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=100,
                                        price=30000,
                                        side="Buy",
                                        trader=context["traders"][3],
                                        tforce="GTT",
                                        expireInSecs=240,
                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][3],
                                         size=100,
                                         price=30000,
                                         status="Active",
                                         ordRef=oref,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=100,
                                        price=30000,
                                        side="Sell",
                                        trader=context["traders"][4],
                                        tforce="GTT",
                                        expireInSecs=120,
                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][4],
                                         size=100,
                                         price=30000,
                                         status="Filled",
                                         ordRef=oref,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    time.sleep(2)
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', "30000")
    ruser_a = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_a, good_pass)
    astsMod.DepositAsset(context,
                         partyId=ruser_a, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
                         )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=45,
                                 price=10000,
                                 side="Buy",
                                 trader=ruser_a,
                                 tforce="GTC",
                                 )

    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=5,
                                        price=15000,
                                        side="Buy",
                                        trader=context["traders"][8],
                                        tforce="GTT",
                                        expireInSecs=240,
                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][8],
                                         size=5,
                                         price=15000,
                                         status="Active",
                                         ordRef=oref,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=5,
                                        price=15000,
                                        side="Sell",
                                        trader=context["traders"][9],
                                        tforce="GTT",
                                        expireInSecs=120,
                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][9],
                                         size=5,
                                         price=15000,
                                         status="Filled",
                                         ordRef=oref,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    time.sleep(2)
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', "15000")
    order = ordersMod.Get_Order_ById(ord_id)
    print(order)
    ordersMod.Verify_Order(context,
                           order,
                           marketId=context["MarketID_Enacted"],
                           partyId=ruser,
                           size="5",
                           price="20",
                           remaining="5",
                           tif="GTC",
                           status="Stopped",
                           # reason='null',
                           side="Buy",
                           kind="Limit",
                           )


@pytest.mark.parametrize(
    "param_req", [(65000, 7), (35000, 12), (15000, 18), (190000, 2000)], indirect=True
)
@pytest.mark.skip(reason="allow bvt to run")
def test_EstimateFeesPersistentOrders(
        context, param_req
):
    """
    User wants to find out the fees on Persistent orders.
    Calling EstimateFee method should calculate the
    correct fees.
    """
    infrBalStart = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    (Mfee, Lfee, Ifee) = marketsTrading.GetFeeFactorForMarket(context["MarketID_Enacted"])
    if not Mfee and not Lfee and not Ifee:
        assert False, "Couldn't get fees for the market: {}".format(
            context["MarketID_Enacted"]
        )
    mkrFee = str(math.ceil((float(Mfee * param_req[0] * param_req[1]))))
    infraFee = str(math.ceil(float(Ifee * param_req[0] * param_req[1])))
    liqFee = str(math.ceil(float(Lfee * param_req[0] * param_req[1])))
    vo = ordersMod.VegaOrder(
        marketId=context["MarketID_Enacted"], price=param_req[0], size=param_req[1]
    )
    fees = ordersMod.EstimateOrderFees(vo)
    assert fees["fee"]["infrastructureFee"] == infraFee
    assert fees["fee"]["liquidityFee"] == liqFee
    assert fees["fee"]["makerFee"] == mkrFee
    infrBal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    assert infrBal == infrBalStart, "InfrafeeAcc Bal. expected: {} Got: {}".format(
        infrBalStart, infrBal
    )


@pytest.mark.parametrize(
    "param_req",
    [
        (65000, 7, "GTC", "Buy", "Limit", 436, 480, 524, 611),
        (35000, 12, "IOC", "Sell", "Market", 757, 833, 908, 1060),
        (15000, 18, "FOK", "Buy", "Market", 1123, 1235, 1348, 1572),
        (190000, 2000, "GFN", "Buy", "Limit", 124838, 137322, 149806, 174774),
        (250000, 10000, "GFA", "Buy", "Limit", 624193, 686612, 749031, 873870),
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_EstimateMarginsOnOrders(
        context, param_req
):
    """
    User wants to find out the Margin levels before submitting
    an order. Calling EstimateMargins method calculates the
    correct margin levels.
    """
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=5,
                                             price=24500,
                                             side="Buy",
                                             trader=context["traders"][4],
                                             tforce="GTT",
                                             expireInSecs=120,
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][4],
                                         size=5,
                                         price=24500,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=5,
                                 price=24500,
                                 side="Sell",
                                 trader=context["traders"][5],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][4],
                                         size=5,
                                         price=24500,
                                         status="Filled",
                                         ordRef=ord_ref_1,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    time.sleep(2)
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', "24500")
    vo = ordersMod.VegaOrder(
        marketId=context["MarketID_Enacted"],
        price=param_req[0],
        size=param_req[1],
        tif=param_req[2],
        side=param_req[3],
        ordType=param_req[4],
    )
    margins = ordersMod.EstimateOrderMargins(vo)
    assert margins["marginLevels"]["maintenanceMargin"] == str(param_req[5])
    assert margins["marginLevels"]["searchLevel"] == str(param_req[6])
    assert margins["marginLevels"]["initialMargin"] == str(param_req[7])
    assert margins["marginLevels"]["collateralReleaseLevel"] == str(param_req[8])


@pytest.mark.skip(reason="allow bvt to run")
def test_PartiallyFilledGFNOrder(
        context
):
    """
    User submits a GFN order.
    Order is PartiallyFilled with another order.
    """
    logging.info("Step1. Submit Limit Order of type GFN")
    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=5,
                                           price=11500,
                                           side="Buy",
                                           trader=context["traders"][1],
                                           tforce="GFN",
                                           )
    logging.info("Step2. Check order received on stream")
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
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

    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=25,
                                           price=11000,
                                           side="Sell",
                                           trader=context["traders"][3],
                                           tforce="GFN",
                                           )
    logging.info("Step3. Check order received on stream")
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][3],
                                         size=25,
                                         price=11000,
                                         remaining=20,
                                         status="Active",
                                         ordRef=ord_ref,
                                         tforce="GFN",
                                         ordtype="Limit",
                                         )
            is not None
    )
    time.sleep(4)
    logging.info("Step4. Check markPrice remains the same")
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', "11500")
    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=10,
                                           price=10500,
                                           side="Buy",
                                           trader=context["traders"][1],
                                           tforce="GFN",
                                           )
    ordersMod.Market_Order_Submit(context,
                                  market=context["MarketID_Enacted"],
                                  size=5,
                                  side="Sell",
                                  trader=context["traders"][4],
                                  tforce="IOC",
                                  )
    logging.info("Step5. Check order received on stream")
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][1],
                                         size=10,
                                         price=10500,
                                         status="Active",
                                         ordRef=ord_ref,
                                         tforce="GFN",
                                         ordtype="Limit",
                                         )
            is not None
    )


# @pytest.mark.parametrize(
#     "order_param",
#     (
#             [35, "Buy", traders[3], "GTC", "midPrice", 500, "staticMidPrice"],
#             # 10250
#             [
#                 16,
#                 "Buy",
#                 traders[4],
#                 "GTC",
#                 "bestBidPrice",
#                 -2000,
#                 "bestStaticBidPrice",
#             ],  # 8500
#             [
#                 19,
#                 "Sell",
#                 traders[5],
#                 "GTT",
#                 "bestOfferPrice",
#                 3000,
#                 "bestStaticOfferPrice",
#             ],  # 14000 -> originally GTT
#             [45, "Sell", traders[3], "GTC", "midPrice", 500, "staticMidPrice"],
#     ),
#     indirect=True,
# )
@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitActivePeggedOrders(
        context,
        order_param,

):
    """
    Submits Active Pegged orders which will be priced.
    """
    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.Limit_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=20,
                                         price=5500 + order_param[5],
                                         side=order_param[1],
                                         trader=context["traders"][1],
                                         tforce="GTC",
                                         )
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=20,
                                     price=6000 - order_param[5],
                                     side="Sell",
                                     trader=context["traders"][2],
                                     tforce="GTC",
                                     )
        time.sleep(3)
        ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]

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
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[2],
                                         size=order_param[0],
                                         price=expectedPrice,
                                         status="Active",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         pegOrdRef=order_param[4],
                                         pegOrdOff=order_param[5],
                                         )
            is not None
    )


# @pytest.mark.parametrize(
#     "order_param",
#     (
#             [25, 10250, "Sell", traders[6], "GTC", "Buy", 10000, traders[6]],
#             [45, 8500, "Sell", traders[8], "GTC", "Buy", 14000, traders[7]],
#     ),
#     indirect=True,
# )
@pytest.mark.skip(reason="allow bvt to run")
def test_FullyFilledPeggedOrder(
        context,
        order_param,
):
    """
    Pegged Orders are FullyFilled with normal orders.
    """
    logging.info("Step1. Submit Limit order that Fills with Pegged")
    expireAt = None
    if order_param[4] == "GTT":
        expireAt = 60
    ebus_ord = utils.scan_events(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=10
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[0],
                                 price=order_param[6],
                                 side=order_param[5],
                                 trader=order_param[3],
                                 tforce=order_param[4],
                                 expireInSecs=expireAt,
                                 )

    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=order_param[0],
                                        price=order_param[1],
                                        side=order_param[2],
                                        trader=order_param[7],
                                        tforce=order_param[4],
                                        expireInSecs=expireAt,
                                        )
    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[7],
                                         size=order_param[0],
                                         side=order_param[2],
                                         price=order_param[1],
                                         status="Filled",
                                         ordRef=oref,
                                         tforce=order_param[4],
                                         ordtype="Limit",
                                         ebusOrdList=ordEvts,
                                         )
            is not None
    )


# @pytest.mark.parametrize(
#     "order_param",
#     (
#             [2, "Sell", traders[2], "GTT", "bestOfferPrice", 3000, "bestStaticOfferPrice"],
#             [5, "Buy", traders[2], "GTT", "bestBidPrice", 1500, "bestStaticBidPrice"],
#             [5, "Buy", traders[2], "GTT", "midPrice", 3000, "staticMidPrice"],
#     ),
#     indirect=True,
# )
def test_TimeExpireActivePeggedOrder(
        context,
        order_param,

):
    """
    Check Active Pegged orders expires as per expiresAt timestamp.
    """
    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 6
    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    print(ref)
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.Limit_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=20,
                                         price=20000 + order_param[5],
                                         side=order_param[1],
                                         trader=context["traders"][1],
                                         tforce="GTC",
                                         )
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=20,
                                     price=20000 + order_param[5],
                                     side="Sell",
                                     trader=context["traders"][2],
                                     tforce="GTC",
                                     )
        time.sleep(2)
        ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]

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
                                         side=order_param[1],
                                         price=expectedPrice,
                                         status="Active",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         )
    time.sleep(expireAt + 3)
    order = ordersMod.Get_Order_ById(ordId)
    ordersMod.Verify_Order(context,
                           order,
                           marketId=context["MarketID_Enacted"],
                           partyId=order_param[2],
                           size=order_param[0],
                           side=order_param[1],
                           price=expectedPrice,
                           status="Expired",
                           tif=order_param[3],
                           kind="Limit",
                           )


# @pytest.mark.parametrize(
#     "order_param",
#     (
#             [
#                 2,
#                 "Sell",
#                 traders[2],
#                 "GTT",
#                 "bestOfferPrice",
#                 500,
#                 "bestStaticOfferPrice",
#                 -2,
#             ],
#             [5, "Buy", traders[3], "GTC", "midPrice", 500, "staticMidPrice", 6],
#     ),
#     indirect=True,
# )
@pytest.mark.skip(reason="allow bvt to run")
def test_SizeAmendCancelPeggedOrder(
        context,
        order_param,

):
    """
    Check Active Pegged orders Expires due to size amended to <= 0.
    """
    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 15
    ref = marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6])
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.Limit_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=20,
                                         price=1000 + order_param[5],
                                         side=order_param[1],
                                         trader=context["traders"][1],
                                         tforce="GTC",
                                         )
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=20,
                                     price=1000 - order_param[5],
                                     side="Sell",
                                     trader=context["traders"][2],
                                     tforce="GTC",
                                     )
        time.sleep(2)
        ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    expectedPrice = int(ref) + order_param[5]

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
                                         side=order_param[1],
                                         price=expectedPrice,
                                         status="Active",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         )
    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"],
                          trader=order_param[2],
                          orderId=ordId,
                          sizeDelta=order_param[7],
                          )
    time.sleep(2)
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[2],
                                         size=order_param[0],
                                         side=order_param[1],
                                         price=expectedPrice,
                                         status="Cancelled",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         )
            is not None
    )


# @pytest.mark.parametrize(
#     "order_param",
#     (
#             [
#                 [
#                     26,
#                     "Buy",
#                     traders[3],
#                     "GTC",
#                     "midPrice",
#                     -1,
#                     "staticMidPrice",
#                     25,
#                     999,
#                     "Sell",
#                     traders[6],
#                     "GTC",
#                     "Buy",
#                     1000,
#                     traders[6],
#                 ]
#             ]
#     ),
#     indirect=True,
# )
@pytest.mark.skip(reason="allow bvt to run")
def test_PartiallyFilledPeggedOrder(
        context,
        order_param,
):
    """
    Pegged Orders are PartiallyFilled with Persistent orders.
    """

    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.Limit_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=20,
                                         price=1000 + order_param[5],
                                         side=order_param[1],
                                         trader=context["traders"][1],
                                         tforce="GTC",
                                         )
            ordersMod.Limit_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=20,
                                         price=1000 - order_param[5],
                                         side="Sell",
                                         trader=context["traders"][2],
                                         tforce="GTC",
                                         )
        time.sleep(2)
        ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]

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

    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=order_param[7],
                                        price=order_param[8],
                                        side=order_param[9],
                                        trader=order_param[10],
                                        tforce=order_param[11],
                                        expireInSecs=expireAt,
                                        )
    time.sleep(2)
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[10],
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
    order = ordersMod.Get_Order_ById(ordId)
    ordersMod.Verify_Order(context,
                           order,
                           marketId=context["MarketID_Enacted"],
                           partyId=order_param[2],
                           size=order_param[0],
                           side=order_param[1],
                           price=expectedPrice,
                           status="Active",
                           remaining=1,
                           tif=order_param[3],
                           kind="Limit",
                           )

    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[7],
                                 price=order_param[13],
                                 side=order_param[12],
                                 trader=order_param[14],
                                 tforce=order_param[11],
                                 expireInSecs=expireAt,
                                 )


@pytest.mark.parametrize(
    "order_param",
    ([45, "Buy", "GTC", "midPrice", 500, "staticMidPrice"],),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_StopActivePeggedOnCloseOut(
        order_param,
        context,
):
    """
    Trader submits Active Pegged order.
    Trader withdraws all the funds from the General acc.
    Trader needs to be closed out due to mark price change.
    Partially Filled Pegged order is Stopped.
    """
    expireAt = None
    if order_param[2] == "GTT":
        expireAt = 60
    for i in range(len(traders)):
        ordersMod.Cancel_Order(context, market=context["MarketID_Enacted"], trader=traders[i])
    time.sleep(2)
    # ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"],
    # marketData=order_param[5]))
    # print(ref)
    # if ref < 2000:
    if order_param[3] == "midPrice" or order_param[3] == "bestBidPrice":
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=20,
                                     price=2500 + order_param[4],
                                     side=order_param[1],
                                     trader=context["traders"][1],
                                     tforce="GTC",
                                     )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=55,
                                 price=3000 - order_param[4],
                                 side="Sell",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )
    time.sleep(2)

    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=15800
                         )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=5,
                                 price=4000 + order_param[4],
                                 side=order_param[1],
                                 trader=ruser,
                                 tforce="GTC",
                                 )
    time.sleep(2)
    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[5]))
    expectedPrice = ref + order_param[4]
    oref_peg = ordersMod.Pegged_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=order_param[0],
                                             side=order_param[1],
                                             trader=ruser,
                                             tforce=order_param[2],
                                             pegRef=order_param[3],
                                             pegOffset=order_param[4],
                                             expireInSecs=expireAt,
                                             )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=ruser,
                                          size=order_param[0],
                                          side=order_param[1],
                                          price=expectedPrice,
                                          status="Active",
                                          ordRef=oref_peg,
                                          tforce=order_param[2],
                                          ordtype="Limit",
                                          pegOrdRef=order_param[3],
                                          pegOrdOff=order_param[4],
                                          )
    assert ord_id is not None
    time.sleep(3)
    bal = int(
        accountsMod.GetPartyAccountBal(
            context,
            trader=ruser, accType="General", asset=context["AssetID_Enacted"]
        )
    )
    print(context["pubkeys"][ruser])
    if bal > 0:
        astsMod.WithdrawAsset(context, trader=ruser, assetId=context["AssetID_Enacted"], amount=int(bal))
        accbal = int(accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID_Enacted"]))
        i = 0
        while accbal != 0:
            time.sleep(1)
            i += 1
            accbal = int(accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID_Enacted"]))
            if i > 15:
                assert False, f"General acc bal: {accbal}, Exp: 0"
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=30,
                                 price=2500,
                                 side="Buy",
                                 trader=context["traders"][3],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=30,
                                 price=2200,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=35,
                                 price=500,
                                 side="Buy",
                                 trader=context["traders"][3],
                                 tforce="GTC",
                                 )
    evtBusTypeList = [conftest.busEventTypeDict.get("Order")["Val"]]
    ebus_ord = utils.scan_events(
        grpc_stub_trd_data, evtBusTypeList, tmout=5
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=35,
                                 price=900,
                                 side="Sell",
                                 trader=context["traders"][3],
                                 tforce="GTC",
                                 )
    # oref, oid = ordersMod.Limit_Order_Submit(context,market=context["MarketID_Enacted"],
    #                           size=30,
    #                           price=1000, side='Sell',
    #                           trader=context["traders"][4],
    #                           tforce='GTT',
    #                           expireInSecs=120)
    # assert ordersMod.CheckOrderOnStream(context,market=context["MarketID_Enacted"],
    #                           trader=context["traders"][4],
    #                           size=30,
    #                           price=1000,
    #                           status='Filled',
    #                           ordRef=oref,
    #                           tforce='GTT',
    #                           ordtype='Limit') is not None
    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=ruser,
                                         size=order_param[0],
                                         side=order_param[1],
                                         price=expectedPrice,
                                         status="Stopped",
                                         ordRef=oref_peg,
                                         tforce=order_param[2],
                                         ordtype="Limit",
                                         pegOrdRef=order_param[3],
                                         pegOrdOff=order_param[4],
                                         ebusOrdList=ordEvts,
                                         )
            is not None
    )


@pytest.mark.skip(reason="need revisiting when liq. mon fixed")
@pytest.mark.skip(reason="allow bvt to run")
def test_WithdrawAllCloseOutPeggedOrders(
        context
):
    """
    Two traders place orders and withdraw the funds before orders
    are matched.
    Two traders has a Long orders position via Pegged orders.
    Other traders trade and the mark price goes below
    traders orders price. Traders must be closed out.
    """
    for i in range(len(traders)):
        ordersMod.Cancel_Order(context, market=context["MarketID_Enacted"], trader=traders[i])
    ordersMod.EndAuctionBidAsk(context, context["MarketID_Enacted"], traders)
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=5,
                                 price=90000,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=5,
                                 price=90000,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000
                         )
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=10,
                                             price=4500,
                                             side="Buy",
                                             trader=ruser,
                                             tforce="GTC",
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=ruser,
                                         size=10,
                                         side="Buy",
                                         price=4500,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )
    # time.sleep(1)
    # EndLiqMonAuct(context["MarketID_Enacted"], traders)
    bal = accountsMod.GetPartyAccountBal(
        context, trader=ruser, accType="General", asset=context["AssetID_Enacted"]
    )
    astsMod.WithdrawAsset(context, trader=ruser, assetId=context["AssetID_Enacted"], amount=int(bal))
    accbal = int(accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID_Enacted"]))
    i = 0
    while accbal != 0:
        time.sleep(1)
        i += 1
        accbal = int(
            accountsMod.GetPartyAccountBal(
                context,
                ruser,
                "General",
                context["AssetID_Enacted"],
            )
        )
        if i > 15:
            assert False, f"Gen acc bal: {accbal}, Exp: 0"

    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=10,
                                 price=4000,
                                 side="Buy",
                                 trader=context["traders"][3],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=10,
                                 price=4500,
                                 side="Sell",
                                 trader=context["traders"][4],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=ruser,
                                         size=10,
                                         price=4500,
                                         side="Buy",
                                         status="Filled",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    astsMod.DepositAsset(context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=3200
                         )
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=3,
                                             price=300,
                                             side="Buy",
                                             trader=ruser,
                                             tforce="GTC",
                                             )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=ruser,
                                          size=3,
                                          side="Buy",
                                          price=300,
                                          status="Active",
                                          ordRef=ord_ref_1,
                                          tforce="GTC",
                                          ordtype="Limit",
                                          )
    assert ord_id is not None
    time.sleep(3)
    bal = accountsMod.GetPartyAccountBal(
        context, trader=ruser, accType="General", asset=context["AssetID_Enacted"]
    )

    astsMod.WithdrawAsset(context, trader=ruser, assetId=context["AssetID_Enacted"], amount=int(bal))
    accbal = int(accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID_Enacted"]))
    i = 0
    while accbal != 0:
        time.sleep(1)
        i += 1
        accbal = int(
            accountsMod.GetPartyAccountBal(
                context,
                ruser,
                "General",
                context["AssetID_Enacted"],
            )
        )
        if i > 15:
            assert False, f"Gen acc bal: {accbal}, Exp: 0"
    ruser_4 = utils.stringRand(10)
    print("ruser_4")
    pubKey = walletsMod.wallet_create_auth(ruser_4, good_pass)
    print(pubKey)
    context["pubkeys"][ruser_4] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_4, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=500000
                         )
    ruser_5 = utils.stringRand(10)
    print("ruser_5")
    pubKey = walletsMod.wallet_create_auth(ruser_5, good_pass)
    print(pubKey)
    context["pubkeys"][ruser_5] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_5, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000
                         )
    ruser_x = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_x, good_pass)
    context["pubkeys"][ruser_x] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_x, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000
                         )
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
    print("ruser_10")
    print(pubKey)
    context["pubkeys"][ruser_10] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_10, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
                         )
    ruser_11 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_11, good_pass)
    print("ruser_11")
    print(pubKey)
    context["pubkeys"][ruser_11] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_11, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
                         )
    ordersMod.EndAuctionBidAsk(context, context["MarketID_Enacted"], traders)
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=5,
                                 price=1000,
                                 side="Buy",
                                 trader=ruser_10,
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=5,
                                 price=1000,
                                 side="Sell",
                                 trader=ruser_11,
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    time.sleep(3)
    for i in range(0, 2):
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=2,
                                     price=1500,
                                     side="Buy",
                                     trader=ruser_4,
                                     tforce="GTC",
                                     )
    for i in range(0, 2):
        ordersMod.Pegged_Order_Submit(context,
                                      market=context["MarketID_Enacted"],
                                      size=2,
                                      side="Buy",
                                      trader=ruser_5,
                                      tforce="GTC",
                                      pegRef="bestBidPrice",
                                      pegOffset=-1,
                                      )
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=2,
                                     price=1500,
                                     side="Buy",
                                     trader=ruser_5,
                                     tforce="GTC",
                                     )
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=2,
                                     price=1500,
                                     side="Sell",
                                     trader=ruser_6,
                                     tforce="GTC",
                                     )
    for i in range(0, 2):
        ordersMod.Pegged_Order_Submit(context,
                                      market=context["MarketID_Enacted"],
                                      size=2,
                                      side="Buy",
                                      trader=ruser_x,
                                      tforce="GTC",
                                      pegRef="bestBidPrice",
                                      pegOffset=-1,
                                      )
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=2,
                                     price=1500,
                                     side="Sell",
                                     trader=ruser_y,
                                     tforce="GTC",
                                     )
    time.sleep(3)
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=8,
                                 price=2000,
                                 side="Buy",
                                 trader=context["traders"][4],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=25,
                                 price=1000,
                                 side="Buy",
                                 trader=ruser_10,
                                 tforce="GTC",
                                 )
    ordersMod.Market_Order_Submit(context,
                                  market=context["MarketID_Enacted"],
                                  size=105,
                                  side="Sell",
                                  trader=ruser_11,
                                  tforce="FOK",
                                  )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=75,
                                 price=1000,
                                 side="Buy",
                                 trader=ruser_10,
                                 tforce="GTC",
                                 )
    time.sleep(6)

    assert (
            marketsTrading.CheckTradesForParty(context,
                                               partyId=ruser_10, direction="seller", nettradeType="CloseOutGood"
                                               )
            == 1
    ), "Network good closeout trade" " for Seller: {}".format(
        context["pubkeys"][ruser_10]
    )
    assert (
            marketsTrading.CheckTradesForParty(context,
                                               partyId=ruser_5, direction="buyer", nettradeType="CloseOutBad"
                                               )
            == 1
    ), "Network bad closeout trade" " for Buyer: {}".format(
        context["pubkeys"][ruser_10]
    )
    assert marketsTrading.CheckNetworkOrder(context, partyId=ruser_5, side="Sell") == 1
    assert (
            marketsTrading.CheckTradesForParty(context,
                                               partyId=ruser_x, direction="buyer", nettradeType="CloseOutBad"
                                               )
            == 1
    )
    assert marketsTrading.CheckNetworkOrder(context, partyId=ruser_x, side="Sell") == 1
    marketsTrading.CheckPositionsForParty(context,
                                          ruser_5, openVolume=0, unrealisedPNL=0, realisedPNL=1455, averageEntryPrice=0
                                          )
    accountsMod.CheckTraderAcctBal(context, ruser_5, context["AssetID_Enacted"], "General", 0)
    marketsTrading.CheckPositionsForParty(context,
                                          ruser_x, openVolume=0, unrealisedPNL=0, realisedPNL=-1000, averageEntryPrice=0
                                          )
    accountsMod.CheckTraderAcctBal(context, ruser_x, context["AssetID_Enacted"], "General", 0)
    accountsMod.CheckMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Insurance",
        asset=context["AssetID_Enacted"],
        balance="0",
    )


# @pytest.mark.parametrize(
#     "order_param",
#     [
#         (
#                 1,
#                 "Buy",
#                 traders[-1],
#                 "GTC",
#                 "bestBidPrice",
#                 -20,
#                 "bestStaticBidPrice",
#                 1,
#                 "Sell",
#                 traders[-1],
#                 "GTC",
#                 "bestOfferPrice",
#                 10,
#                 "bestStaticOfferPrice",
#         ),
#     ],
#     indirect=True,
# )
@pytest.mark.skip(reason="allow bvt to run")
def test_RepriceParkedPeggedOrder(
        context,
        order_param,

):
    """
    Reprice large number of Pegged orders.
    Check that the version number is not updated.
    """
    # evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val'],
    #                   # conftest.busEventTypeDict.get('MarketData')['Val'],
    #                   conftest.busEventTypeDict.get('Auction')['Val']]
    # ebus = utils.scan_events(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=320)
    for i in range(0, 50):
        ordersMod.Pegged_Order_Submit(context,
                                      market=context["MarketID_Enacted"],
                                      size=order_param[0],
                                      side=order_param[1],
                                      trader=order_param[2],
                                      tforce=order_param[3],
                                      pegRef=order_param[4],
                                      pegOffset=order_param[5],
                                      )
        # assert ordersMod.CheckOrderOnStream(context,market=context["MarketID_Enacted"],
        #                           trader=order_param[2],
        #                           size=order_param[0],
        #                           side=order_param[1],
        #                           ordRef=oref,
        #                           tforce=order_param[3],
        #                           ordtype='Limit',
        #                           ) is not None
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=order_param[0],
                                     price=1250 + (i * 10),
                                     side=order_param[1],
                                     trader=order_param[2],
                                     tforce=order_param[3],
                                     )
        ordersMod.Pegged_Order_Submit(context,
                                      market=context["MarketID_Enacted"],
                                      size=order_param[7],
                                      side=order_param[8],
                                      trader=order_param[9],
                                      tforce=order_param[10],
                                      pegRef=order_param[11],
                                      pegOffset=order_param[12],
                                      )
        # assert ordersMod.CheckOrderOnStream(context,market=context["MarketID_Enacted"],
        #                           trader=order_param[9],
        #                           size=order_param[7],
        #                           side=order_param[8],
        #                           ordRef=oref,
        #                           tforce=order_param[10],
        #                           ordtype='Limit',
        #                           ) is not None
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=order_param[7],
                                     price=950 + (i * 10),
                                     side=order_param[8],
                                     trader=order_param[9],
                                     tforce=order_param[10],
                                     )
    for i in range(0, 10):
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=order_param[0],
                                     price=550 + (i * 10),
                                     side=order_param[1],
                                     trader=order_param[2],
                                     tforce=order_param[3],
                                     )

    for i in range(0, 20):
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=order_param[7],
                                     price=450 + (i * 10),
                                     side=order_param[8],
                                     trader=order_param[9],
                                     tforce=order_param[10],
                                     )
    # allEvents = marketsTrading.EBusGetAllEvents(ebus)
    # print(allEvents)
    time.sleep(15)
    jsons = ordersMod.GetOrdersByParty(context, traders[-1])
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert jsons["orders"][i]["version"] == "1"


@pytest.mark.parametrize(
    "order_param",
    [
        (65000, 7, "Buy", "bestBidPrice", 500, "bestStaticBidPrice"),
        (5000, 12, "Sell", "bestOfferPrice", 500, "bestStaticOfferPrice"),
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_PeggedOrdersFeesEstimate(
        order_param,
        context
):
    """
    User wants to find out the fees on Pegged orders.
    Calling EstimateFee method should calculate the
    correct fees.
    *** As Pegged orders are currently only Passive, they cannot
    incur fees while trading, so will return 0. This might
    change in the future***
    """
    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[5]))
    if ref < 1000:
        if order_param[3] == "midPrice" or order_param[3] == "bestBidPrice":
            ordersMod.Limit_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=20,
                                         price=2500 + order_param[4],
                                         side=order_param[2],
                                         trader=context["traders"][1],
                                         tforce="GTC",
                                         )
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=20,
                                     price=20000 - order_param[4],
                                     side="Sell",
                                     trader=context["traders"][2],
                                     tforce="GTC",
                                     )
        time.sleep(2)
    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[5]))
    # offset = order_param[4] * -1
    if ref < 1000:
        assert False, f"For {order_param[5]} the value is: {ref}"
    (Mfee, Lfee, Ifee) = marketsTrading.GetFeeFactorForMarket(context["MarketID_Enacted"])
    if not Mfee and not Lfee and not Ifee:
        assert False, "Couldn't get fees for the market: {}".format(
            context["MarketID_Enacted"]
        )
    # mkrFee = str(math.ceil((float(Mfee * (ref - offset) * order_param[1]))))
    # infraFee = str(math.ceil(float(Ifee * (ref - offset) * order_param[1])))
    # liqFee = str(math.ceil(float(Lfee * (ref - offset) * order_param[1])))
    vo = ordersMod.VegaOrder(
        marketId=context["MarketID_Enacted"],
        price=0,
        size=order_param[1],
        side=order_param[2],
        pegRef=order_param[3],
        pegOff=order_param[4],
    )
    fees = ordersMod.EstimateOrderFees(vo)
    assert fees["fee"]["infrastructureFee"] == "0"
    assert fees["fee"]["liquidityFee"] == "0"
    assert fees["fee"]["makerFee"] == "0"
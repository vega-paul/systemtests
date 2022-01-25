import datetime

from tests import conftest
import pytest
import time
import math
from modules.orderMod import ordersMod
from modules.walletMod import walletsMod
from modules.assetsMod import astsMod
from modules.acctsMod import accountsMod
from modules.marketTrad import marketsTrading
from modules.govMod import governMod
from modules.utils import utils
from settings import *
from modules import grpc_stub_trd_data
import managers.layer
import logging




traders = []
for n in range(4):
    traders.append(utils.stringRand(10))


@pytest.fixture(scope="module", autouse=True)
def createWallets_topUpAccounts(
context
):
    # ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    # tradersDict = {}
    # for trader in traders:
    #     pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
    #     tradersDict[trader] = pubKey
    # astsMod.DepositAsset(context,tDict=tradersDict, assetId="VOTE", amount=1000)
    # # ENACTED Asset
    # context["AssetID_Enacted"] = governMod.NewAsset(context,traders[0], traders[1])
    # for trader in traders[:3]:
    #     if trader not in tradersDict:
    #         pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
    #         tradersDict[trader] = pubKey
    # tradersDict.pop(traders[-1])
    # astsMod.DepositAsset(context,tDict=tradersDict, assetId=context["AssetID_Enacted"], amount=10000000)
    # ruser = utils.stringRand(10)
    # pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    # context["walletsPubKeys"][ruser] = pubKey
    # astsMod.DepositAsset(context,
    #     partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=9000000
    # )
    # liqProvDict = dict()
    # liqProvDict["provider"] = ruser
    # liqProvDict["commitment"] = 200000
    # liqProvDict["fee"] = "0.3"
    # liqProvDict["bshape"] = [
    #     [2, "bestBidPrice", -10],
    # ]
    # liqProvDict["shape"] = [
    #     [13, "bestOfferPrice", 10],
    # ]
    # # ENACTED Market
    # context["MarketID_Enacted"] = governMod.NewMarket(context,
    #     proposer=traders[0],
    #     voter=traders[1],
    #     assetId=context["AssetID_Enacted"],
    #     enactTimeOffset=20,
    #     state="Passed",
    #     liqProv=liqProvDict,
    # )
    # ordersMod.EndOpenAuction(context,context["MarketID_Enacted"], traders)
    # ordersMod.EndAuction(context,context["MarketID_Enacted"], traders)
    # context["pytest.MrktID_1_Enacted"] = governMod.NewMarket(context,
    #     proposer=traders[1],
    #     voter=traders[2],
    #     assetId=context["AssetID_Enacted"],
    #     enactTimeOffset=20,
    #     state="Passed",
    #     liqProv=liqProvDict,
    # )
    # ordersMod.EndOpenAuction(context,context["pytest.MrktID_1_Enacted"], traders)
    # ordersMod.EndAuction(context,context["pytest.MrktID_1_Enacted"], traders)
    return


@pytest.mark.parametrize(
    "param_req",
    ([["Buy", "GTC"], ["Sell", "GTC"], ["Buy", "GFN"], ["Sell", "GFN"]]),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitInvalidGTCOrder(context, param_req):
    """
    Order fails to submit when
    expiresAt is specified for GTC/GFN order.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    ordersMod.Limit_Order_Submit_Exception(context,
        context,
        market=context["MarketID_Enacted"],
        size=21,
        price=22,
        trader=ruser,
        side=param_req[0],
        tforce=param_req[1],
        expireInSecs=120,
        errMsg="non GTT order with expiry",
    )


@pytest.mark.parametrize(
    "param_req",
    ([["Buy", "GTC"], ["Sell", "GTC"], ["Buy", "GFN"], ["Sell", "GFN"]]),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitZeroPriceGTCOrder(context, param_req):
    """
    Order fails to submit when
    price is 0 for GTC/GFN orders
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    ordersMod.Limit_Order_Submit_Exception(context,
        market=context["MarketID_Enacted"],
        size=21,
        price=0,
        side=param_req[0],
        tforce=param_req[1],
                                           trader=ruser,
        errMsg="invalid limit order (missing required price",
    )


@pytest.mark.parametrize(
    "param_req",
    ([["Buy", "GTC"], ["Sell", "GTC"], ["Buy", "GFN"], ["Sell", "GFN"]]),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitZeroSizeGTCOrder(context, param_req):
    """
    Order fails to submit when
    size is 0 for GTC/GFN orders
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    ordersMod.Limit_Order_Submit_Exception(context,
        market=context["MarketID_Enacted"],
        size=0,
        price=100,
        side=param_req[0],
        tforce=param_req[1],
                                           trader=ruser,
        errMsg="order validation failed",
    )


@pytest.mark.parametrize("param_req", ["Buy", "Sell"], indirect=True)
@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitZeroExpireGTTOrder(context, param_req):
    """
    Order fails to submit when
    expiresAt 0 for GTT orders
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    ordersMod.Limit_Order_Submit_Exception(
        context,
        market=context["MarketID_Enacted"],
        size=10,
        price=38,
        side=param_req,
        tforce="GTT",
        trader=ruser,
        expireInSecs=0,
        errMsg="invalid expiration datetime",
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitInvalidMarketIdOrder(
context
):
    """
    Order is submitted for an invalid Market Id.
    Order is rejected due to Invalid Market Id.
    There is no balance on the traders Margin
    account balance.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000
    )
    mId = utils.stringRand(15)
    ord_ref = ordersMod.Limit_Order_Submit(context,
        market=mId,
        size=5000,
        price=70,
        side="Sell",
        trader=ruser,
        tforce="GTT",
        expireInSecs=60,
    )
    assert "order does not exist for reference" in ordersMod.Get_Order_ByRef(ord_ref) 
    assert accountsMod.GetPartyAccountBal(context, ruser, "Margin", context["AssetID_Enacted"]) is None


# @pytest.mark.full
# @pytest.mark.smoke
def test_WashGTTOrder(context
                            ):
    """
    Trader submits both Buy and Sell order
    trying to create a Wash Trade.
    Second Sell order is Stopped.
    """
    ordersMod.CancelOrdersResetMarket(context,
                                      market=context["MarketID_Enacted"],
                                       bestBid=50000,
                                      bestAsk=100000,
                                      provide_price_limits=True,
                                      provide_crossing=True)
    logging.info("Step1. Trader A submits Buy Order 5@2")
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=5,
                                             price=60000,
                                             side="Buy",
                                             trader=context["traders"][3],
                                             tforce="GTT",
                                             expireInSecs=120,
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][3],
                                         size=5,
                                         price=60000,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    logging.info("Step2. Trader A submits Sell Order 5@2 - wash trade")
    ord_ref_2 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=5,
                                             price=60000,
                                             side="Sell",
                                             trader=context["traders"][3],
                                             tforce="GTT",
                                             expireInSecs=120,
                                             )
    logging.info("Step3. Checks Sell order is Rejected for SelfTrading")
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][3],
                                         size=5,
                                         price=60000,
                                         status="Stopped",
                                         ordRef=ord_ref_2,
                                         reason="SelfTrading",
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    logging.info("Step3. Checks Buy order is still Active")
    order = ordersMod.Get_Order_ByRef(ord_ref_1)
    ordersMod.Verify_Order(
        context,
        order,
        marketId=context["MarketID_Enacted"],
        partyId=context["traders"][3],
        size="5",
        price="60000",
        remaining="5",
        tif="GTT",
        status="Active",
        side="Buy",
        kind="Limit",
    )


@pytest.mark.parametrize(
    "order_param",
    (["Buy", traders[0], "Active"], ["Sell", traders[1], "Filled"]),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitDistantFutureGTTOrder(
context, order_param
):
    """
    Limit order is submitted where expiresAt
    is set to couple of years
    """
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        price=1,
        side=order_param[0],
        trader=order_param[1],
        tforce="GTT",
        expireInSecs=1000000000,
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=order_param[1],
            size=1,
            price=1,
            status=order_param[2],
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
        )
        is not None
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_NoFundsSubmitGTTOrder(
context
):
    """
    Trader has no funds in the wallet and submits
    an order. Order is Rejected.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1)
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        price=200,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=120,
    )
    assert ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        size=5,
        price=200,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
    )
    ord_ref_2 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        price=200,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=120,
    )
    assert ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][1],
        size=5,
        price=200,
        status="Filled",
        ordRef=ord_ref_2,
        tforce="GTT",
        ordtype="Limit",
    )
    ordRef = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        price=100000,
        side="Buy",
        trader=ruser,
        tforce="GTT",
        expireInSecs=60,
    )
    time.sleep(4)
    order = ordersMod.Get_Order_ByRef(ordRef)
    if order is None:
        assert False, "Not found order with ref: {}".format(ordRef)
    print(order)

    ordersMod.Verify_Order(context,
        order,
        marketId=context["MarketID_Enacted"],
        partyId=ruser,
        size="5",
        price="100000",
        remaining="5",
        tif="GTT",
        status="Rejected",
        side="Buy",
        kind="Limit",
    )


@pytest.mark.parametrize("param_req", ["Buy", "Sell"])
@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitNegativePriceLimitOrder(context, param_req):
    """
    Limit Order has failed to submit with
    the negative price.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    assert "Value out of range: -1" == ordersMod.Limit_Order_Submit_Exception(
        context,
        market=context["MarketID_Enacted"], size=21, price=-1, side=param_req, tforce="GTC", trader=ruser
    )


@pytest.mark.parametrize(
    "order_param",
    (["Buy", traders[0], "Active"], ["Sell", traders[1], "Filled"]),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_AmendZeroPriceGTCOrder(
context,
    order_param,
):
    """
    Trader tries to amend order by setting price to 0.
    Order cannot be amended.
    """
    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        price=1,
        side=order_param[0],
        trader=order_param[1],
        tforce="GTC",
                                                   confirm_order=True
    )
    ordersMod.Exception_Amend_Order(context,
        market=context["MarketID_Enacted"],
        trader=order_param[1],
        errMsg="no amended fields have been provided",
        orderId=ord_id,
        price=0,
    )
    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
        order,
        id=ord_id,
        marketId=context["MarketID_Enacted"],
        partyId=order_param[1],
        size="1",
        price="1",
        tif="GTC",
        status=order_param[2],
        side=order_param[0],
        kind="Limit",
    )


@pytest.mark.parametrize("param_req", ["Buy", "Sell"])
@pytest.mark.skip(reason="allow bvt to run")
def test_AmendNegPriceGTCOrder(
context,
    param_req,
):
    """
    Trader attempts to amend order using negative price.
    Order is not amended.
    """
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        price=1,
        side=param_req,
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_id = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        size=1,
        price=1,
        # status='Active',
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    ordersMod.Exception_Amend_Order(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        errMsg="Value out of range: -1",
        orderId=ord_id,
        price=-1,
    )
    order = ordersMod.Get_Order_ById(ord_id)
    print(order)
    ordersMod.Verify_Order(context,
        order,
        id=ord_id,
        marketId=context["MarketID_Enacted"],
        partyId=traders[0],
        size="1",
        price="1",
        remaining="1",
        tif="GTC",
        side=param_req,
        kind="Limit",
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_AmendExpiredGTTOrder(
context
):
    """
    Trader submits Limit order that soon expires.
    After expiry, trader attempts to amend the order price.
    Order is not amended.
    """
    ord_ref,ord_id = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=300,
        price=40,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=4,
    )
    ord_id = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][1],
        size=300,
        price=40,
        status="Active",
        ordRef=ord_ref,
        tforce="GTT",
        ordtype="Limit",
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=context["traders"][1],
            size=300,
            price=40,
            status="Expired",
            ordRef=ord_ref,
            tforce="GTT",
            ordtype="Limit",
        )
        is not None
    )
    ordersMod.Amend_Order(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][1],
        orderId=ord_id,
        price=10,
        sizeDelta=20,
    )
    time.sleep(5)
    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
        order,
        id=ord_id,
        marketId=context["MarketID_Enacted"],
        partyId=traders[1],
        size="300",
        price="40",
        remaining="297",
        tif="GTT",
        status="Expired",
        side="Sell",
        kind="Limit",
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_AmendSizePartiallyFilledIOCOrder(
context
):
    """
    Trader submits Limit order.
    Another Market order is submitted which is PartiallyFilled
    with Limit order.
    Trader attempts to amend PartiallyFilled order
    and it fails.
    """
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        price=21,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )

    ord_ref = ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=300,
        side="Sell",
        trader=context["traders"][1],
        tforce="IOC",
    )
    ord_id = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][1],
        status="PartiallyFilled",
        tforce="IOC",
        ordtype="Market",
        ordRef=ord_ref,
        size=300,
    )
    ordersMod.Amend_Order(context,
        market=context["MarketID_Enacted"], trader=context["traders"][1], orderId=ord_id, price=20
    )
    time.sleep(5)
    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
        order,
        id=ord_id,
        marketId=context["MarketID_Enacted"],
        partyId=traders[1],
        size="300",
        price="0",
        # remaining='255',
        tif="IOC",
        status="PartiallyFilled",
        side="Sell",
        kind="Market",
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_PrepSubMrktOrder_NoMarketId(context):
    """
    Submitting an order with no context["MarketID_Enacted"]
    specified
    """
    ordersMod.Sub_Args_Order(context,
        marketId=None,
        size=10,
        side="Buy",
        ordType="Market",
        tif="FOK",
        errMsg=" value '' must not be an empty string",
    )


@pytest.mark.parametrize("param_req", ["IOC", "FOK"], indirect=True)
@pytest.mark.skip(reason="allow bvt to run")
def test_PrepSubMrktOrder_NoSize(context, param_req):
    """
    Submitting a Market order where size is 0
    """
    ordersMod.Sub_Args_Order(context,
        marketId=context["MarketID_Enacted"],
        size=None,
        side="Buy",
        ordType="Market",
        tif=param_req,
        errMsg="order validation failed:"
        " invalid field Size_:"
        " value '0' must be greater than '0'",
    )


@pytest.mark.parametrize("param_req", ["IOC", "FOK"], indirect=True)
@pytest.mark.skip(reason="allow bvt to run")
def test_PrepSubMrktOrder_NegSize(context, param_req):
    """
    Submitting an order with negative size
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    ordersMod.Sub_Args_Order(context,
        marketId=context["MarketID_Enacted"],
        size=-5,
        side="Buy",
        ordType="Market",
        tif=param_req,
                   trader=ruser,
        errMsg="Value out of range: -5",
    )


@pytest.mark.parametrize("param_req", ["Market", "Limit"], indirect=True)
@pytest.mark.skip(reason="allow bvt to run")
def test_PrepSubOrder_NoTiF(context, param_req):
    """
    Submitting an order where TimeInForce
    is not specified
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    ordersMod.Sub_Args_Order(context,
        marketId=context["MarketID_Enacted"],
        size=10,
        side="Buy",
        ordType=param_req,
        tif=None,
                             trader=ruser,
        errMsg="no value has been set for the time in force",
    )


@pytest.mark.parametrize("param_req", ["GTC", "GTT", "GFN", "GFA"], indirect=True)
@pytest.mark.skip(reason="allow bvt to run")
def test_PrepSubMrktOrder_InvalidTiF(context, param_req):
    """
    Submitting an order where TimeInForce
    for Market order is incorrectly specified
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    ordersMod.Sub_Args_Order(context,
        marketId=context["MarketID_Enacted"],
        size=10,
        side="Buy",
        ordType="Market",
        tif=param_req,
                             trader=ruser,
        errMsg="invalid",
    )


@pytest.mark.parametrize("param_req", ["Market", "Limit"], indirect=True)
@pytest.mark.skip(reason="allow bvt to run")
def test_PrepSubOrder_UnspecifiedTiF(context, param_req):
    """
    Submitting an order where TimeInForce
    is Unspecified
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    ordersMod.Sub_Args_Order(context,
        marketId=context["MarketID_Enacted"],
        size=10,
        side="Buy",
        ordType=param_req,
        tif="Unspecified",
                             trader=ruser,
        errMsg="no value",
    )


@pytest.mark.parametrize(
    "param_req",
    [
        "GTC",
        "GTT",
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitInvalidOrderType(context, param_req):
    """
    User submits an order where Type is unspecified
    Order is rejected
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    ordersMod.Sub_Args_Order(context,
        marketId=context["MarketID_Enacted"],
        size=20,
        side="Buy",
        tif=param_req,
                             trader=ruser,
        ordType="Unspecified",
        errMsg="no value has been set for the type",
    )


@pytest.mark.parametrize(
    "param_req",
    [
        "GTC",
        "GTT",
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitInvalidSideType(context, param_req):
    """
    User submits an order where Side is unspecified
    Order is rejected
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    ordersMod.Sub_Args_Order(context,
        marketId=context["MarketID_Enacted"],
        size=20,
        side="Unspecified",
        tif=param_req,
                             trader=ruser,
        ordType="Market",
        errMsg="no value has been set for the side",
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitNetworkOrderType(context):
    """
    User submits an order where Type is Network
    Order is rejected
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    ordersMod.Sub_Args_Order(context,
        marketId=context["MarketID_Enacted"],
        size=20,
        side="Buy",
        tif="GTC",
                             trader=ruser,
        ordType="Network",
        errMsg="unauthorized order type",
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitManyInvalidArgs(context):
    """
    User submits an order where few args are invalid.
    Order is rejected
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    ordersMod.Sub_Args_Order(context,
        marketId=context["MarketID_Enacted"],
        size=20,
        side="Unspecified",
        tif="Unspecified",
                             trader=ruser,
        ordType="Network",
        errMsg="no value has been set for the side",
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitOrderNoSide(context):
    """
    User submits an order where Side is not specified.
    Order is rejected
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    ordersMod.Sub_Args_Order(context,
        marketId=context["MarketID_Enacted"],
        size=20,
        tif="GTC",
                             trader=ruser,
        ordType="Limit",
        errMsg="no value has been set for the side",
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_InvalidTimestampGTT(
context
):
    """
    GTT order is sent with invalid format of
    the timestamp. Order is Rejected.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000
    )
    time.sleep(4)
    for tst in ["tsformat", "negts", "hrfmt"]:
        if tst == "tsformat":
            expireAt = str(
                (datetime.datetime.now() + datetime.timedelta(0, 100)).strftime(
                    "%Y%m%d%H%M%S"
                )
            )
        elif tst == "negts":
            expireAt = str(utils.AddSubVegaTime(-60))
        elif tst == "hrfmt":
            expireAt = str(
                (datetime.datetime.now() + datetime.timedelta(0, 100)).strftime(
                    "%H%M%S"
                )
            )
        oref = ordersMod.Limit_Order_Submit(context,
            market=context["MarketID_Enacted"],
            size=5,
            price=200,
            side="Buy",
            trader=ruser,
            tforce="GTT",
            expireInSecs=expireAt,
        )
        ord_id = ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=ruser,
            size=5,
            price=200,
            status="Rejected",
            ordRef=oref,
            tforce="GTT",
            ordtype="Limit",
        )
        order = ordersMod.Get_Order_ById(ord_id)
        ordersMod.Verify_Order(context,
            order,
            id=ord_id,
            marketId=context["MarketID_Enacted"],
            partyId=ruser,
            size="5",
            price="200",
            remaining="5",
            tif="GTT",
            status="Rejected",
            reason="InvalidExpiryDateTime",
            side="Buy",
            kind="Limit",
        )


@pytest.mark.skip(reason="allow bvt to run")
def test_NoWash_DifferentMarkets(
context
):
    """
    Trader submits Buy order on one market
    and Sell order on another market.
    Both orders are Active (no Wash Trade).
    """
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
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
            size=5,
            price=100,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTT",
            ordtype="Limit",
        )
        is not None
    )
    ord_ref_2 = ordersMod.Limit_Order_Submit(context,
        market=context["pytest.MrktID_1_Enacted"],
        size=5,
        price=100,
        side="Sell",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=120,
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["pytest.MrktID_1_Enacted"],
            trader=context["traders"][0],
            size=5,
            price=100,
            status="Active",
            ordRef=ord_ref_2,
            tforce="GTT",
            ordtype="Limit",
        )
        is not None
    )
    order = ordersMod.Get_Order_ByRef(ord_ref_1)
    ordersMod.Verify_Order(context,
        order,
        marketId=context["MarketID_Enacted"],
        partyId=traders[0],
        size="5",
        price="100",
        remaining="5",
        tif="GTT",
        status="Active",
        side="Buy",
        kind="Limit",
    )
    order = ordersMod.Get_Order_ByRef(ord_ref_2)
    ordersMod.Verify_Order(context,
        order,
        marketId=context["pytest.MrktID_1_Enacted"],
        partyId=traders[0],
        size="5",
        price="100",
        remaining="5",
        tif="GTT",
        status="Active",
        side="Sell",
        kind="Limit",
    )


@pytest.mark.parametrize("param_req", ["IOC", "FOK"])
@pytest.mark.skip(reason="allow bvt to run")
def test_AmendGTC_IOC_FOK_Order(
context,
    param_req,
):
    """
    Trader attempts to amend order from GTC->IOC/FOK.
    Orders cannot be amended.
    """
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        price=1,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_id = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        size=1,
        price=1,
        # status='Active',
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    ordersMod.Amend_Order(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        orderId=ord_id,
        timeInForce=param_req,
    )
    time.sleep(5)
    order = ordersMod.Get_Order_ById(ord_id)
    print(order)
    ordersMod.Verify_Order(context,
        order,
        id=ord_id,
        marketId=context["MarketID_Enacted"],
        partyId=traders[0],
        size="1",
        price="1",
        remaining="1",
        tif="GTC",
        side="Buy",
        kind="Limit",
    )


@pytest.mark.parametrize("param_req", ["IOC", "FOK"])
@pytest.mark.skip(reason="allow bvt to run")
def test_AmendGTT_IOC_FOK_Order(
context,
    param_req,
):
    """
    Trader amend order timeInForce GTT->IOC/FOK.
    Order is not amended.
    """
    ord_ref_1,ord_id = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        price=1,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=120,
                                                    confirm_order=True
    )
    ordersMod.Amend_Order(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        orderId=ord_id,
        timeInForce=param_req,
    )
    time.sleep(5)
    order = ordersMod.Get_Order_ById(ord_id)
    print(order)
    ordersMod.Verify_Order(context,
        order,
        id=ord_id,
        marketId=context["MarketID_Enacted"],
        partyId=traders[0],
        size="1",
        price="1",
        remaining="1",
        tif="GTT",
        side="Buy",
        kind="Limit",
    )



@pytest.mark.skip(reason="allow bvt to run")
def test_OpenAuction_InvalidGTTOrders(
context
):
    """
    Orders from OpenAuction are not valid orders.
    There are no trades on Uncrossing.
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
    newMarketId = governMod.NewMarket(context,
        proposer=traders[1],
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    marketsTrading.CheckMarketData(marketId=newMarketId, state="OpenAuction")

    ordersMod.Limit_Order_Submit_Exception(context,
        market=newMarketId,
        size=5,
        price=22000,
        side="Buy",
        tforce="GFA",
                                           trader=traders[1],
        expireInSecs=120,
        errMsg="non GTT order with expiry",
    )
    ordersMod.Limit_Order_Submit_Exception(context,
        market=newMarketId,
        size=5,
        price=22000,
        side="Buy",
        tforce="GFN",
        expireInSecs=120,
        errMsg="non GTT order with expiry",
    )
    ordersMod.Limit_Order_Submit_Exception(context,
        market=newMarketId,
        size=5,
        price=22000,
        side="Buy",
        tforce="IOC",
                                           trader=traders[1],
        expireInSecs=120,
        errMsg="non GTT order with expiry",
    )
    ordersMod.Limit_Order_Submit_Exception(context,
        market=newMarketId,
        size=5,
        price=22000,
        side="Buy",
        tforce="FOK",
                                           trader=traders[1],
        expireInSecs=120,
        errMsg="non GTT order with expiry",
    )
    # time.sleep(10)
    # CheckMarketData(marketId=newMarketId, state='Continuous')
    # trades = GetTradesForMarket(newMarketId)
    # assert len(trades) == 0, \
    #     "There should be no trades for market: {}".format(newMarketId)


@pytest.mark.parametrize(
    "order_param",
    (
        [
            2,
            "Buy",
            traders[0],
            "GTC",
            "midPrice",
            10,
            "pegged order offset must be < 0",
        ],
        [
            6,
            "Buy",
            traders[1],
            "GTC",
            "bestBidPrice",
            20,
            "pegged order offset must be <= 0",
        ],
        [
            2,
            "Sell",
            traders[2],
            "GTT",
            "bestOfferPrice",
            -50,
            "pegged order offset must be >= 0",
        ],
        [
            20,
            "Buy",
            traders[2],
            "GTT",
            "bestOfferPrice",
            50,
            "pegged buy order cannot reference best ask",
        ],
        [
            20,
            "Sell",
            traders[2],
            "GTT",
            "bestBidPrice",
            -50,
            "pegged sell order cannot reference best bid",
        ],
        [
            10,
            "Sell",
            traders[2],
            "FOK",
            "bestOfferPrice",
            50,
            "pegged orders must be limit orders",
            "Market",
        ],
        [
            5,
            "Sell",
            traders[2],
            "IOC",
            "bestOfferPrice",
            1005,
            "pegged orders must be GTT or GTC orders",
        ],
        [
            15,
            "Buy",
            traders[2],
            "FOK",
            "bestBidPrice",
            -1500,
            "pegged orders must be GTT or GTC orders",
        ],
        [
            25,
            "Buy",
            traders[2],
            "GFN",
            "bestBidPrice",
            -1500,
            "pegged orders must be GTT or GTC orders",
        ],
        [
            15,
            "Sell",
            traders[2],
            "GFA",
            "bestOfferPrice",
            1500,
            "pegged orders must be GTT or GTC orders",
        ],
        [
            15,
            "Sell",
            traders[-1],
            "Unspecified",
            "bestOfferPrice",
            1500,
            "no value has been set for the time in force",
        ],
    ),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitInvalidPreparePeggedOrders(
context, order_param
):
    """
    Submits different types of Pegged orders that
    cannot be accepted.
    """
    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    otype = "Limit"
    if "Market" in order_param:
        otype = "Market"
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    ordersMod.Exception_Pegged_Order_Submit(
        context,
        trader=ruser,
        market=context["MarketID_Enacted"],
        size=order_param[0],
        side=order_param[1],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
        ordType=otype,
        errMsg=order_param[6],
    )


@pytest.mark.parametrize(
    "order_param",
    (
        [
            [2, "Buy", traders[-1], "GTC", "midPrice", 500],
            [2, "Buy", traders[-1], "GTT", "bestBidPrice", 500],
        ]
    ),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitPeggedInsuffAssets(
context, order_param
):
    """
    Submits Pegged orders where user doesn't have
    enough assets to place the order.
    """
    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    oref = ordersMod.Pegged_Order_Submit(context,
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
            price=0,
            status="Rejected",
            ordRef=oref,
            tforce=order_param[3],
            ordtype="Limit",
            reason="InsufficientAssets",
            pegOrdRef=order_param[4],
            pegOrdOff=order_param[5],
        )
        is not None
    )


@pytest.mark.parametrize(
    "order_param",
    (
        [
            [20, 1000, "Buy", traders[-1], "GTC"],
            [25, 5000, "Buy", traders[-1], "GTT"],
            [25, 5000, "Buy", traders[-1], "IOC"],
            [25, 5000, "Buy", traders[-1], "FOK"],
        ]
    ),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitLimitInsuffAssets(
context,
    order_param,
):
    """
    Submit Limit orders where the trader has no sufficient funds.
    """
    expireAt = None
    if order_param[4] == "GTT":
        expireAt = 60
    oref = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[0],
        price=order_param[1],
        side=order_param[2],
        trader=order_param[3],
        tforce=order_param[4],
        expireInSecs=expireAt,
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=order_param[3],
            size=order_param[0],
            price=order_param[1],
            status="Rejected",
            ordRef=oref,
            tforce=order_param[4],
            ordtype="Limit",
            reason="InsufficientAssets",
        )
        is not None
    )


@pytest.mark.parametrize(
    "order_param",
    ([[25, "Buy", traders[-1], "IOC"], [25, "Buy", traders[-1], "FOK"]]),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitMarketInsuffAssets(
context,
    order_param,
):
    """
    Submit Market orders where the trader has no sufficient funds.
    """
    oref = ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[0],
        side=order_param[1],
        trader=order_param[2],
        tforce=order_param[3],
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=order_param[2],
            size=order_param[0],
            status="Rejected",
            ordRef=oref,
            ordtype="Market",
            reason="InsufficientAssets",
        )
        is not None
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_PartiallyFilledGFNOrder(
context
):
    """
    User submits a GFN order.
    Order is PartiallyFilled with another order.
    """
    logging.info("Step1. Submit Limit Order of type GFN")
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        price=11500,
        side="Buy",
        trader=context["traders"][1],
        tforce="GFN",
    )
    logging.info("Step2. Check order received on stream")
    # assert ordersMod.CheckOrderOnStream(context,market=context["MarketID_Enacted"],
    #                           trader=context["traders"][1],
    #                           size=5,
    #                           price=11500,
    #                           status='Active',
    #                           ordRef=ord_ref,
    #                           tforce='GFN',
    #                           ordtype='Limit') is not None

    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=25,
        price=12000,
        side="Sell",
        trader=context["traders"][2],
        tforce="GFN",
    )
    time.sleep(5)
    logging.info("Step3. Check order received on stream")
    # assert ordersMod.CheckOrderOnStream(context,market=context["MarketID_Enacted"],
    #                           trader=context["traders"][1],
    #                           size=25,
    #                           price=11500,
    #                           status='PartiallyFilled',
    #                           ordRef=ord_ref,
    #                           tforce='GFN',
    #                           ordtype='Limit') is not None


@pytest.mark.parametrize(
    "order_param",
    [
        (100, "Buy", traders[3], "GTT", "bestBidPrice", -0, "bestStaticBidPrice"),
        (100, "Sell", traders[3], "GTT", "bestOfferPrice", 10, "bestStaticOfferPrice"),
        (100, "Buy", traders[3], "GTT", "midPrice", 15, "staticMidPrice"),
    ],
    indirect=True,
)

@pytest.mark.skip(reason="allow bvt to run")
def test_Submit_Pegged_InsuffBal_Active(
    order_param,
context
):
    """
    User submits Pegged order.
    As user has no funds the order will be Rejected.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    oref = ordersMod.Pegged_Order_Submit(context,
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
            side=order_param[1],
            price=0,
            status="Rejected",
            reason="InsufficientAssets",
            ordRef=oref,
            tforce=order_param[3],
            ordtype="Limit",
        )
        is not None
    )


@pytest.mark.parametrize(
    "order_param",
    [
        (100, "Buy", traders[2], "GTT", "midPrice", 15, "staticMidPrice", "FOK"),
        (
            100,
            "Sell",
            traders[1],
            "GTT",
            "bestOfferPrice",
            10,
            "bestStaticOfferPrice",
            "IOC",
        ),
    ],
    indirect=True,
)

@pytest.mark.skip(reason="allow bvt to run")
def test_Amend_Pegged_InvalidTForce_Active(
context,
    order_param,

):
    """
    Pegged orders is Active.
    User Amends the timeInForce from GTT to an invalid TiF.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    print(ref)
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
    oref = ordersMod.Pegged_Order_Submit(context,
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
        side=order_param[1],
        price=expectedPrice,
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    ordersMod.Amend_Order(context,
        market=context["MarketID_Enacted"],
        trader=order_param[2],
        orderId=ord_id,
        timeInForce=order_param[7],
    )
    time.sleep(3)
    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
        order,
        marketId=context["MarketID_Enacted"],
        partyId=order_param[2],
        size=order_param[0],
        side=order_param[1],
        price=expectedPrice,
        status="Active",
        tif=order_param[3],
        kind="Limit",
    )


@pytest.mark.parametrize(
    "order_param",
    (
        [
            [2, "Buy", traders[1], "GTC", "midPrice", "staticMidPrice"],
            [2, "Buy", traders[1], "GTC", "bestBidPrice", "bestStaticBidPrice"],
        ]
    ),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitPeggedZeroPrices(
context, order_param
):
    """
    Submits Pegged orders where offset brings the price to zero.
    Orders are Parked.
    """
    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[5]))
    if order_param[5] == "staticMidPrice":
        pegPrice = -ref
    elif order_param[5] == "bestStaticBidPrice":
        pegPrice = ref * -1
    oref = ordersMod.Pegged_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[0],
        side=order_param[1],
        trader=order_param[2],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=pegPrice,
        expireInSecs=expireAt,
    )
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
            pegOrdRef=order_param[4],
            pegOrdOff=pegPrice,
        )
        is not None
    )


@pytest.mark.parametrize(
    "order_param",
    [
        (300, "Sell", traders[0], "GFN", "bestOfferPrice", 1000),
        (
            100,
            "Buy",
            traders[2],
            "GTT",
            "midPrice",
            -1500,
        ),
        (
            100,
            "Buy",
            traders[1],
            "GTC",
            "bestBidPrice",
            -1500,
        ),
        (
            100,
            "Sell",
            traders[0],
            "GTC",
            "Unspecified",
            1500,
        ),
    ],
    indirect=True,
)

@pytest.mark.skip(reason="allow bvt to run")
def test_Amend_To_Pegged(
    order_param,
context
):
    """
    Active Persistent order fail to amend to Pegged.
    """
    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    ord_ref = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[0],
        price=8500 + order_param[5],
        side=order_param[1],
        trader=order_param[2],
        tforce=order_param[3],
        expireInSecs=expireAt,
    )
    ord_id = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=order_param[2],
        size=order_param[0],
        price=8500 + order_param[5],
        status="Active",
        ordRef=ord_ref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(3)
    ordersMod.Amend_Order(context,
        market=context["MarketID_Enacted"],
        trader=order_param[2],
        orderId=ord_id,
        pegRef=order_param[4],
        pegOff=order_param[5],
    )
    time.sleep(3)
    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
        order,
        marketId=context["MarketID_Enacted"],
        partyId=order_param[2],
        size=order_param[0],
        side=order_param[1],
        price=8500 + order_param[5],
        status="Active",
        tif=order_param[3],
        kind="Limit",
    )


@pytest.mark.parametrize(
    "order_param",
    [
        (100, "Buy", traders[2], "GTT", "midPrice", 15, "staticMidPrice"),
        (100, "Sell", traders[1], "GTT", "bestOfferPrice", 10, "bestStaticOfferPrice"),
    ],
    indirect=True,
)

@pytest.mark.skip(reason="allow bvt to run")
def test_Amend_Pegged_InvalidExpiry_Active(
context,
    order_param,
):
    """
    Pegged orders is Active.
    User Amends expiryAt field so that the order
    is Expired.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    print(ref)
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
    oref = ordersMod.Pegged_Order_Submit(context,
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
        side=order_param[1],
        price=expectedPrice,
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(8)
    newExpireTime = utils.AddSubVegaTime(-5)
    ordersMod.Amend_Order(context,
        market=context["MarketID_Enacted"],
        trader=order_param[2],
        orderId=ord_id,
        expireInSecs=newExpireTime,
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=order_param[2],
            size=order_param[0],
            side=order_param[1],
            price=expectedPrice,
            status="Expired",
            ordRef=oref,
            tforce=order_param[3],
            pegOrdRef=order_param[4],
            pegOrdOff=order_param[5],
            ordtype="Limit",
        )
        is not None
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_GetNonExistOrderVersion(
context
):
    """
    Trader submits Limit order.
    Trader requests order by version id which does not exist.
    """
    oref = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        price=15,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_id = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        size=5,
        side="Buy",
        price=15,
        status="Active",
        ordRef=oref,
        tforce="GTC",
        ordtype="Limit",
    )
    time.sleep(2)
    ordersMod.Amend_Order(context,
        market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=ord_id, price=10
    )
    time.sleep(2)
    order = ordersMod.Get_Order_ById(orderId=ord_id, ver=5)
    assert "order not found" in order


# @pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/2900")
@pytest.mark.parametrize(
    "order_param",
    [(100, "Buy", traders[2], "GTC", "midPrice", 15, "staticMidPrice")],
    indirect=True,
)

@pytest.mark.skip(reason="allow bvt to run")
def test_Amend_Pegged_FailPrice_Active(
context,
    order_param,
):
    """
    Pegged orders is Active.
    User attempts to amend price, size and TiF of the order.
    Order cannot be amended.
    """

    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    print(ref)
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
    # oref = ordersMod.Pegged_Order_Submit(context,market=context["MarketID_Enacted"],
    #                            size=100,
    #                            side=order_param[1],
    #                            trader=context["traders"][2],
    #                            tforce='GTT',
    #                            pegRef=order_param[4],
    #                            expireInSecs=60,
    #                            pegOffset=-15,
    #                            )
    # ord_id = ordersMod.CheckOrderOnStream(context,market=context["MarketID_Enacted"],
    #                             trader=context["traders"][2],
    #                             size=100,
    #                             side=order_param[1],
    #                             price=expectedPrice, status='Active',
    #                             ordRef=oref,
    #                             tforce='GTT',
    #                             ordtype='Limit')
    # time.sleep(8)
    # newExpireTime = utils.AddSubVegaTime(-5)
    # Amend_Order(market=context["MarketID_Enacted"],
    #             trader=context["traders"][2],
    #             orderId=ord_id,
    #             expireInSecs=newExpireTime
    #             )
    # oref = ordersMod.Pegged_Order_Submit(context,market=context["MarketID_Enacted"],
    #                            size=100,
    #                            side='Sell',
    #                            trader=context["traders"][1],
    #                            tforce='GTT',
    #                            pegRef='bestOfferPrice',
    #                            expireInSecs=60,
    #                            pegOffset=10,
    #                            )
    # ord_id = ordersMod.CheckOrderOnStream(context,market=context["MarketID_Enacted"],
    #                             trader=context["traders"][1],
    #                             size=100,
    #                             side='Sell',
    #                             price=1025, status='Active',
    #                             ordRef=oref,
    #                             tforce='GTT',
    #                             ordtype='Limit')
    # time.sleep(8)
    # newExpireTime = utils.AddSubVegaTime(-5)
    # Amend_Order(market=context["MarketID_Enacted"],
    #             trader=context["traders"][1],
    #             orderId=ord_id,
    #             expireInSecs=newExpireTime
    #             )
    # time.sleep(3)
    ######
    oref = ordersMod.Pegged_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[0],
        side=order_param[1],
        trader=order_param[2],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
    )
    ord_id = ordersMod.CheckOrderOnStream(context,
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
    time.sleep(3)
    ordersMod.Amend_Order(context,
        market=context["MarketID_Enacted"],
        trader=order_param[2],
        orderId=ord_id,
        sizeDelta=20,
        price=1000,
        timeInForce="GTT",
        expireInSecs=60,
    )
    time.sleep(3)
    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
        order,
        marketId=context["MarketID_Enacted"],
        partyId=order_param[2],
        size=order_param[0],
        side=order_param[1],
        price=expectedPrice,
        status="Active",
        tif=order_param[3],
        kind="Limit",
    )

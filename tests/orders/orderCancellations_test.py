
import json
from vegaapiclient.generated.vega.api.v1 import core as trd
from tests import conftest
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
import pytest
import time
from modules.orderMod import ordersMod
from modules.walletMod import walletsMod
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from modules.utils import utils
from settings import *
from modules import grpc_stub_trd_data
from managers.layer import Prep_data
from google.protobuf.json_format import MessageToJson
import logging

prep_data = Prep_data()


tradersBTCBal = {}
traders = []
for n in range(8):
    traders.append(utils.stringRand(10))


# def pytest_configure():
#     context["AssetID_Enacted"] = (None,)
#     context["MarketID_Enacted"] = (None,)
#     context["pytest.MrktID_1_Enacted"] = (None,)
#     pytest.ProposalID_Enacted = None


@pytest.mark.parametrize(
    "order_param",
    [
        (
                1,
                "Buy",
                "GTC",
                "bestBidPrice",
                20,
                "bestStaticBidPrice",
                1,
                "Sell",
                "GTC",
                "bestOfferPrice",
                10,
                "bestStaticOfferPrice",
        ),
    ],
    indirect=True,
)
@pytest.mark.full
@pytest.mark.smoke
def test_BulkCancelActivePeggedForTrader(
        order_param,
        context
):
    """
    Bulk Cancel large number of Active Pegged orders for a
    specific trader.
    """
    ruser = prep_data.traders(context,count=1, deposit=True)[0]
    pubKey = context["walletsPubKeys"][ruser]
    orders = []
    for i in range(0, 2):
        oref1 = ordersMod.Pegged_Order_Submit(
            context,
            market=context["MarketID_Enacted"],
            size=order_param[0],
            side=order_param[1],
            trader=ruser,
            tforce=order_param[2],
            pegRef=order_param[3],
            pegOffset=str(order_param[4]),
        )
        assert ordersMod.CheckOrderOnStream(context,
                                            market=context["MarketID_Enacted"],
                                            trader=ruser,
                                            size=order_param[0],
                                            side=order_param[1],
                                            status="Active",
                                            ordRef=oref1,
                                            tforce=order_param[2],
                                            ordtype="Limit",
                                            ) is not None
        orders.append(oref1)
        oref2 = ordersMod.Pegged_Order_Submit(
            context,
            market=context["MarketID_Enacted"],
            size=order_param[6],
            side=order_param[7],
            trader=ruser,
            tforce=order_param[8],
            pegRef=order_param[9],
            pegOffset=str(order_param[10]),
        )
        assert ordersMod.CheckOrderOnStream(context,
                                            market=context["MarketID_Enacted"],
                                            trader=ruser,
                                            size=order_param[6],
                                            side=order_param[7],
                                            status="Active",
                                            ordRef=oref2,
                                            tforce=order_param[8],
                                            ordtype="Limit",
                                            ) is not None
        orders.append(oref2)
    now = time.time()
    no_of_orders = len(ordersMod.GetOrdersByParty(context, ruser)["orders"])
    while no_of_orders < 4 and time.time() < now + 60:
        time.sleep(1)
        no_of_orders = len(ordersMod.GetOrdersByParty(context, ruser)["orders"])
    assert no_of_orders == 4
    for ord in range(len(orders)):
        ordersMod.Cancel_Order(context, orderId=orders[ord], trader=ruser)

    retry_orders = 0
    while retry_orders < 10:
        orders = ordersMod.GetOrdersByParty(context, ruser)["orders"]
        cancelled_count = 0
        for order in orders:
            order_status = order["status"]
            if order_status == statusDict.get("Cancelled")["Name"] or order_status == \
                    statusDict.get("Stopped")["Name"]:
                cancelled_count += 1
        if cancelled_count == no_of_orders:
            break
        else:
            retry_orders += 1
            time.sleep(1)

    request = trd.PositionsByPartyRequest(party_id=pubKey)
    response = grpc_stub_trd_data().PositionsByParty(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert len(jsons["positions"]) == 0

    request = trd.PartyAccountsRequest(party_id=pubKey)
    response = grpc_stub_trd_data().PartyAccounts(request)
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        i = 0
        # print(jsons['accounts'])
        for i in range(0, len(jsons["accounts"])):
            if "type" in jsons["accounts"][i]:
                if jsons["accounts"][i]["type"] == "GENERAL" and (
                        jsons["accounts"][i]["asset"] == context["AssetID_Enacted"]
                ):
                    assert 900000 == int(jsons["accounts"][i]["balance"])
                elif jsons["accounts"][i]["type"] == "MARGIN":
                    assert 0 == int(
                        jsons["accounts"][i]["balance"]
                    ), "Margin not set to 0"
    else:
        assert False


@pytest.fixture(scope="module", autouse=True)
@pytest.mark.skip(reason="allow bvt to run")
def createWallets_topUpAccounts(
  context
):
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    # tradersDict = {}
    # for trader in traders[:3]:
    #     pubKey = walletsMod.wallet_create_auth(trader, good_pass)
    #     tradersDict[trader] = pubKey
    # astsMod.DepositAsset(context, tDict=tradersDict, assetId="VOTE", amount=100)
    # # ENACTED Asset
    # context["AssetID_Enacted"] = governMod.NewAsset(context,traders[0], traders[1])
    # for trader in traders:
    #     if trader not in tradersDict:
    #         pubKey = walletsMod.wallet_create_auth(trader, good_pass)
    #         tradersDict[trader] = pubKey
    # astsMod.DepositAsset(tDict=tradersDict, assetId=context["AssetID_Enacted"], amount=100000000)
    # ruser = utils.stringRand(10)
    # pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    # context["walletsPubKeys"][ruser] = pubKey
    # astsMod.DepositAsset(context,
    #     partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=90000000
    # )
    # liqProvDict = dict()
    # liqProvDict["provider"] = ruser
    # liqProvDict["commitment"] = 2400000
    # liqProvDict["fee"] = "0.3"
    # liqProvDict["bshape"] = [
    #     [2, "bestBidPrice", -10],
    # ]
    # liqProvDict["shape"] = [
    #     [13, "bestOfferPrice", 10],
    # ]
    # # Enacted Market
    # context["MarketID_Enacted"] = governMod.NewMarket(context,
    #     proposer=traders[0],
    #     voter=traders[1],
    #     assetId=context["AssetID_Enacted"],
    #     enactTimeOffset=20,
    #     state="Passed",
    #     liqProv=liqProvDict,
    # )
    # ordersMod.EndOpenAuction(context, context["MarketID_Enacted"], traders)
    # ordersMod.EndAuction(context, context["MarketID_Enacted"], traders)
    # # Enacted Market 1
    # context["pytest.MrktID_1_Enacted"] = governMod.NewMarket(context,
    #     proposer=traders[1],
    #     voter=traders[2],
    #     assetId=context["AssetID_Enacted"],
    #     enactTimeOffset=20,
    #     state="Passed",
    #     liqProv=liqProvDict,
    # )
    # ordersMod.EndOpenAuction(context,context["MrktID_1_Enacted"],traders)
    # ordersMod.EndAuction(context, context["MrktID_1_Enacted"], traders)
    # context["walletsPubKeys"][traders[6]] = binascii.hexlify(os.urandom(32)).decode(
    #     "utf-8"
    # )
    return


@pytest.mark.parametrize(
    "order_param",
    [
        ("Sell", traders[0], "IOC"),
        ("Buy", traders[1], "FOK"),
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelOrderWashedTrade(
    context,
        order_param
):
    """
    User Submits a order that doesn't get matched due to Wash Trade.
    Order is Stopped and party is unable to Cancel Stopped order.
    """
    ord_ref = ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side=order_param[0],
        trader=order_param[1],
        tforce=order_param[2],
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=order_param[1],
        side=order_param[0],
        ordRef=ord_ref,
        size=1,
        status="Stopped",
        tforce=order_param[2],
        reason="SelfTrading",
        ordtype="Market",
    )
    time.sleep(2)
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=order_param[1], orderId=ordId)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Stopped"]["Name"]


@pytest.mark.parametrize(
    "order_param",
    ([28, "Buy", traders[2], "GTC", "bestBidPrice", 100, "bestStaticBidPrice"],),
    indirect=True,
)

@pytest.mark.skip(reason="allow bvt to run")
def test_CancelFullyFilledPeggedOrder(
context,
    order_param,

):
    """
    Pegged Orders are FullyFilled with normal orders.
    Attempt to cancel Pegged Orders fails.
    """
    logging.info("Step1. Submit Limit order that PartiallyFills with Pegged")
    expireAt = None
    if order_param[4] == "GTT":
        expireAt = 60
    ref = marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6])
    print(ref)
    if ref < 1000:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.Limit_Order_Submit(context,
                market=context["MarketID_Enacted"],
                size=10,
                price=1100,
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
        # ordersMod.Limit_Order_Submit(context,market=context["MarketID_Enacted"],
        #                    size=1,
        #                    price=6000 - order_param[5],
        #                    side='Sell',
        #                    trader=context["traders"][2],
        #                    tforce='GTC',
        #                    )
        time.sleep(2)
    marketsTrading.EndLiqMonAuct(context,context["MarketID_Enacted"], traders)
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
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=order_param[2],
        size=order_param[0],
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
        pegOrdRef=order_param[4],
        pegOrdOff=order_param[5],
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=10,
        price=900,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTC",
    )
    oref = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=48,
        price=800,
        side="Sell",
        trader=context["traders"][3],
        tforce="GTC",
    )

    time.sleep(2)
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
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
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=order_param[2], orderId=ordId)
    time.sleep(3)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Filled"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelPartiallyFilledGTTOrder(
context
):
    """
    User Submits a GTT order.
    Order is Partially Filled by another order.
    User successfully cancels the order.
    """
    ord_ref = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=10,
        price=10000,
        side="Buy",
        trader=context["traders"][3],
        tforce="GTT",
        expireInSecs=120,
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][3],
        size=10,
        price=10000,
        status="Active",
        ordRef=ord_ref,
        tforce="GTT",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        price=10000,
        side="Sell",
        trader=context["traders"][4],
        tforce="GTT",
        expireInSecs=120,
    )
    ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][3],
        size=10,
        price=10000,
        status="Active",
        remaining=5,
        ordRef=ord_ref,
        tforce="GTT",
        ordtype="Limit",
    )
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][3], orderId=ordId)
    ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][3],
        size=10,
        price=10000,
        status="Cancelled",
        remaining=5,
        ordRef=ord_ref,
        tforce="GTT",
        ordtype="Limit",
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelPartiallyFilledIOCOrder(
context
):
    """
    User Submits IOC order that is PartiallyFilled.
    User attempts to Cancel IOC order and it fails.
    """
    marketsTrading.EndLiqMonAuct(context,context["MarketID_Enacted"], traders)
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        price=41,
        side="Sell",
        trader=context["traders"][2],
        tforce="GTC",
    )

    ord_ref = ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=7,
        side="Buy",
        trader=context["traders"][3],
        tforce="IOC",
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][3],
        ordRef=ord_ref,
        size=7,
        status="PartiallyFilled",
        tforce="IOC",
        ordtype="Market",
    )
    time.sleep(2)
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][3], orderId=ordId)
    time.sleep(1)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["PartiallyFilled"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelPartiallyFilledGFNOrder(
context
):
    """
    User submits a GFN order.
    Order is PartiallyFilled with another order and then
    Cancelled.
    """
    marketsTrading.EndLiqMonAuct(context,context["MarketID_Enacted"], traders)
    logging.info("Step1. Submit Limit Order of type GFN")
    ord_ref = ordersMod.Limit_Order_Submit(context,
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

    ord_ref = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=25,
        price=11000,
        side="Sell",
        trader=context["traders"][2],
        tforce="GFN",
    )
    logging.info("Step3. Check order received on stream")
    ord_id = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][2],
        size=25,
        price=11000,
        remaining=20,
        status="Active",
        ordRef=ord_ref,
        tforce="GFN",
        ordtype="Limit",
    )
    logging.info("Step4. Cancel the order")
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][2], orderId=ord_id)
    logging.info("Step5. Check order is cancelled")
    ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][2],
        size=25,
        status="Cancelled",
        remaining=20,
        ordRef=ord_ref,
        tforce="GFN",
        ordtype="Limit",
    )
    logging.info("Step4. Check markPrice has changed")
    marketsTrading.AssertMarkPrice(context["MarketID_Enacted"], "11500")
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        price=11000,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        # price=11001,
        side="Sell",
        trader=context["traders"][2],
        tforce="FOK",
    )


@pytest.mark.parametrize(
    "order_param",
    ([2, "Sell", traders[0], "GTC", "bestOfferPrice", 3000, "bestStaticOfferPrice"],),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_ParkActivePeggedRefCancelled(
   context,
    order_param
):
    """
    Check Active Pegged orders gets Parked when reference
    order is Cancelled.
    """
    # ordersMod.Limit_Order_Submit(context,market=context["MarketID_Enacted"],
    #                    size=25,
    #                    price=11000 + order_param[5],
    #                    side='Buy',
    #                    trader=context["traders"][1],
    #                    tforce='GTC',
    #                    )
    oref = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=3,
        price=199000,
        side="Sell",
        trader=context["traders"][2],
        tforce="GTT",
        expireInSecs=60,
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][2],
        size=3,
        side="Sell",
        status="Active",
        ordRef=oref,
        tforce="GTT",
        ordtype="Limit",
    )
    expectedPrice = 199000 + order_param[5]
    #
    oref = ordersMod.Pegged_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[0],
        side=order_param[1],
        trader=order_param[2],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
    )
    ordId_1 = ordersMod.CheckOrderOnStream(context,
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
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][2], orderId=ordId)
    time.sleep(3)
    order = ordersMod.Get_Order_ById(ordId_1)
    ordersMod.Verify_Order(context,
        order,
        marketId=context["MarketID_Enacted"],
        partyId=order_param[2],
        size=order_param[0],
        side=order_param[1],
        price=203000,
        status="Active",
        tif=order_param[3],
        kind="Limit",
    )
    marketsTrading.EndLiqMonAuct(context,context["MarketID_Enacted"], traders)
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=25,
        price=14000,
        side="Sell",
        trader=context["traders"][2],
        tforce="GTT",
        expireInSecs=60,
    )
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=order_param[2], orderId=ordId_1)
    time.sleep(3)


@pytest.mark.full
@pytest.mark.smoke
def test_CancelGTCOrder(context
                        ):
    """
    User Submits a GTC order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    """
    logging.info("Step1. Submit Limit Buy GTC order")
    ord_ref_1 = ordersMod.Limit_Order_Submit(
        context,
        market=context["MarketID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordId = ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][0],
                                         size=19,
                                         price=25,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
    assert isinstance(ordId, str)
    logging.info(f"Step2. Cancel GTC {ordId} order")
    scan_from = time.time()
    ordersMod.Cancel_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=ordId)
    logging.info(f"Step3. Check status = Cancelled for the GTC order {ord_ref_1}")
    ordersMod.CheckOrderOnStream(context,
                                 market=context["MarketID_Enacted"],
                                 trader=context["traders"][0],
                                 size=19,
                                 price=25,
                                 status="Cancelled",
                                 ordRef=ord_ref_1,
                                 tforce="GTC",
                                 ordtype="Limit",
                                 first=False
                                 )

@pytest.mark.skip(reason="allow bvt to run")
def test_CancelGTTOrder(
context
):
    """
    User Submits a GTT order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    """
    marketsTrading.EndLiqMonAuct(context,context["MarketID_Enacted"], traders)
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=10,
        price=400000,
        side="Sell",
        trader=context["traders"][5],
        tforce="GTT",
        expireInSecs=120,
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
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
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][5], orderId=ordId)
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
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


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelCancelledOrder(
context
):
    """
    User Submits a GTT order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    User Cancels the order for the second time.
    """
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=10,
        price=400000,
        side="Sell",
        trader=context["traders"][5],
        tforce="GTT",
        expireInSecs=120,
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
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
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][5], orderId=ordId)
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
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
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][5], orderId=ordId)
    time.sleep(3)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Cancelled"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelPartiallyFilledGTCOrder(
context
):
    """
    User Submits a GTC order.
    Order is PartiallyFilled by another order.
    User successfully cancels GTC order.
    """
    ord_ref = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=30,
        price=25,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=20,
        side="Sell",
        trader=context["traders"][1],
        tforce="IOC",
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        size=30,
        price=25,
        status="Active",
        ordRef=ord_ref,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=ordId)
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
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
    # response = ordersMod.Get_Order_ById(ordId)
    # assert response.get('status') == conftest.statusDict['Cancelled']


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelFilledGTCOrder(
context
):
    """
    User Submits a GTC order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    marketsTrading.EndLiqMonAuct(context,context["MarketID_Enacted"], traders)
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=10,
        price=40,
        side="Buy",
        trader=context["traders"][3],
        tforce="GTC",
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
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
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=21,
        price=40,
        side="Sell",
        trader=context["traders"][4],
        tforce="GTC",
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][3],
        size=10,
        price=40,
        status="Filled",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][3], orderId=ordId)
    time.sleep(2)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Filled"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelFilledGTTOrder(
context
):
    """
    User Submits a GTT order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=41,
        price=25,
        side="Buy",
        trader=context["traders"][3],
        tforce="GTT",
        expireInSecs=120,
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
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
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=41,
        price=25,
        side="Sell",
        trader=context["traders"][4],
        tforce="GTT",
        expireInSecs=120,
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][3],
        size=41,
        price=25,
        status="Filled",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][3], orderId=ordId)
    time.sleep(2)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Filled"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelFilledIOC(
context
):
    """
    User Submits an IOC order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        price=41,
        side="Sell",
        trader=context["traders"][2],
        tforce="GTC",
    )

    ord_ref = ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        side="Buy",
        trader=context["traders"][3],
        tforce="IOC",
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][3],
        ordRef=ord_ref,
        size=5,
        status="Filled",
        tforce="IOC",
        ordtype="Market",
    )
    assert isinstance(ordId, str)
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][3], orderId=ordId)
    time.sleep(2)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Filled"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelFilledFOKOrder(
context
):
    """
    User Submits a FOK order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    marketsTrading.EndLiqMonAuct(context,context["MarketID_Enacted"], traders)
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=50,
        price=42,
        side="Buy",
        trader=context["traders"][3],
        tforce="GTC",
    )
    ord_ref = ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=15,
        side="Sell",
        trader=context["traders"][4],
        tforce="FOK",
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][4],
        ordRef=ord_ref,
        size=15,
        status="Filled",
        tforce="FOK",
        ordtype="Market",
    )
    assert isinstance(ordId, str)
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][4], orderId=ordId)
    time.sleep(2)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Filled"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelExpiredGTTOrder(
context
):
    """
    User Submits a GTT order that expires.
    User is unable to Cancel Expired order.
    """
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=300,
        price=40,
        side="Sell",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=5,
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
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
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        size=300,
        price=40,
        status="Expired",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
    )
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=ordId)
    time.sleep(3)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Expired"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelInvalidOrderId(context):
    """
    User is unable to Cancel order with Invalid Id.
    """
    ordersMod.Cancel_Order(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][4],
        orderId="V1234001877-0000000118",
    )
    time.sleep(3)
    response = ordersMod.Get_Order_ById("V1234001877-0000000118")
    assert "order not found" in str(response)


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelAllParamsInvalid(context):
    """
    User is unable to Cancel order with Invalid Id and Party Id.
    """
    print(traders[6])
    ordersMod.Cancel_Order(context,
        market=utils.stringRand(10),
        trader=context["traders"][6],
        orderId="V1234001877-0000000118",
    )
    time.sleep(3)
    response = ordersMod.Get_Order_ById("V1234001877-0000000118")
    assert "order not found" in str(response)


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelIncorrectMarketId(
context
):
    """
    User is unable to Cancel order using wrong Market ID.
    """
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        size=19,
        price=25,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    ordersMod.Cancel_Order(context,market=context["MrktID_1_Enacted"], trader=context["traders"][0], orderId=ordId)
    time.sleep(3)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Active"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelIncorrectPartyId(
context
):
    """
    User is unable to Cancel order using different Party ID.
    """
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        size=19,
        price=25,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][1], orderId=ordId)
    time.sleep(3)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Active"]["Name"]


@pytest.mark.skip
@pytest.mark.skip(reason="allow bvt to run")
def test_CheckPositionsAccountsForCancelledOrders(context):
    """
    Checks that the positions and
    """
    request = trd.PositionsByPartyRequest(party_id=context["walletsPubKeys"][traders[5]])
    response = grpc_stub_trd_data().PositionsByParty(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    # print(jsons)
    assert abs(int(jsons["positions"][0]["openVolume"])) == 0
    assert abs(int(jsons["positions"][0]["unrealisedPnl"])) == 0
    assert abs(int(jsons["positions"][0]["realisedPnl"])) == 0
    assert int(jsons["positions"][0]["averageEntryPrice"]) == 0
    request = trd.PartyAccountsRequest(party_id=context["walletsPubKeys"][traders[5]])
    response = grpc_stub_trd_data().PartyAccounts(request)
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        i = 0
        # print(jsons['accounts'])
        for i in range(0, len(jsons["accounts"])):
            if "type" in jsons["accounts"][i]:
                if jsons["accounts"][i]["type"] == "GENERAL" and (
                    jsons["accounts"][i]["asset"] == context["AssetID_Enacted"]
                ):
                    assert tradersBTCBal[traders[5]] == int(
                        jsons["accounts"][i]["balance"]
                    )
                elif jsons["accounts"][i]["type"] == "MARGIN":
                    assert 0 == int(
                        jsons["accounts"][i]["balance"]
                    ), "Margin not set to 0"
    else:
        assert False


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelNoMarketId(
context
):
    """
    Unable to Cancel order if Market ID not specified.
    """
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        size=19,
        price=25,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    ordersMod.Exception_Order_Cancellation(context,
        market=None, trader=context["traders"][0], orderId=ordId, errMsg="cancel order failure"
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelOrderIdExtra(
context
):
    """
    User submits GTC order.
    User submits order Cancellation
    for OrderID that has extra characters.
    Order is not Cancelled.
    """
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        size=19,
        price=25,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    ordersMod.Cancel_Order(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        orderId=ordId + utils.stringRand(10),
    )
    time.sleep(3)
    order = ordersMod.Get_Order_ById(ordId)
    ordersMod.Verify_Order(context,
        order,
        id=ordId,
        marketId=context["MarketID_Enacted"],
        partyId=traders[0],
        size="19",
        price="25",
        remaining="19",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelNewPubKey(
context
):
    """
    User submits GTC order.
    User generates new key and attempts to Cancel
    the order. Order is still Active.
    """
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        size=19,
        price=25,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    pubKey = context["walletsPubKeys"][traders[0]]
    newpubKey = walletsMod.GenNewWalletKey(context, traders[0])
    astsMod.DepositAsset(context,
        partyId=traders[0],
        pubKey=newpubKey,
        assetId=context["AssetID_Enacted"],
        amount=1000000,
    )

    ordersMod.Exception_Order_Cancellation(context,
        market=None, trader=context["traders"][0], orderId=ordId, errMsg="cancel order failure"
    )
    order = ordersMod.Get_Order_ById(ordId)
    ordersMod.Verify_Order(context,
        order,
        id=ordId,
        marketId=context["MarketID_Enacted"],
        partyId=pubKey,
        size="19",
        price="25",
        remaining="19",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_AmendCancelGTCOrder(
context
):
    """
    User Submits a GTC order.
    User Amends order size.
    User Cancels the order.
    Order status is set to Cancelled.
    """
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=context["traders"][5],
        tforce="GTC",
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][5],
        size=19,
        price=25,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    ordersMod.Amend_Order(context,
        market=context["MarketID_Enacted"], trader=context["traders"][5], orderId=ordId, sizeDelta=2
    )
    assert ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][5],
        size=21,
        price=25,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][5], orderId=ordId)
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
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
                traders[-1],
                "GTC",
                19,
                10,
                "Buy",
                traders[-1],
                "GTC",
                19,
                12,
                "Buy",
                traders[-1],
                "GTC",
                19,
                12,
                "Buy",
                traders[-1],
                "GTC",
                19,
                13,
                "Buy",
                traders[-1],
                "GFN",
                19,
                13,
                "Buy",
                traders[-1],
                "GTT",
            ]
        ]
    ),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelAllForPartyMarket(
context, order_param
):
    """
    Party submits number of Active orders.
    Party cancels all of the orders for the Market.
    """
    marketsTrading.EndLiqMonAuct(context,context["MarketID_Enacted"], traders)
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[0],
        price=order_param[1],
        side=order_param[2],
        trader=order_param[3],
        tforce=order_param[4],
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[5],
        price=order_param[6],
        side=order_param[7],
        trader=order_param[8],
        tforce=order_param[9],
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[10],
        price=order_param[11],
        side=order_param[12],
        trader=order_param[13],
        tforce=order_param[14],
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[15],
        price=order_param[16],
        side=order_param[17],
        trader=order_param[18],
        tforce=order_param[19],
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[20],
        price=order_param[21],
        side=order_param[22],
        trader=order_param[23],
        tforce=order_param[24],
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[25],
        price=order_param[26],
        side=order_param[27],
        trader=order_param[28],
        tforce=order_param[29],
        expireInSecs=120,
    )
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=traders[-1])
    time.sleep(6)
    jsons = ordersMod.GetOrdersByParty(context, traders[-1])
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
                traders[-3],
                "GFN",
                25,
                10,
                "Buy",
                traders[-3],
                "GTC",
                30,
                12,
                "Buy",
                traders[-3],
                "GTC",
                35,
                12,
                "Buy",
                traders[-3],
                "GFN",
                2,
                "Buy",
                traders[-3],
                "GTC",
                "bestBidPrice",
                -5,
            ]
        ]
    ),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelAllPartyMultiMarkets(
context,
    order_param,

):
    """
    Parties submits number of Active orders.
    Party cancels all of the orders for the Market.
    """
    marketsTrading.EndLiqMonAuct(context,context["MarketID_Enacted"], traders)
    marketsTrading.EndLiqMonAuct(context,context["MrktID_1_Enacted"] ,traders)
    ordersMod.Limit_Order_Submit(context,
        market=context["MrktID_1_Enacted"],
        size=order_param[0],
        price=order_param[1],
        side=order_param[2],
        trader=order_param[3],
        tforce=order_param[4],
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[5],
        price=order_param[6],
        side=order_param[7],
        trader=order_param[8],
        tforce=order_param[9],
    )
    # marketsTrading.EndLiqMonAuct(context,context["MarketID_Enacted"], traders)
    # marketsTrading.EndLiqMonAuct(context,context["MrktID_1_Enacted"] traders)
    ordersMod.Limit_Order_Submit(context,
        market=context["MrktID_1_Enacted"],
        size=order_param[10],
        price=order_param[11],
        side=order_param[12],
        trader=order_param[13],
        tforce=order_param[14],
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[15],
        price=order_param[16],
        side=order_param[17],
        trader=order_param[18],
        tforce=order_param[19],
    )
    ordersMod.Pegged_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[20],
        side=order_param[21],
        trader=order_param[22],
        tforce=order_param[23],
        pegRef=order_param[24],
        pegOffset=order_param[25],
    )
    ordersMod.Cancel_Order(context,trader=traders[-3])
    time.sleep(6)
    jsons = ordersMod.GetOrdersByParty(context, traders[-3])
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert (
                jsons["orders"][i]["status"] == conftest.statusDict.get("Cancelled")["Name"]
        ), jsons["orders"][i]["id"]


@pytest.mark.parametrize(
    "order_param",
    (
        [2, "Buy", traders[3], "GTC", "midPrice", 500, "staticMidPrice"],
        [6, "Buy", traders[4], "GTC", "bestBidPrice", 20, "bestStaticBidPrice"],
        [2, "Sell", traders[5], "GTT", "bestOfferPrice", 3000, "bestStaticOfferPrice"],
    ),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelActivePeggedOrder(
context,
    order_param,

):
    """
    Trader submits Pegged order.
    Orders are Active.
    Trader cancels all the orders.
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
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=order_param[2],
        size=order_param[0],
        status="Active",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
        pegOrdRef=order_param[4],
        pegOrdOff=order_param[5],
    )
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=order_param[2], orderId=ordId)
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


@pytest.mark.parametrize(
    "order_param",
    (
        [2, "Buy", traders[3], "GTC", "midPrice", 250000],
        [6, "Buy", traders[4], "GTC", "bestBidPrice", 20000],
    ),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelParkedPeggedOrder(
context,
    order_param,
):
    """
    Trader submits bestBid/Offer/mid Price Pegged orders.
    Orders are Parked.
    Trader cancels the orders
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
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=order_param[2],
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
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=order_param[2], orderId=ordId)
    ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=order_param[2],
        size=order_param[0],
        side=order_param[1],
        price=0,
        status="Cancelled",
        remaining=order_param[0],
        ordRef=oref,
        tforce="GTC",
        ordtype="Limit",
    )


@pytest.mark.parametrize("order_param", [["IOC"], ["FOK"]], indirect=True)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelRejectMarketOrd_InsufficientFees(
context,
    order_param,

):
    """
    User submits a Market order but doesn't have
    sufficient funds for the fees.
    Order status is set to Rejected.
    User tries to cancel the Rejected order and fails.
    """
    marketsTrading.EndLiqMonAuct(context,context["MarketID_Enacted"], traders)
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        price=10,
        side="Buy",
        trader=context["traders"][1],
        tforce="GFN",
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=200,
        price=10,
        side="Sell",
        trader=context["traders"][2],
        tforce="GFN",
    )
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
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
    ord_ref_1 = ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=19,
        side="Sell",
        trader=ruser,
        tforce=order_param[0],
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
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
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=ruser, orderId=ordId)
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=20,
        price=100,
        side="Sell",
        trader=context["traders"][2],
        tforce="GTT",
        expireInSecs=120,
    )
    order = ordersMod.Get_Order_ById(ordId)
    ordersMod.Verify_Order(context,
        order,
        id=ordId,
        marketId=context["MarketID_Enacted"],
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
            traders[-3],
            "GTC",
            "bestBidPrice",
            -20,
            "bestStaticBidPrice",
            1,
            "Sell",
            traders[-3],
            "GTC",
            "bestOfferPrice",
            10,
            "bestStaticOfferPrice",
        ),
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelMultiParkedPeggedForTrader(
context,
    order_param,

):
    """
    Cancel large number of Pegged Parked orders
    for a specific trader on a single market.
    """
    marketsTrading.EndLiqMonAuct(context,context["MarketID_Enacted"], traders)
    for i in range(0, 10):
        oref = ordersMod.Pegged_Order_Submit(context,
            market=context["MarketID_Enacted"],
            size=order_param[7],
            side=order_param[8],
            trader=order_param[9],
            tforce=order_param[10],
            pegRef=order_param[11],
            pegOffset=order_param[12],
        )
        assert (
            ordersMod.CheckOrderOnStream(context,
                market=context["MarketID_Enacted"],
                trader=order_param[9],
                size=order_param[7],
                side=order_param[8],
                ordRef=oref,
                tforce=order_param[10],
                ordtype="Limit",
            )
            is not None
        )
    ordersMod.Cancel_Order(context,trader=traders[-3])
    time.sleep(6)
    jsons = ordersMod.GetOrdersByParty(context,traders[-3])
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
            traders[-3],
            "GTC",
            "bestBidPrice",
            -20,
            "bestStaticBidPrice",
            1,
            "Sell",
            traders[-3],
            "GTC",
            "bestOfferPrice",
            10,
            "bestStaticOfferPrice",
        ),
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelMultiActivePeggedForTrader(
context,
    order_param,
):
    """
    Cancel large number of Active Pegged orders for a
    specific trader.
    """
    marketsTrading.EndLiqMonAuct(context,context["MarketID_Enacted"], traders)
    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    print(ref)
    if ref < 200:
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
    for i in range(0, 2):
        oref = ordersMod.Pegged_Order_Submit(context,
            market=context["MarketID_Enacted"],
            size=order_param[0],
            side=order_param[1],
            trader=order_param[2],
            tforce=order_param[3],
            pegRef=order_param[4],
            pegOffset=order_param[5],
        )
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=order_param[2],
            size=order_param[0],
            side=order_param[1],
            status="Active",
            ordRef=oref,
            tforce=order_param[3],
            ordtype="Limit",
        )
        oref = ordersMod.Pegged_Order_Submit(context,
            market=context["MarketID_Enacted"],
            size=order_param[7],
            side=order_param[8],
            trader=order_param[9],
            tforce=order_param[10],
            pegRef=order_param[11],
            pegOffset=order_param[12],
        )
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=order_param[9],
            size=order_param[7],
            side=order_param[8],
            status="Active",
            ordRef=oref,
            tforce=order_param[10],
            ordtype="Limit",
        )
    ordersMod.Cancel_Order(context,trader=traders[-3])
    time.sleep(6)
    jsons = ordersMod.GetOrdersByParty(context,traders[-3])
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
            traders[0],
            "GTC",
            "bestOfferPrice",
            3000,
            "bestStaticOfferPrice",
            "Active",
        ],
        [
            20,
            "Buy",
            traders[1],
            "GTC",
            "bestBidPrice",
            -980,
            "bestStaticBidPrice",
            "Parked",
        ],
    ),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelCancelledPegged(
context,
    order_param,
):
    """
    Cancelled Active/Parked Pegged order is cancelled for the second time.
    """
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
            price=6000 - order_param[5],
            side="Sell",
            trader=context["traders"][2],
            tforce="GTC",
        )
        time.sleep(2)
        # ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"],
        #                         marketData=order_param[6]))
    # expectedPrice = int(ref) + order_param[5]
    oref = ordersMod.Pegged_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[0],
        side=order_param[1],
        trader=order_param[2],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=order_param[2],
        size=order_param[0],
        side=order_param[1],
        # price=expectedPrice,
        status=order_param[7],
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    time.sleep(2)
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=order_param[2], orderId=ordId)
    assert ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=order_param[2],
        size=order_param[0],
        status="Cancelled",
        remaining=order_param[0],
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=order_param[2], orderId=ordId)
    time.sleep(3)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Cancelled"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelPartyMarketNoOrders(
context
):
    """
    Party cancels all of the orders for the Market
    on which it doesn't have any orders.
    """

    ordersMod.Cancel_Order(context,market=context["MrktID_1_Enacted"], trader=traders[-1])
    time.sleep(4)
    morders = marketsTrading.GetOrdersByMarket(context["pytest.MrktID_1_Enacted"])
    pk = context["walletsPubKeys"][traders[-1]]
    for i in range(len(morders["orders"])):
        assert (
            not morders["orders"][i]["partyId"] == context["walletsPubKeys"][traders[-1]]
        ), (
            f"Not expected but "
            f"found order:"
            f"{morders['orders'][i]} "
            f"for party:"
            f" {pk}"
        )  # noqa E131

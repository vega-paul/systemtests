
import pytest
import time
from modules.walletMod import walletsMod
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from modules import *
from tests import conftest
from settings import *
from modules.utils import utils


traders = []
for n in range(5):
    traders.append(utils.stringRand(10))


@pytest.fixture(scope="module", autouse=True)
def setup_BuiltIn_Asset_AuctionMarkets(
context
):
    # tradersDict = {}
    # for trader in traders[:3]:
    #     pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
    #     tradersDict[trader] = pubKey
    # astsMod.DepositAsset(context,tDict=tradersDict, assetId="VOTE", amount=100)
    # context["AssetID_Enacted"] = governMod.NewAsset(context,traders[0], traders[1])
    # for trader in traders:
    #     if trader not in tradersDict:
    #         pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
    #         tradersDict[trader] = pubKey
    # astsMod.DepositAsset(context,tDict=tradersDict, assetId=context["AssetID_Enacted"], amount=100000000)
    # liqProvDict = dict()
    # liqProvDict["commitment"] = 16000000
    # liqProvDict["fee"] = "0.3"
    # liqProvDict["bshape"] = [
    #     [2, "bestBidPrice", -10],
    # ]
    # liqProvDict["shape"] = [
    #     [13, "bestOfferPrice", 10],
    # ]
    # auct_evtBusTypeList = [conftest.busEventTypeDict.get("Auction")["Val"]]
    # auct_ebus = utils.events_bus_sub(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=35
    # )
    # context["MarketID_Enacted"] = governMod.NewMarket(context,
    #     proposer=traders[0],
    #     voter=traders[2],
    #     assetId=context["AssetID_Enacted"],
    #     sgm=2.0,
    #     enactTimeOffset=20,
    #     state="Passed",
    #     liqProv=liqProvDict,
    #     horizon=[5, 10],
    #     probability=[0.95, 0.99],
    #     auctExt=[6, 8],
    # )
    # time.sleep(1)
    # oref = ordersMod.Limit_Order_Submit(context,
    #     market=context["MarketID_Enacted"],
    #     size=1,
    #     price=100000,
    #     side="Buy",
    #     trader=context["traders"][0],
    #     tforce="GFA",
    # )
    # assert (
    #     ordersMod.CheckOrderOnStream(context,
    #         market=context["MarketID_Enacted"],
    #         trader=context["traders"][0],
    #         size=1,
    #         price=100000,
    #         status="Active",
    #         ordRef=oref,
    #         tforce="GFA",
    #         ordtype="Limit",
    #     )
    #     is not None
    # )
    # ordersMod.Limit_Order_Submit(context,
    #     market=context["MarketID_Enacted"],
    #     size=1,
    #     side="Sell",
    #     price=100000,
    #     trader=context["traders"][1],
    #     tforce="GFA",
    # )
    # ordersMod.Limit_Order_Submit(context,
    #     market=context["MarketID_Enacted"],
    #     size=5,
    #     price=95000,
    #     side="Buy",
    #     trader=context["traders"][0],
    #     tforce="GTC",
    # )
    # ordersMod.Limit_Order_Submit(context,
    #     market=context["MarketID_Enacted"],
    #     size=5,
    #     price=107000,
    #     side="Sell",
    #     trader=context["traders"][1],
    #     tforce="GTC",
    # )
    # assert marketsTrading.EBusCheckAuctionEnd(auct_ebus, marketId=context["MarketID_Enacted"]) is True
    # marketsTrading.EndLiqMonAuct(context,context["MarketID_Enacted"], traders)
    # marketsTrading.CheckMarketData(marketId=context["MarketID_Enacted"], state="Continuous")
    return


def test_TriggerBreachNonPersistentOrder(
context
):
    """
    Both triggers have been hit and auction is extended.
    """

    oref = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Sell",
        price=99844,
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][1],
        size=1,
        price=99844,
        status="Active",
        ordRef=oref,
        tforce="GTC",
        ordtype="Limit",
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Buy",
        price=99844,
        trader=context["traders"][0],
        tforce="FOK",
    )
    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][1], orderId=ordId)
    time.sleep(4)
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get("Auction")["Val"],
        conftest.busEventTypeDict.get("Txfer")["Val"],
    ]
    auct_ebus = utils.events_bus_sub(
        grpc_stub_trd_data, auct_evtBusTypeList, tmout=15
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Sell",
        price=100291,
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Buy",
        price=100291,
        trader=context["traders"][0],
        tforce="GTC",
    )
    assert marketsTrading.WaitMarkPriceUpdate(context["MarketID_Enacted"], 100000) is True
    allevts = marketsTrading.EBusGetAllEvents(auct_ebus)
    a = [x for x in allevts if is_auction_event_for_enacted_market(context, x)]
    assert len(a) > 0
    assert marketsTrading.WaitMarkPriceUpdate(context["MarketID_Enacted"], 100291) is True
    txfrList = marketsTrading.GetTxfrBalListFromEBus(
        allevts, fromAcct=context["walletsPubKeys"][traders[0]]
    )
    assert (conftest.txferTypeDict.get("InfraPayFee")["Name"], 51) in txfrList
    txfrList = marketsTrading.GetTxfrBalListFromEBus(
        allevts, fromAcct=context["walletsPubKeys"][traders[1]]
    )
    assert (conftest.txferTypeDict.get("InfraPayFee")["Name"], 51) in txfrList
    txfrList = marketsTrading.GetTxfrBalListFromEBus(
        allevts, fromAcct=context["walletsPubKeys"][traders[0]]
    )
    assert (conftest.txferTypeDict.get("LiqPayFee")["Name"], 15044) in txfrList
    txfrList = marketsTrading.GetTxfrBalListFromEBus(
        allevts, fromAcct=context["walletsPubKeys"][traders[1]]
    )
    assert (conftest.txferTypeDict.get("LiqPayFee")["Name"], 15044) in txfrList


def is_auction_event_for_enacted_market(context, x):
    return (
            hasattr(x, "auction")
            and x.auction.market_id == context["MarketID_Enacted"]
            and x.auction.trigger == conftest.auctionTriggerDict.get("Price")["Val"]
    )



def test_NoAuctionOutOfBounds(
        context
):
    """
    Prices for submitted orders are out of bounds so
    no price monitoring auctions.
    """

    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Sell",
        price=100447,
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Buy",
        price=100447,
        trader=context["traders"][0],
        tforce="GTC",
    )
    assert marketsTrading.WaitMarkPriceUpdate(context["MarketID_Enacted"], 100447) is True
    marketsTrading.CheckMarketData(marketId=context["MarketID_Enacted"], state="Continuous")



def test_TriggerWithMarketOrder(
context
):
    """
    Auction is extended as the new trigger has been hit
    using Market Order where both triggers are breached.
    """
    marketsTrading.CheckMarketData(marketId=context["MarketID_Enacted"], state="Continuous")
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Sell",
        price=100150,
        trader=context["traders"][1],
        tforce="GTC",
    )
    ref = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Buy",
        price=100150,
        trader=context["traders"][0],
        tforce="GTC",
    )
    # ensure the orders are on stream, and are crossed
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=context["traders"][0],
            size=1,
            side="Buy",
            status="Filled",
            tforce="GTC",
            ordtype="Limit",
            ordRef=ref,
            first=False,
        )
        is not None
    )
    marketsTrading.CheckMarketData(marketId=context["MarketID_Enacted"], state="Continuous")
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=2,
        side="Buy",
        price=95000,
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Buy",
        price=100050,
        trader=context["traders"][0],
        tforce="GTC",
    )

    # triggered a price monitoring auction
    ref = ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=3,
        side="Sell",
        trader=context["traders"][1],
        tforce="FOK",
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=context["traders"][1],
            size=3,
            side="Sell",
            status="Stopped",
            tforce="FOK",
            ordtype="Market",
            ordRef=ref,
        )
        is not None
    )


@pytest.mark.skip(reason="replaced with integration test")
def test_TriggerWithLowerBounds(
        context
):
    """
    Auction is triggered
    using lower price monitoring bound.
    """
    marketsTrading.CheckMarketData(marketId=context["MarketID_Enacted"], state="Continuous")
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Sell",
        price=100150,
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Buy",
        price=100150,
        trader=context["traders"][0],
        tforce="GTC",
    )
    # this check made no sense -> we're triggering auction here
    # why would we expect to see a market in continuous trading mode?
    # CheckMarketData(marketId=context["MarketID_Enacted"], state="Continuous")
    assert marketsTrading.WaitMarkPriceUpdate(context["MarketID_Enacted"], 100150) is True
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Sell",
        price=100160,
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Buy",
        price=100160,
        trader=context["traders"][0],
        tforce="GTC",
    )
    # set up the event stream for auction events
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get("Auction")["Val"],
    ]
    auct_ebus = utils.events_bus_sub(grpc_stub_trd_data, auct_evtBusTypeList)
    assert marketsTrading.EBusCheckAuctionEnd(auct_ebus, marketId=context["MarketID_Enacted"]) is True

    # ensure the mark price is what we expect it to be
    assert marketsTrading.WaitMarkPriceUpdate(context["MarketID_Enacted"], 100160) is True
    # make sure we received an auction end event
    assert (
        marketsTrading.EBusCheckAuctionEnd(
            auct_ebus,
            marketId=context["MarketID_Enacted"],
        )
        is True
    )
    marketsTrading.CheckMarketData(marketId=context["MarketID_Enacted"], state="Continuous")


@pytest.mark.skip(reason="replaced with integration test")
def test_TriggerWithGTT(
        context
):
    """
    Auction is extended as the new trigger has been hit
    using GTT Order.
    """
    # these orders are a bit pointless...
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Sell",
        price=100150,
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Buy",
        price=100150,
        trader=context["traders"][0],
        tforce="GTC",
    )

    # set up the event stream for auction events
    auct_evtBusTypeList = [conftest.busEventTypeDict.get("Auction")["Val"]]
    auct_ebus = utils.events_bus_sub(
        grpc_stub_trd_data,
        auct_evtBusTypeList,
    )

    # GTT order out of price range
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=2,
        side="Sell",
        price=99770,
        trader=context["traders"][2],
        expireInSecs=6,
        tforce="GTT",
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        side="Sell",
        price=99000,
        trader=context["traders"][1],
        tforce="GTC",
    )
    # ensure a trade happens
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Buy",
        price=99950,
        trader=context["traders"][0],
        tforce="GTC",
    )
    # wait for auction to end at new price level, this will take ~15 sec
    assert marketsTrading.WaitMarkPriceUpdate(context["MarketID_Enacted"], 99475) is True
    # make sure we received an auction end event
    assert (
        marketsTrading.EBusCheckAuctionEnd(
            auct_ebus,
            marketId=context["MarketID_Enacted"],
        )
        is True
    )
    marketsTrading.CheckMarketData(marketId=context["MarketID_Enacted"], state="Continuous")


@pytest.mark.skip(reason="replaced with integration test")
def test_TriggerWithAmendOrder(
        context
):
    """
    Auction is triggered by amending an order's price.
    """
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=3,
        side="Sell",
        price=99840,
        trader=context["traders"][1],
        tforce="GTC",
    )
    oref = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        side="Buy",
        price=99600,
        trader=context["traders"][3],
        tforce="GTC",
    )
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["traders"][3],
        size=5,
        side="Buy",
        price=99600,
        status="Active",
        ordRef=oref,
        tforce="GTC",
        ordtype="Limit",
    )
    auct_evtBusTypeList = [
        conftest.busEventTypeDict.get("Auction")["Val"],
    ]
    auct_ebus = utils.events_bus_sub(grpc_stub_trd_data, auct_evtBusTypeList)
    ebus_ord = utils.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=17
    )
    ordersMod.Amend_Order(context,
        market=context["MarketID_Enacted"], trader=context["traders"][3], orderId=ordId, price=100100
    )
    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=context["traders"][3],
            size=5,
            side="Buy",
            price=100100,  # 99900
            status="Filled",
            ordRef=oref,
            tforce="GTC",
            ordtype="Limit",
            ebusOrdList=ordEvts,
        )
        is not None
    )

    # Auction will end in ~6s, new price is 99970
    assert marketsTrading.WaitMarkPriceUpdate(context["MarketID_Enacted"], 99970) is True

    assert marketsTrading.EBusCheckAuctionEnd(auct_ebus, marketId=context["MarketID_Enacted"]) is True


@pytest.mark.skip(reason="inconsistent behaviour, replaced with integration test")
@pytest.mark.parametrize(
    "order_param",
    (
        [
            35,
            "Buy",
            traders[3],
            "GTC",
            "bestBidPrice",
            -1000,
            "bestStaticBidPrice",
            35,
            "Sell",
            traders[2],
            "GTC",
            "bestOfferPrice",
            3000,
        ],
    ),
    indirect=True,
)

def test_TriggerCloseOut(
context, order_param
):
    """
    Auction is triggered and distressed trader needs to be closed out
    once the auction ends.
    """
    # 100000
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=800000
    )
    marketsTrading.CheckMarketData(marketId=context["MarketID_Enacted"], state="Continuous")

    evtBusTypeList = [
        conftest.busEventTypeDict.get("Auction")["Val"],
        conftest.busEventTypeDict.get("Order")["Val"],
    ]
    ebus = utils.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, tmout=20)
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=15,
        side="Sell",
        price=107500,
        trader=context["traders"][1],
        tforce="GTC",
    )
    # CheckMarketData(marketId=context["MarketID_Enacted"], state="MonitorAuction")
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=10,
        side="Buy",
        price=107100,
        trader=context["traders"][0],
        tforce="GTC",
    )

    expireAt = None

    allevts = marketsTrading.EBusGetAllEvents(ebus)
    # print(allevts)
    a = [
        x
        for x in allevts
        if hasattr(x, "auction")
           and x.auction.market_id == context["MarketID_Enacted"]
           and x.auction.trigger == conftest.auctionTriggerDict.get("Price")["Val"]
    ]
    assert len(a) > 0, "Price Mon auction not started..."
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Trade")["Val"],
        conftest.busEventTypeDict.get("Order")["Val"],
        conftest.busEventTypeDict.get("Txfer")["Val"],
    ]
    ebus_auct = utils.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=25
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=10,
        side="Buy",
        price=107300,
        trader=context["traders"][3],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=10,
        side="Sell",
        price=107100,  # 58000
        trader=context["traders"][1],
        tforce="GTC",
    )
    # CheckMarketData(marketId=context["MarketID_Enacted"], state="Continuous")
    ebus = utils.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Auction")["Val"]], tmout=20
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=50,
        side="Buy",
        price=107500,
        trader=ruser,
        tforce="GTC",
    )
    # CheckMarketData(marketId=context["MarketID_Enacted"], state="Continuous")
    # allevts = marketsTrading.EBusGetAllEvents(auct_ebus)
    # print(allevts)
    # a = [x for x in allevts if hasattr(x, "auction") and
    #      x.auction.market_id == context["MarketID_Enacted"]
    #      and x.auction.trigger == conftest.auctionTriggerDict.get(
    #     "Price")["Val"]]
    # assert len(a) > 0
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=70,
        side="Buy",
        price=106000,
        trader=context["traders"][3],
        tforce="GFA",
    )
    for i in range(1):
        ordersMod.Pegged_Order_Submit(context,
            market=context["MarketID_Enacted"],
            size=order_param[0],
            side=order_param[1],
            trader=ruser,
            tforce=order_param[3],
            pegRef=order_param[4],
            pegOffset=order_param[5],
            expireInSecs=expireAt,
        )
        ordersMod.Pegged_Order_Submit(context,
            market=context["MarketID_Enacted"],
            size=order_param[7],
            side=order_param[8],
            trader=ruser,
            tforce=order_param[10],
            pegRef=order_param[11],
            pegOffset=order_param[12],
            expireInSecs=expireAt,
        )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=80,
        side="Sell",
        price=105000,
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=81,
        side="Buy",
        price=106000,
        trader=context["traders"][3],
        tforce="GFA",
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=86,
        side="Buy",
        price=107000,
        trader=context["traders"][3],
        tforce="GTC",
    )
    ordersMod.Pegged_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=100,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
        pegRef="bestBidPrice",
        pegOffset=-5000,
        expireInSecs=expireAt,
    )
    ordersMod.Pegged_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=95,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
        pegRef="bestOfferPrice",
        pegOffset=1000,
        expireInSecs=expireAt,
    )

    assert marketsTrading.EBusCheckAuctionEnd(ebus, marketId=context["MarketID_Enacted"]) is True

    allevts = marketsTrading.EBusGetAllEvents(ebus_auct)
    # print(allevts)
    time.sleep(3)
    txfrList = marketsTrading.GetTxfrBalListFromEBus(allevts, fromAcct=context["walletsPubKeys"][ruser])

    assert (conftest.txferTypeDict.get("LiqPayFee")["Name"], 795000) in txfrList
    assert (conftest.txferTypeDict.get("InfraPayFee")["Name"], 2650) in txfrList
    assert (conftest.txferTypeDict.get("PayMakerFee")["Name"], 2350) in txfrList
    assert (
        marketsTrading.CheckTradesForParty(context,
            partyId=ruser, direction="buyer", nettradeType="CloseOutBad"
        )
        == 1
    )
    accountsMod.CheckTraderAcctBal(context,ruser, context["AssetID_Enacted"], "General", 0)
    accountsMod.CheckTraderAcctBal(context,ruser, context["AssetID_Enacted"], "Margin", 0)
    marketsTrading.CheckPositionsForParty(context,
        ruser, openVolume=0, unrealisedPNL=0, realisedPNL=0, averageEntryPrice=0
    )
    marketsTrading.AssertMarkPrice(context["MarketID_Enacted"], "106000")
    assert (
        marketsTrading.CheckTradesForParty(context,
            partyId=traders[3], direction="seller", nettradeType="CloseOutGood"
        )
        == 1
    )



def test_RemainPriceMonNoBestAsk(
        context
):
    """
    Remain in the Price Mon auction as no best Ask.
    """
    auct_evtBusTypeList = [conftest.busEventTypeDict.get("Auction")["Val"]]
    auct_ebus = utils.events_bus_sub(
        grpc_stub_trd_data,
        auct_evtBusTypeList,
    )
    marketsTrading.CheckMarketData(marketId=context["MarketID_Enacted"], state="Continuous")
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=25,
        price=107900,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTC",
    )
    # ensure we've entered auction
    marketsTrading.CheckMarketData(marketId=context["MarketID_Enacted"], state="MonitorAuction")
    # wait for the auction to get extended
    marketsTrading.EBusCheckAuctionExtension(auct_ebus, marketId=context["MarketID_Enacted"])
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        price=107800,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=25,
        price=107600,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
    )
    # wait for auction to end
    marketsTrading.EBusCheckAuctionEnd(auct_ebus, marketId=context["MarketID_Enacted"])

import calendar
import math
import random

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



traders = []
for n in range(5):
    traders.append(utils.stringRand(10))


@pytest.fixture(autouse=True)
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
    # astsMod.DepositAsset(context,tDict=tradersDict, assetId=context["AssetID_Enacted"], amount=50000000)
    # liqProvDict = dict()
    # liqProvDict["commitment"] = 390500
    # liqProvDict["fee"] = "0.3"
    # liqProvDict["bshape"] = [
    #     [2, "bestBidPrice", -1],
    # ]
    # liqProvDict["shape"] = [
    #     [13, "bestOfferPrice", 1],
    # ]
    # context["MarketID_Enacted"] = governMod.propose_new_market(context,
    #     proposer=traders[1],
    #     voter=traders[2],
    #     assetId=context["AssetID_Enacted"],
    #     sgm=2.0,
    #     enactTimeOffset=20,
    #     state="Passed",
    #     liqProv=liqProvDict,
    # )
    # ordersMod.EndAuctionPriceAndLiquidity(context,context["MarketID_Enacted"], traders)
    return

@pytest.mark.parametrize(
    "order_param",
    [
        (
            1,
            "Buy",
            traders[-1],
            "GTC",
            "bestBidPrice",
            -2000,
            "bestStaticBidPrice",
            1,
            "Sell",
            traders[-2],
            "GTC",
            "bestOfferPrice",
            1000,
            "bestStaticOfferPrice",
        ),
    ],
    indirect=True,
)

def test_TargetStake(
    order_param,
context
):
    """
    Checks that the correct target stake is shown in the
    market data.
    """
    for i in range(0, 5):
        oref, oid = ordersMod.Pegged_Order_Submit(context,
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
            ordRef=oref,
            tforce=order_param[3],
            ordtype="Limit",
        )
        ordersMod.Limit_Order_Submit(context,
            market=context["MarketID_Enacted"],
            size=order_param[0],
            price=1250 + (i * 10),
            side=order_param[1],
            trader=order_param[2],
            tforce=order_param[3],
        )
        oref, oid = ordersMod.Pegged_Order_Submit(context,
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
            ordRef=oref,
            tforce=order_param[10],
            ordtype="Limit",
        )
        ordersMod.Limit_Order_Submit(context,
            market=context["MarketID_Enacted"],
            size=order_param[7],
            price=950 + (i * 10),
            side=order_param[8],
            trader=order_param[9],
            tforce=order_param[10],
        )
        # time.sleep(4)
        # mdata = marketsTrading.GetMarketData(marketId=context["MarketID_Enacted"])
        # print(mdata)
    for i in range(0, 5):
        ordersMod.Limit_Order_Submit(context,
            market=context["MarketID_Enacted"],
            size=order_param[0],
            price=550 + (i * 10),
            side=order_param[1],
            trader=order_param[2],
            tforce=order_param[3],
        )
    evtBusTypeList = [
        conftest.busEventTypeDict.get("RiskFactor")["Val"],
        conftest.busEventTypeDict.get("MarketData")["Val"],
    ]
    ebus = utils.scan_events(
        grpc_stub_trd_data, evtBusTypeList, marketId=context["MarketID_Enacted"], tmout=20
    )
    for i in range(0, 10):
        ordersMod.Limit_Order_Submit(context,
            market=context["MarketID_Enacted"],
            size=order_param[7],
            price=450 + (i * 10),
            side=order_param[8],
            trader=order_param[9],
            tforce=order_param[10],
        )
    allEvents = marketsTrading.EBusGetAllEvents(ebus)
    marketsTrading.CalcAssertTargetStakeForMarket(
        validate=True, busEvents=allEvents, marketId=context["MarketID_Enacted"]
    )



def test_OpenAuctionLP(
context
):
    """
    Liquidity is provided during an Opening Auction only.
    LP orders are Deployed after Liq. Mon. Auction
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 200000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -50], [7, "midPrice", -50]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 50], [5, "midPrice", 50]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    # check marketValue proxy
    # ts = marketsTrading.CalcAssertTargetStakeForMarket(
    #     busEvents=allevts,
    #     marketId=newMarketId)
    # time.sleep(2)
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=49608540
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=191460
    )
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
        == "200000"
    )
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")



def test_TradeLPOrder(
context
):
    """
    LP orders are traded
    during Cont. trading with the Market orders.
    LP orders are refreshed.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Trade")["Val"],
        conftest.busEventTypeDict.get("LiqProvision")["Val"],
        conftest.busEventTypeDict.get("Txfer")["Val"],
    ]
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 37000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", -2],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", 2],
    ]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        #  horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8],
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    # EndAuctionBidAsk(newMarketId, traders)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict_init = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict_init.get("sells")
    assert "" not in lpdict_init.get("buys")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict_init.get("status")
    ordersMod.Market_Order_Submit(context,
        market=newMarketId, size=2, side="Sell", trader=context["traders"][2], tforce="FOK"
    )
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=20)
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1060,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1050,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    allevts = marketsTrading.EBusGetAllEvents(ebus)
    # print(allevts)
    txfrList = marketsTrading.GetTxfrBalListFromEBus(allevts, fromAcct=pubKey, toAcct=pubKey)
    # print(txfrList)
    lfeedistList = [(conftest.txferTypeDict.get("LiqDistFee")["Name"], 18)]
    txfrFList = [x in txfrList for x in lfeedistList]
    assert any(
        txfrFList
    ), f"No liq fee distrib txfer of 41 for {pubKey}, Txfers: {txfrList}"
    # time.sleep(2)
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
        == "37000"
    )
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert len(lpdict.get("buys")) == 1
    assert len(lpdict.get("sells")) == 1
    # ordersMod.CheckLPOrders(lpd=lpdict_init, status='Cancelled')
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")



def test_OpenAuctLPGFA(
context
):
    """
    Liquidity is provided during an Opening Auction only.
    GFA orders are also provided by the LP.
    GFA orders do not count towards LP obligations.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 200000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5], [7, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [5, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId, size=5, price=1800, side="Sell", trader=ruser, tforce="GFA"
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=5,
        price=980,
        side="Buy",
        trader=context["traders"][1],
        tforce="GFA",
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders)
    # ebus = utils.scan_events(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=10)
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=5,
        price=1250,
        side="Sell",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId, size=5, price=1150, side="Buy", trader=ruser, tforce="GTC"
    )
    # allevts = marketsTrading.EBusGetAllEvents(ebus)
    time.sleep(2)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    # print(allevts)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert len(lpdict.get("buys")) == 2
    assert len(lpdict.get("sells")) == 2
    # check marketValue proxy
    # ts = marketsTrading.CalcAssertTargetStakeForMarket(
    #     busEvents=allevts,
    #     marketId=newMarketId)
    # txfrList = marketsTrading.GetTxfrBalListFromEBus(
    #     allevts,
    #     fromAcct=pubKey,
    #     toAcct=pubKey)
    # lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 22)
    #                 ]
    # txfrFList = [x in txfrList for x in lfeedistList]
    # assert any(txfrFList), f"No liq fee distrib txfer of 22 for {pubKey}"
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=49675187
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=124813
    )
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
        == "200000"
    )



def test_OpenAuctLPPegged(
context
):
    """
    Liquidity is provided during an Opening Auction.
    Buy Pegged order is also provided by the LP during
    Open Auction which contributes to the party's LP.
    No Buy Pegged orders are deployed.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 200000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -50], [7, "midPrice", -50]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 50], [5, "midPrice", 50]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.Pegged_Order_Submit(context,
        market=newMarketId,
        size=1000,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        pegRef="bestBidPrice",
        pegOffset=-50,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    # allevts = marketsTrading.EBusGetAllEvents(ebus)
    # print(allevts)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    # check marketValue proxy
    # ts = marketsTrading.CalcAssertTargetStakeForMarket(
    #     busEvents=allevts,
    #     marketId=newMarketId)
    # txfrList = marketsTrading.GetTxfrBalListFromEBus(
    #     allevts,
    #     fromAcct=pubKey,
    #     toAcct=pubKey)
    # lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 630)]
    # txfrFList = [x in txfrList for x in lfeedistList]
    # assert any(txfrFList)
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=49172208
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=627792
    )
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
        == "200000"
    )
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/3365")

def test_ReplenishLPExpirePeggedGTT(
context
):
    """
    Liquidity is provided during an Opening Auction.
    Pegged GTT order is also provided by the LP during
    Order expires before the Open Auction ends so
    it doesn't contributes to the party's LP.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 200000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5], [7, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [5, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    print(newMarketId)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict_init = marketsTrading.GetLPResponseData(lp)
    ordersMod.Pegged_Order_Submit(context,
        market=newMarketId,
        size=50,
        side="Buy",
        trader=ruser,
        tforce="GTT",
        pegRef="bestBidPrice",
        pegOffset=-40,
        expireInSecs=6,
    )
    # allevts = marketsTrading.EBusGetAllEvents(ebus)
    # print(allevts)
    time.sleep(8)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=49642470
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=157530
    )
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
        == "200000"
    )
    ordersMod.CheckLPOrders(lpd=lpdict_init, status="Active")



def test_ContLPPegged(
context
):
    """
    Liquidity is provided during an Opening Auction.
    Pegged order is also provided by the LP
    during Cont. trading and that order counts
    towards the party's LP.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    # ebus = utils.scan_events(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=35)

    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 200000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -3]]
    # [7, 'midPrice', -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5]]
    # [5, 'midPrice', 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    # lpdict_init = marketsTrading.GetLPResponseData(lp)
    ordersMod.Pegged_Order_Submit(context,
        market=newMarketId,
        size=50,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        pegRef="bestBidPrice",
        pegOffset=-10,
    )
    # allevts = marketsTrading.EBusGetAllEvents(ebus)
    # print(allevts)
    time.sleep(5)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=49621870
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=178130
    )
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
        == "200000"
    )
    # ordersMod.CheckLPOrders(lpd=lpdict_init, status='Active', sides='buys')
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")



def test_LPOpenAuctThenCont(
context
):
    """
    Provides Liquidity in both OpenAuction and Cont. trading.
    Liquidity provided in Cont. trading replaces the liq.
    from Opening Auction.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 44000
    liqProvDict["fee"] = "0.04"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -50]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 50]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    time.sleep(3)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict_init = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict_init.get("sells")
    assert "" not in lpdict_init.get("buys")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict_init.get("status")
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=5,
        price=10000,
        side="Sell",
        trader=context["traders"][2],
        tforce="GFN",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=5,
        price=9000,
        side="Buy",
        trader=context["traders"][1],
        tforce="GFN",
    )
    bshape = [[10, "bestBidPrice", -20]]
    sshape = [[5, "bestOfferPrice", 30]]
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=50000,
        fee="0.01",
        buyshape=bshape,
        sellshape=sshape,
    )
    time.sleep(3)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    time.sleep(3)
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"]) == "50000"
    ordersMod.CheckLPOrders(lpd=lpdict_init, status="Cancelled", sides="buys")
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")


# to finish once 3282 fixed
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3282")

def test_CloseOutLPFromLPOrders(
context
):
    """
    LP party gets closed out as the LP orders get traded
    and party's position is distressed.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=6000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    ruser_1 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
    )
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 6000
    liqProvDict["fee"] = "0.02"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -2]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    bshape = [[7, "bestBidPrice", -2]]
    sshape = [[3, "bestOfferPrice", 5]]
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_1,
        commitment=600000,
        fee="0.05",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders)
    # EndAuctionBidAsk(newMarketId, traders)
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1000,
        side="Sell",
        trader=context["traders"][2],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=900,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
    )
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=55,
        side="Buy",
        price=1100,
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=55,
        price=850,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get("Cancelled")["Name"] in lpdict.get("status")
    # CheckPositionsForParty(ruser, openVolume=0, unrealisedPNL=0,
    #                        realisedPNL=-30195, averageEntryPrice=0)
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"]) == "0"
    assert accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID_Enacted"]) == "0"
    assert accountsMod.GetPartyAccountBal(context, ruser, "Margin", context["AssetID_Enacted"]) == "0"



def test_FailAmendCancelLPCont(
context
):
    """
    LP Orders cannot be amended so attempt to amend them fails
    during Cont. trading.
    """
    liqProvDict = dict()
    liqProvDict["provider"] = traders[2]
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=traders[2],
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=traders[2], marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.Amend_Order(context,
        market=newMarketId,
        trader=context["traders"][2],
        orderId=lpdict.get("sells")[0],
        sizeDelta=20,
        price=3000,
        timeInForce="Unspecified",
    )
    time.sleep(3)
    response = ordersMod.Get_Order_ById(lpdict.get("sells")[0])
    assert response["timeInForce"] == conftest.tifDict.get("GTC")["Name"]
    ordersMod.Cancel_Order(context,market=newMarketId, trader=context["traders"][2], orderId=lpdict.get("sells")[0])
    time.sleep(3)
    response = ordersMod.Get_Order_ById(lpdict.get("sells")[0])
    assert response["status"] == conftest.statusDict.get("Active")["Name"]



def test_ZeroCommitment(
context
):
    """
    Provides Liquidity Provision shapes but zero commitment.
    LP Submission is Rejected
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 0
    liqProvDict["fee"] = "0.02"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5]]
    governMod.FailPreparepropose_new_market(
        context,
        proposer=ruser,
        assetId=context["AssetID_Enacted"],
        errmsg="proposal commitment amount is 0 or missing",
        liqProv=liqProvDict,
    )



def test_CeaseLPOpenAuction(
context
):
    """
    Stops providing initial liquidity when sending
    additional liquidity with zero commitment during
    an Opening Auction.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=5000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -50], [2, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=0,
        fee=None,
        buyshape=None,
        sellshape=None,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get("Cancelled")["Name"] in lpdict.get("status")
    time.sleep(3)
    assert accountsMod.GetPartyAccountBal(context, ruser, "Margin", context["AssetID_Enacted"]) == "0"
    assert accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID_Enacted"]) == "5000000"
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"]) == "0"
    assert conftest.liqProvisionDict.get("Cancelled")["Name"] in lpdict.get("status")



def test_CeaseLPBellowTargetStake(
context
):
    """
    Party tries to stops providing LP, but the
    request is Rejected as it is below the target
    stake threshold.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    print(pubKey)
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=5000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    marketsTrading.EndLiqMonAuct(context,newMarketId, traders)
    ordersMod.ProvideLiquidity(
        marketId=newMarketId, trader=ruser, commitment=0, buyshape=None, sellshape=None
    )

    # allevts = marketsTrading.EBusGetAllEvents(auct_ebus)
    # print(allevts)
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=4954612
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=19388
    )
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"]) == "26000"
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")



def test_CeaseLPAboveTargetStake(
context
):
    """
    Party tries to stops providing LP, the
    request is Accepted as it is above the target
    stake threshold.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=500000
    )
    ruser_1 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=90000000
    )
    astsMod.DepositAsset(context,partyId=ruser_1, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser_1
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser_1,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    bshape = [[2, "bestBidPrice", -15], [8, "midPrice", -25]]
    sshape = [[15, "bestOfferPrice", 45], [19, "midPrice", 65]]
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=15000,
        fee="0.02",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="41000")
    ordersMod.ProvideLiquidity(
        marketId=newMarketId, trader=ruser, commitment=0, buyshape=None, sellshape=None
    )

    # allevts = marketsTrading.EBusGetAllEvents(auct_ebus)
    # print(allevts)
    time.sleep(5)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    jsons = ordersMod.GetOrdersByParty(context, ruser)
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert (
                jsons["orders"][i]["status"] == conftest.statusDict.get("Cancelled")["Name"]
        )
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="26000")
    assert accountsMod.GetPartyAccountBal(context, ruser, "Margin", context["AssetID_Enacted"]) == "0"
    assert int(accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID_Enacted"])) == 500000
    assert conftest.liqProvisionDict.get("Cancelled")["Name"] in lpdict.get("status")
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"]) == "0"



def test_DecreaseCommitSuffFunds(
context
):
    """
    Decrease the commitment from initial liquidity when sending
    additional liquidity with smaller commitment amount.
    Party has sufficient funds for the margin.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=90000000
    )
    ruser_1 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=90000000
    )
    astsMod.DepositAsset(context,partyId=ruser_1, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser_1
    liqProvDict["commitment"] = 27000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser_1,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    bshape = [[2, "bestBidPrice", -15], [8, "midPrice", -25]]
    sshape = [[15, "bestOfferPrice", 4], [19, "midPrice", 5]]
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=15000,
        fee="0.02",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="42000")
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict_init = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict_init, status="Active")
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=10000,
        fee="0.03",
        buyshape=bshape,
        sellshape=sshape,
    )

    # allevts = marketsTrading.EBusGetAllEvents(auct_ebus)
    # print(allevts)
    time.sleep(5)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict_init, status="Cancelled")
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    # WaitUpdatePartyAccountBal(party=ruser, accType='General',
    #                           assetId=context["AssetID_Enacted"],
    #                           expbal=89981518)
    # WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
    #                           assetId=context["AssetID_Enacted"],
    #                           expbal=19388)
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"]) == "10000"
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="37000")



def test_DecreaseCommitInSuffFunds(
context
):
    """
    Decrease the commitment from initial liquidity when sending
    additional liquidity with smaller commitment amount.
    Party has insufficient funds for the margin.
    LP Submission is Rejected, but the initial LP
    is preserved.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000
    )
    ruser_1 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=90000000
    )
    astsMod.DepositAsset(context,partyId=ruser_1, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser_1
    liqProvDict["commitment"] = 27000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser_1,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    bshape = [[2, "bestBidPrice", -15], [8, "midPrice", -25]]
    sshape = [[15, "bestOfferPrice", 4], [19, "midPrice", 5]]
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=15000,
        fee="0.02",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="42000")
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"]) == "15000"
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict_init = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict_init, status="Active")
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=90000,
        fee="0.01",
        buyshape=bshape,
        sellshape=sshape,
    )

    # allevts = marketsTrading.EBusGetAllEvents(auct_ebus)
    # # # print(allevts)
    time.sleep(5)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=74094
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=10906
    )
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"]) == "15000"
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="42000")



def test_IncreaseValidCommit(
context
):
    """
    Increase the commitment from initial liquidity when sending
    additional liquidity with larger commitment amount.
    New LP submission is Accepted and Active.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=90000000
    )
    ruser_1 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=90000000
    )
    astsMod.DepositAsset(context,partyId=ruser_1, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser_1
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser_1,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    bshape = [[2, "bestBidPrice", -15], [8, "midPrice", -25]]
    sshape = [[15, "bestOfferPrice", 45], [19, "midPrice", 65]]
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=15000,
        fee="0.02",
        buyshape=bshape,
        sellshape=sshape,
        ref="lp1",
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="41000")
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict_init = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict_init, status="Active")
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=25500,
        fee="0.03",
        buyshape=bshape,
        sellshape=sshape,
        ref="lp2",
    )

    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Bond", assetId=context["AssetID_Enacted"], expbal=25500
    )
    # WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
    #                           assetId=context["AssetID_Enacted"],
    #                           expbal=21812)
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")

    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"]) == "25500"
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="51500")
    ordersMod.CheckLPOrders(lpd=lpdict_init, status="Cancelled")



def test_IncreaseInvalidCommitRejected(
context
):
    """
    Try to increase the commitment from initial liquidity when sending
    additional liquidity with greater commitment amount,
    but not sufficient funds in Gen. account.
    LP Submission is Rejected.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=90000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5], [7, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    bshape = [[20, "bestBidPrice", -15], [80, "midPrice", -2005]]
    sshape = [[80, "bestOfferPrice", 45], [20, "midPrice", 65]]
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=90000000,
        fee="0.01",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=89743365
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=106635
    )
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"]) == "150000"
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")



def test_OverCommitment(
context
):
    """
    Provides Liquidity Provision shapes but commitment is
    greater than the General account balance.
    LP Submission is Rejected
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 110000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        state="Rejected",
        liqProv=liqProvDict,
    )
    assert (
        governMod.CheckFinalProposalState(context,
            ref=None,
            propId=newMarketId,
            state="Rejected",
            rejectReason="FailMarketInit",
        )
        is not None
    )



def test_NegativeFee(context):
    """
    LP Submission with the negative fees
    LP Submission is Rejected
    """

    liqProvDict = dict()
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "-0.05"
    liqProvDict["bshape"] = [[82, "bestBidPrice", -5], [82, "midPrice", -5]]
    liqProvDict["shape"] = [[73, "bestOfferPrice", 5], [53, "midPrice", 5]]
    governMod.FailPreparepropose_new_market(context,
        proposer=traders[0],
        assetId=context["AssetID_Enacted"],
        errmsg="invalid liquidity provision fee",
        liqProv=liqProvDict,
    )



def test_ZeroFee(
        context
):
    """
    LP Submission with the zero fees
    LP Submission is Accepted
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    # auct_ebus = utils.scan_events(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=20)

    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "0"
    liqProvDict["bshape"] = [[82, "bestBidPrice", -5], [82, "midPrice", -5]]
    liqProvDict["shape"] = [[73, "bestOfferPrice", 5], [53, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    time.sleep(5)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=49739729
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=110271
    )
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"]) == "150000"



def test_GtThanMaxFee(context):
    """
    LP Submission with the fee bid that is greater
    than the network parameter max liquidity fee
    LP Submission is Rejected
    """

    liqProvDict = dict()
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "0.5"
    liqProvDict["bshape"] = [[82, "bestBidPrice", -5], [82, "midPrice", -5]]
    liqProvDict["shape"] = [[73, "bestOfferPrice", 5], [53, "midPrice", 5]]
    governMod.FailPreparepropose_new_market(context,
        proposer=traders[0],
        assetId=context["AssetID_Enacted"],
        errmsg="invalid liquidity provision fee",
        liqProv=liqProvDict,
    )



def test_MultiTraderLPSameFees(
        context
):
    """
    Two traders provide valid liquidity for the same market
    during an Opening Auction.
    Both LP Submissions are Active.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    ruser_1 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    # auct_ebus = utils.scan_events(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=20)

    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 200000
    liqProvDict["fee"] = "0.02"
    liqProvDict["bshape"] = [[10, "bestBidPrice", -10], [13, "midPrice", -15]]
    liqProvDict["shape"] = [[10, "bestOfferPrice", 20], [13, "midPrice", 10]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    bshape = [[10, "bestBidPrice", -10], [13, "midPrice", -15]]
    sshape = [[10, "bestOfferPrice", 20], [13, "bestOfferPrice", 10]]
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_1,
        commitment=200000,
        fee="0.02",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    # print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    time.sleep(5)
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"]) == "200000"
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser_1, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert accountsMod.GetPartyAccountBal(context, ruser_1, "Bond", context["AssetID_Enacted"]) == "200000"
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="400000")
    # check for equitylikeshare and averageEntry
    # allevts = marketsTrading.EBusGetAllEvents(auct_ebus)
    # # print(allevts)
    # check Gen bal fees distribution



def test_MultiTraderLPDiffFees(
        context
):
    """
    Three traders provide liquidity for the same market
    during an Opening Auction. They all supply
    different fees.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    ruser_1 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    ruser_2 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_2, good_pass)
    context["pubkeys"][ruser_2] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_2, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    # auct_ebus = utils.scan_events(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=30)

    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 80000
    liqProvDict["fee"] = "0.05"
    liqProvDict["bshape"] = [[10, "bestBidPrice", -5], [13, "midPrice", -5]]
    liqProvDict["shape"] = [[10, "bestOfferPrice", 5], [13, "midPrice", 10]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    bshape = [[10, "bestBidPrice", -10], [13, "midPrice", -15]]
    sshape = [[10, "bestOfferPrice", 20], [13, "bestOfferPrice", 10]]
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_1,
        commitment=80000,
        fee="0.04",
        buyshape=bshape,
        sellshape=sshape,
    )
    bshape = [[10, "bestBidPrice", -10], [13, "midPrice", -15]]
    sshape = [[10, "bestOfferPrice", 20], [13, "bestOfferPrice", 10]]
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_2,
        commitment=90000,
        fee="0.07",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    # allevts = marketsTrading.EBusGetAllEvents(auct_ebus)
    time.sleep(5)
    # print(allevts)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"]) == "80000"
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser_1, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert accountsMod.GetPartyAccountBal(context, ruser_1, "Bond", context["AssetID_Enacted"]) == "80000"
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser_2, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert accountsMod.GetPartyAccountBal(context, ruser_2, "Bond", context["AssetID_Enacted"]) == "90000"



def test_InvalidShape(context):
    """
    LP Submission with the invalid buy/sell shapes
    LP Submission is Rejected
    """
    liqProvDict = dict()
    liqProvDict["provider"] = traders[2]
    liqProvDict["commitment"] = 10000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", 5], [5, "bestBidPrice", 15]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", -5], [25, "bestOfferPrice", -15]]
    governMod.FailPreparepropose_new_market(context,
        proposer=traders[2],
        assetId=context["AssetID_Enacted"],
        errmsg="order in buy side shape offset must be",
        liqProv=liqProvDict,
    )



def test_LargeShapesProportions(
        context
):
    """
    Provides Liquidity Provision with large shapes and proportions.
    LP Submission is accepted.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=5000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 30000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [
        [7, "bestBidPrice", -5],
        [7, "midPrice", -3],
        [867, "midPrice", -4],
        [153, "midPrice", -2],
        [83, "bestBidPrice", -2],
        [45, "bestBidPrice", -9],
        [55, "bestBidPrice", -7],
        [35, "midPrice", -11],
    ]
    liqProvDict["shape"] = [
        [3, "bestOfferPrice", 5],
        [13, "midPrice", 7],
        [952, "bestOfferPrice", 8],
        [911, "midPrice", 9],
        [413, "bestOfferPrice", 5],
        [4113, "midPrice", 3],
    ]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders)
    ordersMod.EndAuctionBidAsk(context,newMarketId, traders, bestBid=1000, bestAsk=1100)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    time.sleep(3)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")



def test_OverMaxShapesAllowed(context):
    """
    Provides Liquidity Provision with shapes that
    are greater than 10, which is max allowed as
    per network parameter.
    LP Submission is Rejected.
    """
    liqProvDict = dict()
    liqProvDict["commitment"] = 30000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [
        [7, "bestBidPrice", -5],
        [7, "midPrice", -3],
        [867, "midPrice", -4],
        [153, "midPrice", -2],
        [83, "bestBidPrice", -2],
        [45, "bestBidPrice", -9],
        [55, "bestBidPrice", -7],
        [35, "midPrice", -11],
        [25, "bestBidPrice", -9],
        [23, "bestBidPrice", -8],
        [24, "bestBidPrice", -6],
    ]
    liqProvDict["shape"] = [
        [3, "bestOfferPrice", 5],
        [13, "midPrice", 7],
        [952, "bestOfferPrice", 8],
        [911, "midPrice", 9],
        [413, "bestOfferPrice", 5],
        [4113, "midPrice", 3],
    ]
    governMod.FailPreparepropose_new_market(context,
        proposer=traders[2],
        assetId=context["AssetID_Enacted"],
        errmsg="shape size exceed max",
        liqProv=liqProvDict,
    )
    # newMarketId = governMod.propose_new_market(context,
    #     proposer=ruser, voter=traders[2],
    #     assetId=context["AssetID_Enacted"], sgm=20.0,
    #     enactTimeOffset=20, state='Passed',
    #     liqProv=liqProvDict)
    # EndAuctionPriceAndLiquidity(newMarketId, traders)
    #
    # lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    # print(lp)
    # lpdict = marketsTrading.GetLPResponseData(lp)
    # assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
    #        lpdict.get('status')



def test_MidPriceOnlyShape(
        context
):
    """
    Provides Liquidity Provision where shapes are
    only referencing midPrice
    LP Submission is Accepted.
    """
    liqProvDict = dict()
    liqProvDict["provider"] = traders[2]
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[20, "midPrice", -500]]
    liqProvDict["shape"] = [[35, "midPrice", 500]]
    newMarketId = governMod.propose_new_market(context,
        proposer=traders[2],
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders)
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=100,
        price=5000,
        side="Sell",
        trader=context["traders"][2],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=100,
        price=3500,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    time.sleep(5)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=traders[2], marketId=newMarketId)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")



def test_ZeroProportion(context):
    """
    Provides Liquidity Provision shapes but proportion
    for one of the shape is 0.
    LP Submission is Rejected
    """
    liqProvDict = dict()
    liqProvDict["commitment"] = 10000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[1, "bestBidPrice", -5]]
    liqProvDict["shape"] = [[0, "bestOfferPrice", 5]]
    governMod.FailPreparepropose_new_market(context,
        proposer=traders[2],
        assetId=context["AssetID_Enacted"],
        errmsg="order in shape without a proportion",
        liqProv=liqProvDict,
    )
    # newMarketId = governMod.propose_new_market(context,
    #     proposer=traders[2], voter=traders[2],
    #     assetId=context["AssetID_Enacted"], sgm=20.0,
    #     enactTimeOffset=20, state='Passed',
    #     liqProv=liqProvDict)
    # EndAuctionPriceAndLiquidity(newMarketId, traders)
    #
    # lp = marketsTrading.GetLiqProvOrders(context,partyId=traders[2], marketId=newMarketId)
    # print(lp)
    # lpdict = marketsTrading.GetLPResponseData(lp)
    # assert conftest.liqProvisionDict.get('Rejected')['Name'] in \
    #        lpdict.get('status')



def test_WithdrawGenAccTradeLps(
        context
):
    """
    Provides Liquidity Provision but withdraws
    all the funds from the Gen. acc.
    LP Submission is accepted.
    LP orders are being traded
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=10000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -50], [7, "midPrice", -50]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 50], [5, "midPrice", 50]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=30,
        state="Passed",
        liqProv=liqProvDict,
    )
    accbal = int(
        accountsMod.GetPartyAccountBal(
            trader=ruser, accType="General", asset=context["AssetID_Enacted"]
        )
    )
    if accbal:
        accs = conftest.acc_sub(
            "!",
            context["pubkeys"][ruser],
            context["AssetID_Enacted"],
            "General"
        )
        astsMod.WithdrawAsset(context, trader=ruser, assetId=context["AssetID_Enacted"], amount=accbal)
        assert (
           accountsMod.GetSubStreamAcc(accs, context["AssetID_Enacted"], "General", 0) is True
        ), "General acc bal for asset: {} not set to 0".format(context["AssetID_Enacted"])
    else:
        assert False, f"No Gen. acc bal for: {pubKey}"
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, duration=25, openBook=True)

    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2720,
        price=9500,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2720,
        price=9500,
        side="Sell",
        trader=context["traders"][0],
        tforce="GTC",
    )
    time.sleep(2)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    # allevts = marketsTrading.EBusGetAllEvents(auct_ebus)
    # # print(allevts)
    assert conftest.liqProvisionDict.get("Cancelled")["Name"] in lpdict.get("status")



def test_InsufficientCommitment(
        context
):
    """
    LP Submission where trader has 0 funds in the General acc.
    LP Submission is Rejected
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1)
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 100000
    liqProvDict["fee"] = "0.05"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=ruser,
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Rejected",
        liqProv=liqProvDict,
    )
    assert (
        governMod.CheckFinalProposalState(context,
            ref=None,
            propId=newMarketId,
            state="Rejected",
            rejectReason="FailMarketInit",
        )
        is not None
    )



def test_NoBuyShape(context):
    """
    Provides Liquidity Provision without the Buy shape
    LP Submission is Rejected.
    """
    liqProvDict = dict()
    liqProvDict["provider"] = traders[2]
    liqProvDict["commitment"] = 10000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[]]
    liqProvDict["shape"] = [[10, "bestOfferPrice", 500]]
    governMod.FailPreparepropose_new_market(context,
        proposer=traders[2],
        assetId=context["AssetID_Enacted"],
        errmsg="empty SIDE_BUY shape",
        liqProv=liqProvDict,
    )



def test_NoSellShape(context):
    """
    Provides Liquidity Provision without the Sell shape
    LP Submission is Rejected.
    """
    liqProvDict = dict()
    liqProvDict["provider"] = traders[2]
    liqProvDict["commitment"] = 10000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -500]]
    liqProvDict["shape"] = [[]]
    governMod.FailPreparepropose_new_market(context,
        proposer=traders[2],
        assetId=context["AssetID_Enacted"],
        errmsg="empty SIDE_SELL shape",
        liqProv=liqProvDict,
    )



def test_TradeReplenishLP(
        context
):
    """
    LP orders are traded
    during Cont. trading with the Market orders.
    LP orders are constantly being replenished.
    """
    ruser_1 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=140000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 135000
    liqProvDict["fee"] = "0.000001"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", -2],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", 2],
    ]
    # ebus = utils.scan_events(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=35)
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_1,
        commitment=200000,
        fee="0.000001",
        buyshape=liqProvDict["bshape"],
        sellshape=liqProvDict["shape"],
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    # allevts = marketsTrading.EBusGetAllEvents(ebus)
    # print(allevts)
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
        == "21247"
    )
    for i in range(25):
        ordersMod.Market_Order_Submit(context,
            market=newMarketId, size=2, side="Sell", trader=context["traders"][2], tforce="FOK"
        )
        ordersMod.Limit_Order_Submit(context,
            market=newMarketId,
            size=1,
            price=1060,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )
        ordersMod.Limit_Order_Submit(context,
            market=newMarketId,
            size=1,
            price=1050,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
        time.sleep(2)
        marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")

    # assert accountsMod.GetPartyAccountBal(
    #     ruser, 'Bond', context["AssetID_Enacted"],
    #     marketId=newMarketId) == '37000'
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    print(lp)
    # lpdict = marketsTrading.GetLPResponseData(lp)
    # print(lpdict)
    # assert '' not in lpdict.get('sells')
    # assert conftest.liqProvisionDict.get('Active')['Name'] in \
    #        lpdict.get('status')
    # assert '' not in lpdict.get('buys')
    # assert len(lpdict.get('buys')) == 1
    # assert len(lpdict.get('sells')) == 1
    # ordersMod.CheckLPOrders(lpd=lpdict, status='Active')



def test_LPValidThenInvalid(
        context
):
    """
    Provides Liquidity Provision which is Accepted.
    Trader resubmits LP which gets Rejected.
    Initial submission is still Active.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    bshape = [[10, "bestBidPrice", 10], [13, "midPrice", -15]]
    sshape = [[10, "bestOfferPrice", -20], [13, "bestOfferPrice", 10]]
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=200000,
        fee="0.01",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders)
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1900,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1500,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    time.sleep(4)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    print(lp)
    # check LP is still active, commitment etc.

    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=788199
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=61801
    )
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"]) == "150000"
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")



def test_CloseOutLPWithLimitTrades(
        context
):
    """
    Trader has been closed out shortly after
    providing Liquidity during Cont.Trading.
    by placing Limit Orders.
    """
    ruser_1 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=500000
    )
    ruser_2 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_2, good_pass)
    context["pubkeys"][ruser_2] = pubKey
    print(pubKey)
    astsMod.DepositAsset(context,
        partyId=ruser_2, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=28600
    )
    astsMod.DepositAsset(context,partyId=ruser_2, pubKey=pubKey, assetId="VOTE", amount=1000)
    ruser_3 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_3, good_pass)
    context["pubkeys"][ruser_3] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_3, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
    )
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Account")["Val"],
        conftest.busEventTypeDict.get("Trade")["Val"],
        conftest.busEventTypeDict.get("LiqProvision")["Val"],
        conftest.busEventTypeDict.get("Txfer")["Val"],
    ]
    liqProvDict = dict()
    liqProvDict["provider"] = ruser_2
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5]]
    liqProvDict["shape"] = [[2, "bestOfferPrice", 5]]
    marketId = governMod.propose_new_market(context,
        proposer=ruser_2,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,marketId, traders)
    ordersMod.EndAuctionBidAsk(context,marketId, traders)
    time.sleep(15)
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=25)
    marketsTrading.CheckMarketData(marketId=marketId, state="Continuous")
    ordersMod.Limit_Order_Submit(context,
        market=marketId, size=10, price=5000, side="Sell", trader=ruser_3, tforce="GTC"
    )
    ordersMod.Limit_Order_Submit(context,
        market=marketId, size=7, price=4500, side="Sell", trader=ruser_2, tforce="GTC"
    )
    ordersMod.Limit_Order_Submit(context,
        market=marketId, size=28, price=4500, side="Buy", trader=ruser_1, tforce="GTC"
    )

    time.sleep(5)
    assert (
        marketsTrading.CheckTradesForParty(context,
            partyId=ruser_3, direction="buyer", nettradeType="CloseOutGood"
        )
        == 1
    )
    assert (
        marketsTrading.CheckTradesForParty(context,
            partyId=ruser_2, direction="seller", nettradeType="CloseOutBad"
        )
        == 1
    )
    marketsTrading.CheckNetworkOrder(context,partyId=ruser_2, side="Buy")
    marketsTrading.CheckPositionsForParty(context,
        ruser_2, openVolume=0, unrealisedPNL=0, realisedPNL=-28726, averageEntryPrice=0
    )
    # CheckMarketAcctBal(marketId=marketId,
    #                    acctype='Insurance',
    #                    asset=context["AssetID_Enacted"],
    #                    balance='28201')
    marketsTrading.AssertLastTrade(
        context, marketId=marketId, price="5000", buyer=ruser_2, seller="network", size="7"
    )
    allEvents = marketsTrading.EBusGetAllEvents(ebus)
    # print(allEvents)
    txfrList = marketsTrading.GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=context["pubkeys"][ruser_2],
        toAcct=context["pubkeys"][ruser_2],
    )
    assert (conftest.txferTypeDict.get("Confiscated")["Name"], 28201) in txfrList
    accountsMod.CheckTraderAcctBal(context,ruser_2, context["AssetID_Enacted"], "General", 0)
    accountsMod.CheckTraderAcctBal(context,ruser_2, context["AssetID_Enacted"], "Bond", 0)
    accountsMod.CheckTraderAcctBal(context,ruser_2, context["AssetID_Enacted"], "Margin", 0)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser_2, marketId=marketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get("Cancelled")["Name"] in lpdict.get("status")
    astsMod.DepositAsset(context,
        partyId=ruser_2,
        pubKey=context["pubkeys"][ruser_2],
        assetId=context["AssetID_Enacted"],
        amount=90000000,
    )
    bshape = [[10, "bestBidPrice", -10], [13, "midPrice", -15]]
    sshape = [[10, "bestOfferPrice", 20], [13, "midPrice", 10]]
    ordersMod.ProvideLiquidity(
        marketId=marketId,
        trader=ruser_2,
        commitment=1000,
        fee="0.01",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.Limit_Order_Submit(context,
        market=marketId, size=4, price=1200, side="Sell", trader=ruser_3, tforce="GTC"
    )

    accbal = int(
        accountsMod.GetPartyAccountBal(context, ruser_2, "Bond", context["AssetID_Enacted"], marketId=marketId)
    )
    i = 0
    while accbal != 1000:
        time.sleep(1)
        i += 1
        accbal = int(
            accountsMod.GetPartyAccountBal(
                ruser_2, "Bond", context["AssetID_Enacted"], marketId=marketId
            )
        )
        if i > 15:
            assert False, f"Bond acc bal: {accbal}, Exp: 1000"
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser_2, marketId=marketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")



def test_CancelAllOrdersMarketLiqMon(
        context
):
    """
    Provides Liquidity during Opening Auction.
    During Liq Mon trader cancels all
    of the orders for the market.
    """

    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=90000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict_init = marketsTrading.GetLPResponseData(lp)
    ordersMod.Cancel_Order(context,market=newMarketId, trader=ruser)
    ordersMod.EndAuctionBidAsk(context,newMarketId, traders, bestBid=1050, bestAsk=1060)
    time.sleep(3)
    ordersMod.CheckLPOrders(lpd=lpdict_init, status="Active")
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=89771235
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=78765
    )
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"]) == "150000"
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="150000")



def test_CancelAllOrdersPartyCont(
        context
):
    """
    Provides Liquidity during Opening Auction.
    During Cont. trading trader cancels all
    of the orders for the party. LP orders
    cannot be cancelled and are Active.
    """

    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=90000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders)
    ordersMod.EndAuctionBidAsk(context,newMarketId, traders, bestBid=1050, bestAsk=1060)
    ordersMod.Cancel_Order(context,trader=ruser)
    time.sleep(6)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=89771235
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=78765
    )
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"]) == "150000"
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="150000")
    # jsons = GetOrdersByParty(ruser)
    # print(jsons)



def test_RepriceLPOrders(
        context
):
    """
    Liquidity orders are repriced when reference price
    changes.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    # EndAuctionBidAsk(newMarketId, traders, bestBid=1050, bestAsk=1060)
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=200,
        price=1400,
        side="Sell",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=200,
        price=1300,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
    )
    time.sleep(2)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    time.sleep(5)
    order = ordersMod.Get_Order_ById(lpdict.get("sells")[0])
    print(order)
    ordersMod.Verify_Order(context,
        order,
        marketId=newMarketId,
        partyId=ruser,
        price="1205",
        tif="GTC",
        status="Active",
        side="Sell",
        kind="Limit",
    )
    time.sleep(3)
    order = ordersMod.Get_Order_ById(lpdict.get("sells")[1])
    print(order)
    ordersMod.Verify_Order(context,
        order,
        marketId=newMarketId,
        partyId=ruser,
        price="1055",
        tif="GTC",
        status="Active",
        side="Sell",
        kind="Limit",
    )
    order = ordersMod.Get_Order_ById(lpdict.get("buys")[0])
    print(order)
    ordersMod.Verify_Order(context,
        order,
        marketId=newMarketId,
        partyId=ruser,
        price="895",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )
    order = ordersMod.Get_Order_ById(lpdict.get("buys")[1])
    print(order)
    ordersMod.Verify_Order(context,
        order,
        marketId=newMarketId,
        partyId=ruser,
        price="1045",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )



def test_WashTradeTradeLP(
        context
):
    """
    Liquidity orders are not Traded as it
    will create a Wash Trade.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=95500000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    # Limit_Order_Submit(market=newMarketId,
    #                    size=100,
    #                    price=800,
    #                    side='Sell',
    #                    trader=context["traders"][0],
    #                    tforce='GTC',
    #                    )
    oref, oid = ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1300,
        price=9500,
        side="Buy",
        trader=ruser,
        tforce="GTC",
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=newMarketId,
            trader=ruser,
            ordRef=oref,
            size=1300,
            price=9500,
            side="Buy",
            status="Stopped",
            reason="SelfTrading",
            tforce="GTC",
            ordtype="Limit",
        )
        is not None
    )



def test_MarginCheckFailLPAfterUncross(
        context
):
    """
    Liquidity orders fail margin check after uncrossing.
    All of the LP orders should be Rejected or Cancelled.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=550
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    ruser_2 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_2, good_pass)
    context["pubkeys"][ruser_2] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_2,
        pubKey=context["pubkeys"][ruser_2],
        assetId=context["AssetID_Enacted"],
        amount=90000000,
    )
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 150
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[52, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    bshape = [[10, "bestBidPrice", -10], [13, "midPrice", -15]]
    sshape = [[10, "bestOfferPrice", 20], [13, "midPrice", 10]]
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_2,
        commitment=30000,
        fee="0.01",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders)
    marketsTrading.EndLiqMonAuct(context,newMarketId, traders)
    # check LP orders not Stopped/Cancelled
    time.sleep(5)
    jsons = ordersMod.GetOrdersByParty(context, ruser)
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert (
                jsons["orders"][i]["status"] == conftest.statusDict.get("Rejected")["Name"]
                or jsons["orders"][i]["status"]
                == conftest.statusDict.get("Cancelled")["Name"]
        )



def test_CloseOutWithLPOrder(
        context
):
    """
    Distressed trader has been closed out.
    Network order is created via one of the
    LP orders.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    print(pubKey)
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=5000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 36000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", -5],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", 5],
    ]

    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders)
    ordersMod.EndAuctionBidAsk(context,newMarketId, traders, bestBid=1000, bestAsk=1100)
    time.sleep(3)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    print(lp)
    ruser_1 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=2178
    )
    # ebus = utils.scan_events(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=5)

    oref = ordersMod.Market_Order_Submit(context,
        market=newMarketId, size=2, side="Sell", trader=ruser_1, tforce="FOK"
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=newMarketId,
            trader=ruser_1,
            size=2,
            status="Filled",
            ordRef=oref,
            tforce="FOK",
            ordtype="Market",
        )
        is not None
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=600,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=700,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    time.sleep(4)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    # print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert accountsMod.GetPartyAccountBal(context, ruser_1, "General", context["AssetID_Enacted"]) == "0"
    assert accountsMod.GetPartyAccountBal(context, ruser_1, "Margin", context["AssetID_Enacted"]) == "0"
    # allEvents = marketsTrading.EBusGetAllEvents(ebus)
    # print(allEvents)



def test_InvalidAssetLP(
        context
):
    """
    Liquidity is provided by the party who doesn't
    have valid asset for the market.
    """
    assetId = governMod.NewAsset(context,traders[0], traders[1])
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId=assetId, amount=50000)
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)

    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 11000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -50], [7, "midPrice", -50]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 50], [5, "midPrice", 50]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Rejected",
        liqProv=liqProvDict,
    )
    assert (
        governMod.CheckFinalProposalState(context,
            ref=None,
            propId=newMarketId,
            state="Rejected",
            rejectReason="FailMarketInit",
        )
        is not None
    )



def test_OnlyMidPriceProbTrad(
        context
):
    """
    Liquidity is provided during an Opening Auction
    and Price Monitoring Auct.
    Only shapes where midPrice is ref have prob
    of trading.
    LP submission is Active and Pegged midPrice orders created.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 200000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -100], [7, "midPrice", -2]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 100], [5, "midPrice", 2]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
        horizon=[5, 10],
        probability=[0.95, 0.99],
        auctExt=[6, 8],
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders)
    ordersMod.EndAuctionBidAsk(context,newMarketId, traders, bestBid=975, bestAsk=1000)
    time.sleep(4)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    print(lpdict)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=23496815
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=26303185
    )
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
        == "200000"
    )
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert len([x for x in lpdict.get("buys") if x != ""]) == 2
    assert len([x for x in lpdict.get("sells") if x != ""]) == 2



def test_FullProbTradingShape(
        context
):
    """
    Liquidity is provided during an Opening Auction
    and Price Monitoring Auct.
    Both shapes have full prob. of trading
    4 LP orders will be created.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 200000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -1], [7, "midPrice", -2]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 1], [5, "midPrice", 2]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
        horizon=[5, 10],
        probability=[0.95, 0.99],
        auctExt=[6, 8],
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    time.sleep(2)
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2,
        price=1300,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2,
        price=800,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1050,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1060,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    # EBusGetAllEvents(ebus)
    time.sleep(20)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
        == "200000"
    )
    # assert accountsMod.GetPartyAccountBal(
    #     ruser, 'General', context["AssetID_Enacted"]) == '45348028'
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=45348028
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=4451994
    )
    assert len(lpdict.get("buys")) == 2
    assert len(lpdict.get("sells")) == 2



def test_NoTxferFeeToInactiveLP(
        context
):
    """
    Liquidity is provided during an Opening Auction
    and Price Monitoring Auct.
    Only Sell shapes have full prob. of trading
    No LP orders will be deployed and there is
    no txfer of liq. fee for the LP party.
    Once party submits valid shape the liq.
    fee is distributed to the LP party.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Auction")["Val"],
        # conftest.busEventTypeDict.get('Account')['Val'],
        conftest.busEventTypeDict.get("Order")["Val"],
        # conftest.busEventTypeDict.get('TxError')['Val'],
        # conftest.busEventTypeDict.get('MarketData')['Val'],
        conftest.busEventTypeDict.get("LiqProvision")["Val"],
        conftest.busEventTypeDict.get("Txfer")["Val"],
    ]
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=55)

    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 200000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -100], [7, "midPrice", -200]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 1], [5, "midPrice", 2]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
        horizon=[5, 10],
        probability=[0.95, 0.99],
        auctExt=[6, 8],
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    time.sleep(2)
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2,
        price=1300,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2,
        price=800,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1050,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1060,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    allEvts = marketsTrading.EBusGetAllEvents(ebus)
    # print(allEvts)
    txfrList = marketsTrading.GetTxfrBalListFromEBus(allEvts, toAcct=pubKey)
    lfeedistList = [(conftest.txferTypeDict.get("LiqDistFee")["Name"], 22)]
    if len(txfrList) > 0:
        txfrFList = [x in txfrList for x in lfeedistList]
        assert (
            False in txfrFList
        ), f"Liq Fee Distrib txfer of 22 for inactive: {pubKey} "
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Pending")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
        == "200000"
    )
    assert accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID_Enacted"]) == "49800000"
    assert accountsMod.GetPartyAccountBal(context, ruser, "Margin", context["AssetID_Enacted"]) == "0"
    bshape = [
        [10, "bestBidPrice", -5],
    ]
    sshape = [
        [10, "bestOfferPrice", 5],
    ]
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=10)
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=200000,
        fee="0.01",
        buyshape=bshape,
        sellshape=sshape,
    )
    allEvts = marketsTrading.EBusGetAllEvents(ebus)
    # print(allEvts)
    txfrList = marketsTrading.GetTxfrBalListFromEBus(allEvts, toAcct=pubKey)
    lfeedistList = [(conftest.txferTypeDict.get("LiqDistFee")["Name"], 22)]
    txfrFList = [x in txfrList for x in lfeedistList]
    assert any(txfrFList), f"No Liq Fee Distrib of 22 for: {pubKey}"
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")



def test_MultiMarketOneLP(
        context
):
    """
    Party submits LP on two markets.
    Both LP Submissions are Active.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    # auct_ebus = utils.scan_events(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=20)

    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 200000
    liqProvDict["fee"] = "0.02"
    liqProvDict["bshape"] = [[10, "bestBidPrice", -10], [13, "midPrice", -15]]
    liqProvDict["shape"] = [[10, "bestOfferPrice", 20], [13, "midPrice", 10]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    liqProvDict["commitment"] = 400000
    newMarketId_1 = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId_1, traders, openBook=True)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    time.sleep(5)
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
        == "200000"
    )
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="200000")
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId_1)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    time.sleep(5)
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert (
        accountsMod.GetPartyAccountBal(
            ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId_1
        )
        == "400000"
    )
    marketsTrading.CheckMarketData(marketId=newMarketId_1, sstake="400000")



def test_DeclinedMarket(
        context
):
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 200000
    liqProvDict["fee"] = "0.02"
    liqProvDict["bshape"] = [[10, "bestBidPrice", -10], [13, "midPrice", -15]]
    liqProvDict["shape"] = [[10, "bestOfferPrice", 20], [13, "midPrice", 10]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[1],
        voteVal="N",
        assetId=context["AssetID_Enacted"],
        state="Declined",
        liqProv=liqProvDict,
    )
    # allevts = marketsTrading.EBusGetAllEvents(ebus)
    # print(allevts)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get("Stopped")["Name"] in lpdict.get("status")
    accbal = int(
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
    )
    i = 0
    while accbal != 0:
        time.sleep(1)
        i += 1
        accbal = int(
            accountsMod.GetPartyAccountBal(
                ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId
            )
        )
        if i > 15:
            assert False, f"Bond acc bal: {accbal}, Exp: 0"
    assert accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID_Enacted"]) == "50000000"


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3337")

def test_BondSlashParty(
        context
):
    """
    Party provides liquidity for the market
    during an Opening Auction. Party suffers
    bond slashing as it's unable to meet the
    margin requirements.
    """
    evtBusTypeList = [conftest.busEventTypeDict.get("Txfer")["Val"]]
    parties = []
    for m in range(2):
        parties.append(utils.stringRand(10))
    tradersDict = {}
    for trader in parties:
        if trader not in tradersDict:
            pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
            tradersDict[trader] = pubKey
    astsMod.DepositAsset(context,tDict=tradersDict, assetId=context["AssetID_Enacted"], amount=50000000)
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    print(pubKey)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=88000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["commitment"] = 1000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", -5],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", 5],
    ]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        horizon=[5, 10],
        probability=[0.95, 0.99],
        auctExt=[6, 8],
        liqProv=liqProvDict,
    )

    bshp = [[2, "bestBidPrice", -3]]
    sshp = [[13, "bestOfferPrice", 6]]
    fees = ["0.01", "0.02", "0.03", "0"]
    commitments = [10000, 100000, 40000, 50000]
    for party in parties[1:]:
        c = random.choice(commitments)
        f = random.choice(fees)
        ordersMod.ProvideLiquidity(
            marketId=newMarketId,
            trader=party,
            commitment=c,
            fee=f,
            buyshape=bshp,
            sellshape=sshp,
            ref=party,
        )
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=25)
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    time.sleep(2)
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2,
        price=1300,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2,
        price=800,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1050,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1060,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    # for i in range(2):
    #     ordersMod.Limit_Order_Submit(context,market=newMarketId,
    #                        size=5,
    #                        price=5050 + i,
    #                        side='Buy',
    #                        trader=ruser,
    #                        tforce='GTC',
    #                        )
    time.sleep(2)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    for i in range(10):
        ordersMod.Limit_Order_Submit(context,
            market=newMarketId,
            size=10,
            price=5045 + i,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
        ordersMod.Limit_Order_Submit(context,
            market=newMarketId,
            size=10,
            price=5060 - i,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )

    # astsMod.DepositAsset(context,partyId=ruser,
    #              pubKey=pubKey,
    #              assetId=context["AssetID_Enacted"],
    #              amount=9000000)
    allevts = marketsTrading.EBusGetAllEvents(ebus)
    txfrList = marketsTrading.GetTxfrBalListFromEBus(allevts, fromAcct=pubKey)
    lfeedistList = [(conftest.txferTypeDict.get("BondSlashing")["Name"], 22)]
    # to confirm amount once bond slashing fixed
    if txfrList:
        print(txfrList)
        txfrFList = [x in txfrList for x in lfeedistList]
        assert any(txfrFList), f"No BondSlashing of 22 for: {pubKey}"
    else:
        assert False, f"No txfers for: {pubKey}"
    # print(allevts)
    # print(pubKey)


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3337")

def test_MultiPartyBondSlash(
        context
):
    """
    Bond Accounts slashed after orders fail Margin check.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Trade")["Val"],
        # conftest.busEventTypeDict.get('Auction')['Val'],
        # conftest.busEventTypeDict.get(
        #     'LiqProvision')['Val'],
        conftest.busEventTypeDict.get("Txfer")["Val"],
    ]
    parties = []
    for m in range(5):
        parties.append(utils.stringRand(10))
    tradersDict = {}
    for trader in parties:
        if trader not in tradersDict:
            pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
            tradersDict[trader] = pubKey
    astsMod.DepositAsset(context,tDict=tradersDict, assetId=context["AssetID_Enacted"], amount=170000)
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=108000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["commitment"] = 1000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", -5],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", 5],
    ]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        horizon=[5, 10],
        probability=[0.95, 0.99],
        auctExt=[6, 8],
        liqProv=liqProvDict,
    )

    bshp = [[2, "bestBidPrice", -3], [7, "midPrice", -2]]
    sshp = [[13, "bestOfferPrice", 5], [5, "midPrice", 5]]
    fees = ["0.01", "0.02", "0.03", "0"]
    commitments = [10000, 20000, 30000, 40000]
    i = 0
    for party in parties[1:]:
        # c = random.choice(commitments)
        # f = random.choice(fees)
        ordersMod.ProvideLiquidity(
            marketId=newMarketId,
            trader=party,
            commitment=commitments[i],
            fee=fees[i],
            buyshape=bshp,
            sellshape=sshp,
            ref=party,
        )
        i += 1
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    time.sleep(2)
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2,
        price=1300,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2,
        price=800,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1050,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1060,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    time.sleep(2)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=20)
    for i in range(5):
        ordersMod.Limit_Order_Submit(context,
            market=newMarketId,
            size=10,
            price=5045 + i,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
        ordersMod.Limit_Order_Submit(context,
            market=newMarketId,
            size=10,
            price=5060 - i,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )
        ordersMod.Pegged_Order_Submit(context,
            market=newMarketId,
            size=2,
            side="Buy",
            trader=parties[0],
            tforce="GTC",
            pegRef="bestBidPrice",
            pegOffset=-3,
        )
        ordersMod.Pegged_Order_Submit(context,
            market=newMarketId,
            size=3,
            side="Sell",
            trader=parties[1],
            tforce="GTC",
            pegRef="bestOfferPrice",
            pegOffset=1,
        )
        ordersMod.Pegged_Order_Submit(context,
            market=newMarketId,
            size=4,
            side="Buy",
            trader=parties[2],
            tforce="GTC",
            pegRef="midPrice",
            pegOffset=-2,
        )
        # Cancel_Order(market=newMarketId,
        #              trader=parties[2])
    # ordersMod.ProvideLiquidity(marketId=newMarketId, trader=ruser,
    #                  commitment=1500,
    #                  fee='0.02',
    #                  buyshape=bshp,
    #                  sellshape=sshp, ref=ruser)
    # Limit_Order_Submit(market=newMarketId,
    #                    size=3,
    #                    price=1055,
    #                    side='Buy',
    #                    trader=context["traders"][0],
    #                    tforce='GTC',
    #                    )
    # Limit_Order_Submit(market=newMarketId,
    #                    size=3,
    #                    price=1054,
    #                    side='Sell',
    #                    trader=context["traders"][1],
    #                    tforce='GTC',
    #                    )
    allevts = marketsTrading.EBusGetAllEvents(ebus)
    print(allevts)
    # add checks on bond slashing

    # txfrList = marketsTrading.GetTxfrBalListFromEBus(
    #     allevts,
    #     fromAcct=pubKey)
    # assert ((conftest.txferTypeDict.get('BondLow')['Name'],
    #          1500) in txfrList)
    # # print(allevts)
    # lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    # print(lp)
    # lpdict = marketsTrading.GetLPResponseData(lp)
    # assert '' not in lpdict.get('sells')
    # assert conftest.liqProvisionDict.get('Active')['Name'] in \
    #        lpdict.get('status')
    # assert '' not in lpdict.get('buys')
    # ebus = utils.scan_events(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=25)
    # ordersMod.ProvideLiquidity(marketId=newMarketId, trader=ruser,
    #                  commitment=0,
    #                  fee='0.00000000001',
    #                  buyshape=bshp,
    #                  sellshape=sshp, ref=ruser)
    # Limit_Order_Submit(market=newMarketId,
    #                    size=4,
    #                    price=1056,
    #                    side='Buy',
    #                    trader=context["traders"][0],
    #                    tforce='GTC',
    #                    )
    # Limit_Order_Submit(market=newMarketId,
    #                    size=4,
    #                    price=1053,
    #                    side='Sell',
    #                    trader=context["traders"][1],
    #                    tforce='GTC',
    #                    )
    # allevts = marketsTrading.EBusGetAllEvents(ebus)
    # txfrList = marketsTrading.GetTxfrBalListFromEBus(
    #     allevts,
    #     fromAcct=pubKey)
    # assert ((conftest.txferTypeDict.get('BondHigh')['Name'],
    #          1500) in txfrList)



def test_CeaseCommitKeepPegged(
        context
):
    """
    Liquidity is provided during an Opening Auction.
    Pegged order are also provided by the same party.
    Commitment is ceased. Pegged orders remain on
    the book and the LP submission is Active.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=10000)
    ruser_1 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=90000000
    )
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 100000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", -3],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", 5],
    ]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        horizon=[5, 10],
        probability=[0.95, 0.99],
        auctExt=[6, 8],
        liqProv=liqProvDict,
    )
    ordersMod.Pegged_Order_Submit(context,
        market=newMarketId,
        size=1604,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        pegRef="bestBidPrice",
        pegOffset=-3,
    )
    ordersMod.Pegged_Order_Submit(context,
        market=newMarketId,
        size=14676,
        side="Sell",
        trader=ruser,
        tforce="GTC",
        pegRef="bestOfferPrice",
        pegOffset=5,
    )
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_1,
        commitment=250000,
        fee="0.001",
        buyshape=liqProvDict["bshape"],
        sellshape=liqProvDict["shape"],
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    time.sleep(2)
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2,
        price=1300,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2,
        price=800,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1050,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1060,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.EndAuctionBidAsk(context,newMarketId, traders)
    # Cancel_Order(trader=ruser)
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=0,
        fee="0.001",
        buyshape=None,
        sellshape=None,
    )
    time.sleep(15)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    # allevts = marketsTrading.EBusGetAllEvents(ebus)
    # print(allevts)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Cancelled")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
        == "0"
    )

    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=31326910
    )
    # WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
    #                           assetId=context["AssetID_Enacted"],
    #                           expbal=18673092)


@pytest.mark.parametrize("order_param", ("Amend", "Cancel"), indirect=True)

def test_AmendCancelPeggedDeployLP(
        context, order_param
):
    """
    Liquidity is provided during an Opening Auction.
    Pegged order are also provided by the same party.
    Pegged orders sizes are then amended/cancelled. LP orders are
    created to replenish the amended size.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 200000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -3], [5, "bestBidPrice", -4]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [16, "bestOfferPrice", 6]]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        horizon=[5, 10],
        probability=[0.95, 0.99],
        auctExt=[6, 8],
        liqProv=liqProvDict,
    )
    ord_ref, ord_id = ordersMod.Pegged_Order_Submit(context,
        market=newMarketId,
        size=1620,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        pegRef="bestBidPrice",
        pegOffset=-3,
    )
    ord_id = ordersMod.CheckOrderOnStream(context,
        market=newMarketId,
        trader=ruser,
        size=1620,
        side="Buy",
        status="Parked",
        ordRef=ord_ref,
        tforce="GTC",
        ordtype="Limit",
    )
    ord_ref, ord_id = ordersMod.Pegged_Order_Submit(context,
        market=newMarketId,
        size=14676,
        side="Sell",
        trader=ruser,
        tforce="GTC",
        pegRef="bestOfferPrice",
        pegOffset=5,
    )
    ord_id_1 = ordersMod.CheckOrderOnStream(context,
        market=newMarketId,
        trader=ruser,
        size=14676,
        side="Sell",
        status="Parked",
        ordRef=ord_ref,
        tforce="GTC",
        ordtype="Limit",
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    time.sleep(2)
    # ebus = utils.scan_events(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=35)
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2,
        price=1300,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2,
        price=800,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1050,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1060,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    time.sleep(20)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    if order_param == "Amend":
        ordersMod.Amend_Order(context,market=newMarketId, trader=ruser, orderId=ord_id, sizeDelta=-30)
        ordersMod.Amend_Order(context,market=newMarketId, trader=ruser, orderId=ord_id_1, sizeDelta=-30)
    elif order_param == "Cancel":
        ordersMod.Cancel_Order(context,market=newMarketId, trader=ruser, orderId=ord_id)
        ordersMod.Cancel_Order(context,market=newMarketId, trader=ruser, orderId=ord_id_1)
    else:
        assert False, f"Invalid param: {order_param}"
    time.sleep(5)
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
        == "200000"
    )
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")



def test_MarketOrderFromLP(
        context
):
    """
    Liquidity is provided during an Opening Auction.
    LP party also submits market order which does not
    contribute to the LP obligations.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Trade")["Val"],
        conftest.busEventTypeDict.get("Txfer")["Val"],
    ]

    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", -2],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", 2],
    ]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        horizon=[5, 10],
        probability=[0.95, 0.99],
        auctExt=[6, 8],
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2,
        price=1300,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2,
        price=800,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1050,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1060,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    time.sleep(20)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=10)
    ordersMod.Market_Order_Submit(context,
        market=newMarketId, size=1, side="Buy", trader=ruser, tforce="FOK"
    )
    allevts = marketsTrading.EBusGetAllEvents(ebus)
    txfrList = marketsTrading.GetTxfrBalListFromEBus(allevts, fromAcct=pubKey, toAcct=pubKey)
    lfeedistList = [(conftest.txferTypeDict.get("LiqDistFee")["Name"], 11)]
    txfrFList = [x in txfrList for x in lfeedistList]
    assert any(txfrFList), f"No Liq. Fee Txfer of 11 for: {pubKey}"
    lp = marketsTrading.GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")



def test_LPFeeFactorFromMany(
        context
):
    """
    Three traders provide liquidity for the same market
    during an Opening Auction. They all supply
    different fees.Fee that meets the target stake is used
    for trading. As the targetStake moves LP is unable
    to withdraw stake that would fall below the target stake.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    ruser_1 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    ruser_2 = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_2, good_pass)
    context["pubkeys"][ruser_2] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_2, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 20000
    liqProvDict["fee"] = "0.05"
    liqProvDict["bshape"] = [
        [10, "bestBidPrice", -5],
    ]
    liqProvDict["shape"] = [
        [10, "bestOfferPrice", 5],
    ]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    bshape = [
        [10, "bestBidPrice", -10],
    ]
    sshape = [
        [10, "bestOfferPrice", 20],
    ]
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_1,
        commitment=20000,
        fee="0.04",
        buyshape=bshape,
        sellshape=sshape,
    )
    bshape = [
        [10, "bestBidPrice", -10],
    ]
    sshape = [
        [10, "bestOfferPrice", 20],
    ]
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_2,
        commitment=15000,
        fee="0.3",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    (Mfee, Lfee, Ifee) = marketsTrading.GetFeeFactorForMarket(newMarketId)
    assert Lfee == 0.05, "Expected Liq. fee. factor of 0.3"
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Trade")["Val"],
        conftest.busEventTypeDict.get("Txfer")["Val"],
    ]
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=7)
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=5,
        price=1050,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=5,
        price=1040,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ord_id = ordersMod.CheckOrderOnStream(context,
        market=newMarketId,
        trader=context["traders"][1],
        size=5,
        price=1040,
        status="Filled",
        ordRef=ord_ref,
        tforce="GTC",
        ordtype="Limit",
    )
    allEvents = marketsTrading.EBusGetAllEvents(ebus)
    assert marketsTrading.FindTradeInEventBus(
        context,
        allEvents,
        sOrdId=ord_id,
        buyer=traders[0],
        seller=traders[1],
        price=1050,
        size=5,
        sliqFee=263,
    )
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=7)
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=5,
        price=1070,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=5,
        price=1060,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ord_id_1 = ordersMod.CheckOrderOnStream(context,
        market=newMarketId,
        trader=context["traders"][1],
        size=5,
        price=1060,
        status="Filled",
        ordRef=ord_ref,
        tforce="GTC",
        ordtype="Limit",
    )
    allEvents = marketsTrading.EBusGetAllEvents(ebus)
    assert marketsTrading.FindTradeInEventBus(
        context,
        allEvents,
        sOrdId=ord_id_1,
        buyer=traders[0],
        seller=traders[1],
        price=1070,
        size=5,
        sliqFee=1605,
    )
    # time.sleep(5)
    # print(allEvents)
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=1000,
        fee="0.15",
        buyshape=bshape,
        sellshape=sshape,
    )
    time.sleep(3)
    (Mfee, Lfee, Ifee) = marketsTrading.GetFeeFactorForMarket(newMarketId)
    assert Lfee == 0.3, "Expected Liq. fee. factor of 0.3"
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="55000")
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_2,
        commitment=50000,
        fee="0.20",
        buyshape=bshape,
        sellshape=sshape,
    )
    time.sleep(3)
    (Mfee, Lfee, Ifee) = marketsTrading.GetFeeFactorForMarket(newMarketId)
    assert Lfee == 0.2, "Expected Liq. fee. factor of 0.2"
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="90000")
    lpPartyList = marketsTrading.GetMarketData(newMarketId, "liqProviderParties")
    assert len(lpPartyList) == 3, f"Expected 3 LP parties for market:{newMarketId}"


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3317")

def test_LowCollateralLP(
        context
):
    """
    Two parties have provided LP.
    One party has a very low collateral.
    When trading occurs party is unable to meet the
    margin requirements.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1200
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 700
    liqProvDict["fee"] = "0.000005"
    liqProvDict["bshape"] = [
        [10, "bestBidPrice", -5],
    ]
    liqProvDict["shape"] = [
        [10, "bestOfferPrice", 5],
    ]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    ruser_1 = utils.stringRand(10)
    pubKey_1  = walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["pubkeys"][ruser_1] = pubKey_1
    astsMod.DepositAsset(context,
        partyId=ruser_1,
        pubKey=pubKey_1,
        assetId=context["AssetID_Enacted"],
        amount=90000000,
    )
    bshp = [[2, "bestBidPrice", -3]]
    sshp = [[13, "bestOfferPrice", 6]]
    ordersMod.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_1,
        commitment=100000,
        fee="0.000001",
        buyshape=bshp,
        sellshape=sshp,
        ref=ruser_1,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    # (Mfee, Lfee, Ifee) = marketsTrading.GetFeeFactorForMarket(
    #     newMarketId)
    # mdata = marketsTrading.GetMarketData(marketId=newMarketId)
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="100700")
    # evtBusTypeList = [
    #     conftest.busEventTypeDict.get('Trade')['Val'],
    #     conftest.busEventTypeDict.get('Txfer')['Val']]
    # ebus = utils.scan_events(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=15)
    for i in range(25):
        ordersMod.Limit_Order_Submit(context,
            market=newMarketId,
            size=5,
            price=880 + i,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
        ordersMod.Limit_Order_Submit(context,
            market=newMarketId,
            size=6,
            price=870 + i,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )
    # allEvents = marketsTrading.EBusGetAllEvents(ebus)
    # print(allEvents)
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
        == "700"
    )



def test_DeployMultiPartyLP(
        context
):
    """
    Deploys 1000 LPs.
    """
    parties = []
    for m in range(1000):
        parties.append(utils.stringRand(10))
    tradersDict = {}
    for trader in parties:
        if trader not in tradersDict:
            pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
            tradersDict[trader] = pubKey
    astsMod.DepositAsset(context,
        tDict=tradersDict, assetId=context["AssetID_Enacted"], amount=50000000
    )  # 50000000
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=900000
    )
    astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["commitment"] = 1000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", -5],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", 5],
    ]
    newMarketId = governMod.propose_new_market(context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        horizon=[5, 10],
        probability=[0.95, 0.99],
        auctExt=[6, 8],
        liqProv=liqProvDict,
    )

    bshp = [[2, "bestBidPrice", -3], [7, "midPrice", -2]]
    sshp = [[13, "bestOfferPrice", 5], [5, "midPrice", 5]]
    fees = ["0.01", "0.02", "0.03", "0"]
    commitments = [10000, 20000, 30000, 40000]
    i = 0
    for party in parties[1:]:
        c = random.choice(commitments)
        f = random.choice(fees)
        ordersMod.ProvideLiquidity(
            marketId=newMarketId,
            trader=party,
            commitment=c,
            fee=f,
            buyshape=bshp,
            sellshape=sshp,
            ref=party,
        )
        i += 1
    ordersMod.EndAuctionPriceAndLiquidity(context,newMarketId, traders, openBook=True)
    time.sleep(2)
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2,
        price=1300,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=2,
        price=800,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1050,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=newMarketId,
        size=1,
        price=1060,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    time.sleep(15)
    # CheckMarketData(marketId=newMarketId, state='Continuous')
    lpPartyList = marketsTrading.GetMarketData(newMarketId, "liqProviderParties")
    assert lpPartyList != [], f"No LP party for market: {newMarketId}"
    assert len(lpPartyList) == 1000, f"Expected 1000 LPs, got: {len(lpPartyList)}"
    for i in range(5):
        ordersMod.Limit_Order_Submit(context,
            market=newMarketId,
            size=10,
            price=1055 + i,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
        ordersMod.Limit_Order_Submit(context,
            market=newMarketId,
            size=10,
            price=1055 - i,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )
        ordersMod.Pegged_Order_Submit(context,
            market=newMarketId,
            size=2,
            side="Buy",
            trader=parties[0],
            tforce="GTC",
            pegRef="bestBidPrice",
            pegOffset=-3,
        )
        ordersMod.Pegged_Order_Submit(context,
            market=newMarketId,
            size=3,
            side="Sell",
            trader=parties[1],
            tforce="GTC",
            pegRef="bestOfferPrice",
            pegOffset=1,
        )
        ordersMod.Pegged_Order_Submit(context,
            market=newMarketId,
            size=4,
            side="Buy",
            trader=parties[2],
            tforce="GTC",
            pegRef="midPrice",
            pegOffset=-2,
        )

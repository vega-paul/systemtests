import calendar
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
from modules.apiMod import apiMod
from modules.smartContractsMod import stakingMod
from modules.marketTrad import marketsTrading
from modules import *
from tests import conftest
from settings import *
from modules import exceptionHandler
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
import vegaapiclient.generated.vega.events.v1 as events
from modules.utils import utils


traders = []
for n in range(10):
    traders.append(utils.stringRand(10))

global mdstream


@pytest.fixture(scope="module", autouse=True)
def setup_margins(
context
):
    # ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])


    # global mdstream
    # tradersDict = {}
    # for trader in traders[:3]:
    #     pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
    #     tradersDict[trader] = pubKey
    # astsMod.DepositAsset(context,tDict=tradersDict, assetId="VOTE", amount=1000)
    # # ENACTED Asset
    # context["AssetID_Enacted"] = governMod.NewAsset(context,traders[0], traders[1])
    # for trader in traders[:9]:
    #     if trader not in tradersDict:
    #         pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
    #         tradersDict[trader] = pubKey
    # astsMod.DepositAsset(context,tDict=tradersDict, assetId=context["AssetID_Enacted"], amount=100000000)
    # pubKey  = walletsMod.wallet_create_auth(traders[9], good_pass)
    # context["walletsPubKeys"][traders[9]] = pubKey
    # astsMod.DepositAsset(context,
    #     partyId=traders[9], pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000
    # )
    # users = []
    # for m in range(2):
    #     users.append(utils.stringRand(10))
    # for trader in users:
    #     pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
    #     context["walletsPubKeys"][trader] = pubKey
    #     print(trader, " - ", pubKey)
    #     astsMod.DepositAsset(context,
    #         partyId=trader,
    #         pubKey=pubKey,
    #         assetId=context["AssetID_Enacted"],
    #         amount=99000000,
    #     )
    # liqProvDict = dict()
    # liqProvDict["commitment"] = 25000000
    # liqProvDict["fee"] = "0.0001"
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
    #     liqProv=liqProvDict,
    # )
    #
    # # Enacted Market 1
    # context["MrktID_1_Enacted"] = governMod.NewMarket(context,
    #     proposer=traders[1],
    #     voter=traders[2],
    #     assetId=context["AssetID_Enacted"],
    #     liqProv=liqProvDict,
    # )
    # ordersMod.EndOpenAuction(context,context["MarketID_Enacted"], traders)
    # ordersMod.EndAuction(context,context["MarketID_Enacted"], traders, bestBid=1, bestAsk=2000000)
    # # Limit_Order_Submit(market=context["MarketID_Enacted"],
    # #                    size=1,
    # #                    price=800,
    # #                    side='Sell',
    # #                    trader=users[1],
    # #                    tforce='GTC')
    # # Limit_Order_Submit(market=context["MarketID_Enacted"],
    # #                    size=1,
    # #                    price=2600,
    # #                    side='Buy',
    # #                    trader=users[0],
    # #                    tforce='GTC')
    #
    # mdstream = conftest.mdata_sub(
    #     marketId=context["MarketID_Enacted"]
    # )
    return


def test_NoMarginAcctsIfNoOrders(context):
    """
    Tests that the newly created accounts do not
    have Margin accounts if no orders.
    """
    for pubKey in context["walletsPubKeys"]:
        request = trd.PartyAccountsRequest(party_id=pubKey)
        response = grpc_stub_trd_data().PartyAccounts(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            i = 0
            for i in range(0, len(jsons["accounts"])):
                print(jsons["accounts"])
                assert jsons["accounts"][i]["owner"] == pubKey
                assert "asset" in jsons["accounts"][i]
                assert "type" in jsons["accounts"][i]
                assert (
                        jsons["accounts"][i]["type"]
                        != conftest.accTypeDict.get("Margin")["Name"]
                ), "There should be no Margin account if no orders placed"
        else:
            assert False


def test_MarginLevels(context):
    """
    Tests that margin levels are empty for the
    newly created accounts if no orders.
    """
    for pubKey in context["walletsPubKeys"]:
        request = trd.MarginLevelsRequest(party_id=pubKey)
        response = grpc_stub_trd_data().MarginLevels(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            assert jsons["marginLevels"] == []
        else:
            assert False


def test_ReleaseMarginOnZeroPosSubmit(
context
):
    """
    Trader has position of +20.
    Trader Submits an order which trades and brings the
    position to 0.
    Margin acc balance should be 0.
    """
    ordersMod.EndAuction(context,context["MarketID_Enacted"], traders, bestBid=1, bestAsk=2000000)

    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
    )

    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        price=1410000,
        side="Sell",
        trader=ruser,
        tforce="GTC",
        confirm_order=True
    )

    oref = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        price=1410000,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
    )

    oref = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Sell",
        trader=ruser,
        price=1410000,
        tforce="GTC",
        confirm_order=True
    )

    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        price=1410000,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
        confirm_order=True
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=0
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=100011280
    )
    assert marketsTrading.GetPartyPosition(context, trader=ruser, posFld="openVolume") == "0"


def test_ReleaseMarginOnZeroPosAmend(
context
):
    """
    Trader has position of +20.
    Trader Amends an order which trades and brings the
    position to 0.
    Margin acc balance should be 0.
    """

    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
                         )

    ord_ref_1, id = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        confirm_order=True
    )
    oref, id = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=19,
        price=25,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
        confirm_order=True
    )
    oref, ord_id = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=19,
        side="Sell",
        trader=ruser,
        price=300,
        tforce="GTC",
        confirm_order=True
    )
    oref, id = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=19,
        price=200,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
        confirm_order=True
    )
    ordersMod.Amend_Order(context,market=context["MarketID_Enacted"], trader=ruser, orderId=ord_id, price=200)
    ordersMod.EndAuction(context,context["MarketID_Enacted"], traders)

    ppos = int(marketsTrading.GetPartyPosition(context,trader=ruser, posFld="openVolume"))
    i = 0
    while ppos != 0:
        i += 1
        ppos = int(marketsTrading.GetPartyPosition(context,trader=ruser, posFld="openVolume"))
        if i > 15:
            assert False, f"Position: {ppos}, Exp: 0"
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=0
    )



def test_MarginCheckFailOnExistingPos(
context
):
    """
    Trader has position.
    Trader Submits an order which fails due to
    margin check failure.
    Margin acc balance remain the same.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    print(pubKey)
    context["walletsPubKeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
    )

    ebus_ord = utils.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    ord_ref_1, id = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        price=141000,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        confirm_order=True
    )

    oref, id = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        price=141000,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
        confirm_order=True
    )

    maccbal = int(accountsMod.GetPartyAccountBal(context,context, ruser, "Margin", context["AssetID_Enacted"]))
    gaccbal = int(accountsMod.GetPartyAccountBal(context,context, ruser, "General", context["AssetID_Enacted"]))

    oref, id = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=10000000,
        side="Sell",
        trader=ruser,
        price=141000000,
        tforce="GTC",
        confirm_order=True
    )
    # assert accountsMod.GetSubStreamAcc(accs, context["AssetID_Enacted"], 'Margin', 0), \
    #     "Margin acc bal not set to 0"
    # #time.sleep(2)
    # ov = marketsTrading.GetPartyPosition(context,trader=ruser, posFld='openVolume')
    # print(ov)
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=maccbal
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=gaccbal
    )


def test_MarginLev_PartFillGTC(
context
):
    """
      Tests that on PartiallyFilled(Active) order
      margin is being recalculated.
      """
    # EndAuction(context["MrktID_Enacted"], traders)
    # mlevs = await asyncio.get_event_loop().run_in_executor(
    #     _executor,
    #     conftest.marginlevs_sub,
    #     context["MrktID_Enacted"],
    #     pytest.walletsPubKeys[traders[3]],
    #     grpc_stub_trd_data,
    # )

    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    print(pubKey)
    context["walletsPubKeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000
    )

    ord_ref_1, id = ordersMod.Limit_Order_Submit(
        context,
        market=context["MrktID_Enacted"],
        size=4,
        price=100000,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        confirm_order=True
    )

    maccbal_bef = int(accountsMod.GetPartyAccountBal(context,context, ruser, "Margin", context["AssetID_Enacted"]))
    gaccbal_bef = int(accountsMod.GetPartyAccountBal(context,context, ruser, "General", context["AssetID_Enacted"]))

    ref,id = ordersMod.Limit_Order_Submit(
        context,
        market=context["MrktID_Enacted"],
        size=3,
        price=100000,
        side="Sell",
        trader=ruser,
        tforce="GTC",
        confirm_order=True
    )

    maccbal_aft = int(accountsMod.GetPartyAccountBal(context,context, ruser, "Margin", context["AssetID_Enacted"]))
    gaccbal_aft = int(accountsMod.GetPartyAccountBal(context,context, ruser, "General", context["AssetID_Enacted"]))
    marketsTrading.AssertMarkPrice(context["MrktID_Enacted"], "100000")



def test_RemainOne_PartFill_IOC(
   context
):
    """
    Tests that on PartiallyFilled IOC order
    margin is being recalculated.
    """
    mlevs = conftest.marginlevs_sub(
        market=context["MrktID_Enacted"],
        pubKey=conftest.walletsPubKeys[traders[6]]
    )

    ord_ref = ordersMod.Market_Order_Submit(
        context,
        market=context["MrktID_Enacted"],
        size=500,
        side="Sell",
        trader=traders[6],
        tforce="IOC",
    )

    marketsTrading.CheckSubMarginLevels(
        mlevs,
        asset=context["AssetID_Enacted"],
        maintMargin=3199997,
        initMargin=3839996,
        searchLev=3519996,
        collRelLev=4479995,
    )
    # time.sleep(2)
    # assert GetPartyAccountBal(context,traders[6], 'Margin',
    #                   



def test_ReleaseMarginWashGTC(
context
):
    """
    Trader submits both Buy and Sell order
    which create a Wash Trade.
    Second Sell order is Stopped.
    Trader cancels Buy order and margin is released.
    """

    margin_before = accountsMod.GetPartyAccountBal(context,traders[7], "Margin", context["AssetID_Enacted"])
    margin_before = margin_before or 0
    
    ord_to_cancel, id_to_cancel = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=10,
        price=38,
        side="Buy",
        trader=context["traders"][7],
        tforce="GTC",
        confirm_order=True
    )
    ord_ref_2, id = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=10,
        price=38,
        side="Sell",
        trader=context["traders"][7],
        tforce="GTT",
        expireInSecs=120,
        confirm_order=True
    )
    order = ordersMod.Get_Order_ByRef(ord_ref_2)
    ordersMod.Verify_Order(context,
        order,
        marketId=context["MarketID_Enacted"],
        partyId=traders[7],
        size="10",
        price="38",
        remaining="10",
        tif="GTT",
        status="Stopped",
        side="Sell",
        reason="SelfTrading",
        kind="Limit",
    )

    # pre_cancel_margin = accountsMod.GetPartyAccountBal(context,traders[7], "Margin", context["AssetID_Enacted"])

    ordersMod.Cancel_Order(context,market=context["MarketID_Enacted"], trader=context["traders"][7], orderId=id_to_cancel)

    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            size=10,
            price=38,
            side="Buy",
            status='Cancelled',
            trader=context["traders"][7],
            tforce="GTC",
            ordRef=ord_to_cancel
        )
        is not None
    )
    assert accountsMod.GetPartyAccountBal(context,traders[7], "Margin", context["AssetID_Enacted"]) == margin_before



def test_MultiMarketTradeMargin(
context
):
    """
    Tests that margin is correctly updated when
    trader is trading across different markets.
    """
    marketsTrading.EndLiqMonAuct(context,context["MarketID_Enacted"], traders)
    marketsTrading.EndLiqMonAuct(context,context["MrktID_1_Enacted"], traders)

    mlevs_1 = conftest.marginlevs_sub(
        market = context["MrktID_1_Enacted"],
        pubKey= context["walletsPubKeys"][traders[8]]
    )

    ebus_ord = utils.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=4,
        price=1000,
        side="Buy",
        trader=context["traders"][8],
        tforce="GTC",
    )

    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)

    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=context["traders"][8],
            size=4,
            price=1000,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
            ebusOrdList=ordEvts
        )
        is not None
    )

    ebus_ord = utils.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    ord_ref_2 = ordersMod.Limit_Order_Submit(context,
        market=context["MrktID_1_Enacted"],
        size=1,
        price=1300000,
        side="Sell",
        trader=context["traders"][8],
        tforce="GTC",
    )

    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)

    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MrktID_1_Enacted"],
            trader=context["traders"][8],
            side="Sell",
            size=1,
            price=1300000,
            status="Active",
            ordRef=ord_ref_2,
            tforce="GTC",
            remaining=1,
            ordtype="Limit",
            ebusOrdList=ordEvts
        )
        is not None
    )
    #time.sleep(2)
    # AssertMarkPrice(context["MarketID_Enacted"], '100000')
    # marketTrading.CheckSubMarginLevels(mlevs, asset=context["AssetID_Enacted"],
    #                      maintMargin=43,
    #                      initMargin=51,
    #                      searchLev=47,
    #                      collRelLev=60)
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=4,
        price=1000,
        side="Sell",
        trader=context["traders"][6],
        tforce="GTC",
    )
    assert marketsTrading.CheckSubMarginLevels(
        mlevs_1,
        asset=context["AssetID_Enacted"],
        maintMargin=43,
        initMargin=51,
        searchLev=47,
        collRelLev=60,
    )


@pytest.mark.full
@pytest.mark.smoke
def test_StoppedFOK_NonMatch(context):
    """
    User submits FOK Market order which is not matched
    immediately. Order is Stopped.
    """

    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])

    logging.info("Step1. Submit Market FOK order")
    ord_ref = ordersMod.Market_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=500,
                                            side="Buy",
                                            trader=context["traders"][0],
                                            tforce="FOK",
                                            )
    marketsTrading.market_check(context, context["MarketID_Enacted"])

    logging.info("Step2. Order doesn't Fills and it's Stopped")
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][0],
                                         ordRef=ord_ref,
                                         size=500,
                                         status="Stopped",
                                         tforce="FOK",
                                         ordtype="Market",
                                         )
            is not None
    )
    return

def test_RejectedFOK_MarginCheckFail(context):
    """
    User submits FOK Market order which is too big in size.
    Margin check fails and order is Rejected.
    """

    ord_ref = ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=2500000000,
        side="Buy",
        trader=context["traders"][0],
        tforce="FOK",
    )


    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=context["traders"][0],
            ordRef=ord_ref,
            size=2500000000,
            status="Rejected",
            tforce="FOK",
            ordtype="Market",
            reason="MarginCheckFailed",
        )
        is not None
    )



def test_FilledFOKOrder(
context
):
    """
    User submits FOK Market order which is matched
    immediately. Order is Filled.
    Trader position is updated and markPrice.
    """
    global mdstream
    mlevs = conftest.marginlevs_sub(
        market=context["MarketID_Enacted"],
        pubKey=context["walletsPubKeys"][traders[5]]
    )
    pos_sub_1 = conftest.party_positions_sub(
        pubKey=context["walletsPubKeys"][traders[5]]
    )

    ref, id = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        price=10000,
        side="Buy",
        trader=context["traders"][5],
        tforce="GTC",
        confirm_order=True
    )
    marketsTrading.CheckSubMarginLevels(mlevs, asset=context["AssetID_Enacted"],
                         initMargin=31578)
    ord_ref = ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        side="Sell",
        trader=context["traders"][2],
        tforce="FOK",
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=context["traders"][2],
            ordRef=ord_ref,
            size=5,
            status="Filled",
            tforce="FOK",
            ordtype="Market"
        )
        is not None
    )
    marketsTrading.AssertPositions(
        context,
        pos_sub_1,
        partyId=traders[5],
        openVol=5,
        avgEntryPrc=10000,
    )
    # CheckMrktDataStream(mdstream, markPrice=100, openInt=9)


@pytest.mark.full
@pytest.mark.smoke
def test_StoppedFOK_MatchPartially(
        context
):
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])

    """
    User submits FOK Market order which is matched
    partially by another order. Order is Stopped.
    """
    mprice = marketsTrading.GetMarkPrice(context["MarketID_Enacted"])
    logging.info("Step1. Submit Limit Buy GTC order")
    ordersMod.Limit_Order_Submit(
        context,
        market=context["MarketID_Enacted"],
        size=15,
        price=11,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTC",
    )
    # time.sleep(10)
    logging.info("Step2. Submit Market Sell FOK order")
    ord_ref = ordersMod.Market_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=800,
                                            side="Sell",
                                            trader=context["traders"][3],
                                            tforce="FOK",
                                            )
    logging.info("Step3. Check Market Sell FOK order is Stopped")
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][2],
                                         ordRef=ord_ref,
                                         size=800,
                                         status="Stopped",
                                         tforce="FOK",
                                         ordtype="Market",
                                         )
            is not None
    )
    logging.info("Step4. Check markPrice is unchanged")
    marketsTrading.AssertMarkPrice(context["MarketID_Enacted"], mprice)


def test_StoppedIOC_NonMatch(context):
    """
    User submits IOC Market order which is not matched
    by another order. Order is Stopped.
    """
    mpriceBef = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData="markPrice"))

    ord_ref = ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=100,
        side="Sell",
        trader=context["traders"][2],
        tforce="IOC",
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=context["traders"][2],
            ordRef=ord_ref,
            size=100,
            status="Stopped",
            tforce="IOC",
            ordtype="Market",
        )
        is not None
    )
    mpriceAft = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData="markPrice"))
    assert mpriceBef == mpriceAft, "markPrice"
    marketsTrading.AssertMarkPrice(context["MarketID_Enacted"], '10000')



def test_IOC_PartialFill(
context
):
    """
    User submits IOC Market order which is partially matched
    by another order. Order is Partially filled.
    markPrice is updated.
    """
    marketsTrading.EndLiqMonAuct(context["MrktID_Enacted"], traders)
    mpriceBef = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData="markPrice"))
    bestAsk = int(marketsTrading.GetMarketData(context["MarketID_Enacted"])['marketData']['bestOfferPrice'])

    astsMod.DepositAsset(context,
        partyId=traders[3], pubKey=context["walletsPubKeys"][traders[3]], assetId=context["AssetID_Enacted"], amount=100000000
    )
    astsMod.DepositAsset(context,
        partyId=traders[4], pubKey=context["walletsPubKeys"][traders[4]], assetId=context["AssetID_Enacted"], amount=10000000000
    )
    reset_ord = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=100,
        price=bestAsk-1,
        side="Sell",
        trader=context["traders"][7],
        tforce="GTC",
        confirm_order=True
    )

    ord_ref1 = ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=300,
        side="Sell",
        trader=context["traders"][3],
        tforce="IOC",
    )

    ord_ref2 = ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=100,
        side="Buy",
        trader=context["traders"][4],
        tforce="IOC",
    )

    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)

    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=context["traders"][3],
            ordRef=ord_ref1,
            size=300,
            remaining=200,
            status="PartiallyFilled",
            tforce="IOC",
            ordtype="Market",
            ebusOrdList=ordEvts
        )
        is not None
    )
    mpriceAft = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData="markPrice"))
    assert mpriceBef != mpriceAft, "markPrice"

    # conftest.orders[traders[1]].append(ord_ref)
    # AssertMarkPrice(context["MarketID_Enacted"], '100')


def test_RejectedIOC_MarginCheckFail(
    CheckMarketData, CheckOrderOnStream, Market_Order_Submit, GetMarketData, EndAuction, grpc_stub_trd_data, EBusGetAllEvents
):
    """
    User submits IOC Market order which is Rejected
    as it fails Margin check. markPrice is not updated.
    """
    ordersMod.EndAuction(context,context["MarketID_Enacted"], traders)
    marketsTrading.CheckMarketData(marketId=context["MarketID_Enacted"], state="Continuous")
    mpriceBef = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData="markPrice"))

    ebus_ord = utils.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    ord_ref = ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=100000000000,
        side="Buy",
        trader=context["traders"][1],
        tforce="IOC",
    )

    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)

    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=context["traders"][1],
            ordRef=ord_ref,
            size=100000000000,
            status="Rejected",
            tforce="IOC",
            ordtype="Market",
            reason="MarginCheckFailed",
            ebusOrdList=ordEvts
        )
        is not None
    )
    mpriceAft = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData="markPrice"))
    assert mpriceBef == mpriceAft, "markPrice"





def test_InsuffMarginUnParkedPegged(
    Limit_Order_Submit,
    Pegged_Order_Submit,
    CheckOrderOnStream,
    GetMarketData,
    GetPartyAccountBal,
    Market_Order_Submit,
    grpc_stub_trd_data,
    DepositAsset,
    wallet_create_auth,
    Cancel_Order,
    Verify_Order,
    EBusGetAllEvents
):
    """
    Trader submits both Buy and Sell Pegged orders.
    Orders are Parked and no margin is taken.
    Another set of orders are placed and orders become Active.
    User does not have sufficient funds for the margin.
    """

    bestAsk = int(marketsTrading.GetMarketData(context["MarketID_Enacted"])['marketData']['bestOfferPrice'])

    ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Buy",
        trader=context["traders"][2],
        tforce="IOC",
    )
    ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Sell",
        trader=context["traders"][1],
        tforce="IOC",
    )

    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    print(pubKey)
    context["walletsPubKeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000
    )

    ebus_ord = utils.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    oref = ordersMod.Pegged_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=20000,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        pegRef="bestBidPrice",
        pegOffset=-10,
    )

    oref2 = ordersMod.Pegged_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=20000,
        side="Sell",
        trader=ruser,
        tforce="GTC",
        pegRef="bestOfferPrice",
        pegOffset=10,
    )

    orders = marketsTrading.EBusGetAllEvents(ebus_ord)

    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=ruser,
            size=20000,
            status="Parked",
            ordRef=oref,
            tforce="GTC",
            ordtype="Limit",
            pegOrdRef="bestBidPrice",
            pegOrdOff=-10,
            ebusOrdList=orders
        )
        is not None
    )
    maccbal_bef = int(accountsMod.GetPartyAccountBal(context,context, ruser, "Margin", context["AssetID_Enacted"]))
    gaccbal_bef = int(accountsMod.GetPartyAccountBal(context,context, ruser, "General", context["AssetID_Enacted"]))

    ebus_ord = utils.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        price=920000,
        side="Buy",
        trader=context["traders"][5],
        tforce="GTC"
    )

    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=5,
        side="Sell",
        price=930000,
        trader=context["traders"][0],
        tforce="GTC"
    )
    ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=1,
        side="Sell",
        trader=context["traders"][4],
        tforce="IOC",
    )

    orders = marketsTrading.EBusGetAllEvents(ebus_ord)

    assert ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=ruser,
        size=20000,
        price=919990,
        side="Buy",
        status="Rejected",
        ordRef=oref,
        tforce="GTC",
        ordtype="Limit",
        reason="MarginCheckFailed",
        pegOrdRef="bestBidPrice",
        pegOrdOff=-10,
        ebusOrdList=orders
    )
    # #time.sleep(3)
    maccbal = int(accountsMod.GetPartyAccountBal(context,context, ruser, "Margin", context["AssetID_Enacted"]))
    gaccbal = int(accountsMod.GetPartyAccountBal(context,context, ruser, "General", context["AssetID_Enacted"]))
    assert maccbal_bef == maccbal, "Margin acc. bal. should be the same"
    assert gaccbal_bef == gaccbal, "General acc. bal. should be the same"


@pytest.mark.skip
def test_ActivePeggedMargin(
context
):
    """
    Margin is correctly updated on the Active Pegged
    order.
    """

    ruser_a = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_a, good_pass)
    astsMod.DepositAsset(context,
        partyId=ruser_a, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000
    )

    evtBusTypeList = [conftest.busEventTypeDict.get("Order")["Val"]]
    ebus = utils.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, tmout=15)

    oref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=6,
        price=1001,
        side="Buy",
        trader=ruser_a,
        tforce="GTT",
        expireInSecs=60,
    )
    orders = marketsTrading.EBusGetAllEvents(ebus)
    ordId = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=ruser_a,
        size=6,
        price=1001,
        side="Buy",
        status="Active",
        ordRef=oref_1,
        tforce="GTT",
        ordtype="Limit",
        ebusOrdList=orders
    )
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    print(pubKey)
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=578
    )
    bal = accountsMod.GetPartyAccountBal(context,context, ruser, "General", context["AssetID_Enacted"])
    print(bal)
    ordersMod.Pegged_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=3,
        side="Sell",
        trader=ruser,
        tforce="GTC",
        pegRef="bestOfferPrice",
        pegOffset=1,
    )
    ruser_b = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser_b, good_pass)
    print(pubKey)
    astsMod.DepositAsset(context,
        partyId=ruser_b, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000
    )
    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=3,
        price=1002,
        side="Sell",
        trader=ruser_b,
        tforce="GTC",
    )
    ordersMod.Amend_Order(context,
        market=context["MarketID_Enacted"],
        trader=ruser_a,
        orderId=ordId,
        price=1002,
    )
    #time.sleep(2)
    maccbal = int(accountsMod.GetPartyAccountBal(context,context, ruser, "Margin", context["AssetID_Enacted"]))
    print(maccbal)
    gaccbal = int(accountsMod.GetPartyAccountBal(context,context, ruser, "General", context["AssetID_Enacted"]))
    print(gaccbal)

    # assert ordersMod.CheckOrderOnStream(context,market=context["MarketID_Enacted"],
    #                           trader=ruser_a,
    #                           size=2,
    #                           price=1000,
    #                           side='Buy',
    #                           status='Active',
    #                           ordRef=ord_ref_1,
    #                           tforce='GTT',
    #                           ordtype='Limit'
    #                           ) is not None

    # ord_ref_1 = ordersMod.Limit_Order_Submit(context,market=context["MarketID_Enacted"],
    #                                size=19,
    #                                price=100, side='Sell',
    #                                trader=ruser,
    #                                tforce='GTT',
    #                                expireInSecs=120)
    # assert ordersMod.CheckOrderOnStream(context,market=context["MarketID_Enacted"],
    #                           trader=ruser_a,
    #                           size=19,
    #                           price=100,
    #                           status='Rejected',
    #                           side='Sell',
    #                           ordRef=ord_ref_1,
    #                           tforce='GTT',
    #                           ordtype='Limit',
    #                           reason='InsufficientFeeFunds'
    #                           ) is not None


# @pytest.mark.marg
# def test_PartiallyFilledGFNMargin(CheckOrderOnStream,
#                                  Limit_Order_Submit,
#                                  marketsTrading.AssertMarkPrice, GetMarkPrice):
#     """
#     User submits a GFN order.
#     Order is PartiallyFilled with another order.
#     """
#     logging.info("Step1. Submit Limit Order of type GFN")
#     ordersMod.Limit_Order_Submit(context,market=context["MarketID_Enacted"],
#                        size=1,
#                        price=215000,
#                        side='Buy',
#                        trader=context["traders"][3],
#                        tforce='GFN')
#     logging.info("Step2. Check order received on stream")
#     # assert ordersMod.CheckOrderOnStream(context,market=context["MarketID_Enacted"],
#     #                           trader=context["traders"][1],
#     #                           size=5,
#     #                           price=11500,
#     #                           status='Active',
#     #                           ordRef=ord_ref,
#     #                           tforce='GFN',
#     #                           ordtype='Limit') is not None
#
#     ordersMod.Limit_Order_Submit(context,market=context["MarketID_Enacted"],
#                        size=1,
#                        price=220000,
#                        side='Sell',
#                        trader=context["traders"][4],
#                        tforce='GFN')
#     #time.sleep(2)


@pytest.mark.parametrize(
    "order_param",
    (
        [
            [2000000000000, "Buy", traders[9], "GTC", "bestBidPrice", "bestStaticBidPrice"],
            [
                4000000000,
                "Sell",
                traders[9],
                "GTC",
                "bestOfferPrice",
                "bestStaticOfferPrice",
            ],
            [20000000, "Buy", traders[9], "GTC", "midPrice", "staticMidPrice"],
        ]
    ),
    indirect=True,
)

def test_MarginCheckFailOnActivePeggedOrder(
    Limit_Order_Submit,
    Pegged_Order_Submit,
    CheckOrderOnStream,
    GetMarketData,
    grpc_stub_trd_data,
    order_param,
    EndAuction,
    EBusGetAllEvents
):
    """
    Trader submits both bestBid/Offer and midPrice Pegged orders.
    Orders are Rejected as the margin check fails.
    """
    ordersMod.EndAuction(context,context["MarketID_Enacted"], traders)
    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[5]))
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            addon = 5000
        elif order_param[4] == "bestOfferPrice":
            addon = -5000
        ordersMod.Limit_Order_Submit(context,
            market=context["MarketID_Enacted"],
            size=20,
            price=100000 - addon,
            side=order_param[1],
            trader=context["traders"][1],
            tforce="GTC",
        )
        if order_param[4] == "midPrice":
            ordersMod.Limit_Order_Submit(context,
                market=context["MarketID_Enacted"],
                size=20,
                price=100000 + addon,
                side="Sell",
                trader=context["traders"][2],
                tforce="GTC",
            )

        # #time.sleep(3)
        ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[5]))
        print(ref)
    if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
        pegOff = round(ref * (-0.5))
    elif order_param[4] == "bestOfferPrice":
        pegOff = round(ref * 0.5)

    evtBusTypeList = [conftest.busEventTypeDict.get("Order")["Val"]]
    ebus_ord = utils.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=15
    )

    oref = ordersMod.Pegged_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=order_param[0],
        side=order_param[1],
        trader=order_param[2],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=pegOff,
    )

    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)

    assert ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=order_param[2],
        size=order_param[0],
        status="Rejected",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
        reason="MarginCheckFailed",
        pegOrdRef=order_param[4],
        pegOrdOff=pegOff,
        ebusOrdList=ordEvts
    )


@pytest.mark.parametrize(
    "order_param",
    (
        [20, "Buy", traders[9], "GTC", "midPrice", -1200000],
        [60, "Buy", traders[9], "GTC", "bestBidPrice", -1200000],
    ),
    indirect=True,
)

def test_NoMarginOnParkedPeggedOrder(
    Limit_Order_Submit,
    Pegged_Order_Submit,
    CheckOrderOnStream,
    order_param,
    GetMarketData,
    GetPartyAccountBal,
    Cancel_Order,
    Verify_Order,
    EndAuction,
    grpc_stub_trd_data,
    EBusGetAllEvents
):
    """
    Trader submits bestBid/Offer/mid Price Pegged orders.
    Orders are Parked.
    There is no Margin being taken.
    """

    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    ordersMod.EndAuction(context,context["MarketID_Enacted"], traders)

    ebus_ord = utils.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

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

    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)

    ordersMod.CheckOrderOnStream(context,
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
        ebusOrdList=ordEvts
    )
    #time.sleep(3)
    assert accountsMod.GetPartyAccountBal(context,order_param[2], "Margin", context["AssetID_Enacted"]) == "0"


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/2878")

def test_PosCloseNoCollateral(
    wallet_create_auth,
    grpc_stub_trd_data,
    DepositAsset,
    CheckOrderOnStream,
    GetPartyPosition,
    Limit_Order_Submit,
    GetPartyAccountBal,
    Market_Order_Submit
):
    """
    Trader has position that he wants to close.
    Trader does not have sufficient funds in the margin
    or general account.
    Trader should be able to close the position.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=17000
    )
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=10,
        price=2500,
        side="Buy",
        trader=ruser,
        tforce="GTC",
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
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
    oref = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=10,
        price=2500,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=context["traders"][1],
            size=10,
            price=2500,
            status="Filled",
            ordRef=oref,
            tforce="GTC",
            ordtype="Limit",
        )
        is not None
    )
    ov = int(marketsTrading.GetPartyPosition(context,trader=ruser, posFld="openVolume"))
    assert ov == 10, f"Expected Open Vol: {ov}"
    print(ov)
    #time.sleep(3)
    ord_ref_1 = ordersMod.Market_Order_Submit(context,
        market=context["MarketID_Enacted"], size=ov, side="Sell", trader=ruser, tforce="IOC"
    )
    assert (
        ordersMod.CheckOrderOnStream(context,
            market=context["MarketID_Enacted"],
            trader=ruser,
            size=ov,
            status="Filled",
            ordRef=ord_ref_1,
            tforce="IOC",
            ordtype="Market",
        )
        is not None
    )
    #time.sleep(2)
    ov = int(marketsTrading.GetPartyPosition(context,trader=ruser, posFld="openVolume"))
    assert ov == 0, f"Expected Open Vol: {ov}"

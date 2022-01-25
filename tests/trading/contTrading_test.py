import calendar
import math
import string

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
from modules.smartContractsMod import stakingMod
from modules.marketTrad import marketsTrading
from modules import *
from tests import conftest
from settings import *
from modules import exceptionHandler
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
import vegaapiclient.generated.vega.events.v1 as events
from modules.utils import utils
import random

traders = []
for n in range(11):
    traders.append(utils.stringRand(10))

users = []
for n in range(5):
    users.append(utils.stringRand(10))

# global infraFeeAccBal
# global liqFeeAccBal
global transferStrm

for n in range(12):
    traders.append(
        "".join(
            random.choice(string.ascii_uppercase + string.digits)
            for _ in range(10)
        )
    )


@pytest.fixture(scope="module", autouse=True)
def setup_AccountsMarketAsset(
        context
):
    global transferStrm
    tradersDict = {}
    for trader in traders:
        pubKey = walletsMod.walletsMod.wallet_create_auth(trader, good_pass)
        tradersDict[trader] = pubKey
    astsMod.astsMod.DepositAsset(context,context, tDict=tradersDict, assetId="VOTE", amount=1000)
    # ENACTED Asset
    context["AssetID_Enacted"] = governMod.NewAsset(context, traders[0], traders[1])
    for trader in traders:
        if trader not in tradersDict:
            pubKey = walletsMod.walletsMod.wallet_create_auth(trader, good_pass)
            tradersDict[trader] = pubKey
    astsMod.astsMod.DepositAsset(context,context, tDict=tradersDict, assetId=context["AssetID_Enacted"], amount=100000000)
    ruser = utils.stringRand(10)
    pubKey = walletsMod.walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    astsMod.astsMod.DepositAsset(context,context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=90000000
                         )
    astsMod.astsMod.DepositAsset(context,context, partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 20000000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", -10],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", 10],
    ]

    # Enacted Market
    context["MarketID_Enacted"] = governMod.NewMarket(context,
                                                      proposer=ruser,
                                                      voter=traders[2],
                                                      assetId=context["AssetID_Enacted"],
                                                      liqProv=liqProvDict,
                                                      )
    ordersMod.EndOpenAuction(context, context["MarketID_Enacted"], traders)
    ordersMod.EndAuction(context, context["MarketID_Enacted"], traders)
    # Enacted Market 1
    context["MrktID_1_Enacted"] = governMod.NewMarket(context,
                                                      proposer=ruser,
                                                      voter=traders[2],
                                                      assetId=context["AssetID_Enacted"],
                                                      liqProv=liqProvDict,
                                                      )
    (pytest.Mfee, pytest.Lfee, pytest.Ifee) = marketsTrading.GetFeeFactorForMarket(
        context["MarketID_Enacted"]
    )
    ordersMod.EndOpenAuction(context, context["MrktID_1_Enacted"], traders)
    ordersMod.EndAuction(context, context["MrktID_1_Enacted"], traders)
    pubKey = walletsMod.walletsMod.wallet_create_auth(users[0], good_pass)
    context["walletsPubKeys"][users[0]] = pubKey
    astsMod.astsMod.DepositAsset(context,context,
                         partyId=users[0], pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
                         )

    pubKey = walletsMod.walletsMod.wallet_create_auth(users[1], good_pass)
    context["walletsPubKeys"][users[1]] = pubKey
    astsMod.astsMod.DepositAsset(context,context,
                         partyId=users[1], pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=500000
                         )
    pubKey = walletsMod.walletsMod.wallet_create_auth(users[2], good_pass)
    context["walletsPubKeys"][users[2]] = pubKey
    astsMod.astsMod.DepositAsset(context,context,
                         partyId=users[2], pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100
                         )

    pubKey = walletsMod.walletsMod.wallet_create_auth(users[4], good_pass)
    context["walletsPubKeys"][users[4]] = pubKey
    astsMod.astsMod.DepositAsset(context,context,
                         partyId=users[4], pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100
                         )

    pubKey = walletsMod.walletsMod.wallet_create_auth(users[3], good_pass)
    context["walletsPubKeys"][users[3]] = pubKey
    astsMod.astsMod.DepositAsset(context,context,
                         partyId=users[3],
                         pubKey=pubKey,
                         assetId=context["AssetID_Enacted"],
                         amount=100000000,
                         )
    transferStrm = conftest.transfers_subscribe_req()
    yield
    assert marketsTrading.GetActiveNetworkOrder() is None


def test_CheckFeesAggressiveSell(
        context
):
    """
    Aggressive Sell order trade causes Seller to pay Fees.
    """
    global transferStrm
    infraFeeAccBal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    liqFeeAccBal = accountsMod.GetMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
    )
    oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], "openInterest")
    smkrFee = float(pytest.Mfee * 110000 * 6)
    sinfraFee = float(pytest.Ifee * 110000 * 6)
    sliqFee = float(pytest.Lfee * 110000 * 6)
    logging.info("Step0. Calculate expected fees for the market/order")

    ordersMod.EndAuction(context, context["MarketID_Enacted"], traders)
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=6,
                                 price=110000,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   size=6,
                                                   price=110000,
                                                   side="Sell",
                                                   trader=context["traders"][1],
                                                   tforce="GTC",
                                                   confirm_order=True
                                                   )
    assert id is not None

    evtBusTypeList = [
        conftest.busEventTypeDict.get("Txfer")["Val"],
        conftest.busEventTypeDict.get("Trade")["Val"],
        conftest.busEventTypeDict.get("MarketData")["Val"],
        conftest.busEventTypeDict.get("Account")["Val"],
    ]
    ebus = utils.events_bus_sub(evtBusTypeList,
                                context=[],
                                tmout=time.time() + 10,
                                marketId=context["MarketID_Enacted"])

    allEvents = marketsTrading.EBusGetAllEvents(ebus)
    txfrList = marketsTrading.GetTxfrBalListFromEBus(
        allEvents, fromAcct=context["walletsPubKeys"][traders[1]]
    )
    assert (conftest.txferTypeDict.get("PayMakerFee")["Name"], smkrFee) in txfrList
    logging.info("Step5. Check MakerFee amt received into " "account via stream")
    txfrList = marketsTrading.GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=context["walletsPubKeys"][traders[0]],
        toAcct=context["walletsPubKeys"][traders[0]],
    )
    assert (conftest.txferTypeDict.get("RecMakerFee")["Name"], smkrFee) in txfrList
    assert marketsTrading.FindTradeInEventBus(context,
                                              allEvents,
                                              sOrdId=ord_id,
                                              buyer=traders[0],
                                              seller=traders[1],
                                              price=110000,
                                              size=6,
                                              smkrFee=smkrFee,
                                              sinfraFee=sinfraFee,
                                              sliqFee=sliqFee,
                                              )
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    time.sleep(3)
    infrBal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    assert infrBal == infraFeeAccBal, "InfrafeeAcc Bal. expected: {} Got: {}".format(
        infraFeeAccBal, infrBal
    )
    currliqbal = accountsMod.GetMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
    )
    assert currliqbal == liqFeeAccBal, "LiqfeeAcc Bal. expected: {} Got: {}".format(
        liqFeeAccBal, currliqbal
    )
    # CheckMarketAcctBal(marketId=context["MarketID_Enacted"],
    #                    acctype='Liquidity',
    #                    asset=context["AssetID_Enacted"],
    #                    balance=liqFeeAccBal)
    new_oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], "openInterest")
    assert new_oi == oi + 6, "OpenInterest mismatch"
    assert 110000 == marketsTrading.GetMarketData(context["MarketID_Enacted"], "markPrice")


def test_CheckFeesAggressiveBuy(
        context
):
    """
    Aggressive Buy order trade causes Buyer to pay Fees.
    """
    infraFeeAccBal = GetInfraAccountBal(context["AssetID_Enacted"])
    # oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], 'openInterest')
    (pytest.Mfee, pytest.Lfee, pytest.Ifee) = GetFeeFactorForMarket(
        context["MarketID_Enacted"]
    )
    logging.info("Step0. Calculate expected fees for the market/order")
    bmkrFee = math.ceil(float(pytest.Mfee * 75000 * 6))
    binfraFee = math.ceil(float(pytest.Ifee * 75000 * 6))
    bliqFee = math.ceil(float(pytest.Lfee * 75000 * 6))
    evtBusTypeList = [
        busEventTypeDict.get("Txfer")["Val"],
        busEventTypeDict.get("Trade")["Val"],
        busEventTypeDict.get("Account")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context, tmout=15)

    logging.info(
        "Step1. Place Limit Sell order 6@75000 on the " "newly Enacted market"
    )
    ord_ref = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=6,
                                           price=75000,
                                           side="Sell",
                                           trader=context["traders"][1],
                                           tforce="GTC",
                                           )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][1],
                                          size=6,
                                          price=75000,
                                          status="Active",
                                          ordRef=ord_ref,
                                          tforce="GTC",
                                          ordtype="Limit",
                                          )
    assert ord_id is not None
    logging.info(
        "Step2. Place Limit Buy order 6@75000 on the " "newly Enacted market"
    )
    Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=6,
        price=75000,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTC",
    )
    allEvents = EBusGetAllEvents(ebus)
    logging.info("Step3. Check MakerFee amt paid into account via stream")
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=context["walletsPubKeys"][context["traders"][2]],
        toAcct=context["walletsPubKeys"][context["traders"][2]],
    )
    assert (txferTypeDict.get("PayMakerFee")["Name"], bmkrFee) in txfrList
    logging.info("Step4. Check MakerFee amt received into " "account via stream")
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=context["walletsPubKeys"][context["traders"][1]],
        toAcct=context["walletsPubKeys"][context["traders"][1]],
    )
    assert (txferTypeDict.get("RecMakerFee")["Name"], bmkrFee) in txfrList
    logging.info("Step5. Check trade/fees are for the Aggressive Buy order")
    assert FindTradeInEventBus(
        allEvents,
        sOrdId=ord_id,
        buyer=context["traders"][2],
        seller=context["traders"][1],
        price=75000,
        size=6,
        bmkrFee=bmkrFee,
        binfraFee=binfraFee,
        bliqFee=bliqFee,
    )
    infraFeeAccBal += binfraFee
    logging.info("Step6. Check Infrastructure acc bal updated")
    infrBal = GetInfraAccountBal(context["AssetID_Enacted"])
    assert infrBal == infraFeeAccBal, "InfrafeeAcc Bal. expected: {} Got: {}".format(
        infraFeeAccBal, infrBal
    )
    logging.info("Step7. Check Liquidity acc bal updated")
    CheckMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
        balance=285000,
    )
    lpPartyList = marketsTrading.GetMarketData(context["MarketID_Enacted"], "liqProviderParties")
    m = context["MarketID_Enacted"]
    assert lpPartyList != [], f"No LP party for market: {m}"
    # txfrList = GetTxfrBalListFromEBus(
    #     allEvents,
    #     toAcct=lpPartyList[0])
    # lfeedistList = [(txferTypeDict.get('LiqDistFee')['Name'],
    #                  bliqFee)]
    # if txfrList:
    #     txfrFList = [x in txfrList for x in lfeedistList]
    #     assert any(txfrFList),
    #     f"No liq. fee distrib for party: {lpPartyList[0]}"
    # else:
    #     assert False, f'No txfers for: {lpPartyList[0]}'
    logging.info("Step8. Check markPrice and openInterest updated")
    CheckMarketData(marketId=context["MarketID_Enacted"], markPrice=75000, openInterest=16)


def test_FillGTC_ToGTC(
        context
):
    """
    GTC order is matched with another GTC order.
    """
    global transferStrm
    infraFeeAccBal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    liqFeeAccBal = accountsMod.GetMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
    )
    oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], "openInterest")
    smkrFee = math.ceil(float(pytest.Mfee * 1000 * 9))
    sinfraFee = math.ceil(float(pytest.Ifee * 1000 * 9))
    sliqFee = math.ceil(float(pytest.Lfee * 1000 * 9))
    tstrm = conftest.trades_subscribe_req(
        marketId=context["MarketID_Enacted"],
        pubKey=context["walletsPubKeys"][traders[0]])

    ordersMod.EndAuction(context, context["MarketID_Enacted"], traders)

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=9,
                                               price=1000,
                                               side="Buy",
                                               trader=context["traders"][0],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   size=9,
                                                   price=1000,
                                                   side="Sell",
                                                   trader=context["traders"][1],
                                                   tforce="GTC",
                                                   confirm_order=True
                                                   )
    assert ord_id is not None
    assert (
            marketsTrading.CheckTrade(context,
                                      tstrm,
                                      sOrdId=ord_id,
                                      buyer=traders[0],
                                      seller=traders[1],
                                      price=1000,
                                      size=9,
                                      smkrFee=smkrFee,
                                      sinfraFee=sinfraFee,
                                      sliqFee=sliqFee,
                                      )
            is True
    )
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    infrBal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    assert infrBal == infraFeeAccBal, "InfrafeeAcc Bal. expected: {} Got: {}".format(
        infraFeeAccBal, infrBal
    )
    currliqbal = accountsMod.GetMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
    )
    assert currliqbal == liqFeeAccBal, "LiqfeeAcc Bal. expected: {} Got: {}".format(
        liqFeeAccBal, currliqbal
    )
    new_oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], "openInterest")
    assert new_oi == oi + 9, "OpenInterest mismatch"
    assert 1000 == marketsTrading.GetMarketData(context["MarketID_Enacted"], "markPrice")
    # CheckMarketAcctBal(marketId=context["MarketID_Enacted"],
    #                    acctype='Liquidity',
    #                    asset=context["AssetID_Enacted"],
    #                    balance='0')
    # CheckMarketData(marketId=context["MarketID_Enacted"],
    #                 markPrice=100,
    #                 openInterest=34)


def test_FillGTT_ToGTT(
        context
):
    """
    GTT order is matched with another GTT order
    """
    global transferStrm
    infraFeeAccBal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    liqFeeAccBal = accountsMod.GetMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
    )
    oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], "openInterest")
    smkrFee = math.ceil(float(pytest.Mfee * 1200 * 30))
    sinfraFee = math.ceil(float(pytest.Ifee * 1200 * 30))
    sliqFee = math.ceil(float(pytest.Lfee * 1200 * 30))
    tstrm = conftest.trades_subscribe_req(
        marketId=context["MarketID_Enacted"],
        pubKey=context["walletsPubKeys"][traders[0]])

    evtBusTypeList = [conftest.busEventTypeDict.get("Order")["Val"]]
    ebus_ord = utils.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=5
    )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=30,
                                 price=1200,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    ord_ref = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=30,
                                           price=1200,
                                           side="Sell",
                                           trader=context["traders"][1],
                                           tforce="GTT",
                                           expireInSecs=120,
                                           )
    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][1],
                                          ordRef=ord_ref,
                                          size=30,
                                          status="Filled",
                                          tforce="GTT",
                                          ordtype="Limit",
                                          ebusOrdList=ordEvts,
                                          )
    assert ord_id is not None
    assert (
            marketsTrading.CheckTrade(context,
                                      tstrm,
                                      sOrdId=ord_id,
                                      buyer=traders[0],
                                      seller=traders[1],
                                      price=1200,
                                      size=30,
                                      smkrFee=smkrFee,
                                      sinfraFee=sinfraFee,
                                      sliqFee=sliqFee,
                                      )
            is True
    )
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    infrBal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    assert infrBal == infraFeeAccBal, "InfrafeeAcc Bal. expected: {} Got: {}".format(
        infraFeeAccBal, infrBal
    )
    currliqbal = accountsMod.GetMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
    )
    assert currliqbal == liqFeeAccBal, "LiqfeeAcc Bal. expected: {} Got: {}".format(
        liqFeeAccBal, currliqbal
    )
    # CheckMarketAcctBal(marketId=context["MarketID_Enacted"],
    #                    acctype='Liquidity',
    #                    asset=context["AssetID_Enacted"],
    #                    balance='0')
    new_oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], "openInterest")
    assert new_oi == oi + 30, "OpenInterest mismatch"
    assert 1200 == marketsTrading.GetMarketData(context["MarketID_Enacted"], "markPrice")
    # CheckMarketData(marketId=context["MarketID_Enacted"],
    #                 markPrice=100,
    #                 openInterest=84)


def test_TradeGTC_ToIOC(
        context
):
    """
    GTC order is matched with another IOC order
    """
    infraFeeAccBal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    liqFeeAccBal = accountsMod.GetMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
    )
    oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], "openInterest")
    smkrFee = math.floor(float(pytest.Mfee * 1400 * 20))
    sinfraFee = math.floor(float(pytest.Ifee * 1400 * 20))
    sliqFee = math.floor(float(pytest.Lfee * 1400 * 20))
    tstrm = conftest.trades_subscribe_req(
        marketId=context["MarketID_Enacted"],
        pubKey=context["walletsPubKeys"][traders[0]])
    ordersMod.EndAuction(context, context["MarketID_Enacted"], traders)
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=20,
                                 price=1400,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ord_ref = ordersMod.Market_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=20,
                                            side="Sell",
                                            trader=context["traders"][1],
                                            tforce="IOC",
                                            )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][1],
                                          ordRef=ord_ref,
                                          size=20,
                                          status="Filled",
                                          tforce="IOC",
                                          ordtype="Market",
                                          )
    assert isinstance(ord_id, str)
    assert (
            marketsTrading.CheckTrade(context,
                                      tstrm,
                                      sOrdId=ord_id,
                                      buyer=traders[0],
                                      seller=traders[1],
                                      price=1400,
                                      size=20,
                                      smkrFee=smkrFee,
                                      sinfraFee=sinfraFee,
                                      sliqFee=sliqFee,
                                      )
            is True
    )
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    time.sleep(3)
    infrBal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    assert infrBal == infraFeeAccBal, "InfrafeeAcc Bal. expected: {} Got: {}".format(
        infraFeeAccBal, infrBal
    )
    currliqbal = accountsMod.GetMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
    )
    assert currliqbal == liqFeeAccBal, "LiqfeeAcc Bal. expected: {} Got: {}".format(
        liqFeeAccBal, currliqbal
    )
    # CheckMarketAcctBal(marketId=context["MarketID_Enacted"],
    #                    acctype='Liquidity',
    #                    asset=context["AssetID_Enacted"],
    #                    balance='0')
    new_oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], "openInterest")
    assert new_oi == oi + 20, "OpenInterest mismatch"
    assert 1400 == marketsTrading.GetMarketData(context["MarketID_Enacted"], "markPrice")
    # CheckMarketData(marketId=context["MarketID_Enacted"],
    #                 markPrice=100,
    #                 openInterest=134)


def test_TradeGTC_ToFOK(
        context
):
    """
    GTC order is matched with another FOK order
    """
    infraFeeAccBal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    liqFeeAccBal = accountsMod.GetMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
    )
    oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], "openInterest")
    smkrFee = math.ceil(float(pytest.Mfee * 1500 * 25))
    sinfraFee = math.ceil(float(pytest.Ifee * 1500 * 25))
    sliqFee = math.ceil(float(pytest.Lfee * 1500 * 25))
    tstrm = conftest.trades_subscribe_req(
        marketId=context["MarketID_Enacted"],
        pubKey=context["walletsPubKeys"][traders[0]])

    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=25,
                                 price=1500,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    ord_ref = ordersMod.Market_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=25,
                                            side="Sell",
                                            trader=context["traders"][1],
                                            tforce="FOK",
                                            )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][1],
                                          ordRef=ord_ref,
                                          size=25,
                                          status="Filled",
                                          tforce="FOK",
                                          ordtype="Market",
                                          )
    assert (
            marketsTrading.CheckTrade(context,
                                      tstrm,
                                      sOrdId=ord_id,
                                      buyer=traders[0],
                                      seller=traders[1],
                                      price=1500,
                                      size=25,
                                      smkrFee=smkrFee,
                                      sinfraFee=sinfraFee,
                                      sliqFee=sliqFee,
                                      )
            is True
    )
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    time.sleep(3)
    infrBal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    assert infrBal == infraFeeAccBal, "InfrafeeAcc Bal. expected: {} Got: {}".format(
        infraFeeAccBal, infrBal
    )
    currliqbal = accountsMod.GetMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
    )
    assert currliqbal == liqFeeAccBal, "LiqfeeAcc Bal. expected: {} Got: {}".format(
        liqFeeAccBal, currliqbal
    )
    # CheckMarketAcctBal(marketId=context["MarketID_Enacted"],
    #                    acctype='Liquidity',
    #                    asset=context["AssetID_Enacted"],
    #                    balance='0')
    new_oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], "openInterest")
    assert new_oi == oi + 25, "OpenInterest mismatch"
    assert 1500 == marketsTrading.GetMarketData(context["MarketID_Enacted"], "markPrice")
    # CheckMarketData(marketId=context["MarketID_Enacted"],
    #                 markPrice=100,
    #                 openInterest=162)


# def test_TradesByParty(grpc_stub_trd_data):
#     """
#     Check trades from the parties that traded in previous
#     tests.
#     """
#     request = trd.TradesByPartyRequest(
#         party_id=context["walletsPubKeys"][traders[0]])
#     response = grpc_stub_trd_data().TradesByParty(request)
#     tt_1_jsons = json.loads(MessageToJson(response,
#                                           including_default_value_fields=True))
#     request = trd.TradesByPartyRequest(
#         party_id=context["walletsPubKeys"][traders[1]])
#     response = grpc_stub_trd_data().TradesByParty(request)
#     tt_2_jsons = json.loads(MessageToJson(response,
#                                           including_default_value_fields=True))
#     assert (len(tt_1_jsons['trades']) == len(tt_2_jsons['trades']))


# def test_PositionsByParty(grpc_stub_trd_data):
#     """
#     Check positions of the parties that
#     traded in previous tests.
#     """
#     request = trd.PositionsByPartyRequest(
#         party_id=context["walletsPubKeys"][traders[0]])
#     response = grpc_stub_trd_data().PositionsByParty(request)
#     tt_1_jsons = json.loads(MessageToJson(response,
#                                           including_default_value_fields=True))
#     request = trd.PositionsByPartyRequest(
#         party_id=context["walletsPubKeys"][traders[1]])
#     response = grpc_stub_trd_data().PositionsByParty(request)
#     tt_2_jsons = json.loads(MessageToJson(response,
#                                           including_default_value_fields=True))
#     # print(tt_2_jsons)
#     assert (abs(int(tt_1_jsons['positions'][0]['openVolume']))
#             == abs(int(tt_2_jsons['positions'][0]['openVolume'])))
#     assert (abs(int(tt_1_jsons['positions'][0]['unrealisedPnl']))
#             == abs(int(tt_2_jsons['positions'][0]['unrealisedPnl'])))
#     assert (abs(int(tt_1_jsons['positions'][0]['realisedPnl']))
#             == abs(int(tt_2_jsons['positions'][0]['realisedPnl'])))
#     assert (int(tt_1_jsons['positions'][0]['averageEntryPrice'])
#             == int(tt_2_jsons['positions'][0]['averageEntryPrice']))


def test_CloseOutTraderBuyOrders(
        context
):
    """
    Trader A has a Long orders position.
    Other traders trade and the mark price goes below
    traders position. Trader A must be closed out.
    """
    ordersMod.EndAuction(context, context["MarketID_Enacted"], traders)
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=5,
                                 price=100,
                                 side="Buy",
                                 trader=context["traders"][5],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )

    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=5,
                                 price=100,
                                 side="Sell",
                                 trader=context["traders"][6],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    time.sleep(5)
    for i in range(0, 2):
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=2,
                                     price=150,
                                     side="Buy",
                                     trader=users[1],
                                     tforce="GTC",
                                     )
    for i in range(0, 2):
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=2,
                                     price=150,
                                     side="Buy",
                                     trader=users[2],
                                     tforce="GTC",
                                     )
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=2,
                                     price=150,
                                     side="Sell",
                                     trader=users[3],
                                     tforce="GTC",
                                     )
    time.sleep(5)
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=25,
                                 price=100,
                                 side="Buy",
                                 trader=context["traders"][5],
                                 tforce="GTC",
                                 )
    ordersMod.Market_Order_Submit(context,
                                  market=context["MarketID_Enacted"],
                                  size=25,
                                  side="Sell",
                                  trader=context["traders"][6],
                                  tforce="FOK",
                                  )
    time.sleep(5)
    # assert CheckTradesForParty(partyId=traders[5],
    #                            direction='seller',
    #                            nettradeType='CloseOutGood'
    #                            ) == 1
    assert (
            marketsTrading.CheckTradesForParty(context,
                                               partyId=users[2], direction="buyer", nettradeType="CloseOutBad"
                                               )
            == 1
    )
    marketsTrading.CheckNetworkOrder(context, partyId=users[2], side="Sell")
    marketsTrading.CheckPositionsForParty(context,
                                          users[2], openVolume=0, unrealisedPNL=0, realisedPNL=-104, averageEntryPrice=0
                                          )
    accountsMod.CheckTraderAcctBal(context, users[2], context["AssetID_Enacted"], "General", 0)
    accountsMod.CheckMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Insurance",
        asset=context["AssetID_Enacted"],
        balance="0",
    )
    marketsTrading.AssertMarkPrice(context["MarketID_Enacted"], "100")
    marketsTrading.AssertLastTrade(context,
                                   marketId=context["MarketID_Enacted"],
                                   price="100",
                                   buyer="network",
                                   seller=users[2],
                                   size="4",
                                   )
    # allEvents = marketsTrading.EBusGetAllEvents(ebus)
    # print(allEvents)


def test_CloseOutTraderSellOrders(
        context
):
    """
    Trader has a Short orders position.
    Other traders trade and the mark price goes below
    traders orders price. Trader must be closed out.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Txfer")["Val"],
        conftest.busEventTypeDict.get("Distressed")["Val"],
        conftest.busEventTypeDict.get("Trade")["Val"],
        conftest.busEventTypeDict.get("PositionSettle")["Val"],
    ]

    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=5,
                                 price=20,
                                 side="Buy",
                                 trader=context["traders"][7],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=5,
                                 price=20,
                                 side="Sell",
                                 trader=context["traders"][8],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    # time.sleep(5)
    # CheckMarketData(marketId=context["MarketID_Enacted"],
    #                 markPrice=20,
    #                 openInterest=188)
    for i in range(0, 2):
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=2,
                                     price=50,
                                     side="Sell",
                                     trader=context["traders"][9],
                                     tforce="GTC",
                                     )
    for i in range(0, 2):
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=2,
                                     price=20,
                                     side="Sell",
                                     trader=users[4],
                                     tforce="GTC",
                                     )
        ordersMod.Limit_Order_Submit(context,
                                     market=context["MarketID_Enacted"],
                                     size=2,
                                     price=20,
                                     side="Buy",
                                     trader=context["traders"][10],
                                     tforce="GTC",
                                     )
    time.sleep(5)
    # CheckMarketData(marketId=context["MarketID_Enacted"],
    #                 markPrice=20,
    #                 openInterest=192)
    assert (
            marketsTrading.CheckTradesForParty(context,
                                               partyId=traders[9], direction="buyer", nettradeType="CloseOutGood"
                                               )
            == 2
    )
    assert (
            marketsTrading.CheckTradesForParty(context,
                                               partyId=users[4], direction="seller", nettradeType="CloseOutBad"
                                               )
            == 1
    )
    marketsTrading.CheckNetworkOrder(context, partyId=users[4], side="Buy")
    marketsTrading.CheckPositionsForParty(context,
                                          users[4], openVolume=0, unrealisedPNL=0, realisedPNL=-102, averageEntryPrice=0
                                          )
    accountsMod.CheckTraderAcctBal(context, users[4], context["AssetID_Enacted"], "General", 0)
    accountsMod.CheckMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Insurance",
        asset=context["AssetID_Enacted"],
        balance="38",
    )
    # AssertMarkPrice( context["MarketID_Enacted"], '20')
    marketsTrading.AssertLastTrade(context,
                                   marketId=context["MarketID_Enacted"],
                                   price="50",
                                   buyer=users[4],
                                   seller="network",
                                   size="4",
                                   )
    ebus = utils.events_bus_sub(evtBusTypeList,
                                marketId=context["MarketID_Enacted"])

    allEvents = marketsTrading.EBusGetAllEvents(ebus)
    txfrList = marketsTrading.GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=context["walletsPubKeys"][users[4]],
        toAcct=context["walletsPubKeys"][users[4]],
    )
    assert (conftest.txferTypeDict.get("Confiscated")["Name"], 38) in txfrList
    # TO DO
    # assert marketsTrading.FindTradeInEventBus(context,
    #     allEvents, sOrdId=ord_id, buyer='network',
    #     seller=traders[9],
    #     price=50, size=2, bmkrFee=smkrFee,
    #     binfraFee=sinfraFee,
    #     bliqFee=sliqFee)


def test_TradesByMarket(context):
    """
    Check trades for the market.
    """
    request = trd.TradesByMarketRequest(market_id=context["MarketID_Enacted"])
    response = grpc_stub_trd_data().TradesByMarket(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert len(jsons["trades"]) > 0


def test_FillGTT_ToIOC(
        context
):
    """
    GTT trade is matched with an IOC trade
    """
    oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], "openInterest")
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=5,
                                 price=1000,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    ord_ref = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=5,
                                           price=1000,
                                           side="Sell",
                                           trader=context["traders"][1],
                                           tforce="GTT",
                                           expireInSecs=120,
                                           )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][1],
                                          ordRef=ord_ref,
                                          size=5,
                                          status="Filled",
                                          tforce="GTT",
                                          ordtype="Limit",
                                          )
    assert ord_id is not None
    time.sleep(3)
    assert marketsTrading.CheckTradeByOrderId(
        direction="sell",
        orderId=ord_id,
        buyer=traders[0],
        seller=traders[1],
        price="1000",
        size="5",
    )
    time.sleep(3)
    new_oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], "openInterest")
    assert new_oi == oi + 5, "OpenInterest mismatch"
    assert 1000 == marketsTrading.GetMarketData(context["MarketID_Enacted"], "markPrice")
    # CheckMarketData(marketId=context["MarketID_Enacted"],
    #                 markPrice=100,
    #                 openInterest=242)


def test_FillGTT_ToFOK(
        context
):
    """
    GTT trade is matched with an FOK trade
    """
    oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], "openInterest")
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=8,
                                 price=1700,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    ord_ref = ordersMod.Market_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=8,
                                            side="Sell",
                                            trader=context["traders"][1],
                                            tforce="FOK",
                                            )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][1],
                                          ordRef=ord_ref,
                                          size=8,
                                          status="Filled",
                                          tforce="FOK",
                                          ordtype="Market",
                                          )
    assert ord_id is not None
    time.sleep(2)
    assert marketsTrading.CheckTradeByOrderId(
        direction="sell",
        orderId=ord_id,
        buyer=traders[0],
        seller=traders[1],
        price="1700",
        size="8",
    )
    time.sleep(3)
    new_oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], "openInterest")
    assert new_oi == oi + 8, "OpenInterest mismatch"
    assert 1700 == marketsTrading.GetMarketData(context["MarketID_Enacted"], "markPrice")


def test_MultiCloseOutTradersBuy(
        context
):
    """
      Two traders has a Long orders position.
      Other traders trade and the mark price goes below
      traders orders price. Traders must be closed out.
      """
    ruser_4 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_4, good_pass)
    context["walletsPubKeys"][ruser_4] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_4, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=500000
    )
    ruser_5 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_5, good_pass)
    context["walletsPubKeys"][ruser_5] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_5, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100
    )
    ruser_x = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_x, good_pass)
    context["walletsPubKeys"][ruser_x] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_x, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100
    )
    ruser_6 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_6, good_pass)
    context["walletsPubKeys"][ruser_6] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_6, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
    )
    ruser_y = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_y, good_pass)
    context["walletsPubKeys"][ruser_y] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_y, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
    )
    ruser_10 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_10, good_pass)
    context["walletsPubKeys"][ruser_10] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_10, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
    )
    ruser_11 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_11, good_pass)
    context["walletsPubKeys"][ruser_11] = pubKey
    astsMod.DepositAsset(context,
        partyId=ruser_11, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
    )

    Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=5,
        price=100,
        side="Buy",
        trader=ruser_10,
        tforce="GTT",
        expireInSecs=120,
    )
    Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=5,
        price=100,
        side="Sell",
        trader=ruser_11,
        tforce="GTT",
        expireInSecs=120,
    )
    logging.info("Step1. Trade orders at markPrice 150")
    for i in range(0, 2):
        Limit_Order_Submit(
            market=context["MarketID_Enacted"],
            size=2,
            price=150,
            side="Buy",
            trader=ruser_4,
            tforce="GTC",
        )
    for i in range(0, 2):
        Limit_Order_Submit(
            market=context["MarketID_Enacted"],
            size=2,
            price=150,
            side="Buy",
            trader=ruser_5,
            tforce="GTC",
        )
        Limit_Order_Submit(
            market=context["MarketID_Enacted"],
            size=2,
            price=150,
            side="Sell",
            trader=ruser_6,
            tforce="GTC",
        )
    for i in range(0, 2):
        Limit_Order_Submit(
            market=context["MarketID_Enacted"],
            size=2,
            price=150,
            side="Buy",
            trader=ruser_x,
            tforce="GTC",
        )
        Limit_Order_Submit(
            market=context["MarketID_Enacted"],
            size=2,
            price=150,
            side="Sell",
            trader=ruser_y,
            tforce="GTC",
        )
    logging.info(
        "Step2. Trade orders at markPrice 120 " "creating volume for traders closeout"
    )
    Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=33,
        price=120,
        side="Buy",
        trader=ruser_10,
        tforce="GTC",
    )
    ordersMod.Market_Order_Submit(context,
                                  market=context["MarketID_Enacted"],
                                  size=25,
                                  side="Sell",
                                  trader=ruser_11,
                                  tforce="FOK",
                                  )
    # allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    logging.info("Step3. Check trade for a Liquidity sourcing trader")
    assert (
            CheckTradesForParty(
                partyId=ruser_10, direction="seller", nettradeType="CloseOutGood"
            )
            == 1
    )
    logging.info("Step4. Check trade for a distressed trader")
    assert (
            CheckTradesForParty(
                partyId=ruser_5, direction="buyer", nettradeType="CloseOutBad"
            )
            == 1
    )
    logging.info("Step5. Check closeout network trade")
    assert CheckNetworkOrder(partyId=ruser_5, side="Sell") == 1
    logging.info("Step6. Check trade for another distressed trader")
    assert (
            CheckTradesForParty(
                partyId=ruser_x, direction="buyer", nettradeType="CloseOutBad"
            )
            == 1
    )
    logging.info("Step7. Check another closeout network trade")
    assert CheckNetworkOrder(partyId=ruser_x, side="Sell") == 1
    logging.info("Step8. Check closed out party positions are 0" " and negative PnL")
    CheckPositionsForParty(
        ruser_5, openVolume=0, unrealisedPNL=0, realisedPNL=-104, averageEntryPrice=0
    )
    logging.info("Step9. Check General acc bal = 0")
    CheckTraderAcctBal(ruser_5, context["AssetID_Enacted"], "General", 0)
    logging.info(
        "Step10. Check another closed out party positions are 0" " and negative PnL"
    )
    CheckPositionsForParty(
        ruser_x, openVolume=0, unrealisedPNL=0, realisedPNL=-104, averageEntryPrice=0
    )
    logging.info("Step11. Check other closed out trader General acc bal = 0")
    CheckTraderAcctBal(ruser_x, context["AssetID_Enacted"], "General", 0)
    logging.info("Step12. Check Insurance acc bal = 0")
    CheckMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Insurance",
        asset=context["AssetID_Enacted"],
        balance="0",
    )
    logging.info("Step13. Check markPrice updated")
    AssertMarkPrice(context["MarketID_Enacted"], "120")
    logging.info("Step14. Check last trade is distressed trader " " closeout")
    AssertLastTrade(
        marketId=context["MarketID_Enacted"],
        price="120",
        buyer="network",
        seller=ruser_x,
        size="4",
    )


def test_NoTradeGTC_ToStopped(
        context
):
    """
    GTC order is not matched with Rejected order
    """
    mprice = int(marketsTrading.GetMarkPrice(marketId=context["MarketID_Enacted"]))
    ord_ref = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=20,
                                           price=mprice * 5,
                                           side="Buy",
                                           trader=context["traders"][3],
                                           tforce="GTC",
                                           )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][3],
                                          ordRef=ord_ref,
                                          size=20,
                                          status="Active",
                                          tforce="GTC",
                                          ordtype="Limit",
                                          )
    assert ord_id is not None
    ord_ref = ordersMod.Market_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=2000,
                                            side="Sell",
                                            trader=context["traders"][4],
                                            tforce="FOK",
                                            )
    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][4],
                                        ordRef=ord_ref,
                                        size=2000,
                                        side="Sell",
                                        status="Stopped",
                                        tforce="FOK",
                                        ordtype="Market",
                                        )
    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id,
                           marketId=context["MarketID_Enacted"],
                           partyId=traders[3],
                           size="20",
                           price=str(mprice * 5),
                           remaining="20",
                           tif="GTC",
                           status="Active",
                           side="Buy",
                           kind="Limit",
                           )


def test_NoTradeGTC_ToExpiredGTT(
        context
):
    """
    GTC order is not matched with GTT
    order that has Expired.
    """
    mprice = int(marketsTrading.GetMarkPrice(marketId=context["MarketID_Enacted"]))
    # print(mprice)
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=20,
                                 price=mprice * 10,
                                 side="Buy",
                                 trader=context["traders"][3],
                                 tforce="GTT",
                                 expireInSecs=4,
                                 )
    time.sleep(5)
    ord_ref = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=20,
                                           side="Sell",
                                           price=mprice * 10,
                                           trader=context["traders"][4],
                                           tforce="GTC",
                                           )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][4],
                                          ordRef=ord_ref,
                                          size=20,
                                          side="Sell",
                                          status="Active",
                                          tforce="GTC",
                                          ordtype="Limit",
                                          )

    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id,
                           marketId=context["MarketID_Enacted"],
                           partyId=traders[4],
                           size="20",
                           price=str(mprice * 10),
                           tif="GTC",
                           status="Active",
                           side="Sell",
                           kind="Limit",
                           )
    marketsTrading.CheckMarketData(marketId=context["MarketID_Enacted"], markPrice=100)


@pytest.mark.parametrize(
    "order_param",
    (
            [
                [
                    19,
                    10,
                    "Buy",
                    traders[11],
                    "GTC",
                    19,
                    500,
                    "Sell",
                    traders[12],
                    "GTC",
                    19,
                    12,
                    "Buy",
                    traders[13],
                    "GTC",
                    19,
                    12,
                    "Sell",
                    traders[14],
                    "GTC",
                    38,
                    9272,
                ]
            ]
    ),
    indirect=True,
)
def test_FullyFillPosFees(
        context, order_param
):
    """
    Check Positions, Infra, Liquidity, OpenInterest when orders are
    fully matched.
    """
    infraFeeAccBal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    liqFeeAccBal = accountsMod.GetMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
    )
    oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], "openInterest")
    # pos_sub_1 = asyncio.get_event_loop(). \
    #     run_in_executor(_executor,
    #                     party_positions_sub,
    #                     context["walletsPubKeys"][order_param[3]],
    #                     grpc_stub_trd_data)
    pos_sub_2 = conftest.party_positions_sub(
        pubKey=context["walletsPubKeys"][order_param[8]]
    )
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
    # marketsTrading.AssertPositions(context,pos_sub_1,
    #                 partyId=order_param[3],
    #                 openVol=order_param[0],
    #                 avgEntryPrc=order_param[1],
    #                 realisedPnL=0,
    #                 unrealisedPnL=0)
    marketsTrading.AssertPositions(context,
                                   pos_sub_2,
                                   partyId=order_param[8],
                                   openVol=-int(order_param[5]),
                                   avgEntryPrc=order_param[6],
                                   realisedPnL=0,
                                   unrealisedPnL=0,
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
    # marketsTrading.AssertPositions(context,pos_sub_1,
    #                 partyId=order_param[3],
    #                 openVol=order_param[0],
    #                 avgEntryPrc=order_param[1],
    #                 realisedPnL=0,
    #                 unrealisedPnL=order_param[20])

    marketsTrading.AssertPositions(context,
                                   pos_sub_2,
                                   partyId=order_param[8],
                                   openVol=-int(order_param[5]),
                                   avgEntryPrc=order_param[6],
                                   realisedPnL=0,
                                   unrealisedPnL=order_param[21],
                                   )
    time.sleep(3)
    infrBal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    infraFeeAccBal += 13
    assert infrBal == infraFeeAccBal, "InfrafeeAcc Bal. expected: {} Got: {}".format(
        infraFeeAccBal, infrBal
    )
    liqFeeAccBal += 3171
    currliqbal = accountsMod.GetMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
    )
    assert currliqbal == liqFeeAccBal, "LiqfeeAcc Bal. expected: {} Got: {}".format(
        liqFeeAccBal, currliqbal
    )
    new_oi = marketsTrading.GetMarketData(context["MarketID_Enacted"], "openInterest")
    assert new_oi == oi + 38, "OpenInterest mismatch"


@pytest.mark.parametrize(
    "order_param",
    (
            [
                [
                    10,
                    15,
                    "Buy",
                    traders[15],
                    "GTC",
                    10,
                    "Sell",
                    traders[16],
                    "IOC",
                    15,
                    20,
                    "Buy",
                    traders[17],
                    "GTC",
                    20,
                    20,
                    "Sell",
                    traders[18],
                    "GTC",
                    10,
                    25,
                    "Buy",
                    traders[17],
                    "GTC",
                    10,
                    20,
                    "Sell",
                    traders[15],
                    "GTC",
                    5,
                    15,
                    50,
                    50,
                    25,
                    21,
                    0,
                    100,
                    5,
                    "Buy",
                    traders[16],
                    "IOC",
                ]
            ]
    ),
    indirect=True,
)
def test_PartialFills(
        context, order_param
):
    """
    Check Positions, Infra, Liquidity, OpenInterest when orders are
    partially matched.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get("MarketData")["Val"],
        conftest.busEventTypeDict.get("Account")["Val"],
        conftest.busEventTypeDict.get("Trade")["Val"],
        conftest.busEventTypeDict.get("PositionSettle")["Val"],
    ]

    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[0],
                                 price=order_param[1],
                                 side=order_param[2],
                                 trader=order_param[3],
                                 tforce=order_param[4],
                                 )
    ordersMod.Market_Order_Submit(context,
                                  market=context["MarketID_Enacted"],
                                  size=order_param[5],
                                  side=order_param[6],
                                  trader=order_param[7],
                                  tforce=order_param[8],
                                  )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[9],
                                 price=order_param[10],
                                 side=order_param[11],
                                 trader=order_param[12],
                                 tforce=order_param[13],
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[14],
                                 price=order_param[15],
                                 side=order_param[16],
                                 trader=order_param[17],
                                 tforce=order_param[18],
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[19],
                                 price=order_param[20],
                                 side=order_param[21],
                                 trader=order_param[22],
                                 tforce=order_param[23],
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[24],
                                 price=order_param[25],
                                 side=order_param[26],
                                 trader=order_param[27],
                                 tforce=order_param[28],
                                 )
    # marketsTrading.AssertPositions(context,pos_sub_1,
    #                 partyId=order_param[3],
    #                 openVol=order_param[29],
    #                 avgEntryPrc=order_param[30],
    #                 realisedPnL=order_param[31],
    #                 unrealisedPnL=order_param[32])
    # marketsTrading.AssertPositions(context,pos_sub_2,
    #                 partyId=order_param[12],
    #                 openVol=order_param[33],
    #                 avgEntryPrc=order_param[34],
    #                 realisedPnL=order_param[35],
    #                 unrealisedPnL=order_param[36])

    # assert CheckMrktDataStream(ebus, marketId=context["MarketID_Enacted"],
    #                            markPrice=25,
    #                            openInt=398,
    #                            mrktStatus='Continuous') is True
    # EBusMarketAccounts(ebus, marketId='!',
    #                    asset=context["AssetID_Enacted"],
    #                    accType='Infra',
    #                    balance=1065)
    # EBusMarketAccounts(ebus,
    #                    marketId=context["MarketID_Enacted"],
    #                    accType='Liquidity',
    #                    asset=context["AssetID_Enacted"],
    #                    balance='313358')
    ordersMod.Market_Order_Submit(context,
                                  market=context["MarketID_Enacted"],
                                  size=order_param[37],
                                  side=order_param[38],
                                  trader=order_param[39],
                                  tforce=order_param[40],
                                  )

    ebus = utils.events_bus_sub(evtBusTypeList,
                                marketId=context["MarketID_Enacted"])
    allEvents = marketsTrading.EBusGetAllEvents(ebus)
    # print(allEvents)
    liqaccbalList = marketsTrading.GetAccBalListFromEBus(
        allEvents,
        asset=context["AssetID_Enacted"],
        marketId=context["MarketID_Enacted"],
        accType="Liquidity",
        owner="*",
    )
    infraaccbalList = marketsTrading.GetAccBalListFromEBus(
        allEvents, asset=context["AssetID_Enacted"], accType="Infra", owner="*"
    )
    # mdList = ['markPrice', 'openInterest', 'marketTradingMode']
    # GetMDatalListFromEBus(eventsList=allEvents, mdList=mdList,
    #                       marketId=context["MarketID_Enacted"],
    #                       )
    # assert CheckMrktDataStream(ebus, marketId=context["MarketID_Enacted"],
    #                            markPrice=20,
    #                            openInt=393,
    #                            mrktStatus='Continuous') is True


@pytest.mark.parametrize(
    "order_param",
    (
            [
                [
                    10,
                    15,
                    "Buy",
                    traders[19],
                    "GTC",
                    10,
                    "Sell",
                    traders[19],
                    "IOC",
                    15,
                    20,
                    "Buy",
                    traders[19],
                    "GTC",
                    20,
                    20,
                    "Sell",
                    traders[19],
                    "GTC",
                    10,
                    25,
                    "Buy",
                    traders[19],
                    "GTC",
                    10,
                    20,
                    "Sell",
                    traders[19],
                    "GTC",
                ]
            ]
    ),
    indirect=True,
)
def test_MultiWashTrades(
        context, order_param
):
    # evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_MARKET_DATA,
    #                   events.BusEventType.BUS_EVENT_TYPE_ACCOUNT]
    # ebus = utils.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList)
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[0],
                                 price=order_param[1],
                                 side=order_param[2],
                                 trader=order_param[3],
                                 tforce=order_param[4],
                                 )
    ordersMod.Market_Order_Submit(context,
                                  market=context["MarketID_Enacted"],
                                  size=order_param[5],
                                  side=order_param[6],
                                  trader=order_param[7],
                                  tforce=order_param[8],
                                  )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[9],
                                 price=order_param[10],
                                 side=order_param[11],
                                 trader=order_param[12],
                                 tforce=order_param[13],
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[14],
                                 price=order_param[15],
                                 side=order_param[16],
                                 trader=order_param[17],
                                 tforce=order_param[18],
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[19],
                                 price=order_param[20],
                                 side=order_param[21],
                                 trader=order_param[22],
                                 tforce=order_param[23],
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[24],
                                 price=order_param[25],
                                 side=order_param[26],
                                 trader=order_param[27],
                                 tforce=order_param[28],
                                 )
    # assert CheckMrktDataStream(ebus, marketId=context["MarketID_Enacted"],
    #                            markPrice=20,
    #                            openInt=393,
    #                            mrktStatus='Continuous') is True
    marketsTrading.CheckPositionsForParty(context,
                                          order_param[3],
                                          openVolume=0,
                                          unrealisedPNL=0,
                                          realisedPNL=0,
                                          averageEntryPrice=0,
                                          )
    # EBusMarketAccounts(ebus, marketId='!',
    #                    asset=context["AssetID_Enacted"],
    #                    accType='Infra',
    #                    balance=1066)
    # EBusMarketAccounts(ebus,
    #                    marketId=context["MarketID_Enacted"],
    #                    accType='Liquidity',
    #                    asset=context["AssetID_Enacted"],
    #                    balance='313388')


@pytest.mark.parametrize(
    "order_param",
    (
            [
                [
                    10,
                    10000,
                    "Buy",
                    traders[20],
                    "GTC",
                    10,
                    "Sell",
                    traders[21],
                    "IOC",
                    15,
                    11000,
                    "Buy",
                    traders[20],
                    "GTC",
                    20,
                    11000,
                    "Sell",
                    traders[21],
                    "GTC",
                    10,
                    12000,
                    "Buy",
                    traders[22],
                    "GTC",
                    10,
                    12000,
                    "Sell",
                    traders[21],
                    "GTC",
                    15,
                    12000,
                    "Sell",
                    traders[21],
                    "GTC",
                    10,
                    12000,
                    "Buy",
                    traders[22],
                    "GTC",
                ]
            ]
    ),
    indirect=True,
)
def test_CheckMakeRecFees(
        context, order_param
):
    """
    Check transfer fees for the Recv and Maker.
    Check fees credited/debited to
    General and Margin accounts.
    """
    global transferStrm
    transferStrm = conftest.transfers_subscribe_req()
    # evtBusTypeList = [
    #     conftest.busEventTypeDict.get('Account')['Val']]
    # ebus = utils.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList)
    smkrFee = math.ceil(float(pytest.Mfee * 1000 * order_param[0]))
    # sinfraFee = \
    # math.ceil(float(pytest.Ifee * order_param[1] * order_param[0]))
    # sliqFee = float(pytest.Lfee * order_param[1] * order_param[0])
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[0],
                                 price=order_param[1],
                                 side=order_param[2],
                                 trader=order_param[3],
                                 tforce=order_param[4],
                                 )
    ordersMod.Market_Order_Submit(context,
                                  market=context["MarketID_Enacted"],
                                  size=order_param[5],
                                  side=order_param[6],
                                  trader=order_param[7],
                                  tforce=order_param[8],
                                  )
    assert accountsMod.CheckBalTransfers(
        transferStrm,
        txfrRef="PayMakerFee",
        asset=context["AssetID_Enacted"],
        accType="Maker",
        bal=smkrFee,
    )
    assert accountsMod.CheckBalTransfers(
        transferStrm,
        txfrRef="RecMakerFee",
        asset=context["AssetID_Enacted"],
        accType="General",
        bal=smkrFee,
    ), True
    # EBusMarketAccounts(ebus, marketId='!',
    #                    asset=context["AssetID_Enacted"],
    #                    accType='Infra',
    #                    balance=1077)
    smkrFee = math.ceil(float(pytest.Mfee * order_param[0] * 25))
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[9],
                                 price=order_param[10],
                                 side=order_param[11],
                                 trader=order_param[12],
                                 tforce=order_param[13],
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[14],
                                 price=order_param[15],
                                 side=order_param[16],
                                 trader=order_param[17],
                                 tforce=order_param[18],
                                 )
    assert accountsMod.CheckBalTransfers(
        transferStrm,
        txfrRef="PayMakerFee",
        asset=context["AssetID_Enacted"],
        accType="Maker",
        bal=smkrFee,
    )
    assert accountsMod.CheckBalTransfers(
        transferStrm,
        txfrRef="RecMakerFee",
        asset=context["AssetID_Enacted"],
        accType="General",
        bal=smkrFee,
    )
    # EBusMarketAccounts(ebus, marketId='!',
    #                    asset=context["AssetID_Enacted"],
    #                    accType='Infra',
    #                    balance=1142)
    bmkrFee = math.ceil(float(pytest.Mfee * order_param[19] * 1000))
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[19],
                                 price=order_param[20],
                                 side=order_param[21],
                                 trader=order_param[22],
                                 tforce=order_param[23],
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[24],
                                 price=order_param[25],
                                 side=order_param[26],
                                 trader=order_param[27],
                                 tforce=order_param[28],
                                 )
    assert accountsMod.CheckBalTransfers(
        transferStrm,
        txfrRef="PayMakerFee",
        asset=context["AssetID_Enacted"],
        accType="Maker",
        bal=bmkrFee,
    )
    assert accountsMod.CheckBalTransfers(
        transferStrm,
        txfrRef="RecMakerFee",
        asset=context["AssetID_Enacted"],
        accType="General",
        bal=bmkrFee,
    )
    # EBusMarketAccounts(ebus, marketId='!',
    #                    asset=context["AssetID_Enacted"],
    #                    accType='Infra',
    #                    balance=1252)
    smkrFee = math.ceil(float(pytest.Mfee * order_param[19] * 11000) / 2)
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[29],
                                 price=order_param[30],
                                 side=order_param[31],
                                 trader=order_param[32],
                                 tforce=order_param[33],
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[34],
                                 price=order_param[35],
                                 side=order_param[36],
                                 trader=order_param[37],
                                 tforce=order_param[38],
                                 )
    assert accountsMod.CheckBalTransfers(
        transferStrm,
        txfrRef="PayMakerFee",
        asset=context["AssetID_Enacted"],
        accType="Maker",
        bal=smkrFee,
    )
    assert accountsMod.CheckBalTransfers(
        transferStrm,
        txfrRef="RecMakerFee",
        asset=context["AssetID_Enacted"],
        accType="General",
        bal=smkrFee,
    )
    # EBusMarketAccounts(ebus, marketId='!',
    #                    asset=context["AssetID_Enacted"],
    #                    accType='Infra',
    #                    balance=1307)


def test_MultiMarketTrades(
        context
):
    """
    Trading is occuring across different Markets.
    Fees account balances are correctly updated.
    """
    (builtinMfee, builtinLfee, builtinIfee) = marketsTrading.GetFeeFactorForMarket(
        context["MrktID_1_Enacted"]
    )

    ruser = utils.stringRand(10)
    pubKey = walletsMod.walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    astsMod.astsMod.DepositAsset(context,context,
                         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000000
                         )
    ruser_1 = utils.stringRand(10)
    pubKey = walletsMod.walletsMod.wallet_create_auth(ruser_1, good_pass)
    context["walletsPubKeys"][ruser_1] = pubKey
    astsMod.astsMod.DepositAsset(context,context,
                         partyId=ruser_1, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000000
                         )
    ruser_2 = utils.stringRand(10)
    pubKey = walletsMod.walletsMod.wallet_create_auth(ruser_2, good_pass)
    context["walletsPubKeys"][ruser_2] = pubKey
    astsMod.astsMod.DepositAsset(context,context,
                         partyId=ruser_2, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000000
                         )
    smkrFee = math.ceil(float(pytest.Mfee * 10000 * 5))
    sinfraFee = math.ceil(float(pytest.Ifee * 10000 * 5))
    sliqFee = math.ceil(float(pytest.Lfee * 10000 * 5))
    bmkrFee_1 = math.ceil(float(builtinMfee * 5000 * 10))
    binfraFee_1 = math.ceil(float(builtinIfee * 5000 * 10))
    bliqFee_1 = math.ceil(float(builtinLfee * 5000 * 10))
    infraFeeAccBal = int(marketsTrading.GetInfraAccountBal(context["AssetID_Enacted"]))
    liqFeeAccBal = accountsMod.GetMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
    )
    tstrm = conftest.trades_subscribe_req(
        marketId=context["MarketID_Enacted"],
        pubKey=context["walletsPubKeys"][ruser])

    tstrm_1 = conftest.trades_subscribe_req(
        marketId=context["MrktID_1_Enacted"],
        pubKey=context["walletsPubKeys"][ruser])

    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   size=5,
                                                   price=10000,
                                                   side="Buy",
                                                   trader=ruser,
                                                   tforce="GTC",
                                                   confirm_order=True
                                                   )
    assert ord_id is not None
    ord_ref, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                                     market=context["MrktID_1_Enacted"],
                                                     size=10,
                                                     price=5000,
                                                     side="Sell",
                                                     trader=ruser,
                                                     tforce="GTC",
                                                     confirm_order=True
                                                     )
    assert ord_id_1 is not None
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=5,
                                 price=10000,
                                 side="Sell",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    infraFeeAccBal += sinfraFee
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MrktID_1_Enacted"],
                                 size=10,
                                 price=5000,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )
    infraFeeAccBal += binfraFee_1
    assert (
            marketsTrading.CheckTrade(context,
                                      tstrm, bOrdId=ord_id, smkrFee=smkrFee, sinfraFee=sinfraFee, sliqFee=sliqFee
                                      )
            is True
    )
    liqFeeAccBal += sliqFee
    assert (
            marketsTrading.CheckTrade(context,
                                      tstrm_1,
                                      sOrdId=ord_id_1,
                                      bmkrFee=bmkrFee_1,
                                      binfraFee=binfraFee_1,
                                      bliqFee=bliqFee_1,
                                      )
            is True
    )
    time.sleep(2)
    infrBal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    assert infrBal == infraFeeAccBal, "InfrafeeAcc Bal. expected: {} Got: {}".format(
        infraFeeAccBal, infrBal
    )
    accountsMod.CheckMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
        balance=liqFeeAccBal,
    )
    # CheckMarketData(marketId=context["MarketID_Enacted"],
    #                 markPrice=10000,
    #                 openInterest=445)
    # CheckMarketData(marketId=context["MrktID_1_Enacted"],
    #                 markPrice=5000,
    #                 openInterest=15)


def test_SubmitInvalidTiFs(context):
    """
    Submits both Limit and Market
    GFA orders during Continuous trading.
    Orders are Rejected as the trading mode
    is Continuous.
    """

    ord_ref = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=5,
                                           side="Sell",
                                           price=10000,
                                           trader=context["traders"][1],
                                           tforce="GFA",
                                           )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][1],
                                         ordRef=ord_ref,
                                         size=5,
                                         side="Sell",
                                         status="Rejected",
                                         reason="GFADuringContinuous",
                                         tforce="GFA",
                                         ordtype="Limit",
                                         )
            is not None
    )

    ordersMod.Sub_Args_Order(context,
                             trader=context["traders"][1],
                             marketId=context["MarketID_Enacted"],
                             size=10,
                             side="Buy",
                             ordType="Market",
                             tif="GFA",
                             errMsg="invalid time in force for market order",
                             )


def test_Fill_GFN_To_GFN(
        context
):
    """
    GFN order is submitted and it trades
    with another GFN order.
    Correct Fees are generated on the trade.
    """
    mprice = int(marketsTrading.GetMarkPrice(marketId=context["MarketID_Enacted"]))
    smkrFee = math.ceil(float(pytest.Mfee * mprice * 10))
    sinfraFee = math.ceil(float(pytest.Ifee * mprice * 10))
    sliqFee = math.ceil(float(pytest.Lfee * mprice * 10))

    tstrm = conftest.trades_subscribe_req(
        marketId=context["MarketID_Enacted"],
        pubKey=context["walletsPubKeys"][traders[0]])


    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=10,
                                 price=mprice,
                                 side="Buy",
                                 trader=context["traders"][1],
                                 tforce="GFN",
                                 )
    ord_ref_1, ord_id = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=10,
                                             price=mprice,
                                             side="Sell",
                                             trader=context["traders"][0],
                                             tforce="GFN",
                                            confirm_order=True
                                             )
    assert (
            marketsTrading.CheckTrade(context,
                                      tstrm,
                                      sOrdId=ord_id,
                                      buyer=traders[1],
                                      seller=traders[0],
                                      price=mprice,
                                      size=10,
                                      smkrFee=smkrFee,
                                      sinfraFee=sinfraFee,
                                      sliqFee=sliqFee,
                                      )
            is True
    )


@pytest.mark.parametrize("param_req", ["IOC", "FOK"], indirect=True)
def test_Fill_GFN_To_IOC_FOK(
        context,
        param_req
):
    """
    GFN order is submitted and it trades
    with another IOC/FOK order.
    Correct Fees are generated on the trade.
    """
    mprice = int(marketsTrading.GetMarkPrice(marketId=context["MarketID_Enacted"]))
    smkrFee = math.ceil(float(pytest.Mfee * mprice * 10))
    sinfraFee = math.ceil(float(pytest.Ifee * mprice * 10))
    sliqFee = math.ceil(float(pytest.Lfee * mprice * 10))
    evtBusTypeList = [conftest.busEventTypeDict.get("Trade")["Val"]]

    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=10,
                                 side="Buy",
                                 price=mprice,
                                 trader=context["traders"][1],
                                 tforce="GFN",
                                 )
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=10,
                                             side="Sell",
                                             price=mprice,
                                             trader=context["traders"][0],
                                             tforce=param_req,
                                             )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][0],
                                          size=10,
                                          price=int(mprice),
                                          status="Filled",
                                          ordRef=ord_ref_1,
                                          tforce=param_req,
                                          ordtype="Limit",
                                          )
    ebus = utils.events_bus_sub(evtBusTypeList,
                                marketId=context["MarketID_Enacted"])
    assert (
            marketsTrading.EBusTrades(
                ebus,
                sOrdId=ord_id,
                buyer=traders[1],
                seller=traders[0],
                price=mprice,
                size=10,
                smkrFee=smkrFee,
                sinfraFee=sinfraFee,
                sliqFee=sliqFee,
            )
            is True
    )


# @pytest.mark.trd
# def test_Fill_GFN_To_GFN(
#         grpc_stub_trd_data,
#         CheckTrade, CheckOrderOnStream,
#         Limit_Order_Submit,
#         GetMarkPrice
# ):
#     """
#     GFN order is submitted and it trades
#     with another GFN order.
#     Correct Fees are generated on the trade.
#     """
#     ordersMod.Limit_Order_Submit(context,market=context["MarketID_Enacted"],
#                        size=15,
#                        price=20,
#                        side='Buy',
#                        trader=context["traders"][1],
#                        tforce='GFN')
#     ordersMod.Limit_Order_Submit(context,market=context["MarketID_Enacted"],
#                        size=15,
#                        price=12000,
#                        side='Sell',
#                        trader=context["traders"][2],
#                        tforce='GFN')
#     time.sleep(3)


@pytest.mark.parametrize(
    "order_param",
    (
            [
                [
                    59,
                    10,
                    "Sell",
                    traders[2],
                    "GFN",
                    10,
                    "Buy",
                    traders[6],
                    "GTC",
                    "bestBidPrice",
                    -10,
                    "bestStaticBidPrice",
                ]
            ]
    ),
    indirect=True,
)
def test_PeggedPassiveBuy(
        context, order_param
):
    """
    Pegged orders are automatically Filled
    as Passive Buys.
    Correct Fees are generated on the trade.
    """
    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[11]))
    expectedPrice = ref + order_param[10]
    smkrFee = math.ceil(float(pytest.Mfee * expectedPrice * 10))
    sinfraFee = math.ceil(float(pytest.Ifee * expectedPrice * 10))
    sliqFee = math.ceil(float(pytest.Lfee * expectedPrice * 10))
    evtBusTypeList = [conftest.busEventTypeDict.get("Trade")["Val"]]
    ebus = utils.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, tmout=15)
    expireAt = None
    if order_param[8] == "GTT":
        expireAt = 60
    ovbef = marketsTrading.GetPartyPosition(context, trader=order_param[7], posFld="openVolume")
    oref = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=order_param[5],
                                         side=order_param[6],
                                         trader=order_param[7],
                                         tforce=order_param[8],
                                         pegRef=order_param[9],
                                         pegOffset=order_param[10],
                                         expireInSecs=expireAt,
                                         )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[7],
                                         size=order_param[5],
                                         ordRef=oref,
                                         tforce=order_param[8],
                                         ordtype="Limit",
                                         pegOrdRef=order_param[9],
                                         pegOrdOff=order_param[10],
                                         )
            is not None
    )
    oref = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=order_param[0],
                                        price=order_param[1],
                                        side=order_param[2],
                                        trader=order_param[3],
                                        tforce=order_param[4],
                                        )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=order_param[3],
                                          size=order_param[0],
                                          price=expectedPrice,
                                          status="Filled",
                                          ordRef=oref,
                                          tforce=order_param[4],
                                          ordtype="Limit",
                                          )
    trades = marketsTrading.EBusGetAllEvents(ebus)
    assert marketsTrading.FindTradeInEventBus(context,
                                              trades,
                                              sOrdId=ord_id,
                                              buyer=order_param[7],
                                              seller=order_param[3],
                                              price=expectedPrice,
                                              size=order_param[5],
                                              smkrFee=smkrFee,
                                              sinfraFee=sinfraFee,
                                              sliqFee=sliqFee,
                                              )
    ovaft = marketsTrading.GetPartyPosition(context, trader=order_param[7], posFld="openVolume")
    assert (int(ovbef) + order_param[5]) == int(ovaft), "OpenVolume mismatch"
    # print(trades)


@pytest.mark.parametrize(
    "order_param",
    (
            [
                [
                    5,
                    "Sell",
                    traders[6],
                    "GTC",
                    "bestOfferPrice",
                    1000,
                    "bestStaticOfferPrice",
                    5,
                    13000,
                    "Sell",
                    traders[2],
                    "GFN",
                    30,
                    14000,
                    "Buy",
                    traders[3],
                    "GTC",
                ]
            ]
    ),
    indirect=True,
)
def test_PeggedPassiveSell(
        context,
        order_param,

):
    """
    Pegged orders are automatically Filled
    as Passive Sells.
    Correct Fees are generated on the trade.
    """
    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    bmkrFee = math.ceil(float(pytest.Mfee * expectedPrice * order_param[0]))
    binfraFee = math.ceil(float(pytest.Ifee * expectedPrice * order_param[0]))
    bliqFee = math.ceil(float(pytest.Lfee * expectedPrice * order_param[0]))
    evtBusTypeList = [conftest.busEventTypeDict.get("Trade")["Val"]]
    ordersMod.Pegged_Order_Submit(context,
                                  market=context["MarketID_Enacted"],
                                  size=order_param[0],
                                  side=order_param[1],
                                  trader=order_param[2],
                                  tforce=order_param[3],
                                  pegRef=order_param[4],
                                  pegOffset=order_param[5],
                                  )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[7],
                                 price=order_param[8],
                                 side=order_param[9],
                                 trader=order_param[10],
                                 tforce=order_param[11],
                                 )
    oref = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=order_param[12],
                                        price=order_param[13],
                                        side=order_param[14],
                                        trader=order_param[15],
                                        tforce=order_param[16],
                                        )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=order_param[15],
                                          size=order_param[12],
                                          side=order_param[14],
                                          price=order_param[13],
                                          status="Filled",
                                          ordRef=oref,
                                          tforce=order_param[16],
                                          ordtype="Limit",
                                          )
    ebus = utils.events_bus_sub(evtBusTypeList,
                                marketId=context["MarketID_Enacted"],
                                tmout=15)
    trades = marketsTrading.EBusGetAllEvents(ebus)
    # print(trades)
    assert marketsTrading.FindTradeInEventBus(context,
                                              trades,
                                              bOrdId=ord_id,
                                              buyer=order_param[15],
                                              seller=order_param[2],
                                              price=order_param[8],
                                              size=order_param[0],
                                              bmkrFee=bmkrFee,
                                              binfraFee=binfraFee,
                                              bliqFee=bliqFee,
                                              )


@pytest.mark.parametrize(
    "order_param",
    (
            [
                [
                    5,
                    "Sell",
                    traders[6],
                    "GTC",
                    "bestOfferPrice",
                    1000,
                    "bestStaticOfferPrice",
                    5,
                    14000,
                    "Sell",
                    traders[5],
                    "GFN",
                    10,
                    15000,
                    "Buy",
                    traders[6],
                    "GFN",
                    6,
                    14000,
                    "Sell",
                    traders[5],
                    "GFN",
                    10,
                    15000,
                    "Buy",
                    traders[6],
                    "GTC",
                ]
            ]
    ),
    indirect=True,
)
def test_NoFillPeggedWashedTrade(
        context,
        order_param,

):
    """
    Pegged order does not get Filled as Washed Trade would be
    be generated.
    """
    for i in range(len(traders)):
        ordersMod.Cancel_Order(context, market=context["MarketID_Enacted"], trader=traders[i])
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=1,
                                 price=10000,
                                 side="Buy",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    oref = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=order_param[0],
                                         side=order_param[1],
                                         trader=order_param[2],
                                         tforce=order_param[3],
                                         pegRef=order_param[4],
                                         pegOffset=order_param[5],
                                         )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=5,
                                 price=14000,
                                 side="Sell",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[7],
                                 price=order_param[8],
                                 side=order_param[9],
                                 trader=order_param[10],
                                 tforce=order_param[11],
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[12],
                                 price=order_param[13],
                                 side=order_param[14],
                                 trader=order_param[15],
                                 tforce=order_param[16],
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[17],
                                 price=order_param[18],
                                 side=order_param[19],
                                 trader=order_param[20],
                                 tforce=order_param[21],
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=order_param[22],
                                 price=order_param[23],
                                 side=order_param[24],
                                 trader=order_param[25],
                                 tforce=order_param[26],
                                 )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[2],
                                         size=order_param[0],
                                         side=order_param[1],
                                         price=0,
                                         ordRef=oref,
                                         status="Parked",
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         pegOrdRef=order_param[4],
                                         pegOrdOff=order_param[5],
                                         )
            is not None
    )


def test_MultiMarketCloseOutTradersBuy(
        context
):
    """
    Traders has a Long position on one market.
    Trader has a Short position on another market.
    Other traders trade and the mark price goes below
    so that Trader must be closed out on one market.
    Trader still has positions on another market.
    """
    ruser_4 = utils.stringRand(10)
    pubKey = walletsMod.walletsMod.wallet_create_auth(ruser_4, good_pass)
    context["walletsPubKeys"][ruser_4] = pubKey
    astsMod.astsMod.DepositAsset(context,context,
                         partyId=ruser_4, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=900000
                         )
    print(ruser_4, pubKey)
    ruser_5 = utils.stringRand(10)
    pubKey = walletsMod.walletsMod.wallet_create_auth(ruser_5, good_pass)
    context["walletsPubKeys"][ruser_5] = pubKey
    astsMod.astsMod.DepositAsset(context,context,
                         partyId=ruser_5, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=2000
                         )
    print(ruser_5, pubKey)
    ruser_10 = utils.stringRand(10)
    pubKey = walletsMod.walletsMod.wallet_create_auth(ruser_10, good_pass)
    context["walletsPubKeys"][ruser_10] = pubKey
    astsMod.astsMod.DepositAsset(context,context,
                         partyId=ruser_10, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
                         )
    ruser_11 = utils.stringRand(10)
    pubKey = walletsMod.walletsMod.wallet_create_auth(ruser_11, good_pass)
    context["walletsPubKeys"][ruser_11] = pubKey
    astsMod.astsMod.DepositAsset(context,context,
                         partyId=ruser_11, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
                         )
    # evtBusTypeList = [conftest.busEventTypeDict.get('Txfer')['Val'],
    #                   conftest.busEventTypeDict.get('Trade')['Val'],
    #                   conftest.busEventTypeDict.get('Account')['Val']]
    # ebus = utils.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList)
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
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MrktID_1_Enacted"],
                                 size=5,
                                 price=1000,
                                 side="Buy",
                                 trader=ruser_10,
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MrktID_1_Enacted"],
                                 size=5,
                                 price=1000,
                                 side="Sell",
                                 trader=ruser_11,
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    time.sleep(3)

    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=4,
                                 price=1500,
                                 side="Buy",
                                 trader=ruser_5,
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=4,
                                 price=1500,
                                 side="Sell",
                                 trader=ruser_4,
                                 tforce="GTC",
                                 )
    # Limit_Order_Submit(market=context["MrktID_1_Enacted"],
    #                    size=4,
    #                    price=1500,
    #                    side='Sell',
    #                    trader=ruser_5,
    #                    tforce='GTC')
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MrktID_1_Enacted"],
                                 size=4,
                                 price=1500,
                                 side="Buy",
                                 trader=ruser_4,
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MrktID_1_Enacted"],
                                 size=4,
                                 price=300,
                                 side="Sell",
                                 trader=ruser_11,
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=4,
                                 price=300,
                                 side="Buy",
                                 trader=ruser_4,
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=4,
                                 price=500,
                                 side="Buy",
                                 trader=ruser_10,
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MrktID_1_Enacted"],
                                 size=4,
                                 price=2500,
                                 side="Sell",
                                 trader=ruser_10,
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=4,
                                 price=500,
                                 side="Sell",
                                 trader=ruser_11,
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MrktID_1_Enacted"],
                                 size=4,
                                 price=2500,
                                 side="Buy",
                                 trader=ruser_4,
                                 tforce="GTC",
                                 )
    # allEvents = marketsTrading.EBusGetAllEvents(ebus)
    # print(allEvents)
    # txfrList = marketsTrading.GetTxfrBalListFromEBus(
    #     allEvents,
    #     fromAcct=context["walletsPubKeys"][ruser_5],
    #     toAcct=context["walletsPubKeys"][ruser_5])
    # assert (conftest.txferTypeDict.get('MtMLoss')['Name'],
    #         2024) in txfrList
    time.sleep(3)

    assert marketsTrading.CheckNetworkOrder(context, partyId=ruser_5, side="Sell") == 1

    marketsTrading.CheckPositionsForParty(context,
                                          ruser_5, openVolume=0, unrealisedPNL=0, realisedPNL=-2024, averageEntryPrice=0
                                          )
    accountsMod.CheckTraderAcctBal(context, ruser_5, context["AssetID_Enacted"], "General", 0)

    accountsMod.CheckMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Insurance",
        asset=context["AssetID_Enacted"],
        balance="0",
    )
    assert accountsMod.GetPartyAccountBal(context, ruser_5, "Margin", context["AssetID_Enacted"]) == "0"
    # AssertMarkPrice(context["MarketID_Enacted"], '100')
    # marketsTrading.AssertLastTrade(context,marketId=context["MarketID_Enacted"],
    #                 price='100',
    #                 buyer='network',
    #                 seller=ruser_x,
    #                 size='4')

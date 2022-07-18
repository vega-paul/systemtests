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
from modules.smartContractsMod import contractMod
from modules.marketTrad import marketsTrading
from modules import *
from tests import conftest
from settings import *
from modules import exceptionHandler
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
import vegaapiclient.generated.vega.events.v1 as events
from modules.utils import utils
from tests.TxfersAndMargins.conftest import *
import random




global traders

scenario_csv = "margins_txfers_with_fees.csv"



@pytest.fixture(autouse=True, scope='module')
def setup(
context
):
    global traders
    traders = []
    dir_path = os.path.dirname(os.path.realpath(__file__))
    testScenList = ReadTestCSVFile(dir_path + "/" + scenario_csv)
    traders = [x for x in testScenList[0] if "Trader" in x]
    if not traders:
        print("Scenario must have traders...Exiting")
        sys.exit(1)
    for trader in traders:
        pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
        astsMod.deposit_asset(context, trader_id=trader, pubKey=pubKey, asset_id="VOTE", amount=1000)
    context["AssetID"] = governMod.NewAsset(context,traders[0], traders[1], maxDep=10000000000)

    step = testScenList[0].get("Step")
    if "Fund" in step:
        for trader in traders:
            act = testScenList[0].get(trader)
            if "Deposit" in act and context["AssetID"]:
                amount = int("".join(filter(lambda d: str.isdigit(d) or d == ".", act)))
                pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
                context["pubkeys"][trader] = pubKey
                astsMod.deposit_asset(context,
                                      trader_id=trader,
                                      pubKey=pubKey,
                                      asset_id=context["AssetID"],
                                      amount=amount,
                                      )
    # Enacted Market
    liqProvDict = dict()
    liqProvDict["provider"] = traders[0]
    liqProvDict["commitment"] = 59000000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "100"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "100"],
    ]
    context["MarketID"] = governMod.propose_new_market(context,
        proposer=traders[0],
        voter=traders[1],
        enactTimeOffset=35,
        state="Passed",
        assetId=context["AssetID"],
        ravp=0.001,
        sgm=2.5,
        mu=0,
        liqProv=liqProvDict,
    )



def test_Margin_Transfers_Fees_Scenario_1(
context
):
    evtBusTypeList = [
        busEventTypeDict.get("Txfer")["Val"],
        busEventTypeDict.get("PositionSettle")["Val"],
        busEventTypeDict.get("Trade")["Val"],
        busEventTypeDict.get("Account")["Val"],
        busEventTypeDict.get("MarginLevs")["Val"],
    ]
    dir_path = os.path.dirname(os.path.realpath(__file__))
    testScenList = ReadTestCSVFile(dir_path + "/" + scenario_csv)
    tlist = [x for x in testScenList[0] if "Trader" in x]
    tradOrdDict = dict()
    for trader in tlist:
        tradOrdDict.setdefault(trader, None)
    eBusAuct = utils.scan_events(
        grpc_stub_trd_data, [busEventTypeDict.get("Auction")["Val"]]
    )
    for testItem in testScenList[1:]:
        print("running step:", testItem.get("Step"))
        if "Wait Auction End" in testItem.get("Step"):
            assert marketsTrading.EBusCheckAuctionEnd(eBusAuct, marketId=context["MarketID"]) is True
        elif "Slippage" in testItem["Step"]:
            stepReorder = {
                k: v
                for k, v in testItem.items()
                if k in traders and testItem[k] != "" and testItem[k][0].isdigit()
            }
            if stepReorder:
                testItem = {
                    k: stepReorder[k] for k in sorted(stepReorder, key=stepReorder.get)
                }
            for trader, val in testItem.items():
                if trader in traders and val != "":
                    print("running trader step: ", trader, testItem[trader])
                    ordDet = testItem[trader].split()
                    ordId = OrderPlacement(
                        ordDet[0],
                        ordDet[1],
                        trader,
                        context["MarketID"],
                        tradOrdDict[trader],
                        slippage=True,
                    )
                    if ordId:
                        tradOrdDict[trader] = ordId
        else:
            for trader in traders:
                eBusMon = utils.scan_events(
                    grpc_stub_trd_data, evtBusTypeList, tmout=20
                )
                if trader in testItem and testItem[trader] != "":
                    print("running trader step: ", trader, testItem[trader])
                    ordDet = testItem[trader].split()
                    ordId = OrderPlacement(
                        ordDet[0],
                        ordDet[1],
                        trader,
                        context["MarketID"],
                        tradOrdDict[trader],
                    )
                    if ordId:
                        tradOrdDict[trader] = ordId
            ValidateAccsTxfersViaEbus(
                eBusMon,
                marketId=context["MarketID"],
                assetId=context["AssetID"],
                expected=testItem,
            )

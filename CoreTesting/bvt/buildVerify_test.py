from concurrent.futures import ThreadPoolExecutor
from CoreTesting import conftest
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
import grpc
import asyncio
from google.protobuf.empty_pb2 import Empty
from CoreTesting import exceptionHandler
import json
import pytest
import time
import math
import requests
from google.protobuf.json_format import MessageToJson

_executor = ThreadPoolExecutor(2)

import logging

LOGGER = logging.getLogger(__name__)

traders = [0] * 10


# for n in range(3):
#     traders.append(conftest.stringRand(10))

def pytest_configure(context):
    context["AssetID_Declined"] = None
    context["AssetID_Open"] = None
    context["AssetID_Passed"] = None
    pytest.AssetID_Rejected = None


def get_test_asset_id(state, context):
    if state == "Declined":
        return context["AssetID_Declined"]
    if state == "Open":
        return context["AssetID_Open"]
    if state == "Passed":
        return context["AssetID_Passed"]
    if state == "Rejected":
        pytest.AssetID_Rejected
    return None


@pytest.fixture(scope="module")
def event_loop():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield loop
    loop.close()


def setup_module(module):
    LOGGER.info("\n***********TEST->%s***********" % (module.__name__))
    return


#
@pytest.fixture(scope="module", autouse=True)
@pytest.mark.asyncio
async def setup_BuiltIn_Asset_Market_Proposal(
        EndAuction, EndOpenAuction, NewMarket, CheckMarketData, GetMarketData, DepositAsset, set_stake_holder,
        pause_until_new_epoch, context):
    #     traders = context["traders"]
    #     yield

    # refresh the enacted market for the tests in case reruns caused auction etc

    # top up balances
    # LOGGER.info('**Topping up Asset balances for all know traders**')
    # await DepositAsset(tDict=context["walletsPubKeys"], assetId=context["AssetID_Enacted"], amount=100000000)
    # LOGGER.info('Topped up Asset balances %s' % context["AssetID_Enacted"], )
    liqProvDict = dict()
    liqProvDict["provider"] = context["stake_holders"][0]
    liqProvDict["commitment"] = 390500
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", -1],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", 1],
    ]
    context["MarketID_Enacted"] = await NewMarket(proposer=context["stake_holders"][0],
                                                  voter=context["stake_holders"][1],
                                                  assetId=context["AssetID_Enacted"], liqProv=liqProvDict,
                                                  closeTimeOffset=12,
                                                  enactTimeOffset=14
                                                  )
    assert context["MarketID_Enacted"] is not None
    EndOpenAuction(context["MarketID_Enacted"], traders, openBook=True)
    EndAuction(context["MarketID_Enacted"], traders, bestBid=50000, bestAsk=100100)
    market_status = ''
    count = 0
    # time.sleep(5)
    while market_status != 'TRADING_MODE_CONTINUOUS' and count < 50:
        market_status = GetMarketData(marketId=context["MarketID_Enacted"], marketData='marketTradMode')
        LOGGER.info("Market is now %s" % market_status)
        time.sleep(1)
        count += 1
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    if count == 50:
        mrk = context["MarketID_Enacted"]
        LOGGER.info(GetMarketData(mrk))
        assert False, f"market {mrk} not continuous"

    # @pytest.mark.asyncio
    # async def setup_BuiltIn_Asset_Market_Proposal(
    #
    #     GetActiveNetworkOrder,
    #     grpc_stub_trd_data,
    #     DepositAsset,
    #     NewAsset,
    #     NewMarket,
    #     EndOpenAuction,
    #     EndAuction,
    #     wallet_create_auth,
    #     CheckMarketData,
    #     NewMarket_Proposal_Chain_Submission,
    #     GetFeeFactorForMarket,
    #     EBusGetAllEvents,
    # ):
    # LOGGER.info('Setup traders')
    # tradersDict = {}
    # for trader in traders:
    #     pubKey = wallet_create_auth(trader, conftest.good_pass)
    #     tradersDict[trader] = pubKey
    #
    # # ENACTED Asset
    # LOGGER.info('Create and Enact Asset using VEGA staked wallets')
    # context["AssetID_Enacted"] = await NewAsset(context["stake_holders"][0], context["stake_holders"][1])
    #
    # for trader in traders:
    #     if trader not in tradersDict:
    #         pubKey = wallet_create_auth(trader, conftest.good_pass)
    #         tradersDict[trader] = pubKey
    #
    # LOGGER.info('Deposit Asset balances for each trader')
    # await DepositAsset(tDict=tradersDict, assetId=context["AssetID_Enacted"], amount=100000000)
    #
    # LOGGER.info('Create random trader')
    # # ruser = conftest.stringRand(10)
    # # pubKey = wallet_create_auth(ruser, conftest.good_pass)
    # # context["walletsPubKeys"][ruser] = pubKey
    # #
    # # LOGGER.info('Deposit Asset balance for random trader')
    # # await DepositAsset(
    # #     partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=90000000
    # # )
    #
    # LOGGER.info('Deposit Asset balance for staked wallets')
    # await DepositAsset(
    #     partyId=context["stake_holders"][0], pubKey=context["walletsPubKeys"][context["stake_holders"][0]], assetId=context["AssetID_Enacted"], amount=90000000
    # )
    # await DepositAsset(
    #     partyId=context["stake_holders"][1], pubKey=context["walletsPubKeys"][context["stake_holders"][1]], assetId=context["AssetID_Enacted"], amount=90000000
    # )
    #
    # LOGGER.info('Create and enact market using VEGA staked accounts')
    return

    # liqProvDict = dict()
    # liqProvDict["provider"] = context["stake_holders"][0]
    # liqProvDict["commitment"] = 390500
    # liqProvDict["fee"] = "0.3"
    # liqProvDict["bshape"] = [
    #     [2, "bestBidPrice", -1],
    # ]
    # liqProvDict["shape"] = [
    #     [13, "bestOfferPrice", 1],
    # ]
    # # # Enacted Market
    # context["MarketID_Enacted"] = await NewMarket(
    #     proposer=context["stake_holders"][0],
    #     voter=context["stake_holders"][1],
    #     assetId=context["AssetID_Enacted"],
    #     liqProv=liqProvDict,
    # )
    # # LOGGER.info('EndOpenAuction')
    # EndOpenAuction(context["MarketID_Enacted"], traders)
    # # LOGGER.info('EndAuction')
    #
    # EndAuction(context["MarketID_Enacted"], traders, bestBid=50000, bestAsk=100100)
    # time.sleep(5)
    # market_status = ''
    # count = 0
    # while market_status != 'TRADING_MODE_CONTINUOUS' and count < 20:
    #     market_status = GetMarketData(marketId=context["MarketID_Enacted"], marketData='marketTradMode')
    #     LOGGER.info("Market is now %s" % market_status)
    #     time.sleep(1)
    #     count += 1
    # assert GetMarketData(marketId=context["MarketID_Enacted"], marketData='marketTradMode') == 'TRADING_MODE_CONTINUOUS'


def test_Markets(grpc_stub_trd_data):
    """
    Gets all the markets and checks that
    data structure is as expected.
    """
    LOGGER.info("Step1. Get list of all Markets")
    try:
        response = grpc_stub_trd_data.Markets(Empty())
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        LOGGER.info(
            "Step2. Iterate through the Markets and validate" "data structure"
        )
        for i in range(0, len(jsons["markets"])):
            assert "id" in jsons["markets"][i]
            assert "tradableInstrument" in jsons["markets"][i]
            assert "instrument" in jsons["markets"][i]["tradableInstrument"]
            assert "id" in jsons["markets"][i]["tradableInstrument"]["instrument"]
            assert "code" in jsons["markets"][i]["tradableInstrument"]["instrument"]
            assert "name" in jsons["markets"][i]["tradableInstrument"]["instrument"]
            assert "metadata" in jsons["markets"][i]["tradableInstrument"]["instrument"]
            assert "future" in jsons["markets"][i]["tradableInstrument"]["instrument"]
            assert (
                    "maturity"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"]
            )
            assert (
                    "settlementAsset"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"]
            )
            assert (
                    "oracleSpecForSettlementPrice"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"]
            )
            assert (
                    "oracleSpecForTradingTermination"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"]
            )
            assert (
                    "id"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForSettlementPrice"
                    ]
            )
            assert (
                    "pubKeys"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForSettlementPrice"
                    ]
            )
            assert (
                    "filters"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForSettlementPrice"
                    ]
            )
            assert (
                    "conditions"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForSettlementPrice"
                    ]["filters"][0]
            )
            assert (
                    "key"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForSettlementPrice"
                    ]["filters"][0]
            )

            assert (
                    "id"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForTradingTermination"
                    ]
            )
            assert (
                    "pubKeys"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForTradingTermination"
                    ]
            )
            assert (
                    "filters"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForTradingTermination"
                    ]
            )
            assert (
                    "conditions"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForTradingTermination"
                    ]["filters"][0]
            )
            assert (
                    "key"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForTradingTermination"
                    ]["filters"][0]
            )
            assert (
                    "oracleSpecBinding"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"]
            )
            assert (
                    "settlementPriceProperty"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecBinding"
                    ]
            )
            assert (
                    "tradingTerminationProperty"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecBinding"
                    ]
            )
            assert "marginCalculator" in jsons["markets"][i]["tradableInstrument"]
            assert (
                    "scalingFactors"
                    in jsons["markets"][i]["tradableInstrument"]["marginCalculator"]
            )
            assert (
                    "searchLevel"
                    in jsons["markets"][i]["tradableInstrument"]["marginCalculator"][
                        "scalingFactors"
                    ]
            )
            assert (
                    int(
                        jsons["markets"][i]["tradableInstrument"]["marginCalculator"][
                            "scalingFactors"
                        ]["initialMargin"]
                    )
                    > 0
            )
            assert (
                    int(
                        jsons["markets"][i]["tradableInstrument"]["marginCalculator"][
                            "scalingFactors"
                        ]["collateralRelease"]
                    )
                    > 0
            )
            assert "logNormalRiskModel" in jsons["markets"][i]["tradableInstrument"]
            assert (
                    "riskAversionParameter"
                    in jsons["markets"][i]["tradableInstrument"]["logNormalRiskModel"]
            )
            assert (
                    "tau" in jsons["markets"][i]["tradableInstrument"]["logNormalRiskModel"]
            )
            assert (
                    "params"
                    in jsons["markets"][i]["tradableInstrument"]["logNormalRiskModel"]
            )
            assert "decimalPlaces" in jsons["markets"][i]
            assert "fees" in jsons["markets"][i]
            assert "factors" in jsons["markets"][i]["fees"]
            assert "makerFee" in jsons["markets"][i]["fees"]["factors"]
            assert "infrastructureFee" in jsons["markets"][i]["fees"]["factors"]
            assert "liquidityFee" in jsons["markets"][i]["fees"]["factors"]
            assert "tickSize" in jsons["markets"][i]["continuous"]

    else:
        assert False, "No response for Markets()"


@pytest.mark.full
@pytest.mark.commit
@pytest.mark.asyncio
async def test_Withdraw_Enacted_BuiltIn_Asset(
        grpc_stub_trd_data,
        wallet_create_auth,
        WithdrawAsset,
        GetPartyAccountBal,
        DepositAsset,
        GetMarketData,
        context
):
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    """
    Withdraw funds of the newly created (Enacted) Asset
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    LOGGER.info("Step1. Deposit 200 for the Enacted Asset - GTK")
    await DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=200
    )
    LOGGER.info("Step2. Withdraw 100 for the Enacted Asset - GTK")
    await WithdrawAsset(trader=ruser, assetId=context["AssetID_Enacted"], amount="100")
    LOGGER.info("Step2. Check asset balance = 100")
    accbal = int(GetPartyAccountBal(ruser, "General", context["AssetID_Enacted"]))
    i = 0
    while accbal != 100:
        time.sleep(1)
        i += 1
        accbal = int((GetPartyAccountBal(ruser, "General", context["AssetID_Enacted"])))
        if i > 15:
            assert False, f"General acc bal: {accbal}, Exp: 100"


@pytest.mark.skip(reason="Needs to be replaced with integration test")
@pytest.mark.asyncio
async def test_CheckFeesAggressiveSell(

        grpc_stub_trd_data,
        CheckOrderOnStream,
        GetFeeFactorForMarket,
        Limit_Order_Submit,
        CheckMarketAcctBal,
        GetTxfrBalListFromEBus,
        GetMarketData,
        CheckTrade,
        EBusGetAllEvents,
        EndLiqMonAuct,
        GetMarketAcctBal,
        FindTradeInEventBus,
        CheckMarketData,
        GetInfraAccountBal,
        CheckBalTransfers,
        context
):
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    """
    Aggressive Sell order trade causes Seller to pay Fees.
    """
    (pytest.Mfee, pytest.Lfee, pytest.Ifee) = GetFeeFactorForMarket(
        context["MarketID_Enacted"]
    )
    LOGGER.info("Step0. Calculate expected fees for the market/order")
    smkrFee = math.ceil(float(pytest.Mfee * 100000 * 5))
    sinfraFee = math.ceil(float(pytest.Ifee * 100000 * 5))
    sliqFee = math.ceil(float(pytest.Lfee * 100000 * 5))
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Txfer")["Val"],
        conftest.busEventTypeDict.get("Trade")["Val"],
        conftest.busEventTypeDict.get("MarketData")["Val"],
        conftest.busEventTypeDict.get("Account")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context, tmout=15)
    LOGGER.info(
        "Step1. Place Limit Buy order 5@100000 on the " "newly Enacted market"
    )
    Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=5,
        price=100000,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    LOGGER.info(
        "Step2. Place Limit Sell order 5@100000 on the "
        "newly Enacted market in Cont. trading mode"
    )
    infraFeeAccBal = GetInfraAccountBal(context["AssetID_Enacted"])
    evtBusTypeList = [conftest.busEventTypeDict.get("Order")["Val"]]
    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, context, tmout=5
    )
    ord_ref = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=5,
        price=100000,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    LOGGER.info("Step3. Check the orders are matched")
    ordEvts = EBusGetAllEvents(ebus_ord)
    ord_id = CheckOrderOnStream(
        market=context["MarketID_Enacted"],
        trader=context["traders"][1],
        size=5,
        price=100000,
        status="Filled",
        ordRef=ord_ref,
        tforce="GTC",
        ordtype="Limit",
        ebusOrdList=ordEvts,
    )
    assert ord_id is not None
    allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    CheckMarketData(marketId=context["MarketID_Enacted"], state="Continuous")
    LOGGER.info("Step4. Check MakerFee amt paid into account via stream")
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=context["walletsPubKeys"][context["traders"][1]],
        toAcct=context["walletsPubKeys"][context["traders"][1]],
    )
    assert (conftest.txferTypeDict.get("PayMakerFee")["Name"], smkrFee) in txfrList
    LOGGER.info("Step5. Check MakerFee amt received into " "account via stream")
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=context["walletsPubKeys"][context["traders"][0]],
        toAcct=context["walletsPubKeys"][context["traders"][0]],
    )
    assert (conftest.txferTypeDict.get("RecMakerFee")["Name"], smkrFee) in txfrList
    LOGGER.info("Step6. Check trade/fees are for the Aggressive Sell order")
    assert FindTradeInEventBus(
        allEvents,
        sOrdId=ord_id,
        buyer=context["traders"][0],
        seller=context["traders"][1],
        price=100000,
        size=5,
        smkrFee=smkrFee,
        sinfraFee=sinfraFee,
        sliqFee=sliqFee,
    )
    LOGGER.info("Step7. Check Infrastructure acc bal updated")
    infrBal = GetInfraAccountBal(context["AssetID_Enacted"])
    infraFeeAccBal += sinfraFee
    assert infrBal == infraFeeAccBal, "InfrafeeAcc Bal. expected: {} Got: {}".format(
        infraFeeAccBal, infrBal
    )
    LOGGER.info("Step8. Check Liquidity acc bal updated")
    # liqFeeAccBal += sliqFee
    CheckMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
        balance=sliqFee,
    )
    lpPartyList = GetMarketData(context["MarketID_Enacted"], "liqProviderParties")
    m = context["MarketID_Enacted"]
    assert lpPartyList != [], f"No LP party for market: {m}"
    # txfrList = GetTxfrBalListFromEBus(
    #     allEvents,
    #     toAcct=lpPartyList[0])
    # lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'],
    #                  sliqFee)]
    # txfrFList = [x in txfrList for x in lfeedistList]
    # assert any(txfrFList), f"No liq. fee distrib for party: {lpPartyList[0]}"
    LOGGER.info("Step9. Check markPrice and openInterest updated")
    CheckMarketData(marketId=context["MarketID_Enacted"], markPrice=100000, openInterest=10)


@pytest.mark.skip(reason="Needs to be replaced with integration test")
@pytest.mark.asyncio
async def test_CheckFeesAggressiveBuy(

        grpc_stub_trd_data,
        CheckBalTransfers,
        CheckOrderOnStream,
        Limit_Order_Submit,
        GetMarketAcctBal,
        GetTxfrBalListFromEBus,
        GetMarketData,
        GetFeeFactorForMarket,
        EBusGetAllEvents,
        GetInfraAccountBal,
        FindTradeInEventBus,
        CheckMarketAcctBal,
        CheckMarketData,
        context
):
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    """
    Aggressive Buy order trade causes Buyer to pay Fees.
    """
    infraFeeAccBal = GetInfraAccountBal(context["AssetID_Enacted"])
    # oi = GetMarketData(context["MarketID_Enacted"], 'openInterest')
    (pytest.Mfee, pytest.Lfee, pytest.Ifee) = GetFeeFactorForMarket(
        context["MarketID_Enacted"]
    )
    LOGGER.info("Step0. Calculate expected fees for the market/order")
    bmkrFee = math.ceil(float(pytest.Mfee * 75000 * 6))
    binfraFee = math.ceil(float(pytest.Ifee * 75000 * 6))
    bliqFee = math.ceil(float(pytest.Lfee * 75000 * 6))
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Txfer")["Val"],
        conftest.busEventTypeDict.get("Trade")["Val"],
        conftest.busEventTypeDict.get("Account")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context, tmout=15)

    LOGGER.info(
        "Step1. Place Limit Sell order 6@75000 on the " "newly Enacted market"
    )
    ord_ref = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=6,
        price=75000,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ord_id = CheckOrderOnStream(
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
    LOGGER.info(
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
    LOGGER.info("Step3. Check MakerFee amt paid into account via stream")
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=context["walletsPubKeys"][context["traders"][2]],
        toAcct=context["walletsPubKeys"][context["traders"][2]],
    )
    assert (conftest.txferTypeDict.get("PayMakerFee")["Name"], bmkrFee) in txfrList
    LOGGER.info("Step4. Check MakerFee amt received into " "account via stream")
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=context["walletsPubKeys"][context["traders"][1]],
        toAcct=context["walletsPubKeys"][context["traders"][1]],
    )
    assert (conftest.txferTypeDict.get("RecMakerFee")["Name"], bmkrFee) in txfrList
    LOGGER.info("Step5. Check trade/fees are for the Aggressive Buy order")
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
    LOGGER.info("Step6. Check Infrastructure acc bal updated")
    infrBal = GetInfraAccountBal(context["AssetID_Enacted"])
    assert infrBal == infraFeeAccBal, "InfrafeeAcc Bal. expected: {} Got: {}".format(
        infraFeeAccBal, infrBal
    )
    LOGGER.info("Step7. Check Liquidity acc bal updated")
    CheckMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
        balance=285000,
    )
    lpPartyList = GetMarketData(context["MarketID_Enacted"], "liqProviderParties")
    m = context["MarketID_Enacted"]
    assert lpPartyList != [], f"No LP party for market: {m}"
    # txfrList = GetTxfrBalListFromEBus(
    #     allEvents,
    #     toAcct=lpPartyList[0])
    # lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'],
    #                  bliqFee)]
    # if txfrList:
    #     txfrFList = [x in txfrList for x in lfeedistList]
    #     assert any(txfrFList),
    #     f"No liq. fee distrib for party: {lpPartyList[0]}"
    # else:
    #     assert False, f'No txfers for: {lpPartyList[0]}'
    LOGGER.info("Step8. Check markPrice and openInterest updated")
    CheckMarketData(marketId=context["MarketID_Enacted"], markPrice=75000, openInterest=16)


@pytest.mark.skip(reason="Needs to be replaced with integration test")
@pytest.mark.asyncio
async def test_MultiCloseOutTradersBuy(

        Limit_Order_Submit,
        Market_Order_Submit,
        DepositAsset,
        CheckTradesForParty,
        CheckPositionsForParty,
        CheckTraderAcctBal,
        AssertMarkPrice,
        EBusGetAllEvents,
        AssertLastTrade,
        grpc_stub_trd_data,
        wallet_create_auth,
        CheckMarketAcctBal,
        CheckNetworkOrder,
        context,
        GetMarketData
):
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    """
    Two traders has a Long orders position.
    Other traders trade and the mark price goes below
    traders orders price. Traders must be closed out.
    """
    ruser_4 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_4, conftest.good_pass)
    context["walletsPubKeys"][ruser_4] = pubKey
    await DepositAsset(
        partyId=ruser_4, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=500000
    )
    ruser_5 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_5, conftest.good_pass)
    context["walletsPubKeys"][ruser_5] = pubKey
    await DepositAsset(
        partyId=ruser_5, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100
    )
    ruser_x = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_x, conftest.good_pass)
    context["walletsPubKeys"][ruser_x] = pubKey
    await DepositAsset(
        partyId=ruser_x, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100
    )
    ruser_6 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_6, conftest.good_pass)
    context["walletsPubKeys"][ruser_6] = pubKey
    await DepositAsset(
        partyId=ruser_6, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
    )
    ruser_y = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_y, conftest.good_pass)
    context["walletsPubKeys"][ruser_y] = pubKey
    await DepositAsset(
        partyId=ruser_y, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
    )
    ruser_10 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_10, conftest.good_pass)
    context["walletsPubKeys"][ruser_10] = pubKey
    await DepositAsset(
        partyId=ruser_10, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
    )
    ruser_11 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_11, conftest.good_pass)
    context["walletsPubKeys"][ruser_11] = pubKey
    await DepositAsset(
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
    time.sleep(3)
    LOGGER.info("Step1. Trade orders at markPrice 150")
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
    time.sleep(3)
    LOGGER.info(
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
    Market_Order_Submit(
        market=context["MarketID_Enacted"],
        size=25,
        side="Sell",
        trader=ruser_11,
        tforce="FOK",
    )
    # allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    time.sleep(5)
    LOGGER.info("Step3. Check trade for a Liquidity sourcing trader")
    assert (
            CheckTradesForParty(
                partyId=ruser_10, direction="seller", nettradeType="CloseOutGood"
            )
            == 1
    )
    LOGGER.info("Step4. Check trade for a distressed trader")
    assert (
            CheckTradesForParty(
                partyId=ruser_5, direction="buyer", nettradeType="CloseOutBad"
            )
            == 1
    )
    LOGGER.info("Step5. Check closeout network trade")
    assert CheckNetworkOrder(partyId=ruser_5, side="Sell") == 1
    LOGGER.info("Step6. Check trade for another distressed trader")
    assert (
            CheckTradesForParty(
                partyId=ruser_x, direction="buyer", nettradeType="CloseOutBad"
            )
            == 1
    )
    LOGGER.info("Step7. Check another closeout network trade")
    assert CheckNetworkOrder(partyId=ruser_x, side="Sell") == 1
    LOGGER.info("Step8. Check closed out party positions are 0" " and negative PnL")
    CheckPositionsForParty(
        ruser_5, openVolume=0, unrealisedPNL=0, realisedPNL=-104, averageEntryPrice=0
    )
    LOGGER.info("Step9. Check General acc bal = 0")
    CheckTraderAcctBal(ruser_5, context["AssetID_Enacted"], "General", 0)
    LOGGER.info(
        "Step10. Check another closed out party positions are 0" " and negative PnL"
    )
    CheckPositionsForParty(
        ruser_x, openVolume=0, unrealisedPNL=0, realisedPNL=-104, averageEntryPrice=0
    )
    LOGGER.info("Step11. Check other closed out trader General acc bal = 0")
    CheckTraderAcctBal(ruser_x, context["AssetID_Enacted"], "General", 0)
    LOGGER.info("Step12. Check Insurance acc bal = 0")
    CheckMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Insurance",
        asset=context["AssetID_Enacted"],
        balance="0",
    )
    LOGGER.info("Step13. Check markPrice updated")
    AssertMarkPrice(context["MarketID_Enacted"], "120")
    LOGGER.info("Step14. Check last trade is distressed trader " " closeout")
    AssertLastTrade(
        marketId=context["MarketID_Enacted"],
        price="120",
        buyer="network",
        seller=ruser_x,
        size="4",
    )


@pytest.mark.asyncio
@pytest.mark.skip(reason="Needs to be replaced with integration test")
async def test_RejectedGTT_InsufficientFees(
        CheckOrderOnStream,
        DepositAsset,
        GetPartyAccountBal,
        wallet_create_auth,
        Limit_Order_Submit,
        context,
        GetMarketData
):
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    """
    User submits a GTT order but doesn't have
    sufficient funds for the fees.
    Order status is set to Rejected.
    """

    ruser_a = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_a, conftest.good_pass)
    await DepositAsset(
        partyId=ruser_a, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000
    )
    # bal = GetPartyAccountBal(
    #     ruser_a, 'General',
    #     context["AssetID_Enacted"])
    # time.sleep(10)
    ord_ref_1 = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=20,
        price=100,
        side="Buy",
        trader=ruser_a,
        tforce="GTT",
        expireInSecs=120,
    )
    assert (
            CheckOrderOnStream(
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

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    await DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=578
    )
    # bal = GetPartyAccountBal(
    #     ruser, 'General', context["AssetID_Enacted"])
    ord_ref_1 = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=19,
        price=100,
        side="Sell",
        trader=ruser,
        tforce="GTT",
        expireInSecs=120,
    )
    assert (
            CheckOrderOnStream(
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


@pytest.mark.asyncio
@pytest.mark.skip(reason="Needs to be replaced with integration test")
async def test_PartiallyFilledGTC(
        CheckOrderOnStream, Limit_Order_Submit, AssertMarkPrice, context
):
    """
    Submits a GTC order which get PartiallyFilled(Active).
    markPrice is being updated.
    """
    LOGGER.info("Step1. Submit order: Buy 3@3000")
    ord_ref_1 = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=3,
        price=3000,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    assert (
            CheckOrderOnStream(
                market=context["MarketID_Enacted"],
                trader=context["traders"][0],
                size=3,
                price=3000,
                status="Active",
                ordRef=ord_ref_1,
                tforce="GTC",
                ordtype="Limit",
            )
            is not None
    )
    LOGGER.info("Step2. Submit order: Sell 2@3000")
    Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=2,
        price=3000,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    assert (
            CheckOrderOnStream(
                market=context["MarketID_Enacted"],
                trader=context["traders"][0],
                size=3,
                price=3000,
                status="Active",
                ordRef=ord_ref_1,
                tforce="GTC",
                ordtype="Limit",
            )
            is not None
    )
    time.sleep(4)
    LOGGER.info("Step3. Check markPrice = 3000")
    AssertMarkPrice(context["MarketID_Enacted"], "3000")


@pytest.mark.asyncio
@pytest.mark.skip(reason="Needs to be replaced with integration test")
async def test_ExpiredGTTOrder(

        CheckOrderOnStream,
        Limit_Order_Submit,
        AssertMarkPrice,
        Get_Order_ById,
        Verify_Order,
        context
):
    """
    Submit GTT order which Expires without
    being fully Filled. markPrice is not updated.
    """
    LOGGER.info("Step1. Submit GTT 5 sec order: Sell 30@3500")
    ord_ref_1 = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=30,
        price=3500,
        side="Sell",
        trader=context["traders"][2],
        tforce="GTT",
        expireInSecs=5,
    )
    ord_id = CheckOrderOnStream(
        market=context["MarketID_Enacted"],
        trader=context["traders"][2],
        size=30,
        price=3500,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTT",
        ordtype="Limit",
    )
    time.sleep(5)
    LOGGER.info("Step2. After 5 secs " " order expires check markPrice remains 3000")
    AssertMarkPrice(context["MarketID_Enacted"], "3000")
    LOGGER.info(
        "Step3. Check the state of the Expired order"
        "and that it hasn't traded any volume"
    )
    order = Get_Order_ById(ord_id)
    Verify_Order(
        order,
        id=ord_id,
        marketId=context["MarketID_Enacted"],
        partyId=context["traders"][2],
        size="30",
        price="3500",
        remaining="30",
        tif="GTT",
        status="Expired",
        side="Sell",
        kind="Limit",
    )


@pytest.mark.full
@pytest.mark.commit
@pytest.mark.asyncio
async def test_RejectedGTT_MarginCheckFail(CheckOrderOnStream, Limit_Order_Submit, context, GetMarketData):
    """
    User submits a GTT order where size and price
    are too big causing Margin Check Failure.
    Order status is set to Rejected.
    """
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    LOGGER.info("Step1. Submit Order with huge price and size")
    ord_ref_1 = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=500000000000,
        price=220000,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTT",
        expireInSecs=120,
    )
    LOGGER.info("Step2. Check Order is Rejected" " with Margin Check Failure")
    assert (
            CheckOrderOnStream(
                market=context["MarketID_Enacted"],
                trader=context["traders"][2],
                size=500000000000,
                price=220000,
                status="Rejected",
                ordRef=ord_ref_1,
                tforce="GTT",
                ordtype="Limit",
                reason="MarginCheckFailed",
            )
            is not None
    )


@pytest.mark.full
@pytest.mark.commit
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "order_param",
    (
            [2, 150, "Buy", 0, "IOC"],
            [6, 170, "Buy", 1, "GTC"],
            [2, 160, "Buy", 2, "FOK"],
    ),
    indirect=True,
)
async def test_GetOrderByMarketAndId(

        Limit_Order_Submit,
        grpc_stub_trd_data,
        CheckOrderOnStream,
        order_param,
        OrderHasAllFields,
        context,
        GetMarketData
):
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    """
    Submit GTC order.
    Retrieve order using OrderByMarketID
    and check fields and values.
    """
    orders_sub_req = trd.OrdersSubscribeRequest(market_id=context["MarketID_Enacted"],
                                                party_id=context["walletsPubKeys"][context["traders"][order_param[3]]])
    ord_subs = grpc_stub_trd_data.OrdersSubscribe(orders_sub_req, timeout=30)

    LOGGER.info("Step1. Submit a Limit Order")
    ord_ref = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=order_param[0],
        price=order_param[1],
        side=order_param[2],
        trader=context["traders"][order_param[3]],
        tforce=order_param[4],
    )
    LOGGER.info("Step2. Check Order received on stream")
    ord_id = CheckOrderOnStream(
        market=context["MarketID_Enacted"],
        trader=context["traders"][order_param[3]],
        size=order_param[0],
        price=order_param[1],
        ordRef=ord_ref,
        tforce=order_param[4],
        ordtype="Limit",
        ords_sub=ord_subs
    )
    LOGGER.info("Step3. Fetch Order by Market and ID Request")
    request = trd.OrderByMarketAndIDRequest(
        market_id=context["MarketID_Enacted"], order_id=ord_id
    )
    time.sleep(3)
    response = grpc_stub_trd_data.OrderByMarketAndID(request)
    order = json.loads(MessageToJson(response, including_default_value_fields=True))
    LOGGER.info("Step4. Check all order fields present in response")
    OrderHasAllFields(order)


def test_OrdersByMarket(
        grpc_stub_trd, grpc_stub_trd_data, OrderListHasAllFields, context, GetMarketData
):
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    """
    Retrieves all the orders for the Market.
    Checks that all of the order fields are
    present.
    """
    LOGGER.info("Step1. Call OrdersByMarketRequest for single market")
    request = trd.OrdersByMarketRequest(market_id=context["MarketID_Enacted"])
    response = grpc_stub_trd_data.OrdersByMarket(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    LOGGER.info("Step2. Go through the list of all orders, check all fields present")
    assert len(jsons["orders"]) > 0
    for i in range(0, len(jsons["orders"])):
        OrderListHasAllFields(jsons["orders"][i])


@pytest.mark.full
@pytest.mark.commit
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "order_param",
    (
            [2, 120, "Buy", 0, "IOC"],
            [6, 130, "Buy", 1, "GTC"],
            [2, 140, "Buy", 2, "FOK"],
    ),
    indirect=True,
)
async def test_OrdersByPartyId(

        Limit_Order_Submit,
        grpc_stub_trd_data,
        order_param,
        OrderListHasAllFields,
        context,
        GetMarketData

):
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    """
    Check that orders belong to the given
    PartyId using OrdersByParty.
    """
    LOGGER.info("Step1. Submit Limit order")
    Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=order_param[0],
        price=order_param[1],
        side=order_param[2],
        trader=context["traders"][order_param[3]],
        tforce=order_param[4],
    )
    LOGGER.info("Step2. Retrieve the order by party")
    request = trd.OrdersByPartyRequest(party_id=context["walletsPubKeys"][context["traders"][order_param[3]]])
    response = grpc_stub_trd_data.OrdersByParty(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    LOGGER.info("Step3. Check data structure of the orders")
    assert len(jsons["orders"]) > 0
    for i in range(0, len(jsons["orders"])):
        OrderListHasAllFields(jsons["orders"][i])


@pytest.mark.full
@pytest.mark.commit
@pytest.mark.asyncio
async def test_StoppedFOK_NonMatch(fix_market_check, Market_Order_Submit, CheckOrderOnStream, context, GetMarketData):
    """
    User submits FOK Market order which is not matched
    immediately. Order is Stopped.
    """
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    await fix_market_check(marketId=context["MarketID_Enacted"])

    LOGGER.info("Step1. Submit Market FOK order")
    ord_ref = Market_Order_Submit(
        market=context["MarketID_Enacted"],
        size=50,
        side="Buy",
        trader=context["traders"][0],
        tforce="FOK",
    )
    await fix_market_check(context["MarketID_Enacted"])

    LOGGER.info("Step2. Order doesn't Fills and it's Stopped")
    assert (
            CheckOrderOnStream(
                market=context["MarketID_Enacted"],
                trader=context["traders"][0],
                ordRef=ord_ref,
                size=50,
                status="Stopped",
                tforce="FOK",
                ordtype="Market",
            )
            is not None
    )
    return


@pytest.mark.full
@pytest.mark.commit
@pytest.mark.asyncio
async def test_StoppedFOK_MatchPartially(

        Market_Order_Submit,
        Limit_Order_Submit,
        CheckOrderOnStream,
        GetMarkPrice,
        AssertMarkPrice,
        context,
        GetMarketData,
        fix_market_check
):
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    await fix_market_check(marketId=context["MarketID_Enacted"])

    """
    User submits FOK Market order which is matched
    partially by another order. Order is Stopped.
    """
    mprice = GetMarkPrice(context["MarketID_Enacted"])
    LOGGER.info("Step1. Submit Limit Buy GTC order")
    Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=15,
        price=11,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTC",
    )
    LOGGER.info("Step2. Submit Market Sell FOK order")
    ord_ref = Market_Order_Submit(
        market=context["MarketID_Enacted"],
        size=800,
        side="Sell",
        trader=context["traders"][1],
        tforce="FOK",
    )
    LOGGER.info("Step3. Check Market Sell FOK order is Stopped")
    assert (
            CheckOrderOnStream(
                market=context["MarketID_Enacted"],
                trader=context["traders"][1],
                ordRef=ord_ref,
                size=800,
                status="Stopped",
                tforce="FOK",
                ordtype="Market",
            )
            is not None
    )
    time.sleep(3)
    LOGGER.info("Step4. Check markPrice is unchanged")
    AssertMarkPrice(context["MarketID_Enacted"], mprice)


@pytest.mark.full
@pytest.mark.commit
@pytest.mark.asyncio
async def test_FilledIOCOrder(

        CheckOrderOnStream,
        Limit_Order_Submit,
        CheckTradeByOrderId,
        AssertMarkPrice,
        CheckMarketData,
        context,
        CancelAllOrders,
        GetMarketData,
        fix_market_check

):
    LOGGER.info(GetMarketData(context["MarketID_Enacted"]))
    await fix_market_check(marketId=context["MarketID_Enacted"])

    """
    User submits IOC Market order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """
    ord_ref = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=1,
        price=13000,
        side="Buy",
        trader=context["traders"][3],
        tforce="GTC",
    )
    # CancelAllOrders(traders=context["traders"])
    ord_ref = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=1,
        price=13000,
        side="Sell",
        trader=context["traders"][2],
        tforce="IOC",
    )
    LOGGER.info("Step2. Check IOC order is Filled")
    ordId = CheckOrderOnStream(
        market=context["MarketID_Enacted"],
        trader=context["traders"][2],
        status="Filled",
        tforce="IOC",
        ordtype="Limit",
        ordRef=ord_ref,
        size=1,
    )
    LOGGER.info("Step3. Check IOC order has traded")
    time.sleep(2)
    assert (
            CheckTradeByOrderId(
                direction="sell",
                orderId=ordId,
                buyer=context["traders"][3],
                seller=context["traders"][2],
                price="13000",
                size="1",
            )
            is not None
    )
    LOGGER.info("Step4. Check markPrice is updated")
    # best bid on book is 50k
    AssertMarkPrice(context["MarketID_Enacted"], "13000")


@pytest.mark.full
@pytest.mark.commit
@pytest.mark.asyncio
async def test_CancelGTCOrder(
        Limit_Order_Submit, CheckOrderOnStream, Cancel_Order, context, GetMarketData
):
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    """
    User Submits a GTC order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    """
    LOGGER.info("Step1. Submit Limit Buy GTC order")
    ord_ref_1 = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordId = CheckOrderOnStream(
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
    LOGGER.info(f"Step2. Cancel GTC {ordId} order")
    Cancel_Order(market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=ordId)
    LOGGER.info(f"Step3. Check status = Cancelled for the GTC order {ord_ref_1}")
    CheckOrderOnStream(
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        size=19,
        price=25,
        status="Cancelled",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )


# def test_CancelGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
#                         Cancel_Order):
#     """
#     User Submits a GTT order.
#     Order is Active before being Cancelled.
#     Order status is set to Cancelled.
#     """
#     LOGGER.info("Step1. Submit GTT order")
#     ord_ref_1 = Limit_Order_Submit(market=context["MarketID_Enacted"], size=10,
#                                    price=400, side='Sell',
#                                    trader=context["traders"][2],
#                                    tforce='GTT',
#                                    expireInSecs=120)
#     ordId = CheckOrderOnStream(market=context["MarketID_Enacted"],
#                                trader=context["traders"][2],
#                                size=10,
#                                price=400, status='Active',
#                                ordRef=ord_ref_1,
#                                tforce='GTT',
#                                ordtype='Limit')
#     assert isinstance(ordId, str)
#     time.sleep(2)
#     LOGGER.info("Step2. Cancel GTT order")
#     Cancel_Order(market=context["MarketID_Enacted"],
#                  trader=context["traders"][2], orderId=ordId)
#     LOGGER.info("Step3. Check status = Cancelled for the GTT order")
#     assert CheckOrderOnStream(market=context["MarketID_Enacted"],
#                               trader=context["traders"][2],
#                               size=10,
#                               price=400, status='Cancelled',
#                               ordRef=ord_ref_1,
#                               tforce='GTT',
#                               ordtype='Limit')

@pytest.mark.full
@pytest.mark.commit
@pytest.mark.asyncio
async def test_WashGTTOrder(
        Limit_Order_Submit, CheckOrderOnStream, Get_Order_ByRef, Verify_Order, context, GetMarketData
):
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    """
    Trader submits both Buy and Sell order
    trying to create a Wash Trade.
    Second Sell order is Stopped.
    """
    LOGGER.info("Step1. Trader A submits Buy Order 5@10000")
    ord_ref_1 = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=5,
        price=10000,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=120,
    )
    assert (
            CheckOrderOnStream(
                market=context["MarketID_Enacted"],
                trader=context["traders"][0],
                size=5,
                price=10000,
                status="Active",
                ordRef=ord_ref_1,
                tforce="GTT",
                ordtype="Limit",
            )
            is not None
    )
    LOGGER.info("Step2. Trader A submits Sell Order 5@10000 - wash trade")
    ord_ref_2 = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=5,
        price=10000,
        side="Sell",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=120,
    )
    LOGGER.info("Step3. Checks Sell order is Rejected for SelfTrading")
    assert (
            CheckOrderOnStream(
                market=context["MarketID_Enacted"],
                trader=context["traders"][0],
                size=5,
                price=10000,
                status="Stopped",
                ordRef=ord_ref_2,
                reason="SelfTrading",
                tforce="GTT",
                ordtype="Limit",
            )
            is not None
    )
    LOGGER.info("Step3. Checks Buy order is still Active")
    order = Get_Order_ByRef(ord_ref_1)
    print(order)
    Verify_Order(
        order,
        marketId=context["MarketID_Enacted"],
        partyId=context["traders"][0],
        size="5",
        price="10000",
        remaining="5",
        tif="GTT",
        status="Active",
        side="Buy",
        kind="Limit",
    )


@pytest.mark.full
@pytest.mark.commit
@pytest.mark.asyncio
async def test_AmendSizeIncreaseGTCOrder(
        CheckOrderOnStream,
        Limit_Order_Submit,
        GetMarketData,
        Amend_Order,
        Get_Order_ById,
        Verify_Order,
        context
):
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    """
    Trader submits Buy GTC order.
    Trader amends order by increasing its size.
    Result: Order has a new bigger Size
    """
    LOGGER.info("Step1. Trader submits Buy Order 21@22")
    ord_ref_1 = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=21,
        price=22,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_id = CheckOrderOnStream(
        market=context["MarketID_Enacted"],
        trader=context["traders"][0],
        size=21,
        price=22,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    LOGGER.info("Step2. Trader amends the order by increasing" "the order size by 5")
    Amend_Order(
        market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=ord_id, sizeDelta=5
    )
    assert (
            CheckOrderOnStream(
                market=context["MarketID_Enacted"],
                trader=context["traders"][0],
                size=26,
                price=22,
                status="Active",
                ordRef=ord_ref_1,
                tforce="GTC",
                ordtype="Limit",
                amendVer="2",
            )
            is not None
    )
    LOGGER.info("Step3. Order is stored with the new size")
    order = Get_Order_ById(ord_id)
    Verify_Order(
        order,
        id=ord_id,
        marketId=context["MarketID_Enacted"],
        partyId=context["traders"][0],
        size="26",
        price="22",
        remaining="26",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )


@pytest.mark.full
@pytest.mark.commit
@pytest.mark.asyncio
async def test_OpenAuction_Trade(
        grpc_stub_trd_data,
        EBusGetAllEvents,
        CheckOrderOnStream,
        GetMarketData,
        Limit_Order_Submit,
        FindTradeInEventBus,
        GetMarkPrice,
        NewMarket,
        CheckMarketAcctBal,
        CheckOrdersAfterAuctionEnd,
        GetInfraAccountBal,
        CalcAssertTargetStakeForMarket,
        context,
        NewAsset,
        DepositAsset,
        GetPartyAccountBal
):
    """
    Orders during the Opening Auctions that have
    uncrossed generate the trades
    """

    LOGGER.info('**Enacting Asset using VEGA staked wallets**')
    test_asset = await NewAsset(context["stake_holders"][0], context["stake_holders"][1])

    await DepositAsset(partyId=context["stake_holders"][0],
                       pubKey=context["walletsPubKeys"][context["stake_holders"][0]], assetId=test_asset,
                       amount=100000000)
    bal0 = GetPartyAccountBal(context["stake_holders"][0], "General", test_asset)
    infrabal = GetInfraAccountBal(test_asset)
    LOGGER.info(f"Step1. Check Infra account balance {infrabal}")
    LOGGER.info("Step2. Create new market")
    liqProvDict = {}
    liqProvDict["commitment"] = 260000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5]]
    marketId = await NewMarket(
        proposer=context["stake_holders"][0],
        voter=context["stake_holders"][1],
        enactTimeOffset=30,
        state="Passed",
        assetId=test_asset,
        liqProv=liqProvDict,
    )

    # deposit assets for traders

    for tr in range(3):
        party = context["traders"][tr]
        pubkey = context["walletsPubKeys"][party]
        await DepositAsset(partyId=party,
                           pubKey=pubkey, assetId=test_asset,
                           amount=100000000)
        GetPartyAccountBal(party, "General", test_asset)

    LOGGER.info(GetMarketData(marketId)["marketTradingMode"])
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Trade")["Name"]

        # conftest.busEventTypeDict.get("RiskFactor")["Name"],
        # conftest.busEventTypeDict.get("MarketData")["Name"],
    ]

    LOGGER.info("Step3. Get markPrice")
    oref = Limit_Order_Submit(
        market=marketId,
        size=5,
        price=9000,
        side="Buy",
        trader=context["traders"][0],
        tforce="GFA"
    )
    assert (
            CheckOrderOnStream(
                market=marketId,
                trader=context["traders"][0],
                size=5,
                side='Buy',
                price=9000,
                status="Active",
                ordRef=oref,
                tforce="GFA",
                ordtype="Limit",
            )
            is not None
    )
    Limit_Order_Submit(
        market=marketId,
        size=5,
        side="Sell",
        price=9000,
        trader=context["traders"][1],
        tforce="GFA",
    )

    oref = Limit_Order_Submit(
        market=marketId,
        size=4,
        price=8000,
        side="Buy",
        trader=context["traders"][0],
        tforce="GFA"
    )

    ord_id_1 = CheckOrderOnStream(
        market=marketId,
        trader=context["traders"][0],
        size=4,
        side='Buy',
        price=8000,
        status="Active",
        ordRef=oref,
        tforce="GFA",
        ordtype="Limit",
    )
    oref_1 = Limit_Order_Submit(
        market=marketId,
        size=4,
        side="Sell",
        price=8000,
        trader=context["traders"][1],
        tforce="GFA",
    )
    ord_id_2 = CheckOrderOnStream(
        market=marketId,
        trader=context["traders"][1],
        size=4,
        side='Sell',
        price=8000,
        status="Active",
        ordRef=oref_1,
        tforce="GFA",
        ordtype="Limit",
    )

    Limit_Order_Submit(
        market=marketId,
        size=4,
        price=3000,
        side="Buy",
        trader=context["traders"][2],
        tforce="GFA",
    )

    oref = Limit_Order_Submit(
        market=marketId,
        size=3,
        price=3000,
        side="Sell",
        trader=context["traders"][1],
        tforce="GFA",
    )
    ord_id_3 = CheckOrderOnStream(
        market=marketId,
        trader=context["traders"][1],
        size=3,
        price=3000,
        side='Sell',
        status="Active",
        ordRef=oref,
        tforce="GFA",
        ordtype="Limit",
    )

    Limit_Order_Submit(
        market=marketId,
        size=1,
        price=1950,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    Limit_Order_Submit(
        market=marketId,
        size=2,
        price=15900,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )

    now = time.time()


    trade_events = conftest.events_bus_sub(evtBusTypeList,
                                           context=context,
                                           tmout=now + 30,
                                           marketId=marketId)
    # allEvents = EBusGetAllEvents(ebus)
    assert FindTradeInEventBus(
        trade_events,
        sOrdId=ord_id_3,
        buyer=context["traders"][0],
        seller=context["traders"][1],
        price=8000,
        size=3,
    )
    assert FindTradeInEventBus(
        trade_events,
        sOrdId=ord_id_2,
        buyer=context["traders"][0],
        seller=context["traders"][1],
        price=8000,
        size=2,
    )
    assert FindTradeInEventBus(
        trade_events,
        bOrdId=ord_id_1,
        buyer=context["traders"][0],
        seller=context["traders"][1],
        price=8000,
        size=2,
    )
    CheckOrdersAfterAuctionEnd(marketId)
    assert GetInfraAccountBal(test_asset) == infrabal
    CheckMarketAcctBal(
        marketId=marketId,
        acctype="Liquidity",
        asset=test_asset,
        balance="0",
    )
    CheckMarketAcctBal(
        marketId=marketId,
        acctype="Insurance",
        asset=test_asset,
        balance="0",
    )
    CalcAssertTargetStakeForMarket(busEvents=trade_events, marketId=marketId)


@pytest.mark.full
@pytest.mark.commit
@pytest.mark.asyncio
async def test_SubmitGFNGTTOrder(
        CheckOrderOnStream, Limit_Order_Submit, AssertMarkPrice, GetMarkPrice, NewMarket, CheckMarketData, context,
        GetMarketData, Get_Order_ByRef, EndAuction
):
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    """
    User submits a GFN and GTT orders that will not match.
    """
    EndAuction(context["MarketID_Enacted"], traders, bestBid=60000, bestAsk=110100)

    LOGGER.info("Step1. Submit Limit Order of type GFN")
    ord_ref = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=5,
        price=12500,
        side="Buy",
        trader=context["traders"][0],
        tforce="GFN",
    )
    LOGGER.info("Step2. Check order received on stream")
    assert (
        CheckOrderOnStream(
            market=context["MarketID_Enacted"],
            trader=context["traders"][0],
            size=5,
            price=12500,
            status="Active",
            ordRef=ord_ref,
            tforce="GFN",
            ordtype="Limit",
        )
        is not None, f"Unable to locate order {ord_ref} on event stream"
    )

    CheckMarketData(marketId=context["MarketID_Enacted"])
    ord_ref = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=1000,
        price=13000,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=150,
    )

    # time.sleep(3)
    # j = Get_Order_ByRef(ord_ref)
    LOGGER.info("Step3. Check order received on stream")
    assert (
        CheckOrderOnStream(
            market=context["MarketID_Enacted"],
            trader=context["traders"][1],
            size=1000,
            price=13000,
            status="Active",
            ordRef=ord_ref,
            tforce="GTT",
            ordtype="Limit",
        )
        is not None, f"Unable to locate order {ord_ref} on event stream"
    )


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/193")
@pytest.mark.full
@pytest.mark.commit
@pytest.mark.parametrize(
    "order_param",
    (
            [2, "Buy", 0, "GTC", "midPrice", -5, "midPrice"],
            [6, "Buy", 1, "GTC", "bestBidPrice", -2, "bestStaticBidPrice"],
            [2, "Sell", 2, "GTT", "bestOfferPrice", 3, "bestStaticOfferPrice"],
    ),
    indirect=True,
)
@pytest.mark.asyncio
async def test_SubmitPeggedOrders(
        Pegged_Order_Submit, CheckOrderOnStream, order_param, GetMarketData, NewMarket, EndOpenAuction, EndAuction,
        context
):
    """
    Submits different types of Pegged orders and check that
    they are Active.
    """

    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    LOGGER.info("Step1. Submit {} Pegged Order ".format(order_param[3]))
    oref = Pegged_Order_Submit(
        market=context["MarketID_Enacted"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )
    LOGGER.info("Step1. Check {} Pegged Order is Active".format(order_param[3]))
    assert (
            CheckOrderOnStream(
                market=context["MarketID_Enacted"],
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
            is not None
    )


@pytest.mark.full
@pytest.mark.commit
@pytest.mark.skip(reason="Needs to be replaced with integration test")
@pytest.mark.asyncio
async def test_LiqProviderSubmission(
        grpc_stub_trd_data,
        DepositAsset,
        WaitUpdatePartyAccountBal,
        Limit_Order_Submit,
        CheckMarketData,
        NewMarket,
        EndOpenAuction,
        EndAuction,
        wallet_create_auth,
        EBusGetAllEvents,
        CalcAssertTargetStakeForMarket,
        ProvideLiquidity,
        GetLiqProvOrders,
        GetLPResponseData,
        GetPartyAccountBal,
        context
):
    """
    Liquidity is provided by the party during an
    Market proposal. Market is voted in and after
    Open Auction LP orders are created and submission is Active.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    await DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    )
    await DepositAsset(partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1)
    # ebus = conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=40)

    liqProvDict = dict()
    liqProvDict["provider"] = context["stake_holders"][0]
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5], [7, "midPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5], [5, "midPrice", 5]]
    newMarketId = await NewMarket(
        proposer=context["stake_holders"][0],
        voter=context["stake_holders"][1],
        assetId=context["AssetID_Enacted"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    CheckMarketData(marketId=newMarketId, state="OpenAuction")
    EndOpenAuction(newMarketId, traders)
    CheckMarketData(marketId=newMarketId, state="MonitorAuction")
    EndAuction(newMarketId, traders, bestBid=100, bestAsk=300)
    CheckMarketData(marketId=newMarketId, state="Continuous")
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert len(lpdict.get("buys")) == len(lpdict.get("sells")) == 2
    # check marketValue proxy
    # ts = CalcAssertTargetStakeForMarket(
    #     busEvents=allevts,
    #     marketId=newMarketId)
    WaitUpdatePartyAccountBal(
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=20956917
    )
    WaitUpdatePartyAccountBal(
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=29017083
    )
    assert (
            GetPartyAccountBal(ruser, "Bond", context["AssetID_Enacted"], marketId=newMarketId)
            == "26000"
    )


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.commit
@pytest.mark.parametrize(
    "order_param",
    [
        (
                1,
                "Buy",
                "GTC",
                "bestBidPrice",
                -20,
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
async def test_BulkCancelActivePeggedForTrader(
        Pegged_Order_Submit,
        Verify_Order,
        GetMarketData,
        Get_Order_ById,
        CheckOrderOnStream,
        grpc_stub_trd_data,
        order_param,
        Limit_Order_Submit,
        DepositAsset,
        wallet_create_auth,
        Cancel_Order,
        GetOrdersByParty,
        context
):
    LOGGER.info(GetMarketData(context["MarketID_Enacted"])["marketTradingMode"])
    """
    Bulk Cancel large number of Active Pegged orders for a
    specific trader.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    await DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=900000
    )
    ref = int(GetMarketData(context["MarketID_Enacted"], marketData=order_param[5]))
    if ref < 200:
        if order_param[3] == "midPrice" or order_param[3] == "bestBidPrice":
            Limit_Order_Submit(
                market=context["MarketID_Enacted"],
                size=20,
                price=1000 + order_param[4],
                side=order_param[1],
                trader=context["traders"][1],
                tforce="GTC",
            )
        Limit_Order_Submit(
            market=context["MarketID_Enacted"],
            size=20,
            price=1000 - order_param[4],
            side="Sell",
            trader=context["traders"][2],
            tforce="GTC",
        )
        time.sleep(2)
    for i in range(0, 2):
        oref = Pegged_Order_Submit(
            market=context["MarketID_Enacted"],
            size=order_param[0],
            side=order_param[1],
            trader=ruser,
            tforce=order_param[2],
            pegRef=order_param[3],
            pegOffset=order_param[4],
        )
        CheckOrderOnStream(
            market=context["MarketID_Enacted"],
            trader=ruser,
            size=order_param[0],
            side=order_param[1],
            status="Active",
            ordRef=oref,
            tforce=order_param[2],
            ordtype="Limit",
        )
        oref = Pegged_Order_Submit(
            market=context["MarketID_Enacted"],
            size=order_param[6],
            side=order_param[7],
            trader=ruser,
            tforce=order_param[8],
            pegRef=order_param[9],
            pegOffset=order_param[10],
        )
        CheckOrderOnStream(
            market=context["MarketID_Enacted"],
            trader=ruser,
            size=order_param[6],
            side=order_param[7],
            status="Active",
            ordRef=oref,
            tforce=order_param[8],
            ordtype="Limit",
        )
    Cancel_Order(trader=ruser)
    time.sleep(6)
    jsons = GetOrdersByParty(ruser)
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert (
                jsons["orders"][i]["status"] == conftest.statusDict.get("Cancelled")["Name"]
                or jsons["orders"][i]["status"]
                == conftest.statusDict.get("Stopped")["Name"]
        )
    request = trd.PositionsByPartyRequest(party_id=pubKey)
    response = grpc_stub_trd_data.PositionsByParty(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    # assert (abs(int(jsons['positions'][0]['openVolume'])) == 0)
    # assert (abs(int(jsons['positions'][0]['unrealisedPnl'])) == 0)
    # assert (abs(int(jsons['positions'][0]['realisedPnl'])) == 0)
    # assert (int(jsons['positions'][0]['averageEntryPrice']) == 0)
    request = trd.PartyAccountsRequest(party_id=pubKey)
    response = grpc_stub_trd_data.PartyAccounts(request)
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


def test_Assets():
    """
    Checks that assets graphQl schema
    has the correct structure.
    """
    query = """{
        assets {
          id
          name
          symbol
          minLpStake
          source {
            ... on BuiltinAsset {
              maxFaucetAmountMint
            }
            ... on ERC20 {
              contractAddress
            }
          }
          totalSupply
          decimals
        }
    }
    """

    r = requests.post(conftest.envs[conftest.env]["data_gql_node"], json={"query": query})
    json_data = json.loads(r.text)
    # print(json_data)
    for asset in json_data["data"].get("assets"):
        if asset:
            assert "id" in asset, asset
            assert "name" in asset, asset
            assert "symbol" in asset, asset
            assert "totalSupply" in asset, asset
            assert "decimals" in asset, asset
            assert "minLpStake" in asset, asset
            if "contractAddress" not in asset["source"]:
                assert "maxFaucetAmountMint" in asset["source"], asset
        else:
            assert False, "No assets from GraphQL query"

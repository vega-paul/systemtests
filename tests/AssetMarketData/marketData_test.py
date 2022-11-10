import json

import grpc
import pytest

from modules import exceptionHandler
from modules.govMod import governMod
from modules.orderMod import ordersMod
from google.protobuf.json_format import MessageToJson, MessageToDict
from google.protobuf.empty_pb2 import Empty

import time
import asyncio
from data_node.api.v2 import trading_data_pb2 as trd_v2
from modules.assetsMod import astsMod
from modules.utils import utils
from modules.marketTrad import marketsTrading
from settings import *
import logging
from modules.apiMod.apiMod import get_api

api = get_api()


global mdstrm


@pytest.fixture(scope="module")
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


@pytest.fixture(autouse=True, scope='module')
def createWallets_topUpAccounts(
context
):
    utils.reset_epoch(context)
    marketsTrading.traders(context, count=5, deposit=True, trader_type='traders')
    governMod.market(context, reset=True)



def test_CheckDepositsForParties(context):
    for trader in traders[3:]:
        deposits = astsMod.GetDepositsForParty(trader)
        if not deposits:
            assert False, "Expected deposits but found none for pubkey: {}".format(
                context["pubkeys"][trader]
            )
        else:
            assert len(deposits) == 1

            assert deposits["deposits"][0]["asset"] == context["AssetID"]
            assert deposits["deposits"][0]["amount"] == "10000000"


# TO DO: verify expiry and withdrawn fields
def test_CheckWithdrawalsForParties(context):
    for trader in traders[3:]:
        wdrawals = astsMod.GetWithdrawalsForParty(context,trader)
        if not wdrawals:
            assert False, "Expected withdrawals but found none for pubkey: {}".format(
                context["pubkeys"][trader]
            )
        else:
            assert len(wdrawals) == 1
            assert wdrawals["withdrawals"][0]["asset"] == context["AssetID"]
            assert wdrawals["withdrawals"][0]["amount"] == "1000"


def test_Markets(context):
    """
    Gets all the markets and checks that
    data structure is as expected.
    """
    try:
        response = api.grpc_stub_trd_data_v2.ListMarkets(Empty())
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    if response:
        markets = [MessageToDict(edge.node) for edge in response.markets.edges]
        for market in markets:
            assert "id" in market
            assert "tradableInstrument" in market
            assert "instrument" in market["tradableInstrument"]
            assert "id" in market["tradableInstrument"]["instrument"]
            assert "code" in market["tradableInstrument"]["instrument"]
            assert "name" in market["tradableInstrument"]["instrument"]
            # assert ('baseName' in
            #        jsons['markets'][i]['tradableInstrument']['instrument'])
            # assert ('quoteName' in
            #         jsons['markets'][i]['tradableInstrument']['instrument'])
            assert "metadata" in market["tradableInstrument"]["instrument"]
            # assert (int(jsons['markets'][i]['tradableInstrument']
            #             ['instrument']['initialMarkPrice']) > 0)
            assert "future" in market["tradableInstrument"]["instrument"]
            assert (
                "maturity"
                in market["tradableInstrument"]["instrument"]["future"]
            )
            assert (
                "settlementAsset"
                in market["tradableInstrument"]["instrument"]["future"]
            )
            assert (
                "oracleSpec"
                in market["tradableInstrument"]["instrument"]["future"]
            )
            assert (
                "id"
                in market["tradableInstrument"]["instrument"]["future"][
                    "oracleSpec"
                ]
            )
            assert (
                "pubKeys"
                in market["tradableInstrument"]["instrument"]["future"][
                    "oracleSpec"
                ]
            )
            assert (
                "filters"
                in market["tradableInstrument"]["instrument"]["future"][
                    "oracleSpec"
                ]
            )
            assert (
                "conditions"
                in market["tradableInstrument"]["instrument"]["future"][
                    "oracleSpec"
                ]["filters"][0]
            )
            assert (
                "key"
                in market["tradableInstrument"]["instrument"]["future"][
                    "oracleSpec"
                ]["filters"][0]
            )
            assert (
                "oracleSpecBinding"
                in market["tradableInstrument"]["instrument"]["future"]
            )
            assert (
                "settlementDataProperty"
                in market["tradableInstrument"]["instrument"]["future"][
                    "oracleSpecBinding"
                ]
            )
            assert "marginCalculator" in market["tradableInstrument"]
            assert (
                "scalingFactors"
                in market["tradableInstrument"]["marginCalculator"]
            )
            assert (
                "searchLevel"
                in market["tradableInstrument"]["marginCalculator"][
                    "scalingFactors"
                ]
            )
            assert (
                int(
                    market["tradableInstrument"]["marginCalculator"][
                        "scalingFactors"
                    ]["initialMargin"]
                )
                > 0
            )
            assert (
                int(
                    market["tradableInstrument"]["marginCalculator"][
                        "scalingFactors"
                    ]["collateralRelease"]
                )
                > 0
            )
            assert "logNormalRiskModel" in market["tradableInstrument"]
            assert (
                "riskAversionParameter"
                in market["tradableInstrument"]["logNormalRiskModel"]
            )
            assert (
                "tau" in market["tradableInstrument"]["logNormalRiskModel"]
            )
            assert (
                "params"
                in market["tradableInstrument"]["logNormalRiskModel"]
            )
            assert "decimalPlaces" in market
            assert "fees" in market
            assert "factors" in market["fees"]
            assert "makerFee" in market["fees"]["factors"]
            assert "infrastructureFee" in market["fees"]["factors"]
            assert "liquidityFee" in market["fees"]["factors"]
            assert "tickSize" in market["continuous"]

    else:
        assert False


def test_MarketsData(context):
    """
    Gets all the markets data and checks that
    data structure is as expected.
    """
    response = api.grpc_stub_trd_data_v2.ListLatestMarketData(Empty())
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        for i in range(0, len(jsons["marketsData"])):
            # print(jsons['marketsData'][i])
            assert "markPrice" in jsons["marketsData"][i]
            assert "market" in jsons["marketsData"][i]
            assert "marketTradingMode" in jsons["marketsData"][i]
            assert "timestamp" in jsons["marketsData"][i]
            assert "bestBidPrice" in jsons["marketsData"][i]
            assert "bestBidVolume" in jsons["marketsData"][i]
            assert "bestOfferPrice" in jsons["marketsData"][i]
            assert "bestOfferVolume" in jsons["marketsData"][i]
            assert "midPrice" in jsons["marketsData"][i]
            assert "openInterest" in jsons["marketsData"][i]
            assert "auctionStart" in jsons["marketsData"][i]
            assert "auctionEnd" in jsons["marketsData"][i]
            assert "indicativePrice" in jsons["marketsData"][i]
            assert "indicativeVolume" in jsons["marketsData"][i]
    else:
        assert False


def test_MarketDataByID(context):
    """
    Gets MarketDataByID and checks
    that all fields are present.
    """
    market_ids = []
    try:
        response = api.grpc_stub_trd_data_v2.ListMarkets(Empty())
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    if response:
        market_ids = [edge.node.id for edge in response.markets.edges]
    for market in market_ids:
        request = trd_v2.GetLatestMarketDataRequest(market_id=market)
        try:
            response = api.grpc_stub_trd_data_v2.GetLatestMarketData(request)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                print("Market: ", market)
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            assert "markPrice" in jsons["marketData"]
            assert "market" in jsons["marketData"]
            assert "timestamp" in jsons["marketData"]
            assert "bestBidPrice" in jsons["marketData"]
            assert "bestBidVolume" in jsons["marketData"]
            assert "bestOfferPrice" in jsons["marketData"]
            assert "bestOfferVolume" in jsons["marketData"]
            assert "midPrice" in jsons["marketData"]
            assert "openInterest" in jsons["marketData"]
            assert "auctionStart" in jsons["marketData"]
            assert "auctionEnd" in jsons["marketData"]
            assert "indicativePrice" in jsons["marketData"]
            assert "indicativeVolume" in jsons["marketData"]
        else:
            assert False


@pytest.mark.full
def test_get_markets_by_id(context):
    """
    Gets all markets with MarketByID and checks
    that all fields are present.
    Details of a market's instrument must be available for each market through the API (0001-MKTF-001)
    Details of a market's product must be available for each market through the API (0001-MKTF-002)
    Details of a market's tradable instrument must be available for each market through the API (0001-MKTF-003)
    Market framework can report position decimal places 0001-MKTF-004
    """
    markets = marketsTrading.list_markets()['markets']['edges']
    for each in markets:
        market = each['node']

        assert "id" in market
        assert "tradableInstrument" in market
        assert "instrument" in market["tradableInstrument"]
        assert "id" in market["tradableInstrument"]["instrument"]
        assert "code" in market["tradableInstrument"]["instrument"]
        assert "metadata" in market["tradableInstrument"]["instrument"]
        assert "future" in market["tradableInstrument"]["instrument"]
        assert (
                "settlementAsset"
                in market["tradableInstrument"]["instrument"]["future"]
        )
        assert (
                "dataSourceSpecForSettlementData"
                in market["tradableInstrument"]["instrument"]["future"]
        )
        assert (
                "dataSourceSpecForTradingTermination"
                in market["tradableInstrument"]["instrument"]["future"]
        )
        assert (
                "dataSourceSpecBinding"
                in market["tradableInstrument"]["instrument"]["future"]
        )
        assert (
                "id"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecForSettlementData"
                ]
        )
        assert (
                "signers"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecForSettlementData"
                ]["data"]['external']['oracle']
        )
        assert (
                "filters"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecForSettlementData"
                ]["data"]['external']['oracle']
        )
        assert (
                "conditions"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecForSettlementData"
                ]["data"]['external']['oracle']["filters"][0]
        )
        assert (
                "key"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecForSettlementData"
                ]["data"]['external']['oracle']["filters"][0]
        )
        assert "logNormalRiskModel" in market["tradableInstrument"]
        assert (
                "riskAversionParameter"
                in market["tradableInstrument"]["logNormalRiskModel"]
        )
        assert "tau" in market["tradableInstrument"]["logNormalRiskModel"]
        assert (
                "params" in market["tradableInstrument"]["logNormalRiskModel"]
        )
        assert "decimalPlaces" in market
        assert "settlementDataDecimals" in market["tradableInstrument"]["instrument"]["future"]
        assert "positionDecimalPlaces" in market


def test_MarketDepthEmpty(
        context
):
    """
    Checks MarketDepth is empty when no orders.
    """
    marketsTrading.CheckMarketDepth(marketId=context["MrktID_Enacted"])


@pytest.mark.parametrize("order_param", [["IOC"], ["FOK"]], indirect=True)
def test_MarketDepthMarketOrders(
        context, order_param
):
    """
    User submits a Market order during an auction.
    Orders do not remain in the market depth.
    """
    ord_ref_1 = ordersMod.market_order_submit(context,
        market=context["MrktID_Enacted"],
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce=order_param[0],
    )
    assert (
        ordersMod.find_and_verify_order_event(context,
            market=context["MrktID_Enacted"],
            trader=context["traders"][0],
            size=10,
            price=0,
            status="Rejected",
            ordRef=ord_ref_1,
            tforce=order_param[0],
            ordtype="Market",
        )
        is not None
    )
    marketsTrading.CheckMarketDepth(marketId=context["MrktID_Enacted"])


def test_MarketDepthRejectedOrder(context):
    """
    MarketDepth is empty as all of the orders
    are Rejected.
    """
    for i in range(1, 3):
        ordersMod.limit_order_submit(context,
            market=context["MrktID_Enacted"],
            size=20000000000,
            price=1000000000 * i,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
    for i in range(1, 3):
        ordersMod.limit_order_submit(context,
            market=context["MrktID_Enacted"],
            size=20000000000,
            price=1000000000 * i,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )
    time.sleep(4)
    marketsTrading.CheckMarketDepth(marketId=context["MrktID_Enacted"])

def test_MarketDepthExpiredOrder(
        context
):
    """
    MarketDepth is empty as all of the orders
    are Expired.
    """
    evtBusTypeList = [busEventTypeDict.get("Order")["Val"]]
    ebus_ord = utils.scan_events(
        grpc_stub_trd_data, evtBusTypeList, tmout=7
    )
    oref, oid = ordersMod.limit_order_submit(context,
        market=context["MrktID_Enacted"],
        size=15,
        price=33,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=6,
    )
    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)
    assert (
        ordersMod.find_and_verify_order_event(context,
            market=context["MrktID_Enacted"],
            trader=context["traders"][0],
            size=15,
            side="Buy",
            status="Expired",
            ordRef=oref,
            tforce="GTT",
            ordtype="Limit",
            ebusOrdList=ordEvts,
        )
        is not None
    )
    marketsTrading.CheckMarketDepth(marketId=context["MrktID_Enacted"])


def test_MarketDepthBuyAndSellOrders(
        context
):
    """
    MarketDepth is empty as all of the orders
    are Filled.
    """
    for i in range(len(traders)):
        ordersMod.cancel_order(context,market=context["MrktID_Enacted"], trader=traders[i])
    ordersMod.limit_order_submit(context,
        market=context["MrktID_Enacted"],
        size=10,
        price=38,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=120,
    )
    ordersMod.limit_order_submit(context,
        market=context["MrktID_Enacted"],
        size=10,
        price=38,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTT",
        expireInSecs=120,
    )
    time.sleep(4)
    buyDepth = [{"price": "38", "numberOfOrders": "1", "volume": "10"}]
    sellDepth = [{"price": "38", "numberOfOrders": "1", "volume": "10"}]
    marketsTrading.CheckMarketDepth(
        marketId=context["MrktID_Enacted"], buydepth=buyDepth, selldepth=sellDepth
    )


def test_MarketDepthCancelOrder(
        context
):
    """
    MarketDepth is empty as all of the orders
    are Cancelled.
    """
    for i in range(len(traders)):
        ordersMod.cancel_order(context,market=context["MrktID_Enacted"], trader=traders[i])
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
        market=context["MrktID_Enacted"],
        size=10,
        price=38,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=120,
    )
    ordId = ordersMod.find_and_verify_order_event(context,
        market=context["MrktID_Enacted"],
        trader=context["traders"][0],
        size=10,
        price=38,
        status="Active",
        ordRef=ord_ref,
        tforce="GTT",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    ordersMod.cancel_order(context,market=context["MrktID_Enacted"], trader=context["traders"][0], orderId=ordId)
    assert (
        ordersMod.find_and_verify_order_event(context,
            market=context["MrktID_Enacted"],
            trader=context["traders"][0],
            size=10,
            price=38,
            status="Cancelled",
            ordRef=ord_ref,
            tforce="GTT",
            ordtype="Limit",
        )
        is not None
    )
    marketsTrading.CheckMarketDepth(marketId=context["MrktID_Enacted"])


def test_MarketDepthSellOnly(
        context
):
    """
    Tests the marketdepth if there are only Sell
    orders in the book
    """
    ordersMod.limit_order_submit(context,
        market=context["MrktID_Enacted"],
        size=5,
        price=30,
        side="Sell",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=120,
    )
    time.sleep(4)
    sellDepth = [{"price": "30", "numberOfOrders": "1", "volume": "5"}]
    marketsTrading.CheckMarketDepth(marketId=context["MrktID_Enacted"], selldepth=sellDepth)


def test_MarketDepthBuyOnly(
        context
):
    """
    Tests the marketdepth if there are only Buy
    orders in the book
    """
    for i in range(len(traders)):
        ordersMod.cancel_order(context,market=context["MrktID_Enacted"], trader=traders[i])
    ordersMod.limit_order_submit(context,
        market=context["MrktID_Enacted"],
        size=7,
        price=29,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=120,
    )
    time.sleep(4)
    buyDepth = [{"price": "29", "numberOfOrders": "1", "volume": "7"}]
    marketsTrading.CheckMarketDepth(marketId=context["MrktID_Enacted"], buydepth=buyDepth)


def test_MarketDepthLevel1(context):
    """
    Tests the marketdepth if there are both Buy
    and Sells orders in the book at the same price.
    """
    for i in range(len(traders)):
        ordersMod.cancel_order(context,market=context["MrktID_Enacted"], trader=traders[i])
    for i in range(0, 2):
        ordersMod.limit_order_submit(context,
            market=context["MrktID_Enacted"],
            size=2,
            price=15,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
    for i in range(0, 2):
        ordersMod.limit_order_submit(context,
            market=context["MrktID_Enacted"],
            size=2,
            price=20,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )
    time.sleep(4)
    buyDepth = [{"price": "15", "numberOfOrders": "2", "volume": "4"}]
    sellDepth = [{"price": "20", "numberOfOrders": "2", "volume": "4"}]
    marketsTrading.CheckMarketDepth(
        marketId=context["MrktID_Enacted"], buydepth=buyDepth, selldepth=sellDepth
    )


def test_MarketDepthLevel2(context):
    """
    Tests the marketdepth if there are both Buy
    and Sells orders in the book in a different
    prices.
    """
    for i in range(len(traders)):
        ordersMod.cancel_order(context,market=context["MrktID_Enacted"], trader=traders[i])
    for i in range(1, 3):
        ordersMod.limit_order_submit(context,
            market=context["MrktID_Enacted"],
            size=2,
            price=5 * i,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
    for i in range(1, 3):
        ordersMod.limit_order_submit(context,
            market=context["MrktID_Enacted"],
            size=2,
            price=11 * i,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )
    time.sleep(4)
    buyDepth = [
        {"price": "10", "numberOfOrders": "1", "volume": "2"},
        {"price": "5", "numberOfOrders": "1", "volume": "2"},
    ]
    sellDepth = [
        {"price": "11", "numberOfOrders": "1", "volume": "2"},
        {"price": "22", "numberOfOrders": "1", "volume": "2"},
    ]
    marketsTrading.CheckMarketDepth(
        marketId=context["MrktID_Enacted"], buydepth=buyDepth, selldepth=sellDepth
    )


def test_MarketDataBestBid(context):
    """
    Checks for market data BestBid Price and Volume.
    """
    for i in range(len(traders)):
        ordersMod.cancel_order(context,market=context["MrktID_Enacted"], trader=traders[i])
    for i in range(1, 11):
        ordersMod.limit_order_submit(context,
            market=context["MrktID_Enacted"],
            size=i,
            price=5 * i,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
    time.sleep(4)
    request = trd_v2.GetLatestMarketDataRequest(market_id=context["MrktID_Enacted"])
    response = api.grpc_stub_trd_data_v2.GetLatestMarketData(request)
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        # print(jsons)
        assert jsons["marketData"]["bestBidPrice"] == "50"
        assert jsons["marketData"]["bestBidVolume"] == "10"


def test_MarketDataBestAsk(context):
    """
    Checks for market BestOffer Price and Volume.
    """
    for i in range(len(traders)):
        ordersMod.cancel_order(context,market=context["MrktID_Enacted"], trader=traders[i])
    for i in range(1, 11):
        ordersMod.limit_order_submit(context,
            market=context["MrktID_Enacted"],
            size=i,
            price=10 * i,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )
    time.sleep(4)
    request = trd_v2.GetLatestMarketDataRequest(market_id=context["MrktID_Enacted"])
    response = api.grpc_stub_trd_data_v2.GetLatestMarketData(request)
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        # print(jsons)
        assert jsons["marketData"]["bestOfferPrice"] == "10"
        assert jsons["marketData"]["bestOfferVolume"] == "1"


@pytest.mark.skip("WIP")

def test_MarketCrossedBook(
        context
):
    """
    Checks the correctness of the MarketDepth
    as received on the stream.
    """
    global mdstrm
    for i in range(1, 20):
        ordersMod.limit_order_submit(context,
            market=context["MrktID_Enacted"],
            size=2,
            price=10 * i,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
    for i in range(1, 20):
        ordersMod.limit_order_submit(context,
            market=context["MrktID_Enacted"],
            size=2,
            price=10 * i,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )
    for i in range(1, 10):
        ordersMod.limit_order_submit(context,
            market=context["MrktID_Enacted"],
            size=2,
            price=12 * i,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
    for i in range(1, 10):
        ordersMod.limit_order_submit(context,
            market=context["MrktID_Enacted"],
            size=2,
            price=10 * i,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )
    # MarketDepthStream(mdstrm)


@pytest.mark.full
@pytest.mark.parametrize(
    "order_param",
    (
            [2, 150, "Buy", 0, "IOC", "Stopped"],
            [6, 170, "Buy", 1, "GTC", "Active"],
            [2, 160, "Buy", 2, "FOK", "Stopped"],
    ),
    indirect=True,
)
def test_GetOrderByMarketAndId(
        order_param,
        context,

):
    """
    Submit GTC order.
    Retrieve order using OrderByMarketID
    and check fields and values.
    """
    ordersMod.reset_market(context, market=context["MarketID"])
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                           market=context["MarketID"],
                                           size=order_param[0],
                                           price=order_param[1],
                                           side=order_param[2],
                                           trader=context["traders"][order_param[3]],
                                           tforce=order_param[4],
                                           confirm_order=True,
                                           confirm_status=order_param[5],
                                           )
    order = marketsTrading.order_by_id(ord_id)
    ordersMod.OrderHasAllFields(order)


@pytest.mark.full
def test_OrdersByMarket(context
                        ):
    """
    Retrieves all the orders for the Market.
    Checks that all of the order fields are
    present.

    """
    logging.info("Step1. Call OrdersByMarketRequest for single market")
    request = trd_v2.ListOrdersRequest(market_id=context["MarketID"])
    response = api.grpc_stub_trd_data_v2.ListOrders(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    logging.info("Step2. Go through the list of all orders, check all fields present")
    orders = jsons["orders"]['edges']
    assert len(orders) > 0
    for order in orders:
        ordersMod.OrderListHasAllFields(order['node'])

@pytest.mark.full
@pytest.mark.parametrize(
    "order_param",
    (
            [2, 120, "Buy", 0, "IOC", "Stopped"],
            [6, 130, "Buy", 1, "GTC", "Active"],
            [2, 140, "Buy", 2, "FOK", "Stopped"],
    ),
    indirect=True,
)
def test_OrdersByPartyId(context, order_param):
    """
    Check that orders belong to the given
    PartyId using OrdersByParty.
    """
    ordersMod.reset_market(context, market=context["MarketID"])
    logging.info("Step1. Submit Limit order")
    oref, oid = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        price=order_param[1],
        side=order_param[2],
        trader=context["traders"][order_param[3]],
        tforce=order_param[4],
        confirm_order=True,
        confirm_status=order_param[5]
    )
    logging.info("Step2. Retrieve the order by party")
    # First, make sure we can retrieve the order at all. This proves data-node has received the event.
    ordersMod.Get_Order_ById(orderId=oid)
    # Now retrieve by party.
    request = trd_v2.ListOrdersRequest(party_id=context["pubkeys"][context["traders"][order_param[3]]])
    response = api.grpc_stub_trd_data_v2.ListOrders(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    logging.info("Step3. Check data structure of the orders")
    orders = jsons["orders"]['edges']
    assert len(orders) > 0
    for order in orders:
        ordersMod.OrderListHasAllFields(order['node'])


@pytest.mark.parametrize(
    "order_param",
    (
        [2, 15, "Buy", 0, "IOC"],
        [6, 17, "Buy", 1, "GTC"],
        [2, 15, "Buy", 2, "FOK"],
    ),
    indirect=True,
)
def test_OrdersByOrderId(
        context, order_param
):
    """
    Check that orders can be retrieved
    with OrdersByOrderId.
    """
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
        market=context["MrktID_Enacted"],
        size=order_param[0],
        price=order_param[1],
        side=order_param[2],
        trader=order_param[3],
        tforce=order_param[4],
    )
    ord_id = ordersMod.find_and_verify_order_event(context,
        market=context["MrktID_Enacted"],
        trader=order_param[3],
        size=order_param[0],
        price=order_param[1],
        ordRef=ord_ref,
        tforce=order_param[4],
        ordtype="Limit",
    )
    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
        order,
        id=ord_id,
        marketId=context["MrktID_Enacted"],
        partyId=order_param[3],
        size=str(order_param[0]),
        price=str(order_param[1]),
        tif=order_param[4],
        side=order_param[2],
        kind="Limit",
    )


@pytest.mark.parametrize(
    "order_param",
    (
        [2, 15, "Sell", 0, "IOC"],
        [6, 13, "Buy", 1, "GTC"],
        [2, 10, "Buy", 2, "FOK"],
    ),
    indirect=True,
)
def test_OrderByReference(
        context, order_param
):
    """
    Check that orders can be retrieved
    with OrdersByReference.
    """
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
        market=context["MrktID_Enacted"],
        size=order_param[0],
        price=order_param[1],
        side=order_param[2],
        trader=order_param[3],
        tforce=order_param[4],
    )
    time.sleep(5)
    request = api.trd_v2.ListOrdersRequest(reference=str(ord_ref))
    response = api.grpc_stub_trd_data_v2.ListOrders(request)
    assert len(response.orders.edges) > 0
    order = MessageToDict(response.orders.edges[0].node, including_default_value_fields=True)
    ordersMod.OrderHasAllFields(order)


def test_PartyById(context):
    """
    Retrieves parties by PartyID
    """
    for trader in traders:
        request = trd_v2.GetParty(party_id=context["pubkeys"][trader])
        response = api.grpc_stub_trd_data_v2.GetParty(request)
        party = MessageToDict(response.party, including_default_value_fields=True)
        assert party["id"] == context["pubkeys"][trader]


def test_GetAllParties(context):
    """
    Retrieves parties by PartyID
    """
    response = api.grpc_stub_trd_data_v2.ListParties(Empty())
    assert response.parties.edges > 0, "Parties not returned"
    returned_party_ids = [edge.node.id  for edge in response.parties.edges ]
    for party_id in context["pubkeys"].values():
        assert party_id in returned_party_ids

import grpc
import pytest
from modules.orderMod import ordersMod
from modules import grpc_stub_trd_data, exceptionHandler

import json
from google.protobuf.json_format import MessageToJson
from google.protobuf.empty_pb2 import Empty

import time
import asyncio
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from modules.assetsMod import astsMod
from modules.utils import utils
from modules.marketTrad import marketsTrading
from settings import *
import logging
from managers.layer import Prep_data

prep_data = Prep_data()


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
    prep_data.traders(context, count=5, deposit=True, trader_type='traders')
    prep_data.market(context, reset=True)

    return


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


# def test_Statistics(GetStatistics, grpc_stub_trd_data):
#     """
#     Checks Core statistics.
#     """
#     try:
#         response = GetStatistics()
#     except grpc.RpcError as e:
#         if e.code() == grpc.StatusCode.INTERNAL:
#             exceptionHandler.get_status_metadata(e)
#         else:
#             raise e
#     except Exception as e:
#         raise e
#     if response:
#         jsons = json.loads(
#             MessageToJson(response, including_default_value_fields=True))


def test_Markets(context):
    """
    Gets all the markets and checks that
    data structure is as expected.
    """
    try:
        response = grpc_stub_trd_data().Markets(Empty())
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        for i in range(0, len(jsons["markets"])):
            assert "id" in jsons["markets"][i]
            assert "tradableInstrument" in jsons["markets"][i]
            assert "instrument" in jsons["markets"][i]["tradableInstrument"]
            assert "id" in jsons["markets"][i]["tradableInstrument"]["instrument"]
            assert "code" in jsons["markets"][i]["tradableInstrument"]["instrument"]
            assert "name" in jsons["markets"][i]["tradableInstrument"]["instrument"]
            # assert ('baseName' in
            #        jsons['markets'][i]['tradableInstrument']['instrument'])
            # assert ('quoteName' in
            #         jsons['markets'][i]['tradableInstrument']['instrument'])
            assert "metadata" in jsons["markets"][i]["tradableInstrument"]["instrument"]
            # assert (int(jsons['markets'][i]['tradableInstrument']
            #             ['instrument']['initialMarkPrice']) > 0)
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
                "oracleSpec"
                in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"]
            )
            assert (
                "id"
                in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                    "oracleSpec"
                ]
            )
            assert (
                "pubKeys"
                in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                    "oracleSpec"
                ]
            )
            assert (
                "filters"
                in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                    "oracleSpec"
                ]
            )
            assert (
                "conditions"
                in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                    "oracleSpec"
                ]["filters"][0]
            )
            assert (
                "key"
                in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                    "oracleSpec"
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
        assert False


def test_MarketsData(context):
    """
    Gets all the markets data and checks that
    data structure is as expected.
    """
    response = grpc_stub_trd_data().MarketsData(Empty())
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
    marketList = []
    try:
        response = grpc_stub_trd_data().Markets(Empty())
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        for i in range(0, len(jsons["markets"])):
            marketList.append(jsons["markets"][i]["id"])
    for market in marketList:
        request = trd.MarketDataByIDRequest(market_id=market)
        try:
            response = grpc_stub_trd_data().MarketDataByID(request)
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
    marketList = []
    try:
        response = grpc_stub_trd_data().Markets(Empty())
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        for i in range(0, len(jsons["markets"])):
            marketList.append(jsons["markets"][i]["id"])
    found_at_least_one_market = False
    for market in marketList:
        request = trd.MarketByIDRequest(market_id=market)
        try:
            response = grpc_stub_trd_data().MarketByID(request)
        except grpc.RpcError as grpc_error:
            if grpc_error.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(grpc_error)
            else:
                raise err
        except Exception as err:
            raise err
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True)
        )
        found_at_least_one_market = True
        assert "id" in jsons["market"]
        assert "tradableInstrument" in jsons["market"]
        assert "instrument" in jsons["market"]["tradableInstrument"]
        assert "id" in jsons["market"]["tradableInstrument"]["instrument"]
        assert "code" in jsons["market"]["tradableInstrument"]["instrument"]
        assert "metadata" in jsons["market"]["tradableInstrument"]["instrument"]
        assert "future" in jsons["market"]["tradableInstrument"]["instrument"]
        assert (
            "settlementAsset"
            in jsons["market"]["tradableInstrument"]["instrument"]["future"]
        )
        assert (
            "oracleSpecForSettlementPrice"
            in jsons["market"]["tradableInstrument"]["instrument"]["future"]
        )
        assert (
            "oracleSpecForTradingTermination"
            in jsons["market"]["tradableInstrument"]["instrument"]["future"]
        )
        assert (
            "oracleSpecBinding"
            in jsons["market"]["tradableInstrument"]["instrument"]["future"]
        )
        assert (
            "id"
            in jsons["market"]["tradableInstrument"]["instrument"]["future"][
                "oracleSpecForSettlementPrice"
            ]
        )
        assert (
            "pubKeys"
            in jsons["market"]["tradableInstrument"]["instrument"]["future"][
                "oracleSpecForSettlementPrice"
            ]
        )
        assert (
            "filters"
            in jsons["market"]["tradableInstrument"]["instrument"]["future"][
                "oracleSpecForSettlementPrice"
            ]
        )
        assert (
            "conditions"
            in jsons["market"]["tradableInstrument"]["instrument"]["future"][
                "oracleSpecForSettlementPrice"
            ]["filters"][0]
        )
        assert (
            "key"
            in jsons["market"]["tradableInstrument"]["instrument"]["future"][
                "oracleSpecForSettlementPrice"
            ]["filters"][0]
        )
        assert "logNormalRiskModel" in jsons["market"]["tradableInstrument"]
        assert (
            "riskAversionParameter"
            in jsons["market"]["tradableInstrument"]["logNormalRiskModel"]
        )
        assert "tau" in jsons["market"]["tradableInstrument"]["logNormalRiskModel"]
        assert (
            "params" in jsons["market"]["tradableInstrument"]["logNormalRiskModel"]
        )
        assert "decimalPlaces" in jsons["market"]
        assert "settlementPriceDecimals" in jsons["market"]["tradableInstrument"]["instrument"]["future"]
        assert "positionDecimalPlaces" in jsons["market"]
        logging.info(f"Verified market content {jsons['market']['id']}")
    if not found_at_least_one_market:
        raise AssertionError(f"No markets returned for checking")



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
    request = trd.MarketDataByIDRequest(market_id=context["MrktID_Enacted"])
    response = grpc_stub_trd_data().MarketDataByID(request)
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
    request = trd.MarketDataByIDRequest(market_id=context["MrktID_Enacted"])
    response = grpc_stub_trd_data().MarketDataByID(request)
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
    order = marketsTrading.orderByMarketAndID(context["MarketID"], ord_id)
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
    request = trd.OrdersByMarketRequest(market_id=context["MarketID"])
    response = grpc_stub_trd_data().OrdersByMarket(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    logging.info("Step2. Go through the list of all orders, check all fields present")
    assert len(jsons["orders"]) > 0
    for i in range(0, len(jsons["orders"])):
        ordersMod.OrderListHasAllFields(jsons["orders"][i])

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
    request = trd.OrdersByPartyRequest(party_id=context["pubkeys"][context["traders"][order_param[3]]])
    response = grpc_stub_trd_data().OrdersByParty(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    logging.info("Step3. Check data structure of the orders")
    assert len(jsons["orders"]) > 0
    for i in range(0, len(jsons["orders"])):
        ordersMod.OrderListHasAllFields(jsons["orders"][i])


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
    request = trd.OrderByReferenceRequest(reference=str(ord_ref))
    response = grpc_stub_trd_data().OrderByReference(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    ordersMod.OrderHasAllFields(jsons)


def test_PartyById(context):
    """
    Retrieves parties by PartyID
    """
    for trader in traders:
        request = trd.PartyByIDRequest(party_id=context["pubkeys"][trader])
        response = grpc_stub_trd_data().PartyByID(request)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        assert jsons["party"]["id"] == context["pubkeys"][trader]


def test_GetAllParties(context):
    """
    Retrieves parties by PartyID
    """
    response = grpc_stub_trd_data().Parties(Empty())
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    assert len(jsons["parties"]) > 0, "Parties not returned"
    all_parties = [x["id"] for x in jsons["parties"] if x["id"] != "network"]
    for party in context["pubkeys"].values():
        assert party in all_parties

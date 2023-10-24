from __future__ import annotations

import math
import time
from decimal import Decimal
from functools import reduce
from typing import Tuple
from dataclasses import dataclass

import grpc
import requests
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson

import settings
from decorators import timefunc
from modules import exceptionHandler
from modules.networkMod import networkMod
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.acctsMod import accountsMod
from modules.utils import utils
from modules.walletMod import walletsMod
from data_node.api.v2 import trading_data_pb2 as trd_v2
from vega.events.v1 import events_pb2
from modules.apiMod import apiMod
from modules.assetsMod import astsMod
from types import SimpleNamespace
from settings import *

api = apiMod.get_api()


def CheckSubMarginLevels(
    marglevs=None,
    asset=None,
    initMargin=None,
    maintMargin=None,
    searchLev=None,
    collRelLev=None,
):
    initm = maintm = srchlev = collev = False
    for lev in marglevs:
        margin = marglevs[lev]
        if "initMargin" in lev:
            if int(margin) == int(initMargin):
                initm = True
        if "maintenanceMargin" in lev:
            if int(margin) == int(maintMargin):
                maintm = True
        if "searchLevel" in lev:
            if int(margin) == int(searchLev):
                srchlev = True
        if "collateralReleaseLevel" in lev:
            if int(margin) == int(collRelLev):
                collev = True
    if initm and maintm and srchlev and collev:
        return True
    else:
        return False


def get_margin_levels(market, pubkey):
    margin_lev_req = trd_v2.ListMarginLevelsRequest(market_id=market, party_id=pubkey)
    resp = api.grpc_stub_trd_data_v2.ListMarginLevels(margin_lev_req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    return jsons


def CheckMarginLevels(market, pubKey, asset, initMargin):  # not used anywhere
    jsons = get_margin_levels(market, pubKey)
    checked = False
    for i in range(0, len(jsons["marginLevels"])):
        if jsons["marginLevels"][i]["asset"] == asset:
            assert jsons["marginLevels"][i]["initialMargin"] == initMargin
            checked = True
    assert checked, "Margin levels not found"


def assert_market_price(marketId, marketData, val, scaled=False):
    time.sleep(3)  # allow datanode to update
    if not scaled:
        scaled_val = apply_market_precision(price=val, market=marketId)
    else:
        scaled_val = val
    curr_marketData_price = get_market_data(marketId=marketId, marketData=marketData)
    assert str(scaled_val) == str(
        curr_marketData_price
    ), f"Price mismatch expected {marketData} to be={val} actual={curr_marketData_price}"


def WaitMarkPriceUpdate(marketId, markPriceupdt):  # used in obsolete tests only
    start = time.time()
    while time.time() - start <= max_wait:
        request = trd_v2.ListLatestMarketDataResponse()
        response = api.grpc_stub_trd_data_v2.ListLatestMarketData(request)
        if response:
            jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
            # print(jsons)
            for i in range(0, len(jsons["marketsData"])):
                if jsons["marketsData"][i]["market"] == marketId:
                    if int(jsons["marketsData"][i]["markPrice"]) == markPriceupdt:
                        return True
        time.sleep(1)

        return None


def WaitTradeByOrderId(order_id, wait=5):
    now = time.time()
    trade = None
    while time.time() <= now + wait:
        try:
            trade = CheckTradeByOrderId(get_context(), orderId=order_id)
            if trade:
                break
        except AssertionError:
            pass
        logging.info(f"Waiting for trade for order: {order_id}. Waiting up to {time.time() - now} secs.")
        time.sleep(0.2)
    assert trade, f"Did not find trade for order: {order_id}"


def CheckTradeByOrderId(
    context,
    direction=None,
    orderId=None,
    buyer=None,
    seller=None,
    price=None,
    size=None,
):
    logging.info(f"Checking trades by order id: {orderId}")
    request = trd_v2.ListTradesRequest(order_ids=[orderId])
    try:
        response = api.grpc_stub_trd_data_v2.ListTrades(request)
        # print(response)
    except grpc.RpcError as e:
        assert False, str(e)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    logging.info(f"Checking trades {jsons}")
    if not jsons["trades"]:
        return None
    found = False
    for trade in jsons["trades"]:
        if direction:
            if direction.lower() == "sell":
                if trade["sellOrder"] != orderId:
                    continue
            elif direction.lower() == "buy":
                if trade["buyOrder"] != orderId:
                    continue
        if buyer:
            if trade["buyer"] != context["pubkeys"][buyer]:
                continue
        if seller:
            if trade["seller"] != context["pubkeys"][seller]:
                continue
        if price:
            if trade["price"] != str(price):
                continue
        if size:
            if trade["size"] != size:
                continue
        found = True
    assert found, f"Could not find trade in {jsons['trades']}"
    return True


def TradeStreamCheck(
    context,
    trade,
    buyer=None,
    seller=None,
    price=None,
    size=None,
    bmkrFee=None,
    binfraFee=None,
    bliqFee=None,
    smkrFee=None,
    sinfraFee=None,
    sliqFee=None,
):
    # print(trade)
    if buyer:
        assert context["pubkeys"][buyer] == trade.buyer
    if seller:
        assert context["pubkeys"][seller] == trade.seller
    if price:
        assert str(price) == str(trade.price)
    if size:
        assert str(size) == str(trade.size)
    if bmkrFee:
        assert str(bmkrFee) == str(trade.buyerFee.makerFee)
    if binfraFee:
        assert str(binfraFee) == str(trade.buyerFee.infrastructureFee)
    if bliqFee:
        assert str(bliqFee) == str(trade.buyerFee.liquidityFee)
    if smkrFee:
        assert str(smkrFee) == str(trade.sellerFee.makerFee)
    if sinfraFee:
        assert str(sinfraFee) == str(trade.sellerFee.infrastructureFee)
    if sliqFee:
        assert str(sliqFee) == str(trade.sellerFee.liquidityFee)
    return True


def CheckTrade(
    context,
    tstrm=None,
    bOrdId=None,
    sOrdId=None,
    buyer=None,
    seller=None,
    price=None,
    size=None,
    bmkrFee=None,
    binfraFee=None,
    bliqFee=None,
    smkrFee=None,
    sinfraFee=None,
    sliqFee=None,
):
    """
    Checks for trade data on the stream.
    """
    for t_str in tstrm:
        t = json.loads(t_str, object_hook=lambda d: SimpleNamespace(**d))
        trade = t.trade
        if bOrdId:
            if trade.buyOrder == bOrdId:
                assert TradeStreamCheck(
                    context,
                    trade,
                    buyer,
                    seller,
                    price,
                    size,
                    bmkrFee,
                    binfraFee,
                    bliqFee,
                    smkrFee,
                    sinfraFee,
                    sliqFee,
                )
                return True
        elif sOrdId:
            if trade.sellOrder == sOrdId:
                assert TradeStreamCheck(
                    context,
                    trade,
                    buyer,
                    seller,
                    price,
                    size,
                    bmkrFee,
                    binfraFee,
                    bliqFee,
                    smkrFee,
                    sinfraFee,
                    sliqFee,
                )
                return True
    return False


def CheckFeesForTrade(context, direction=None, order_id=None, buyer=None, seller=None, price=None, size=None, wait=2):
    """
    Checks for Fees on the Trade.
    """
    request = trd_v2.ListTradesRequest(order_ids=[order_id])
    now = time.time()
    while now + wait > time.time():
        try:
            response = api.grpc_stub_trd_data_v2.ListTrades(request)
            break
        except grpc.RpcError as e:
            assert False, str(e)
            time.sleep(0.2)
    assert response, f"Did not find trade for order {order_id}"
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    # print(jsons)
    if not jsons["trades"]:
        return None, "No trades for order"
    if direction:
        if direction.lower() == "sell":
            assert jsons["trades"][0]["sell_order"] == order_id
        elif direction.lower() == "buy":
            assert jsons["trades"][0]["buy_order"] == order_id
    if buyer:
        assert jsons["trades"][0]["buyer"] == context["pubkeys"][buyer]
    if seller:
        assert jsons["trades"][0]["seller"] == context["pubkeys"][seller]
    if price:
        assert jsons["trades"][0]["price"] == str(price)
    if size:
        assert jsons["trades"][0]["size"] == size
    return True


def get_last_trade(market_id):
    """Returns the last trade on a given market id"""
    request = trd_v2.GetLastTradeRequest(market_id=market_id)
    response = api.grpc_stub_trd_data_v2.GetLastTrade(request)
    trade = json.loads(MessageToJson(response, including_default_value_fields=True))["trade"]
    return trade


def AssertLastTrade(context, marketId, price, buyer, seller, size):  # used in obsolete tests only
    trade = get_last_trade()
    if marketId:
        assert trade["marketId"] == marketId
    if price:
        assert trade["price"] == str(price)
    if buyer:
        if buyer in context["pubkeys"]:
            assert trade["buyer"] == context["pubkeys"][buyer]
        else:
            assert trade["buyer"] == buyer
    if seller:
        if seller in context["pubkeys"]:
            assert trade["seller"] == context["pubkeys"][seller]
        else:
            assert trade["seller"] == seller
    if size:
        assert trade["size"] == size


def CheckTradesForParty(context, partyId, direction, nettradeType):  # used in obsolete tests only
    request = trd_v2.ListTradesRequest(party_ids=[context["pubkeys"][partyId]])
    response = api.grpc_stub_trd_data_v2.ListTrades(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    # print(jsons)
    net_ords_cnt = 0
    for i in range(0, len(jsons["trades"])):
        if jsons["trades"][i][direction] == "network":
            net_ords_cnt += 1
            assert jsons["trades"][i]["type"] == tradeTypeDict.get(nettradeType)["Name"]
    return net_ords_cnt


def get_positions(party, timeout=10):  # not used anywhere
    request = trd_v2.ListPositionsRequest(
        party_id=party,
    )
    now = time.time()
    while time.time() <= now + timeout:
        try:
            response = api.grpc_stub_trd_data_v2.ListPositions(request)
            jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
            if jsons:
                return jsons
        except grpc.RpcError:
            continue
    raise AssertionError(f"Timed out getting positions for party {party}")


def get_position_size_for_market(party, market):
    """
    Returns total position size for a market for a given party.
    Parameters
    ----------
    party
    market

    Returns (int) position_size
    -------

    """
    logging.info(f"Looking for position size for party {party} for market {market}")
    positions = get_positions(party)["positions"]
    for node in positions["edges"]:
        if node["node"]["marketId"] == market:
            position_size = int(node["node"]["openVolume"])
            logging.info(f"Found position size {position_size}")
            return position_size
    logging.info(f"Found no open position for party/market.")
    return 0


def wait_for_party_positions(
    context,
    trader,
    openVolume=None,
    unrealisedPNL=None,
    realisedPNL=None,
    averageEntryPrice=None,
    timeout=30,
):
    party = context["pubkeys"][trader]
    logging.info(f"Verifying position data for {trader=} {party=}")
    logging.info(f"Position fields to check {openVolume=} {unrealisedPNL=} {realisedPNL=} {averageEntryPrice=}")
    verified = False
    now = time.time()
    while time.time() <= now + timeout:
        if openVolume is not None:
            node_openVolume = GetPartyPosition(context, trader, "openVolume")
            if str(node_openVolume) == str(openVolume):
                verified = True
                logging.info(f"Verified {openVolume=}")
        if unrealisedPNL is not None:
            node_unrealisedPnl = GetPartyPosition(context, trader, "unrealisedPnl")
            if str(node_unrealisedPnl) == str(unrealisedPNL):
                verified = True
                logging.info(f"Verified {unrealisedPNL=}")
        if realisedPNL is not None:
            node_realisedPnl = GetPartyPosition(context, trader, "realisedPnl")
            if str(node_realisedPnl) == str(realisedPNL):
                verified = True
                logging.info(f"Verified {realisedPNL=}")
        if averageEntryPrice is not None:
            node_averageEntryPrice = GetPartyPosition(context, trader, "averageEntryPrice")
            if str(node_averageEntryPrice) == str(averageEntryPrice):
                verified = True
                logging.info(f"Verified {averageEntryPrice=}")

        if verified:
            break
        time.sleep(0.5)
    if not verified:
        raise AssertionError(f"Unable to reconcile position data in allotted time")
    else:
        logging.info(f"Position data verified in {time.time() - now}secs")
        return


def GetPartyPosition(context, trader, posFld=None):
    party = context["pubkeys"][trader]
    request = trd_v2.ListPositionsRequest(party_id=party)
    response = api.grpc_stub_trd_data_v2.ListPositions(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    positions = [edge for edge in jsons["positions"]["edges"]]
    if posFld is not None:
        try:
            return positions[0]["node"][posFld]
        except IndexError:
            return 0
    return positions[0]["node"]


def GetAllPositions(market_id):
    pos_filter = trd_v2.PositionsFilter()
    pos_filter.market_ids.append(market_id)
    request = trd_v2.ListAllPositionsRequest(filter=pos_filter)
    response = api.grpc_stub_trd_data_v2.ListAllPositions(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    positions = [edge for edge in jsons["positions"]["edges"]]
    return positions


def CheckNetworkOrder(context, partyId=None, side=None):  # used in obsolete tests
    request = trd_v2.ListOrdersRequest(filter=trd_v2.OrderFilter(party_ids=[context["pubkeys"][partyId]]))
    response = api.grpc_stub_trd_data_v2.ListOrders(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    net_ords_cnt = 0
    #  print(jsons)
    for i in range(0, len(jsons["orders"])):
        if jsons["orders"][i]["type"] == orderTypeDict.get("Network")["Name"]:
            net_ords_cnt += 1
            assert jsons["orders"][i]["side"] == sideDict.get(side)["Name"]
            assert jsons["orders"][i]["status"] == statusDict.get("Filled")["Name"], "Network order not Filled"
            assert jsons["orders"][i]["reference"].startswith("distressed")
            assert jsons["orders"][i]["timeInForce"] == tifDict.get("FOK")["Name"], "Network order" "not set to FOK"
            assert jsons["orders"][i]["remaining"] == "0"
    return net_ords_cnt


def GetActiveNetworkOrder():  # used in obsolete tests
    request = trd_v2.ListOrdersRequest(filter=trd_v2.OrderFilter(party_ids=["network"]))
    response = api.grpc_stub_trd_data_v2.ListOrders(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))

    # print(jsons)
    for i in range(0, len(jsons["orders"])):
        if jsons["orders"][i]["type"] == orderTypeDict.get("Network")["Name"]:
            if jsons["orders"][i]["status"] == statusDict.get("Active")["Name"]:
                return jsons["orders"][i]["id"]
    return None


def get_network_trades(market_id, wait=10):
    trades = []
    now = time.time()
    while now + wait > time.time():
        try:
            network_trades = json.loads(
                MessageToJson(
                    api.grpc_stub_trd_data_v2.ListTrades(
                        trd_v2.ListTradesRequest(market_ids=[market_id], party_ids=["network"])
                    ).trades
                )
            )
            for t in network_trades["edges"]:
                trades.append(t["node"])
            return trades
        except KeyError:
            time.sleep(0.1)
            continue
    logging.info(f"No network party trades found in {wait}s")
    return trades


def MarketDepthLoop(jsons, depth, direction):
    match = True
    for i in range(len(depth)):
        if jsons[direction]:
            match = True
            if jsons[direction][i]["price"] != depth[i].get("price"):
                match = False
                break
            if jsons[direction][i]["numberOfOrders"] != depth[i].get("numberOfOrders"):
                match = False
                break
            if jsons[direction][i]["volume"] != depth[i].get("volume"):
                match = False
                break

    return match


def get_market_depth(marketId, timeout=10, wait_for_last_trade=False):
    request = trd_v2.GetLatestMarketDepthRequest(market_id=marketId)
    now = time.time()
    while time.time() <= now + timeout:
        try:
            response = api.grpc_stub_trd_data_v2.GetLatestMarketDepth(request)
            if response:
                jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
                if wait_for_last_trade and "lastTrade" not in jsons:
                    continue
                return jsons
        except grpc.RpcError as err:
            logging.info(f"Getting market depth has failed due to: {err}")
        except Exception as e:
            raise e
    raise AssertionError(f"Unable to GetLatestMarketDepth in {timeout}s with {wait_for_last_trade=}")


def wait_for_market_depth_price_levels(market_id, side: str, depth: int, wait=10):
    """
    Waits for market depth price levels to reach a required depth
    """
    now = time.time()
    while now + wait > time.time():
        market_depth = get_market_depth(marketId=market_id)
        logging.info(f"Market depth {market_depth}")
        logging.info(f"While waiting for len {depth}")
        time.sleep(0.5)
        if len(market_depth[side]) == depth:
            return

    raise AssertionError(f"Market depth did not reach {depth} price levels {market_depth}")


def wait_for_market_depth_shape(market_id, side, shape, wait=20):
    now = time.time()
    while now + wait > time.time():
        market_depth = get_market_depth(marketId=market_id)
        logging.info(f"Market depth {market_depth}")
        logging.info(f"While waiting for shape {shape}")
        for item in market_depth.get(side):
            if shape == item:
                logging.info(f"Found market depth shape for {side=} and {shape=}.")
                return
        logging.info(f"Market shape depth for {side=} and {shape=} not found. Waiting with current {wait=}.")
        time.sleep(0.2)
    raise AssertionError(f"Did not find market depth for {side=} and {shape=}.")


def CheckMarketDepth(marketId, buydepth=None, selldepth=None, timeout=10):  # used in obsolete tests
    """
    Check marketdepth
    allow for timeout to validate full results
    """
    jsons = get_market_depth(marketId, timeout)
    assert jsons["marketId"] == marketId
    if buydepth:
        assert MarketDepthLoop(
            jsons, buydepth, "buy"
        ), f"Failed market depth check buy side. EXPECTED DEPTH:\n{buydepth}\nACTUAL DEPTH:\n{jsons['buy']}"
    else:
        assert jsons["buy"] == []
    if selldepth:
        assert MarketDepthLoop(
            jsons, selldepth, "sell"
        ), f"Failed market depth check sell side. EXPECTED DEPTH:\n{selldepth}\nACTUAL DEPTH:\n{jsons['sell']}"
    else:
        assert jsons["sell"] == []
    return


def AssertPositions(
    context,
    stream=None,
    partyId=None,
    openVol=None,
    avgEntryPrc=None,
    realisedPnL=None,
    unrealisedPnL=None,
):
    for pos in stream:
        # print('Position is: ', pos)
        if openVol:
            assert pos.position.open_volume == int(openVol)
        if avgEntryPrc:
            assert pos.position.average_entry_price == int(avgEntryPrc)
        if realisedPnL:
            assert pos.position.realised_pnl == int(realisedPnL)
        if unrealisedPnL:
            assert pos.position.unrealised_pnl == int(unrealisedPnL)
        if partyId:
            assert pos.position.party_id == context["pubkeys"][partyId]
        return True
    return None


def get_market(marketId=None, wait=10):
    request = trd_v2.GetMarketRequest(market_id=marketId)
    now = time.time()
    while now + wait > time.time():
        try:
            response = api.grpc_stub_trd_data_v2.GetMarket(request)
        except grpc.RpcError as e:
            time.sleep(0.2)
        else:
            return json.loads(MessageToJson(response, including_default_value_fields=True))["market"]
    raise AssertionError(f"Failed to retrieve markets using GetMarket")


def get_product(market_id):
    market_details = get_market(marketId=market_id)
    instrument = market_details["tradableInstrument"]["instrument"]
    if instrument.get("future"):
        return instrument["future"]
    if instrument.get("perpetual"):
        return instrument["perpetual"]
    assert False, f"unknown product types: {instrument}"


def list_markets():
    try:
        response = api.grpc_stub_trd_data_v2.ListMarkets(Empty())
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    return jsons


def list_successor_markets(marketId=None, full_history=False, wait=10):
    request = trd_v2.ListSuccessorMarketsRequest(market_id=marketId, include_full_history=full_history)
    try:
        response = api.grpc_stub_trd_data_v2.ListSuccessorMarkets(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e

    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    return jsons


def get_market_data(marketId=None, marketData=None):
    request = trd_v2.GetLatestMarketDataRequest(market_id=marketId)
    response = None
    now = time.time()
    while time.time() <= now + 20:
        try:
            response = api.grpc_stub_trd_data_v2.GetLatestMarketData(request)
        except grpc.RpcError as err:
            logging.info(f"MarketDataByIDRequest response not ready yet {marketId} {err}")
            time.sleep(0.2)
            continue
        else:
            break
    assert response != "", f"Unable to retrieve market data {marketId}"
    if marketData is not None:
        marketData = json.loads(MessageToJson(response, including_default_value_fields=True))["marketData"][marketData]
    else:
        marketData = json.loads(MessageToJson(response, including_default_value_fields=True))["marketData"]
    return marketData


def get_market_data_history(marketId, start_timestamp, end_timestamp):
    request = trd_v2.GetMarketDataHistoryByIDRequest(
        market_id=marketId, start_timestamp=start_timestamp, end_timestamp=end_timestamp
    )
    response = None
    now = time.time()
    while time.time() <= now + 20:
        try:
            response = api.grpc_stub_trd_data_v2.GetMarketDataHistoryByID(request)
        except grpc.RpcError as err:
            logging.info(f"MarketDataByIDRequest response not ready yet {marketId} {err}")
            time.sleep(0.2)
            continue
        else:
            break
    assert response != "", f"Unable to retrieve market data {marketId}"
    marketData = json.loads(MessageToJson(response, including_default_value_fields=True))["marketData"]
    return marketData


def GetOrdersByMarket(marketId):
    request = trd_v2.ListOrdersRequest(filter=trd_v2.OrderFilter(market_ids=[marketId]))
    response = None
    now = time.time()
    while time.time() <= now + 20:
        try:
            response = api.grpc_stub_trd_data_v2.ListOrders(request)
        except grpc.RpcError:
            logging.info(f"GetOrdersByMarket response not ready yet {marketId}")
            time.sleep(0.2)
            continue
        else:
            break

    assert response is not None, f"Unable to retrieve GetOrdersByMarket response for market {marketId} is: {response}"
    orders = json.loads(MessageToJson(response, including_default_value_fields=True))["orders"]["edges"]
    return [order["node"] for order in orders]


def get_order_by_market_and_state(market_id, state) -> list:
    """Filter by market id and state
    Gets a market id and state as strings and returns a list of filtered orders by state
    Uses the GetOrdersByMarket as a source for orders
    """
    orders = GetOrdersByMarket(market_id)

    filter_by_state = list(state)
    filtered_orders_list = list(filter(lambda d: d["status"] in filter_by_state, orders))
    return filtered_orders_list


def wait_for_oracle_spec_deactivation(market_id, including_settlement=False, timeout=10):
    now = time.time()

    logging.info("Waiting for oracle deactivation...")
    while time.time() <= now + timeout:
        oracles = networkMod.get_data_sources(market_id)
        status_list = [oracle["status"] for oracle in oracles]
        if including_settlement:
            if status_list.count("STATUS_DEACTIVATED") == 2:
                logging.info(f"All oracle specs successfully deactivated")
                return
            else:
                time.sleep(0.2)
        else:
            if status_list.count("STATUS_DEACTIVATED") == 1:
                logging.info(f"Termination oracle spec successfully deactivated")
                return
            else:
                time.sleep(0.2)
    raise Exception(f"Oracle deactivation check failed. Oracle specs:\n{oracles}")


def CheckMarketOrdersCount(market, expected_count, timeout=10):
    now = time.time()
    while time.time() <= now + timeout:
        try:
            market_orders = GetOrdersByMarket(market)
            assert len(market_orders) == expected_count
            return
        except AssertionError as e:
            if time.time() < now + timeout - 0.5:
                time.sleep(0.5)
            else:
                raise e


def CheckMarketData(
    marketId=None,
    markPrice=None,
    bestBid=None,
    bestOffer=None,
    mid=None,
    bestStaticBid=None,
    bestStaticOffer=None,
    midStatic=None,
    bestBidVolume=None,
    bestOfferVolume=None,
    openInterest=None,
    state=None,
    sstake=None,
    tstake=None,
    mvalproxy=None,
    status=None,
    wait=0,
):
    assert marketId is not None, f"Cannot return market data without marketId"
    if wait != 0:
        until = time.time() + wait
        last_err = None
        while time.time() < until:
            try:
                return CheckMarketData(
                    marketId,
                    markPrice,
                    bestBid,
                    bestOffer,
                    mid,
                    bestStaticBid,
                    bestStaticOffer,
                    midStatic,
                    bestBidVolume,
                    bestOfferVolume,
                    openInterest,
                    state,
                    sstake,
                    tstake,
                    mvalproxy,
                    status,
                    wait=0,
                )
            except AssertionError:
                logging.info(f"Market not ready yet. Waiting up to {until - time.time()} seconds.")
                time.sleep(0.2)
        # Once we fall out the bottom of this loop, we'll run through the function as normal, meaning we'll fail
        # the final check if the market is still not OK.
    data = get_market_data(marketId)
    assert data is not None
    logging.info(data)
    if data:
        if markPrice:
            assert int(data["markPrice"]) == int(markPrice)
        if mid:
            assert int(data["midPrice"]) == int(mid)
        if bestBid:
            assert int(data["bestBidPrice"]) == int(bestBid)
        if bestOffer:
            assert int(data["bestOfferPrice"]) == int(bestOffer)
        if bestBidVolume:
            assert int(data["bestBidVolume"]) == int(bestBidVolume)
        if bestOfferVolume:
            assert int(data["bestOfferVolume"]) == int(bestOfferVolume)
        if midStatic:
            assert int(data["staticMidPrice"]) == int(midStatic)
        if bestStaticBid:
            assert int(data["bestStaticBidPrice"]) == int(bestStaticBid)
        if bestStaticOffer:
            assert int(data["bestStaticOfferPrice"]) == int(bestStaticOffer)
        if openInterest:
            assert int(data["openInterest"]) == int(openInterest)
        if sstake:
            assert int(data["suppliedStake"]) == int(sstake)
        if tstake:
            assert int(data["targetStake"]) == int(tstake)
        if state:
            assert data["marketTradingMode"] == tradingModeDict.get(state)["Name"]
        if status:
            assert data["status"] == tradingModeDict.get(state)["Name"]


def CheckMrktDataStream(
    stream=None,
    marketId=None,
    markPrice=None,
    bbPrice=None,
    bbVol=None,
    boPrice=None,
    boVol=None,
    auctStart=None,
    auctEnd=None,
    indPrice=None,
    indVol=None,
    mrktStatus=None,
    openInt=None,
    auctDur=None,
):
    try:
        for md in stream:
            # print('MData is: ', md)
            events = md.events
            for event in events:
                numchecks = checks = 0
                if (
                    event.market_data.market == marketId
                    and event.market_data.market_trading_mode == tradingModeDict.get(mrktStatus)["Val"]
                ):
                    if markPrice:
                        checks += 1
                        if event.market_data.mark_price == markPrice:
                            numchecks += 1
                    if bbPrice:
                        checks += 1
                        if event.market_data.best_bid_price == bbPrice:
                            numchecks += 1
                    if bbVol:
                        checks += 1
                        if event.market_data.best_bid_volume == bbVol:
                            numchecks += 1
                    if boPrice:
                        checks += 1
                        if event.market_data.best_offer_price == boPrice:
                            numchecks += 1
                    if boVol:
                        checks += 1
                        if event.market_data.best_offer_volume == boVol:
                            numchecks += 1
                    if openInt:
                        checks += 1
                        if event.market_data.open_interest == openInt:
                            numchecks += 1
                    if auctStart:
                        checks += 1
                        if event.market_data.auction_start == auctStart:
                            numchecks += 1
                    if auctEnd:
                        checks += 1
                        if event.market_data.auction_end == auctEnd:
                            numchecks += 1
                    if indPrice:
                        checks += 1
                        if event.market_data.indicative_price == indPrice:
                            numchecks += 1
                    if indVol:
                        checks += 1
                        if event.market_data.indicative_volume == indVol:
                            numchecks += 1
                    if auctDur:
                        assert (
                            int((event.market_data.auction_end - event.market_data.auction_start) / 1000000000)
                            == auctDur
                        )
                    if numchecks == checks:
                        return True
        return False
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
            return None
    return None


def market_depth_stream_equals(actual_depth: dict, expected_depth: dict) -> bool:
    """Checks if two market depth snapshot datasets are equal
    Example dict shape:
    {'price': '144400000', 'numberOfOrders': '1', 'volume': '3000000'}"""
    if (
        actual_depth.keys() == expected_depth.keys()
        and actual_depth["price"] == expected_depth["price"]
        and actual_depth["numberOfOrders"] == expected_depth["numberOfOrders"]
        and actual_depth["volume"] == expected_depth["volume"]
    ):
        return True
    return False


def market_depth_stream_check_matches(
    md_strm, bdepth: dict = None, sdepth: dict = None, is_update_stream=False
) -> bool:
    """
    Searches the market depth stream for a particular piece of data on buy and/or sell side of the order book
    md_strm - GRPC stream object
    bdepth - buy side depth items intended for checking against
    sdepth - sell side depth items intended for checking against
    is_update_stream - set to true to get only updates on market depth from a differently shaped json
    """
    slist = []
    blist = []
    stream_data = []
    root_key = "update" if is_update_stream else "marketDepth"
    try:
        for each_m_depth_l in md_strm:
            each_m_depth_list = json.loads(MessageToJson(each_m_depth_l))
            logging.info(f"{each_m_depth_list=}")
            for depth in each_m_depth_list[root_key]:
                if depth not in stream_data:
                    stream_data.append(depth)  # collect unique messages for timeout debugging
                # scan and compare all key-value pairs for matching data
                if sdepth and "sell" in depth:
                    for i in depth["sell"]:
                        slist.append(market_depth_stream_equals(i, sdepth))
                if bdepth and "buy" in depth:
                    for i in depth["buy"]:
                        blist.append(market_depth_stream_equals(i, bdepth))
                # continue the loop only if a data match hasn't been found
                if sdepth and not bdepth:
                    if not any(slist):
                        logging.info(f"Failed finding a match on sell side. Stream data:\n{stream_data}")
                        continue
                    else:
                        return True
                elif bdepth and not sdepth:
                    if not any(blist):
                        logging.info(f"Failed finding a match on buy side. Stream data:\n{stream_data}")
                        continue
                    else:
                        return True
                elif sdepth and bdepth:
                    if not (any(slist) and any(blist)):
                        logging.info(f"Failed finding a match on both sides. Stream data:\n{stream_data}")
                        continue
                    else:
                        return True
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
            logging.info(f"Failed finding a match. Here' s the market depth stream data:\n{stream_data}")
            return False


def GetFeeFactorForMarket(marketId=None):
    response = api.grpc_stub_trd_data_v2.ListMarkets(Empty())
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        for market_row in jsons["markets"]["edges"]:
            if marketId == market_row["node"]["id"]:
                market_node_row = market_row["node"]
                mfee = market_node_row["fees"]["factors"]["makerFee"]
                lfee = market_node_row["fees"]["factors"]["liquidityFee"]
                ifee = market_node_row["fees"]["factors"]["infrastructureFee"]  # noqa E501
                if mfee == "":
                    mfee = 0
                if lfee == "":
                    lfee = 0
                if ifee == 0:
                    ifee = 0
                try:
                    return float(mfee), float(lfee), float(ifee)
                except ValueError:
                    assert False, (mfee, lfee, ifee)
    return None


def GetAccBalListFromEBus(
    eventsList=None,
    marketId="!",
    asset=None,
    accType=None,
    owner=None,
):
    balList = []
    accEvtsList = [x for x in eventsList if x.type == events_pb2.BusEventType.BUS_EVENT_TYPE_ACCOUNT]
    if accEvtsList:
        for i in range(0, len(accEvtsList)):
            # print(accEvtsList[i])
            if accEvtsList[i].account.market_id == marketId:
                if owner:
                    # print(owner)
                    if accEvtsList[i].account.owner != owner:
                        continue
                    # print(asset)
                    # print(accTypeDict.get(accType))
                    # print(accEvtsList[i].account.type)
                if (
                    accEvtsList[i].account.asset == asset
                    and accEvtsList[i].account.type == accTypeDict.get(accType)["Val"]
                ):
                    balList.append(accEvtsList[i].account.balance)
        if balList:
            return balList
        else:
            return "No events found that match filter"
    else:
        return "No events of type: BUS_EVENT_TYPE_ACCOUNT found"


def GetTxfrBalListFromEBus(eventsList=None, reference=None, fromAcct=None, toAcct=None):
    balList = []
    txfrEvtsList = [x for x in eventsList if x.type == busEventTypeDict.get("Txfer")["Val"]]
    if txfrEvtsList:
        for i in range(0, len(txfrEvtsList)):
            for j in range(len(txfrEvtsList[i].ledger_movements.ledger_movements)):
                for m in range(
                    0,
                    len(txfrEvtsList[i].ledger_movements.ledger_movements[j].Entries),
                ):
                    if (
                        fromAcct is not None
                        and fromAcct in txfrEvtsList[i][j].Entries[m].from_account
                        or toAcct is not None
                        and toAcct in txfrEvtsList[i].ledger_movements.ledger_movements[j].Entries[m].to_account
                    ):
                        balList.append(
                            (
                                txfrEvtsList[i].ledger_movements.ledger_movements[j].Entries[m].reference,
                                txfrEvtsList[i].ledger_movements.ledger_movements[j].Entries[m].amount,
                            )
                        )
        if balList:
            return balList
        else:
            return "No events found that match filter"
    else:
        return "No events of type: " "BUS_EVENT_TYPE_LEDGER_MOVEMENTS found"


def GetOrderslListFromEBus(
    eventsList=None,
    orderId=None,
):
    ordList = []
    ordEvtsList = [x for x in eventsList if x.type == busEventTypeDict.get("Order")["Val"]]
    if ordEvtsList:
        for i in range(len(ordEvtsList)):
            if ordEvtsList[i].order.id == orderId:
                ordList.append(
                    (
                        {"status": vega_pb2.Order.Status.Name(ordEvtsList[i].order.status)},
                        {"version": ordEvtsList[i].order.version},
                    )
                )
    return ordList


def GetMDatalListFromEBus(
    eventsList=None,
    marketId=None,
    mdList=None,
):
    mdDict = {}
    if eventsList:
        for md_row in eventsList:
            row_obj = json.loads(md_row, object_hook=lambda d: SimpleNamespace(**d))
            if row_obj.marketData.market == marketId:
                for j, _ in enumerate(mdList):
                    try:
                        mdDict[mdList[j]] = getattr(row_obj.marketData, mdList[j])
                    except AttributeError:
                        continue

    return mdDict


def EBusCheckAuctionExtension(evtstrm=None, marketId=None, reason=None):
    unspec = [auctionTriggerDict["Unspecified"]["Val"]]
    try:
        for evts in evtstrm:
            subEvents = evts.events
            for event in subEvents:
                print(event)
                if hasattr(event.auction, "leave"):
                    continue
                if event.auction.market_id == marketId:
                    if reason is None:
                        assert event.auction.extension_trigger not in unspec, "unspecified trigger auction event"
                    else:
                        trig = auctionTriggerDict[reason]["Val"]
                        assert event.auction.extension_trigger == trig
        assert False, "no auction extension event"
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
            return "Not received auction end for market: {}".format(marketId)


def EBusCheckAuctionEnd(evtstrm=None, marketId=None):
    try:
        for evts_j in evtstrm:
            evts = json.loads(evts_j, object_hook=lambda d: SimpleNamespace(**d))
            subEvents = evts.events
            for event in subEvents:
                print(event)
                if hasattr(event.auction, "leave") and event.auction.market_id == marketId:
                    if event.auction.leave:
                        return True
        assert False, "no auction leave event"
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
            return "Not received auction end for market: {}".format(marketId)


def EBusMarketAccounts(evtstrm=None, marketId=None, asset=None, accType=None, balance=None):
    try:
        for evts in evtstrm:
            subEvents = evts.events
            for event in subEvents:
                # print(event)
                if (
                    event.account.asset == asset
                    and event.account.market_id == marketId
                    and event.account.type == accTypeDict.get(accType)["Name"]
                ):
                    assert event.account.balance == balance
                    return True
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
            return "Balance for account not found on the event bus"


def EBusTrades(
    context,
    evtstrm=None,
    bOrdId=None,
    sOrdId=None,
    buyer=None,
    seller=None,
    bmkrFee=None,
    binfraFee=None,
    bliqFee=None,
    smkrFee=None,
    sinfraFee=None,
    sliqFee=None,
    price=None,
    size=None,
):
    try:
        for evts in evtstrm:
            subEvents = evts.events
            for event in subEvents:
                # print(event)
                if bOrdId:
                    if event.trade.buy_order == bOrdId:
                        assert TradeStreamCheck(
                            context,
                            event.trade,
                            buyer,
                            seller,
                            price,
                            size,
                            bmkrFee,
                            binfraFee,
                            bliqFee,
                            smkrFee,
                            sinfraFee,
                            sliqFee,
                        )
                        return True
                elif sOrdId:
                    if event.trade.sell_order == sOrdId:
                        assert TradeStreamCheck(
                            context,
                            event.trade,
                            buyer,
                            seller,
                            price,
                            size,
                            bmkrFee,
                            binfraFee,
                            bliqFee,
                            smkrFee,
                            sinfraFee,
                            sliqFee,
                        )
                        return True
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
            return "Trade not found on the event bus"


def EBusGetAllEvents(evtstrm=None, party=None):
    eventsList = []
    for event in evtstrm:
        logging.debug("Found event %s" % event)
        if party is not None:
            if party not in MessageToJson(event, including_default_value_fields=True):
                continue
        logging.debug(event)
        eventsList.append(event)
    return eventsList


def EBusGetMatchingEvents(evtstrm=None, object=None, values=None, debug=False, towait=None):
    eventsList = []
    found_event = False
    for event in evtstrm:
        jevent = json.loads(event)
        try:
            jevent_object = jevent[object]
            mismatch = False
            # logging.info("Found event %s" % event)
            if values is not None:
                for k, v in values.items():
                    if debug:
                        logging.info("%s %s %s" % (k, v, jevent_object[k]))
                    if str(jevent_object[k]) != str(v):
                        logging.info(f"mismatch event {str(jevent_object[k])} with {str(v)}")
                        mismatch = True
                        break
        except AttributeError:
            logging.info(f"Cant locate {object} in event")
        if not mismatch:
            eventsList.append(event)
            found_event = True
            if values is not None:
                logging.info(f"matched event {event}")
            break
        if found_event:
            break
    return eventsList


def CalcAssertTargetStakeForMarket(validate=False, market_events=None, marketId=None):
    """
    Both calculates and/or asserts target stake
    based on the data from the event bus
    """

    mdList = ["markPrice", "openInterest", "targetStake"]
    mdDict = GetMDatalListFromEBus(
        eventsList=market_events,
        mdList=mdList,
        marketId=marketId,
    )
    resp = apiMod.GetNetworkParams()
    scalFactVal = [x["value"] for x in resp["networkParameters"] if x["key"] == "market.stake.target.scalingFactor"]

    riskfactors = json.loads(MessageToJson(vega_pb2.RiskFactor(market=marketId), including_default_value_fields=True))

    ts = math.ceil(
        max(
            int(riskfactors.get("short").strip() or 0),
            int(riskfactors.get("long").strip() or 0),
        )
        * int(scalFactVal[0])
        * int(mdDict.get("markPrice"))
        * int(mdDict.get("openInterest"))
    )
    if validate:
        assert (int(mdDict.get("target_stake"))) == ts, (
            f"Expected target stake: {ts}," f" but got: {mdDict.get('target_stake')}"
        )
    return ts


def GetTradesForMarket(marketId, wait=5, expected_count=None):
    logging.info(f"Listing trades for {marketId=}")
    request = trd_v2.ListTradesRequest(market_ids=[marketId])
    c = 0
    found_trades = []
    now = time.time()
    while now + wait > time.time():
        try:
            response = api.grpc_stub_trd_data_v2.ListTrades(request)
            jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        except grpc.RpcError:
            logging.info(f"TradesByMarket response not ready yet {marketId}")
            time.sleep(0.5)
            continue
        else:
            c += 1
            trades = jsons["trades"]["edges"]
            found_trades = [trade["node"] for trade in trades]
            if expected_count is not None:
                if len(found_trades) == expected_count:
                    end = time.time()
                    logging.info(f"Reached {expected_count=} trades in {end - now}s")
                    return found_trades
                else:
                    if c % 5 == 0:
                        logging.info(f"Waiting to reach {expected_count=} trades")
                        time.sleep(0.5)
                    continue
            # just return any trades found as we are not waiting for a specific count
            if len(found_trades) > 0:
                logging.info(f"Returning trades found")
                return found_trades
    if expected_count == 0 and len(found_trades) == 0:
        return
    # failed to reach expected count
    actual_count = len(found_trades)
    raise AssertionError(
        f"Timed out getting trades for market {marketId=} {expected_count=} {actual_count=} {wait=} {found_trades=}"
    )


def check_buy_sell_fees(context, market, test_trade):
    """
    A "buyer_fee" and "seller_fee" are exposed in APIs for every trade, split into the three components
    (after the trade definitely happened) (0029-FEES-010)
    """
    buyer_fees = test_trade["buyerFee"]
    seller_fees = test_trade["sellerFee"]
    logging.info(f"Fees on trade {test_trade['id']}: buyer = {buyer_fees}; seller = {seller_fees}")

    trade_value = int(test_trade["price"]) * int(test_trade["size"])

    # Check the passive/price maker does not pay fees
    all(int(value) == 0 for value in buyer_fees.values())

    mfee = int(trade_value * context["fee_factors"]["maker_fee"])
    ifee = int(trade_value * context["fee_factors"]["infrastructure_fee"])
    lfee = int(trade_value * GetFeeFactorForMarket(market)[1])

    diff_precision = context["precisions"]["asset"] - (
        context["precisions"]["market"] + context["precisions"]["position"]
    )
    adjust_mfee = apply_market_precision(price=mfee, override_market_precision=(diff_precision))
    adjust_ifee = apply_market_precision(price=ifee, override_market_precision=(diff_precision))
    adjust_lfee = apply_market_precision(price=lfee, override_market_precision=(diff_precision))

    assert (
        int(seller_fees["makerFee"]) == adjust_mfee
    ), f"Maker fee - expected {adjust_mfee}, got {seller_fees['makerFee']}"
    assert (
        int(seller_fees["infrastructureFee"]) == adjust_ifee
    ), f"Infrastructure fee - expected {adjust_ifee}, got {seller_fees['infrastructureFee']}"
    assert (
        int(seller_fees["liquidityFee"]) == adjust_lfee
    ), f"Liquidity fee - expected {adjust_lfee}, got {seller_fees['liquidityFee']}"


def calc_balance_diffs(assetId, trade, settlement_data=0):
    """
    This function calculates the expected balance changes for buyer and seller depending on
    aggressor, fees, trade value and settlement price if supplied

    Trade should be the trade object from the event row
    settlement_data should be supplied scaled (market precision) if applicable to test
    """
    buyer_change = seller_change = 0
    aggressor = trade["aggressor"]
    trade_price = int(trade["price"])
    trade_size = int(trade["size"])
    trade_buyer_fees = trade["buyerFee"]
    trade_seller_fees = trade["sellerFee"]
    amount_to_scale = abs(trade_price - settlement_data) * trade_size
    market_details = get_market(marketId=trade["marketId"])
    market_precision = int(market_details["decimalPlaces"])
    position_precision = int(market_details["positionDecimalPlaces"])
    asset_precision = int(astsMod.get_asset_by_id(asset=assetId)["details"]["decimals"])
    diff_precision = asset_precision - (market_precision + position_precision)
    scaled_trade_value = astsMod.scale_to_asset_decimal_places(
        asset=assetId, amount=Decimal(amount_to_scale), override_asset_precision=diff_precision
    )

    if aggressor == "SIDE_SELL":
        trade_maker_fee = int(trade_seller_fees["makerFee"])
        trade_infra_fee = int(trade_seller_fees["infrastructureFee"])
        trade_liq_fee = int(trade_seller_fees["liquidityFee"])
        buyer_change = Decimal((scaled_trade_value * -1) + trade_maker_fee + (trade_size * settlement_data))
        seller_change = Decimal(
            scaled_trade_value - (trade_infra_fee + trade_liq_fee + trade_maker_fee) - (trade_size * settlement_data)
        )
    else:
        trade_maker_fee = int(trade_buyer_fees["makerFee"])
        trade_infra_fee = int(trade_buyer_fees["infrastructureFee"])
        trade_liq_fee = int(trade_buyer_fees["liquidityFee"])
        buyer_change = Decimal(scaled_trade_value + trade_infra_fee + trade_liq_fee + trade_maker_fee) * -1
        seller_change = Decimal(scaled_trade_value + (trade_maker_fee))
    return buyer_change, seller_change


def FindTradeInEventBus(
    context,
    trdsList,
    bOrdId=None,
    sOrdId=None,
    buyer=None,
    seller=None,
    bmkrFee=None,
    binfraFee=None,
    bliqFee=None,
    smkrFee=None,
    sinfraFee=None,
    sliqFee=None,
    price=None,
    size=None,
):
    for trade_str in trdsList:
        trade = json.loads(trade_str, object_hook=lambda d: SimpleNamespace(**d))
        tr = trade.trade
        if tr.buyOrder == bOrdId:
            if context["pubkeys"][seller] == tr.seller:
                if TradeStreamCheck(
                    context,
                    tr,
                    buyer,
                    seller,
                    price,
                    size,
                    bmkrFee,
                    binfraFee,
                    bliqFee,
                    smkrFee,
                    sinfraFee,
                    sliqFee,
                ):
                    return True
        elif sOrdId:
            if tr.sellOrder == sOrdId:
                if context["pubkeys"][buyer] == tr.buyer:
                    if TradeStreamCheck(
                        context,
                        tr,
                        buyer,
                        seller,
                        price,
                        size,
                        bmkrFee,
                        binfraFee,
                        bliqFee,
                        smkrFee,
                        sinfraFee,
                        sliqFee,
                    ):
                        return True
    if sOrdId:
        logging.info(f"Unable to find trade with order id: {sOrdId}")
    elif bOrdId:
        logging.info(f"Unable to find trade with order id: {bOrdId}")
    return False


def market_check(marketId, reqd_state="TRADING_MODE_CONTINUOUS"):
    state = None
    logging.info(f"Using MarketDataByIDRequest to get state reqd={reqd_state} {get_market_data(marketId=marketId)}")
    now = time.time()
    c = 0
    while state != reqd_state and now + 10 > time.time():
        state = get_market_data(marketId=marketId, marketData="marketTradingMode")
        if state == reqd_state:
            break
        c += 1
        if c % 5 == 0:
            logging.info(f"[Market state mismatch] {reqd_state=} {state=} {time.time() - now}s")
        time.sleep(0.2)

    if state == reqd_state:
        took = time.time() - now
        logging.info(f"Market {marketId} is {state} took {took}s")
        return

    # handle market data state exception
    logging.info(f"[Market state mismatch] failed to reach {reqd_state=} dumping all data....")

    market_details = get_market(marketId=marketId)
    market_details_trading_mode = market_details["tradingMode"]
    logging.info(f"get_market {market_details_trading_mode} {market_details}")

    # wait 10s to collect all marketdata events and check last row
    md_events = utils.scan_events("BUS_EVENT_TYPE_MARKET_DATA", marketId=marketId)  # run full 10s
    last_md_event = md_events.pop()
    last_market_data_event_trading_mode_found = json.loads(last_md_event)["marketData"]["marketTradingMode"]
    last_market_data_event_block_found = json.loads(last_md_event)["id"]
    logging.info(
        f"[Market state mismatch] market_data event->{last_market_data_event_block_found} {last_market_data_event_trading_mode_found=} {last_md_event}"
    )

    logging.info(f"[Market state mismatch] These orders are still persistent on book")
    orders = GetOrdersByMarket(marketId)
    for o in orders:
        if o["status"] not in [
            "STATUS_CANCELLED",
            "STATUS_REJECTED",
            "STATUS_FILLED",
            "STATUS_STOPPED",
            "STATUS_PARTIALLY_FILLED",
        ]:
            logging.info(f"order still open {o}")
    raise AssertionError("[Market state mismatch]")


def order_by_id(ord_Id, timeout=30):
    request = trd_v2.GetOrderRequest(order_id=ord_Id)
    response = None
    now = time.time()
    while time.time() <= now + timeout:
        try:
            response = api.grpc_stub_trd_data_v2.GetOrder(request)
        except grpc.RpcError:
            logging.info(f"OrderByID response not ready yet, order ID: {ord_Id}")
            time.sleep(1)
            continue
        else:
            break
    assert response is not None, f"Unable to retrieve OrderByMarketAndID response for order: {ord_Id}"
    order = json.loads(MessageToJson(response, including_default_value_fields=True))
    return order


def wait_for_market_details_update(market_id, param, exp_value, timeout=10):
    market_details = get_market(market_id)
    exp_value = str(exp_value)
    if type(param) == list:
        path_value = str(reduce(dict.get, param, market_details))
    else:
        path_value = str(market_details[param])

    logging.info(f"{market_id=} and {market_details=}")
    logging.info(f"Param value is currently: {path_value}")

    start = time.time()
    while time.time() <= start + timeout:
        market_details = get_market(market_id)
        if type(param) == list:
            path_value = reduce(dict.get, param, market_details)
        else:
            path_value = param
        if str(path_value) == str(exp_value):
            break
        logging.info(f"Market param {param} is currently: {path_value=}")
        time.sleep(0.2)
    assert str(path_value) == str(
        exp_value
    ), f"Unable to match market param '{path_value=} with expected value {exp_value}"


def wait_for_market_data_triggers_update(market_id, exp_dict_values: dict, timeout=10):
    """
    Wait for price monitoring bound triggers (list) to update on market data
    """
    now = time.time()
    while now + timeout > time.time():
        market_triggers = get_market(market_id)["priceMonitoringSettings"]["parameters"]["triggers"]
        for trigger in market_triggers:
            if trigger == exp_dict_values:
                return
        time.sleep(0.2)
    assert (
        market_triggers == exp_dict_values
    ), f"For market {market_id} triggers not updated expected - {exp_dict_values}"


def wait_for_market_data_update(market_id, param, exp_value, timeout=10):
    market_data = get_market_data(market_id)
    logging.info(f"Market with id: {market_id} and data: {market_data}")
    logging.info(f"Market param {param} is currently: {market_data[param]}")
    start = time.time()
    while time.time() <= start + timeout and market_data[param] != exp_value:
        time.sleep(0.2)
        market_data = get_market_data(market_id)
        if market_data[param] == exp_value:
            break
        logging.info(f"Market param {param} is currently: {market_data[param]}")
    assert (
        market_data[param] == exp_value
    ), f"Unable to match market param '{market_data[param]}' with expected value {exp_value}"


def get_orders_by_side(order_list, order_side):
    filter_value_side_list = [order_side]
    orders_by_side = list(filter(lambda d: d["side"] in filter_value_side_list, order_list))
    return orders_by_side


def get_orders_by_price(order_list, order_price):
    filter_value_price_list = [order_price]
    orders_by_price = list(filter(lambda d: d["price"] in filter_value_price_list, order_list))
    return orders_by_price


def wait_for_orders_count(market_id, exp_count, order_side=None, order_price=None, timeout=10):
    market_orders = GetOrdersByMarket(market_id)
    market_orders_by_side = get_orders_by_side(market_orders, order_side)
    market_orders_by_side_and_price = get_orders_by_price(market_orders_by_side, order_price)

    logging.info(
        f"Market with id: {market_id} has the following {order_side} orders with price={order_price}: {market_orders_by_side_and_price}"
    )
    logging.info(f"Market orders count by side and price is currently: {len(market_orders_by_side_and_price)}")

    start = time.time()
    while time.time() <= start + timeout and len(market_orders_by_side_and_price) != exp_count:
        time.sleep(0.2)
        market_orders = GetOrdersByMarket(market_id)
        market_orders_by_side = get_orders_by_side(market_orders, order_side)
        market_orders_by_side_and_price = get_orders_by_price(market_orders_by_side, order_price)

        if market_orders_by_side_and_price == exp_count:
            break
        logging.info(
            f"Market {order_side} and price {order_price} orders count is currently: {len(market_orders_by_side_and_price)}"
        )

    assert (
        len(market_orders_by_side_and_price) == exp_count
    ), f"Unable to match orders by side={order_side} and price={order_price} count of '{len(market_orders_by_side_and_price)}' with expected value {exp_count}"


def get_market_state(market_id):
    """Returns the state of the specified market"""
    market = get_market(market_id)
    return market["state"]


def wait_for_market_state(market_id, expected_state, timeout=10, wait_timeout=False):
    state = get_market_state(market_id)
    logging.info(f"State is currently: {state} {market_id}")
    c = 0
    start = time.time()
    while time.time() <= start + timeout:
        state = get_market_state(market_id)
        if state == expected_state:
            logging.info(f"Reached expected state: {state} {market_id}")
            if not wait_timeout:
                break
        time.sleep(0.2)
        c += 1
        if c % 5 == 0:
            logging.info(f"State is not {expected_state} currently {state} {market_id}")
    assert state == expected_state


def wait_for_market_terminated(market_id, timeout=10):
    wait_for_market_state(market_id, "STATE_TRADING_TERMINATED", timeout=timeout)


def wait_for_market_settled(market_id, timeout=30):
    wait_for_market_state(market_id, "STATE_SETTLED", timeout=timeout)


def wait_for_market_closed(market_id, timeout=30):
    wait_for_market_state(market_id, "STATE_CLOSED", timeout=timeout)


def wait_for_market_suspended(market_id, timeout=30):
    wait_for_market_state(market_id, "STATE_SUSPENDED_VIA_GOVERNANCE", timeout=timeout)


def find_market_state_event(market_id, state):
    evts = utils.scan_events(
        busEventTypeDict.get("MarketUpdated")["Name"],
        marketId=market_id,
        search_list=f'"state":"{state}"',
        rows_reqd=1,
    )
    assert len(evts) == 1, f"Did not find expected settled events for market: {evts}"
    return evts[0]


def find_market_settled_event(market_id):
    return find_market_state_event(market_id, state="STATE_SETTLED")


def find_market_cancelled_event(market_id):
    return find_market_state_event(market_id, state="STATE_CANCELLED")


def wait_for_party_position(context, trader, expected_val, posFld, timeout=10):  # used in obsolete test
    now = time.time()
    matched = False
    while time.time() <= now + timeout:
        positions = str(GetPartyPosition(context, trader, posFld))
        if positions == str(expected_val):
            matched = True
            break
        time.sleep(0.2)
    assert matched, f"Unable to match party positions API response '{posFld}' with expected value {expected_val}"
    return matched


def Get_Party_OpenVolume(context, trader):  # not used anywhere
    req = trd_v2.ListPositionsRequest(party_id=context["pubkeys"][trader])
    response = api.grpc_stub_trd_data_v2.ListPositions(req)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    try:
        vol = jsons["positions"][0].get("openVolume", 0)
    except IndexError:
        # no positions
        return 0
    else:
        return int(vol)


def transfers_subscribe_req():  # not used anywhere
    return api.grpc_stub_trd_data_v2.TransferResponsesSubscribe(Empty(), timeout=90)


def get_oracle_spec(id):
    request = trd_v2.GetOracleSpecRequest(oracle_spec_id=id)
    return api.grpc_stub_trd_data_v2.GetOracleSpec(request)


def get_market_precision(market):
    return int(get_market(marketId=market)["decimalPlaces"])


def apply_market_precision(market=None, price=None, market_precision=None, override_market_precision=None):
    if price is not None:
        if override_market_precision is None:
            if market_precision is None:
                market_precision = get_market_precision(market)
                if market_precision is None:
                    return price
        else:
            market_precision = override_market_precision
        precision_price = ("%.{0}f".format(market_precision) % float(price)).replace(".", "")
        return int(precision_price)
    else:
        return None


def apply_position_precision(market, size=None):
    if size is not None:
        if market is None:
            return size
        market_details = get_market(marketId=market)
        if market_details is None:
            return size
        position_precision = market_details["positionDecimalPlaces"]
        if int(position_precision) >= 0:
            precision_size = ("%.{0}f".format(position_precision) % float(size)).replace(".", "")
        else:
            precision_size = float(size) / 10 ** abs(int(position_precision))
        return int(precision_size)
    else:
        return None


def wait_for_trade(marketId, ord1=None, ord2=None, wait_time=30, return_trade=False):
    """
    Waits for a trade to take place between the two orders, on the given market. Will wait for both the event and
    data node API to report the event.
    """
    event_trade = []
    if ord1 and ord2 is None:
        search_crit = [marketId]
    else:
        search_crit = [ord1, ord2]
    now = time.time()
    logging.info(f"Waiting for orders to produce trade....")
    while now + wait_time > time.time():
        event_trade = utils.scan_events(busEventTypeDict.get("Trade")["Name"], search_list=search_crit, rows_reqd=1)
        if len(event_trade) > 0:
            secs = time.time() - now
            logging.info(f"Trade found in {secs}s")
            break
    if len(event_trade) == 0:
        logging.info("dump all orders for analysis as was unable to find trade")
        orders = GetOrdersByMarket(marketId)
        for ord in orders:
            logging.info(ord)
    assert len(event_trade) > 0, f"Core did not match orders {search_crit} in {wait_time}s- trade missing"
    # Wait for the trade to also appear in the data node API, since there is a fractional gap between the event
    # being emitted and the data node database (and hence, APIs) catching up.
    api_trade = wait_for_trade_with_orders(ord1, ord2)
    assert api_trade["id"] == json.loads(event_trade[0])["trade"]["id"]
    logging.info(f"Trade confirmed for {search_crit}")
    if return_trade:
        return api_trade


def return_price_bounds(marketId):
    md = get_market_data(marketId=marketId)
    logging.info(f"price mon bounds {md}")
    assert "priceMonitoringBounds" in md, f"Market has no 'priceMonitoringBounds' data?"
    bounds = md["priceMonitoringBounds"][0]
    maxValidPrice = bounds["maxValidPrice"]
    minValidPrice = bounds["minValidPrice"]
    return minValidPrice, maxValidPrice


def check_price_mon_bounds_state(market_id, has_bounds=False, timeout=10):
    now = time.time()
    while now + timeout > time.time():
        md = get_market_data(market_id)
        if not has_bounds:
            if not md["priceMonitoringBounds"]:
                assert True
                return
        elif has_bounds:
            if md["priceMonitoringBounds"]:
                assert True
                return
        time.sleep(0.2)
    raise AssertionError(f"Expecting priceMonitoringBounds {has_bounds} for {market_id} {md=}")


def check_market_response_elements(market_data=None, els=True):
    """
    Assert all the data elements for market returned by the API
    """
    assert "markPrice" in market_data
    assert "bestBidPrice" in market_data
    assert "bestBidVolume" in market_data
    assert "bestOfferPrice" in market_data
    assert "bestOfferVolume" in market_data
    assert "bestStaticBidPrice" in market_data
    assert "bestStaticBidVolume" in market_data
    assert "bestStaticOfferPrice" in market_data
    assert "bestStaticOfferVolume" in market_data
    assert "midPrice" in market_data
    assert "staticMidPrice" in market_data
    assert "market" in market_data
    assert "timestamp" in market_data
    assert "openInterest" in market_data
    assert "auctionEnd" in market_data
    assert "auctionStart" in market_data
    assert "indicativePrice" in market_data
    assert "indicativeVolume" in market_data
    assert "marketTradingMode" in market_data
    assert "trigger" in market_data
    assert "extensionTrigger" in market_data
    assert "targetStake" in market_data
    assert "suppliedStake" in market_data
    assert "liquidityProviderFeeShare" in market_data
    if els:
        assert "party" in market_data["liquidityProviderFeeShare"][0]
        assert "equityLikeShare" in market_data["liquidityProviderFeeShare"][0]
        assert "averageEntryValuation" in market_data["liquidityProviderFeeShare"][0]
    assert "priceMonitoringBounds" in market_data


def check_market_depth_response_elements(market_depth=None):
    """
    Assert all the data elements for market depth returned by the API
    """
    assert "marketId" in market_depth
    assert "buy" in market_depth
    assert "price" in market_depth["buy"][0]
    assert "numberOfOrders" in market_depth["buy"][0]
    assert "volume" in market_depth["buy"][0]
    assert "sell" in market_depth
    assert "price" in market_depth["sell"][0]
    assert "numberOfOrders" in market_depth["sell"][0]
    assert "volume" in market_depth["sell"][0]
    lastTrade = market_depth["lastTrade"]
    assert "id" in lastTrade
    assert "marketId" in lastTrade
    assert "price" in lastTrade
    assert "size" in lastTrade
    assert "buyer" in lastTrade
    assert "seller" in lastTrade
    assert "aggressor" in lastTrade
    assert "buyOrder" in lastTrade
    assert "sellOrder" in lastTrade
    assert "timestamp" in lastTrade
    assert "type" in lastTrade
    assert "buyerFee" in lastTrade
    assert "makerFee" in lastTrade["buyerFee"]
    assert "infrastructureFee" in lastTrade["buyerFee"]
    assert "liquidityFee" in lastTrade["buyerFee"]
    assert "sellerFee" in lastTrade
    assert "makerFee" in lastTrade["sellerFee"]
    assert "infrastructureFee" in lastTrade["sellerFee"]
    assert "liquidityFee" in lastTrade["sellerFee"]
    assert "buyerAuctionBatch" in lastTrade
    assert "sellerAuctionBatch" in lastTrade
    assert "sequenceNumber" in market_depth


class Position:
    def __init__(self, id, market_precision, position_precision):
        self.market_id = id
        self.open_volume: int = 0
        self.average_entry_price: float = 0
        self.unrealised_pnl: int = 0
        self.realised_pnl: int = 0
        self.market_precision = market_precision
        self.position_precision = position_precision

    ### Update the position for a given trade volume (signed, -ve is sold volume, +ve is bought) and price and print the record
    def update(self, traded_volume: int, traded_price: int) -> None:
        traded_volume = traded_volume * (10**self.position_precision)
        traded_price = traded_price * (10**self.market_precision)

        opened_volume, closed_volume = self.calculate_open_closed_volume(traded_volume)
        realised_pnl_delta = self.close(closed_volume, traded_price)
        self.open(opened_volume, traded_price)
        self.mtm(
            mark_price=traded_price
        )  # note: in reality mark price will come from the market and may not be the price of the trade being processed

    ### Split the traded volume (signed, -ve is sold volume, +ve is bought) into position volume is closed (reduced absolute size) and opened (increases it)
    ### Note that if both opened and closed volume are non-zero, that means the position switched direction from long to short or vice versa.
    def calculate_open_closed_volume(self, traded_volume: int) -> Tuple[int, int]:
        if self.open_volume != 0 and (
            (self.open_volume > 0) != (traded_volume > 0)
        ):  # If sign of open volume and traded volume differ then some volume has been closed
            closed_volume = self.open_volume if abs(traded_volume) > abs(self.open_volume) else -traded_volume
            return traded_volume + closed_volume, closed_volume
        return traded_volume, 0

    ### Process closed volume and return the newly realised PnL amount
    def close(self, closed_volume, traded_price):
        if closed_volume == 0:
            return 0
        else:
            realised_pnl_delta = closed_volume * (
                self.product_value(traded_price) - self.product_value(self.average_entry_price)
            )
            self.realised_pnl = self.realised_pnl + realised_pnl_delta
            self.open_volume -= closed_volume
            return realised_pnl_delta

    ### Process opened volume
    def open(self, opened_volume, traded_price):
        self.average_entry_price = self.update_vwap(
            self.average_entry_price, self.open_volume, opened_volume, traded_price
        )
        self.open_volume += opened_volume

    ### Mark the open position to market - update the unrealised PnL for a new mark price
    def mtm(self, mark_price: int) -> None:
        self.unrealised_pnl = (
            0
            if self.open_volume == 0
            else self.open_volume * (self.product_value(mark_price) - self.product_value(self.average_entry_price))
        )

    # Update a Volume Weighted Average Price without iterating over the input trades
    def update_vwap(self, vwap: float, volume: int, add_volume: int, add_price: int) -> int:
        if volume + add_volume == 0:
            return None
        else:
            updated_vwap = (((0 if vwap == None else vwap) * volume) + (add_price * add_volume)) / (volume + add_volume)
            return int(updated_vwap)

    # This would be the product.value() method on the product (for futures, value of one at price P == P)
    def product_value(self, price):
        return price


def get_core_rest_api_markets():
    """
    Retrieve all markets from Core Rest API endpoint
    """
    url = get_base_url()["core_rest_url"]
    url = f"{url}/markets"
    response = requests.get(url)
    assert response.status_code == 200, f"{url} responded with status {response.status_code}"
    markets = response.json()["markets"]
    return markets


def get_datanode_rest_api_markets():
    """
    Retrieve all markets from Datanode Rest API endpoint
    """
    url = get_base_url()["data_rest_url"]
    url = f"{url}/markets"
    response = requests.get(url)
    assert response.status_code == 200, f"{url} responded with status {response.status_code}"
    markets = response.json()["markets"]
    return markets


def get_datanode_rest_api_market(market_id=None):
    """
    Retrieve market from Datanode Rest API endpoint
    """
    url = get_base_url()["data_rest_url"]
    url = f"{url}/markets/{market_id}"
    response = requests.get(url)
    assert response.status_code == 200, f"{url} responded with status {response.status_code}"
    market = response.json()["market"]
    return market


def get_datanode_rest_api_market_data(market_id=None):
    """
    Retrieve market data from Datanode Rest API endpoint
    """
    url = get_base_url()["data_rest_url"]
    url = f"{url}/markets-data/{market_id}"
    response = requests.get(url)
    assert response.status_code == 200, f"{url} responded with status {response.status_code}"
    market_data = response.json()
    return market_data


@timefunc
def traders(
    context,
    count=1,
    deposit=None,
    update_balance=False,
    asset_to_deposit="AssetID",
    deposit_amount=100_000_000,
    trader_type="traders",
    new_trader_set=False,
):
    if USE_CACHE:
        logging.warning(
            "-----------------CACHE IS ENABLED--------------- This is faster, but may break your tests. Turn off if you don't know what you're doing."
        )
    # If using the cache, take (possibly dangerous) shortcuts and don't top up balances.

    assert asset_to_deposit is None or len(asset_to_deposit) <= 63, f"Are you using an asset_id here?"
    new_trader_set = new_trader_set
    deposit = deposit and not USE_CACHE

    if type(asset_to_deposit) == list and (type(deposit_amount) == int or type(deposit_amount) == float):
        deposit_amount = [deposit_amount] * len(asset_to_deposit)
    if type(asset_to_deposit) == list and type(deposit_amount) == list:
        assert len(asset_to_deposit) == len(deposit_amount), f"Unequal deposits and assets supplied"
    # if not list and None, convert to list
    if (
        type(deposit_amount) != list
        and type(asset_to_deposit) != list
        and deposit_amount is not None
        and asset_to_deposit is not None
    ):
        deposit_amount = [deposit_amount]
        asset_to_deposit = [asset_to_deposit]

    # Deposit = None is default, which means deposit if new, don't if old. In that case, leave the default
    # deposit amount.
    deposit_amount = [0] if deposit is False else deposit_amount
    if new_trader_set or trader_type not in context:
        logging.info(f"Trader processing - {count} new {trader_type} entities required")
        context[trader_type] = []

    existing_trader_set = context[trader_type]

    if count <= len(existing_trader_set):
        if not update_balance:
            logging.info(f"Trader processing - returning {count} found {trader_type} list")
            return context[trader_type][:count]
        else:
            logging.info(
                f"Trader processing - attempting trader balance top up {deposit_amount} for type {trader_type}"
            )
            deposit = True
    else:
        create_count = count - len(existing_trader_set)

        logging.info(
            f"Trader processing - didn't find enough traders. Adding {create_count} and topping up all traders."
        )
        deposit = True if deposit is None else deposit
        [context[trader_type].append(utils.setup_quick_user(context)[0]) for _ in range(count)]

    traders_to_top_up = context[trader_type][:count]
    if deposit and asset_to_deposit:
        deposit_matrix = [
            {"trader_id": t, "amount": d, "asset_name": a}
            for a, d in zip(asset_to_deposit, deposit_amount)
            for t in traders_to_top_up
        ]

        # create distinct assets from matrix if not in context
        asset_matrix = {"asset_name": row["asset_name"] for row in deposit_matrix if row["asset_name"] not in context}
        if len(asset_matrix) > 0:
            asset_ids = utils.submit_to_pool(context, astsMod.create_asset, [asset_matrix])
            for idx, asset in enumerate([asset_matrix]):
                context[asset["asset_name"]] = asset_ids[idx]

        utils.submit_to_pool(context, astsMod.deposit_asset, deposit_matrix)
        logging.info(f"Trader processing - {deposit_matrix=}")
    else:
        logging.info(f"No deposit {deposit=} and asset {asset_to_deposit=}")
    logging.info(f"Trader processing - complete")
    return traders_to_top_up


def get_market_cumulative_trade_volume(market_id):
    market_cumulative_trade_volume = 0
    # Retrieve and store the market decimal places
    market_decimal_places = int(get_market(marketId=market_id)["decimalPlaces"])
    market_scale_precision = 10**market_decimal_places
    market_settlement_asset = get_product(market_id)["settlementAsset"]
    settlement_asset_quantum = int(astsMod.get_asset_by_id(asset=market_settlement_asset)["details"]["quantum"])
    # Retrieve the list of trades for the market and iterate and calculate size * price
    market_trades = GetTradesForMarket(marketId=market_id)
    logging.info(f"List of trades for market {market_id} is {market_trades}")

    for trade in market_trades:
        market_cumulative_trade_volume = market_cumulative_trade_volume + (
            int(trade["size"]) / market_scale_precision * int(trade["price"]) / market_scale_precision
        )

    logging.info(f"Calculated market cumulative trade volume is {market_cumulative_trade_volume}")
    market_cumulative_trade_volume = market_cumulative_trade_volume * settlement_asset_quantum
    return market_cumulative_trade_volume


def calculate_market_threshold_value(market_id):
    # Retrieve the quantum value of the settlement asset and store for calcs
    market_settlement_asset = get_product(market_id)["settlementAsset"]
    settlement_asset_quantum = int(astsMod.get_asset_by_id(asset=market_settlement_asset)["details"]["quantum"])
    logging.info(f"Settlement Asset quantum is {settlement_asset_quantum}")

    # Retrieve the rewards.marketCreationQuantumMultiple network param for calcs
    market_quantum_multiple = int(networkMod.return_network_param("rewards.marketCreationQuantumMultiple"))
    logging.info(
        f"Market Creation Quantum multiple param rewards.marketCreationQuantumMultiple value is {market_quantum_multiple} "
    )
    # Market threshold is the product of settlement quantum and network param rewards.marketCreationQuantumMultiple
    market_threshold = settlement_asset_quantum * market_quantum_multiple
    logging.info(f"Calculated market threshold for rewards payout is {market_threshold}")
    return market_threshold


def wait_for_trade_with_orders(ord_id1, ord_id2, timeout=10):
    """
    Waits for a trade to take place between the two provided order ids.
    """
    logging.info(f"Looking for trade between orders: {ord_id1}, {ord_id2}")
    orders = [[ordersMod.get_order_by_id(o)["reference"]] for o in [ord_id1, ord_id2]]
    now = time.time()
    while time.time() <= now + timeout:
        api_trades = get_trade_for_orders(
            orders, expected_orders=False
        )  # warning -this may return multiple trades if orders have non-unique references
        api_trades = [t for t in api_trades if sorted([t["sellOrder"], t["buyOrder"]]) == sorted([ord_id1, ord_id2])]
        if len(api_trades) > 0:
            break
        time.sleep(0.2)

    assert len(api_trades) == 1
    return api_trades[0]


def get_trade_for_orders(orders: list, expected_orders=True, wait_time=5):
    """Takes a list of order tuples, where the first element of each tuple is an order ref.
    i.e: [(ord_ref, ord_id),(ord_ref), (ord_ref)]
    TODO: Just take order refs list and update callers."""
    trades = []
    for o in orders:
        order_id = ordersMod.Get_Order_ByRef(o[0])["id"]
        request = trd_v2.ListTradesRequest(order_ids=[order_id])
        now = time.time()
        logging.info(f"Waiting for orders to produce trade....")
        while now + wait_time > time.time():
            try:
                response = api.grpc_stub_trd_data_v2.ListTrades(request)
                trade_json = json.loads(MessageToJson(response, including_default_value_fields=True))
                if len(trade_json) > 0:
                    [trades.append(trade["node"]) for trade in trade_json["trades"]["edges"]]
                    break
            except:
                continue
    if len(trades) == 0 and expected_orders is True:
        utils.find_tx_errors(orders)
        raise AssertionError(f"No trades found for orders {orders}")
    trades = [i for n, i in enumerate(trades) if i not in trades[n + 1 :]]
    return trades


def get_trade_values(market_id):
    """
    Return totalled trade value amounts across all market trades
    """
    trades = GetTradesForMarket(market_id)
    trade_value_total = sum([int(tr["price"]) * int(tr["size"]) for tr in trades])
    return trade_value_total


def wait_for_mtm_timestamp_to_be(market, value, timeout=5):
    now = time.time()
    while time.time() <= now + timeout:
        market_data = get_market_data(market)
        mtm_timestamp = int(int(market_data["nextMarkToMarket"]) / 10**9)
        if mtm_timestamp == value:
            return
        time.sleep(0.2)  # standard sleep time for system-tests
    assert mtm_timestamp >= value, "Expect MTM timestamp not found"


def list_candle_intervals(market_id):
    request = trd_v2.ListCandleIntervalsRequest(market_id=market_id)
    response = api.grpc_stub_trd_data_v2.ListCandleIntervals(request)
    return json.loads(MessageToJson(response, including_default_value_fields=True))


def get_party_els(market_id, pubkey, wait=False, timeout=10):
    assert len(pubkey) == 64
    now = time.time()
    while now + timeout > time.time():
        market_data = get_market_data(marketId=market_id)
        lpfs = market_data["liquidityProviderFeeShare"]
        try:
            pubkey_fee_share = [fee_share for fee_share in lpfs if fee_share["party"] == pubkey][0]
        except IndexError:
            if wait:
                continue
            logging.info(f"No ELS for {pubkey=} - defaulting 0")
            return 0
        else:
            logging.info(f"ELS for {pubkey=} is {pubkey_fee_share['equityLikeShare']}")
            return Decimal(pubkey_fee_share["equityLikeShare"])


def get_market_volume_for_price(market_id=None, price=None, side="buy"):
    market_depth = get_market_depth(marketId=market_id)
    for i in range(len(market_depth[side])):
        if market_depth[side][i]["price"] == str(price):
            return int(market_depth[side][i]["volume"])
    return 0


def wait_for_successor_window_passed(market_id):
    val = networkMod.get_network_param("market.liquidity.successorLaunchWindowLength").network_parameter.value
    assert val[-1] == "s", f"Function only equipped to deal with seconds. Fix if you need others!"
    window_length = int(val[:-1])
    state = get_market_state(market_id)
    if state == "STATE_SETTLED":
        event = find_market_settled_event(market_id)
    elif state == "STATE_CANCELLED":
        event = find_market_cancelled_event(market_id)
    else:
        raise AssertionError(f"Function doesn't know how to measure in current state: {state}")
    # Successor window starts closing the block after the settled event
    height = utils.block_height_from_event(event)
    close_time_string = utils.get_vegatime_for_block_height(height + 1)
    close_time = utils.vega_time_to_timestamp(close_time_string)
    window_expire_time = close_time + window_length
    logging.info(f"Successor window expires in {int(time.time()-window_expire_time)}. Waiting...")
    assert (
        window_expire_time - utils.nanoseconds_to_seconds(networkMod.get_vega_time()) < 60
    ), f"Is this a mistake? Seems like a long time to wait."
    while utils.nanoseconds_to_seconds(networkMod.get_vega_time()) <= window_expire_time:
        time.sleep(0.2)
    logging.info(f"Window should be expired.")


def wait_for_equity_like_share(market_id, value, timeout=5):
    now = time.time()
    while time.time() < now + timeout:
        found_value = float(get_market_data(market_id)["liquidityProviderFeeShare"][0]["equityLikeShare"])
        if found_value == float(value):
            logging.info(f"Hooray")
            return found_value
        time.sleep(0.2)

    raise AssertionError(f"Did not get expected equityLikeShare value for {market_id} : {value}. Found: {found_value}")


def wait_for_equity_like_share_greater(market_id, value, timeout=5):
    now = time.time()
    while time.time() < now + timeout:
        try:
            found_value = int(get_market_data(market_id)["liquidityProviderFeeShare"][0]["equityLikeShare"])
            if found_value > int(value):
                return found_value
            logging.info(f"Did not find expected liquidityProviderFeeShare value. Found: {found_value}")
        except IndexError as e:
            logging.info(f"No liquidityProviderFeeShare found for market. Waiting...")
        time.sleep(0.2)

    raise AssertionError(f"Did not get expected equityLikeShare value for {market_id} > {value}. Found: {found_value}")


def list_market_funding_periods(market_id=None, timeout=5):
    request = trd_v2.ListFundingPeriodsRequest(market_id=market_id)
    now = time.time()
    while time.time() <= now + timeout:
        try:
            response = api.grpc_stub_trd_data_v2.ListFundingPeriods(request)
            if response:
                jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
                return jsons
        except grpc.RpcError as err:
            logging.info(f"listing funding periods has failed: {err}")
        except Exception as e:
            raise e
        time.sleep(0.1)
    raise AssertionError(f"Unable to ListFundingPeriods within {timeout}")


def list_market_funding_period_data_points(market_id=None, source=None, timeout=5):
    assert source in {"internal", "external", None}

    p_source = None
    if source == "internal":
        p_source = events_pb2.FundingPeriodDataPoint.Source.SOURCE_INTERNAL
    elif source == "external":
        p_source = events_pb2.FundingPeriodDataPoint.Source.SOURCE_EXTERNAL

    request = trd_v2.ListFundingPeriodDataPointsRequest(market_id=market_id, source=p_source)
    now = time.time()
    while time.time() <= now + timeout:
        try:
            response = api.grpc_stub_trd_data_v2.ListFundingPeriodDataPoints(request)
            if response:
                jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
                return jsons
        except grpc.RpcError as err:
            logging.info(f"listing funding period data-points has failed: {err}")
        except Exception as e:
            raise e
        time.sleep(0.1)
    raise AssertionError(f"Unable to ListFundingPeriodDataPoints within {timeout}")


def terminate_perpetual_market(market_id=None, proposer=None):
    # perpetual market termination
    proposal = governMod.UpdateMarketStateProposal(market_id, update_type="Terminate", submit_price=True)
    proposal.propose(proposer, state="Enacted")
    wait_for_market_state(market_id, "STATE_CLOSED")


def get_perpetual_settlement_interval(market_id):
    """
    Return the settlement schedule interval in seconds
    # TODO might be nicer as a method on a PerpetualMarket object
    """
    instrument = get_market(marketId=market_id)["tradableInstrument"]["instrument"]
    perp = instrument.get("perpetual")
    assert perp, f"expected market to be a perpetual but it was not"

    logging.info(f"perpetual details: {perp}")
    interval = perp["dataSourceSpecForSettlementSchedule"]["data"]["internal"]["timeTrigger"]["triggers"][0]["every"]
    logging.info(f"found settlement schedule interval: {interval}")
    return int(interval)


def wait_for_first_funding_period_data_point(market_id, source=None):
    data_points = []
    wait = time.time() + 30
    while time.time() < wait:
        resp = list_market_funding_period_data_points(market_id, source=source)
        data_points = resp["fundingPeriodDataPoints"]["edges"]
        if len(data_points) > 0:
            return data_points
        time.sleep(0.5)
    assert len(data_points) > 0, f"expected any data-point by now, it did not arrive"


def assert_funding_payments(market_id, win_party, lose_party):
    """
    Check that at the end of the current finding period of the given market, a funding payment value is
    calculated and visible via the APIs, and that the given lose/win parties have win/lose ledger entires
    for the payment when the funding period ends.
    """
    # now wait for the funding period to end and that we have non-zero funding payment
    funding_period = wait_for_funding_period_end(market_id)
    assert str(funding_period["fundingPayment"]) != "0"
    assert str(funding_period["fundingRate"]) != "0"
    assert str(funding_period["internalTwap"]) != "0"
    assert str(funding_period["externalTwap"]) != "0"
    assert str(funding_period["start"]) != "0"
    assert str(funding_period["end"]) != "0"

    # check that a funding-rate is seen in the market data
    market_data = get_market_data(market_id)
    funding_rate = market_data["productData"]["perpetualData"]["fundingRate"]
    assert str(funding_rate) not in {"", "0"}, f"expected a non-zero funding rate in market data, got {funding_rate}"

    mid_period = (int(funding_period["start"]) + int(funding_period["end"])) / 2
    logging.info(f"checking that {win_party} had a won payment taken in this funding period")
    entries = accountsMod.list_ledger_entries(
        market_id=market_id,
        to_party_id=win_party,
        transfer_type="PerpetualsFundingWin",
        from_timestamp=mid_period,
    )
    assert len(entries) == 1

    logging.info(f"checking that {lose_party} had a loss payment taken in this funding period")
    entries = accountsMod.list_ledger_entries(
        market_id=market_id,
        from_party_id=lose_party,
        transfer_type="PerpetualsFundingLoss",
        from_timestamp=mid_period,
    )
    assert len(entries) == 1


def wait_for_funding_period_end(market_id, seq=None):
    """
    Wait until the current funding period ends, and returns it. If a funding period seq is provided, will
    return when a funding period above that sequence exists.
    """
    # Get current seq. Record as -1 if none seen yet, so any seq will be higher.
    if seq is None:
        seq = get_current_funding_period_id(market_id)

    # we'll wait the data-source interval plus some tolerance
    now = time.time() + get_perpetual_settlement_interval(market_id) + 10
    while time.time() < now:
        resp = list_market_funding_periods(market_id)

        if len(resp["fundingPeriods"]["edges"]) != 0:
            if seq < int(resp["fundingPeriods"]["edges"][0]["node"]["seq"]):
                return resp["fundingPeriods"]["edges"][1]["node"]

        time.sleep(0.5)
    assert False, f"next funding period did not appear"


def wait_for_first_data_point(market_id, source=None):
    data_points = []
    wait = time.time() + 30
    while time.time() < wait:
        resp = list_market_funding_period_data_points(market_id, source=source)
        data_points = resp["fundingPeriodDataPoints"]["edges"]
        if len(data_points) > 0:
            return data_points
        time.sleep(0.5)
    assert len(data_points) > 0, f"expected any data-point by now, it did not arrive"


def get_current_funding_period_id(market_id):
    """
    Return the current funding period sequence id. Returns -1 if no funding periods have yet passed.
    """
    seq = -1
    current = list_market_funding_periods(market_id)
    if len(current["fundingPeriods"]["edges"]) != 0:
        seq = int(current["fundingPeriods"]["edges"][0]["node"]["seq"])
    return seq


@dataclass
class PriceLevel:
    price: int
    volume: int
    orders: int

    @staticmethod
    def from_dict(d: dict) -> PriceLevel:
        return PriceLevel(
            int(d["price"]),
            int(d["volume"]),
            int(d["numberOfOrders"]),
        )


@dataclass
class MarketDepth:
    decimals: int
    position_decimals: int
    bids: list[PriceLevel]
    asks: list[PriceLevel]

    @classmethod
    def from_dict(cls, decimals: int, position_decimals: int, d: dict) -> MarketDepth:
        bids = [PriceLevel.from_dict(l) for l in d["buy"]]
        asks = [PriceLevel.from_dict(l) for l in d["sell"]]
        return cls(decimals, position_decimals, bids, asks)

    @property
    def best_bid(self) -> int:
        return self.bids[0].price // pow(10, self.decimals)

    @property
    def best_ask(self) -> int:
        return self.asks[0].price // pow(10, self.decimals)

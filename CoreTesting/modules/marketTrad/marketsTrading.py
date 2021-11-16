import grpc
import json
import pytest
import math
from google.protobuf.json_format import MessageToJson
from google.protobuf.empty_pb2 import Empty
from CoreTesting import conftest, exceptionHandler
import time
import logging
from vegaapiclient.generated.vega import events, vega_pb2
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd


LOGGER = logging.getLogger(__name__)

@pytest.fixture(scope="module")
def CheckSubMarginLevels():
    def _CheckMarginLevels(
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
            if 'initMargin' in lev:
                if int(margin) == int(initMargin):
                    initm = True
            if 'maintenanceMargin' in lev:
                if int(margin) == int(maintMargin):
                    maintm = True
            if 'searchLevel' in lev:
                if int(margin) == int(searchLev):
                    srchlev = True
            if 'collateralReleaseLevel' in lev:
                if int(margin) == int(collRelLev):
                    collev = True
        if initm and maintm and srchlev and collev:
            return True
        else:
            return False

    return _CheckMarginLevels


#
# @pytest.fixture(scope='module')
# def CheckMarginLevels(grpc_stub_trd_data):
#     def _CheckMarginLevels(market, pubKey, asset, initMargin):
#         margin_lev_req = trd.MarginLevelsRequest(
#             marketID=market,
#             partyID=pubKey)
#
#         resp = grpc_stub_trd_data.MarginLevels(
#             margin_lev_req)
#         jsons = json.loads(
#             MessageToJson(resp, including_default_value_fields=True))
#         # print(dir(lev))
#         # print(jsons)
#         checked = False
#         for i in range(0, len(jsons['marginLevels'])):
#             if jsons['marginLevels'][i]['asset'] == asset:
#              assert jsons['marginLevels'][i]['initialMargin'] == initMargin
#                 checked = True
#         assert checked, "Margin levels not found"
#
#     return _CheckMarginLevels


@pytest.fixture(scope="module")
def AssertMarkPrice(grpc_stub_trd_data):
    def _AssertMarkPrice(marketId, new_price):
        request = trd.MarketsDataResponse()
        response = grpc_stub_trd_data.MarketsData(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            # print(jsons)
            checked = False
            for i in range(0, len(jsons["marketsData"])):
                if jsons["marketsData"][i]["market"] == marketId:
                    assert jsons["marketsData"][i]["markPrice"] == str(new_price)
                    checked = True
            assert checked, "Mark Price set to: {}, Expected: {}".format(
                jsons["marketsData"][i]["markPrice"], new_price
            )
        else:
            assert False, "No Mark Price for Market: {}".format(marketId)

    return _AssertMarkPrice


@pytest.fixture(scope="module")
def GetMarkPrice(grpc_stub_trd_data):
    def _GetMarkPrice(marketId):
        start = time.time()
        while time.time() - start < conftest.max_wait:
            request = trd.MarketsDataResponse()
            response = grpc_stub_trd_data.MarketsData(request)
            if response:
                jsons = json.loads(
                    MessageToJson(response, including_default_value_fields=True)
                )
                # print(jsons)
                for i in range(0, len(jsons["marketsData"])):
                    if jsons["marketsData"][i]["market"] == marketId:
                        return jsons["marketsData"][i]["markPrice"]
            time.sleep(1)

        return None

    return _GetMarkPrice


@pytest.fixture(scope="module")
def WaitMarkPriceUpdate(grpc_stub_trd_data):
    def _GetMarkPrice(marketId, markPriceupdt):
        start = time.time()
        while time.time() - start < conftest.max_wait:
            request = trd.MarketsDataResponse()
            response = grpc_stub_trd_data.MarketsData(request)
            if response:
                jsons = json.loads(
                    MessageToJson(response, including_default_value_fields=True)
                )
                # print(jsons)
                for i in range(0, len(jsons["marketsData"])):
                    if jsons["marketsData"][i]["market"] == marketId:
                        if int(jsons["marketsData"][i]["markPrice"]) == markPriceupdt:
                            return True
            time.sleep(1)

        return None

    return _GetMarkPrice


@pytest.fixture(scope="module")
def CheckTradeByOrderId(grpc_stub_trd_data, context):
    def _CheckTradeByOrderId(
        direction=None, orderId=None, buyer=None, seller=None, price=None, size=None
    ):
        request = trd.TradesByOrderRequest(order_id=orderId)
        try:
            response = grpc_stub_trd_data.TradesByOrder(request)
            # print(response)
        except grpc.RpcError as e:
            assert False, str(e)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        # print(jsons)
        if not jsons["trades"]:
            return None
        if direction:
            if direction.lower() == "sell":
                assert jsons["trades"][0]["sellOrder"] == orderId
            elif direction.lower() == "buy":
                assert jsons["trades"][0]["buyOrder"] == orderId
        if buyer:
            assert jsons["trades"][0]["buyer"] == context["walletsPubKeys"][buyer]
        if seller:
            assert jsons["trades"][0]["seller"] == context["walletsPubKeys"][seller]
        if price:
            assert jsons["trades"][0]["price"] == str(price)
        if size:
            assert jsons["trades"][0]["size"] == size
        return True

    return _CheckTradeByOrderId


@pytest.fixture(scope="module")
def TradeStreamCheck(context):
    def _TradeStreamCheck(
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
            assert context["walletsPubKeys"][buyer] == trade.buyer
        if seller:
            assert context["walletsPubKeys"][seller] == trade.seller
        if price:
            assert str(price) == trade.price
        if size:
            assert size == trade.size
        if bmkrFee:
            assert bmkrFee == trade.buyer_fee.maker_fee
        if binfraFee:
            assert binfraFee == trade.buyer_fee.infrastructure_fee
        if bliqFee:
            assert bliqFee == trade.buyer_fee.liquidity_fee
        if smkrFee:
            assert smkrFee == trade.seller_fee.maker_fee
        if sinfraFee:
            assert sinfraFee == trade.seller_fee.infrastructure_fee
        if sliqFee:
            assert sliqFee == trade.seller_fee.liquidity_fee
        return True

    return _TradeStreamCheck


@pytest.fixture(scope="module")
def CheckTrade(TradeStreamCheck):
    def _CheckTrade(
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
        try:
            for t in tstrm:
                trades = t.trades
                for trade in trades:
                    # print("trade is: ", trade)
                    if bOrdId:
                        if trade.buy_order == bOrdId:
                            assert TradeStreamCheck(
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
                        if trade.sell_order == sOrdId:
                            assert TradeStreamCheck(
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
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
                return "Trade not found on the subscription stream"
        return "Trade not found on the subscription stream"

    return _CheckTrade


@pytest.fixture(scope="module")
def CheckFeesForTrade(grpc_stub_trd_data):
    def _CheckFeesForTrade(
        direction=None, orderId=None, buyer=None, seller=None, price=None, size=None
    ):
        """
        Checks for Fees on the Trade.
        """
        request = trd.TradesByOrderRequest(order_id=orderId)
        try:
            response = grpc_stub_trd_data.TradesByOrder(request)
        except grpc.RpcError as e:
            assert False, str(e)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        # print(jsons)
        if not jsons["trades"]:
            return None, "No trades for order"
        if direction:
            if direction.lower() == "sell":
                assert jsons["trades"][0]["sell_order"] == orderId
            elif direction.lower() == "buy":
                assert jsons["trades"][0]["buy_order"] == orderId
        if buyer:
            assert jsons["trades"][0]["buyer"] == context["walletsPubKeys"][buyer]
        if seller:
            assert jsons["trades"][0]["seller"] == context["walletsPubKeys"][seller]
        if price:
            assert jsons["trades"][0]["price"] == str(price)
        if size:
            assert jsons["trades"][0]["size"] == size
        return True

    return _CheckFeesForTrade


@pytest.fixture(scope="module")
def AssertLastTrade(grpc_stub_trd_data):
    def _AssertLastTrade(marketId, price, buyer, seller, size):

        request = trd.LastTradeRequest(market_id=marketId)
        response = grpc_stub_trd_data.LastTrade(request)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        # print(jsons)
        if marketId:
            assert jsons["trade"]["marketId"] == marketId
        if price:
            assert jsons["trade"]["price"] == str(price)
        if buyer:
            if buyer in context["walletsPubKeys"]:
                assert jsons["trade"]["buyer"] == context["walletsPubKeys"][buyer]
            else:
                assert jsons["trade"]["buyer"] == buyer
        if seller:
            if seller in context["walletsPubKeys"]:
                assert jsons["trade"]["seller"] == context["walletsPubKeys"][seller]
            else:
                assert jsons["trade"]["seller"] == seller
        if size:
            assert jsons["trade"]["size"] == size

    return _AssertLastTrade


@pytest.fixture(scope="module")
def CheckTradesForParty(grpc_stub_trd_data):
    def _CheckNetworkTradesForParty(partyId, direction, nettradeType):
        request = trd.TradesByPartyRequest(party_id=context["walletsPubKeys"][partyId])
        response = grpc_stub_trd_data.TradesByParty(request)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        # print(jsons)
        net_ords_cnt = 0
        for i in range(0, len(jsons["trades"])):
            if jsons["trades"][i][direction] == "network":
                net_ords_cnt += 1
                assert (
                    jsons["trades"][i]["type"]
                    == conftest.tradeTypeDict.get(nettradeType)["Name"]
                )
        return net_ords_cnt

    return _CheckNetworkTradesForParty


@pytest.fixture(scope="module")
def CheckPositionsForParty(grpc_stub_trd_data):
    def _CheckPositionsForParty(
        trader,
        openVolume=None,
        unrealisedPNL=None,
        realisedPNL=None,
        averageEntryPrice=None,
    ):
        request = trd.PositionsByPartyRequest(party_id=context["walletsPubKeys"][trader])
        response = grpc_stub_trd_data.PositionsByParty(request)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        # print(jsons)
        if openVolume:
            assert (
                abs(int(jsons["positions"][0]["openVolume"])) == openVolume
            ), "OpenVolume not matching"
        if unrealisedPNL:
            assert (
                abs(int(jsons["positions"][0]["unrealisedPnl"])) == unrealisedPNL
            ), "Unrealised PNL not matching"
        if realisedPNL:
            assert (
                int(jsons["positions"][0]["realisedPnl"]) == realisedPNL
            ), "Realised PNL not matching"
        if averageEntryPrice:
            assert int(jsons["positions"][0]["averageEntryPrice"]) == averageEntryPrice

    return _CheckPositionsForParty


@pytest.fixture(scope="module")
def GetPartyPosition(grpc_stub_trd_data):
    def _GetPartyPosition(trader, posFld):
        request = trd.PositionsByPartyRequest(party_id=context["walletsPubKeys"][trader])
        response = grpc_stub_trd_data.PositionsByParty(request)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        # print(jsons)
        if len(jsons["positions"]) > 0:
            if posFld in jsons["positions"][0]:
                return jsons["positions"][0][posFld]
            else:
                assert False, " {} not found in {}".format(
                    posFld, jsons["positions"][0]
                )
        else:
            assert False, "{} has no positions".format(context["walletsPubKeys"][trader])

    return _GetPartyPosition


@pytest.fixture(scope="module")
def CheckNetworkOrder(grpc_stub_trd, grpc_stub_trd_data):
    def _CheckNetworkOrder(partyId=None, side=None):
        request = trd.OrdersByPartyRequest(party_id=context["walletsPubKeys"][partyId])
        response = grpc_stub_trd_data.OrdersByParty(request)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        net_ords_cnt = 0
        #  print(jsons)
        for i in range(0, len(jsons["orders"])):
            if (
                jsons["orders"][i]["type"]
                == conftest.orderTypeDict.get("Network")["Name"]
            ):
                net_ords_cnt += 1
                assert jsons["orders"][i]["side"] == conftest.sideDict.get(side)["Name"]
                assert (
                    jsons["orders"][i]["status"]
                    == conftest.statusDict.get("Filled")["Name"]
                ), "Network order not Filled"
                assert jsons["orders"][i]["reference"].startswith("distressed")
                assert (
                    jsons["orders"][i]["timeInForce"]
                    == conftest.tifDict.get("FOK")["Name"]
                ), ("Network order" "not set to FOK")
                assert jsons["orders"][i]["remaining"] == "0"
        return net_ords_cnt

    return _CheckNetworkOrder


@pytest.fixture(scope="module")
def GetActiveNetworkOrder(grpc_stub_trd, grpc_stub_trd_data):
    def _GetActiveNetworkOrder():
        request = trd.OrdersByPartyRequest(party_id="network")
        response = grpc_stub_trd_data.OrdersByParty(request)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))

        # print(jsons)
        for i in range(0, len(jsons["orders"])):
            if (
                jsons["orders"][i]["type"]
                == conftest.orderTypeDict.get("Network")["Name"]
            ):
                if (
                    jsons["orders"][i]["status"]
                    == conftest.statusDict.get("Active")["Name"]
                ):
                    return jsons["orders"][i]["id"]
        return None

    return _GetActiveNetworkOrder


@pytest.fixture(scope="module")
def MarketDepthLoop():
    def _MarketDepthLoop(jsons, depth, direction):
        for i in range(len(depth)):
            if jsons[direction]:
                assert jsons[direction][i]["price"] == depth[i].get("price")
                assert jsons[direction][i]["numberOfOrders"] == depth[i].get(
                    "numberOfOrders"
                )
                assert jsons[direction][i]["volume"] == depth[i].get("volume")

    return _MarketDepthLoop


@pytest.fixture(scope="module")
def CheckMarketDepth(grpc_stub_trd_data, MarketDepthLoop):
    def _CheckMarketDepth(marketId, buydepth=None, selldepth=None):
        request = trd.MarketDepthRequest(
            market_id=marketId,
        )
        response = grpc_stub_trd_data.MarketDepth(request)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        if jsons:
            # print(jsons)
            assert jsons["marketId"] == marketId
            if buydepth:
                MarketDepthLoop(jsons, buydepth, "buy")
            else:
                assert jsons["buy"] == []
            if selldepth:
                MarketDepthLoop(jsons, selldepth, "sell")
            else:
                assert jsons["sell"] == []
        else:
            assert False, "Couldn't get MarketDepth for market: %s" % marketId

    return _CheckMarketDepth


@pytest.fixture(scope="module")
def GetStatistics(grpc_stub_trd_data):
    def _GetStatistics():
        response = grpc_stub_trd_data.Statistics(Empty())
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            print(jsons)
            assert jsons == "abc"

    return _GetStatistics


@pytest.fixture(scope="module")
def AssertPositions(grpc_stub_trd_data):
    def _AssertPositions(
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
                assert pos.position.party_id == context["walletsPubKeys"][partyId]
            return True
        return None

    return _AssertPositions


@pytest.fixture(scope="module")
def EndLiqMonAuct(grpc_stub_trd_data, EndAuction):
    def _EndLiqMonAuct(marketId=None, traders=None):
        try:
            time.sleep(2)
            request = trd.MarketDataByIDRequest(market_id=marketId)
            response = grpc_stub_trd_data.MarketDataByID(request)
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
        except grpc.RpcError as e:
            if (
                e.code() == grpc.StatusCode.INTERNAL
                or e.code() == grpc.StatusCode.INVALID_ARGUMENT
            ):
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
        # print(jsons['marketData']['marketTradingMode'])
        if (
            jsons["marketData"]["marketTradingMode"]
            == conftest.tradingModeDict.get("MonitorAuction")["Name"]
        ):
            EndAuction(marketId, traders)
            time.sleep(2)

    return _EndLiqMonAuct


@pytest.fixture(scope="module")
def GetMarketData(grpc_stub_trd_data):
    def _GetMarketData(marketId=None, marketData=None):
        # time.sleep(2)
        try:
            request = trd.MarketDataByIDRequest(market_id=marketId)
            response = grpc_stub_trd_data.MarketDataByID(request)
        except grpc.RpcError as e:
            if (
                e.code() == grpc.StatusCode.INTERNAL
                or e.code() == grpc.StatusCode.INVALID_ARGUMENT
            ):
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
        # print(response)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            if marketData is None:
                return jsons["marketData"]
            if marketData == "marketTradMode":
                return jsons["marketData"]["marketTradingMode"]
            elif marketData == "bestBidPrice":
                return int(jsons["marketData"]["bestBidPrice"])
            elif marketData == "bestOfferPrice":
                return int(jsons["marketData"]["bestOfferPrice"])
            elif marketData == "bestStaticBidPrice":
                return int(jsons["marketData"]["bestStaticBidPrice"])
            elif marketData == "bestStaticOfferPrice":
                return int(jsons["marketData"]["bestStaticOfferPrice"])
            elif marketData == "midPrice":
                return int(jsons["marketData"]["midPrice"])
            elif marketData == "staticMidPrice":
                return int(jsons["marketData"]["staticMidPrice"])
            elif marketData == "openInterest":
                return int(jsons["marketData"]["openInterest"])
            elif marketData == "markPrice":
                return int(jsons["marketData"]["markPrice"])
            elif marketData == "liqProviderParties":
                plist = []
                for prov in jsons["marketData"]["liquidityProviderFeeShare"]:
                    plist.append(prov["party"])
                return plist
            else:
                return jsons
                # assert False, 'Market data: {} does not exist in: {}'.format(
                #     marketData, jsons)
        else:
            assert False, "No response for MarketDataByID"

    return _GetMarketData


@pytest.fixture(scope="module")
def GetOrdersByMarket(grpc_stub_trd_data):
    def _GetOrdersByMarket(marketId):
        request = trd.OrdersByMarketRequest(market_id=marketId)
        response = grpc_stub_trd_data.OrdersByMarket(request)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        if not jsons["orders"]:
            assert False, "Expected orders but got none"
        return jsons

    return _GetOrdersByMarket







@pytest.fixture(scope="module")
def CheckMarketData(grpc_stub_trd_data):
    def _CheckMarketData(
        marketId=None,
        markPrice=None,
        bestBid=None,
        bestOffer=None,
        openInterest=None,
        state=None,
        sstake=None,
        tstake=None,
        mvalproxy=None,
        status=None,
    ):
        # time.sleep(4)
        try:
            request = trd.MarketDataByIDRequest(market_id=marketId)
            response = grpc_stub_trd_data.MarketDataByID(request)

        except Exception as e:
            print(str(e))
            return True
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            if jsons:
                if markPrice:
                    assert jsons["marketData"]["markPrice"] == str(markPrice)
                if bestBid:
                    assert jsons["marketData"]["bestBidPrice"] == str(bestBid)
                if bestOffer:
                    assert jsons["marketData"]["bestOfferPrice"] == str(bestOffer)
                if openInterest:
                    assert jsons["marketData"]["openInterest"] == str(openInterest)
                if state:
                    assert (
                        jsons["marketData"]["marketTradingMode"]
                        == conftest.tradingModeDict.get(state)["Name"]
                    )
                if status:
                    assert (
                        jsons["marketData"]["status"]
                        == conftest.tradingModeDict.get(state)["Name"]
                    )
                if sstake:
                    assert jsons["marketData"]["suppliedStake"] == str(sstake)
                if tstake:
                    assert jsons["marketData"]["targetStake"] == str(tstake)
                if mvalproxy:
                    assert jsons["marketData"]["marketValueProxy"] == str(mvalproxy)

    return _CheckMarketData


@pytest.fixture(scope="module")
def CheckMrktDataStream(grpc_stub_trd_data):
    def _MrktDataStream(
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
                        and event.market_data.market_trading_mode
                        == conftest.tradingModeDict.get(mrktStatus)["Val"]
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
                                int(
                                    (
                                        event.market_data.auction_end
                                        - event.market_data.auction_start
                                    )
                                    / 1000000000
                                )
                                == auctDur
                            )
                        if numchecks == checks:
                            return True
            return False
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
                return None
        return None

    return _MrktDataStream


@pytest.fixture(scope="module")
def MarketDepthStreamCheck():
    def _MarketDepthLoop(actdepth, expdepth):
        if (
            actdepth.price == expdepth["price"]
            and actdepth.number_of_orders == expdepth["numberOfOrders"]
            and actdepth.volume == expdepth["volume"]
        ):
            return True
        return False

    return _MarketDepthLoop


@pytest.fixture(scope="module")
def MarketDepthStream(grpc_stub_trd_data, MarketDepthStreamCheck):
    def _MarketDepth(md_strm, bdepth=None, sdepth=None):
        slist = []
        blist = []
        try:
            for md in md_strm:
                # print(md)
                if hasattr(md.market_depth, "sell") and sdepth:
                    for i in range(len(md.market_depth.sell)):
                        slist.append(
                            MarketDepthStreamCheck(md.market_depth.sell[i], sdepth)
                        )
                if hasattr(md.market_depth, "buy") and bdepth:
                    for i in range(len(md.market_depth.buy)):
                        blist.append(
                            MarketDepthStreamCheck(md.market_depth.buy[i], bdepth)
                        )
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
                if sdepth:
                    assert any(slist) is True
                if bdepth:
                    assert any(bdepth) is True
                return None
        return None

    return _MarketDepth


@pytest.fixture(scope="module")
def GetLiqProvOrders(grpc_stub_trd_data):
    def _GetLiqProvOrders(partyId=None, marketId=None):
        start = time.time()
        while time.time() - start < conftest.max_wait:
            try:
                if partyId in context["walletsPubKeys"]:
                    request = trd.LiquidityProvisionsRequest(
                        market=marketId, party=context["walletsPubKeys"][partyId]
                    )
                else:
                    assert False, "party not found in the list"
            except Exception as e:
                print(str(e))
                return str(e)
            try:
                response = grpc_stub_trd_data.LiquidityProvisions(request)
                jsons = json.loads(
                    MessageToJson(response, including_default_value_fields=True)
                )
                # print(jsons)
                if jsons["liquidityProvisions"]:
                    return jsons
            except grpc.RpcError as e:
                if (
                    e.code() == grpc.StatusCode.INTERNAL
                    or e.code() == grpc.StatusCode.INVALID_ARGUMENT
                ):
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
            time.sleep(2)
        pubKey = context["walletsPubKeys"][partyId]
        assert False, f"No Liq. Prov for: {pubKey} on market: {marketId}"

    return _GetLiqProvOrders


@pytest.fixture(scope="module")
def GetFeeFactorForMarket(grpc_stub_trd_data):
    def _GetFeeFactorForMarket(marketId=None):
        response = grpc_stub_trd_data.Markets(Empty())
        if response:
            # print(response)
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            for i in range(0, len(jsons["markets"])):
                if marketId == jsons["markets"][i]["id"]:
                    # print(jsons['markets'][i])
                    mfee = jsons["markets"][i]["fees"]["factors"]["makerFee"]
                    lfee = jsons["markets"][i]["fees"]["factors"]["liquidityFee"]
                    ifee = jsons["markets"][i]["fees"]["factors"][
                        "infrastructureFee"
                    ]  # noqa E501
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

    return _GetFeeFactorForMarket


@pytest.fixture(scope="module")
def GetAccBalListFromEBus():
    def _FindAccountBalInEBus(
        eventsList=None,
        marketId="!",
        asset=None,
        accType=None,
        owner=None,
    ):
        balList = []
        accEvtsList = [
            x
            for x in eventsList
            if x.type == events.events.BusEventType.BUS_EVENT_TYPE_ACCOUNT
        ]
        if accEvtsList:
            for i in range(0, len(accEvtsList)):
                # print(accEvtsList[i])
                if accEvtsList[i].account.market_id == marketId:
                    if owner:
                        # print(owner)
                        if accEvtsList[i].account.owner != owner:
                            continue
                        # print(asset)
                        # print(conftest.accTypeDict.get(accType))
                        # print(accEvtsList[i].account.type)
                    if (
                        accEvtsList[i].account.asset == asset
                        and accEvtsList[i].account.type
                        == conftest.accTypeDict.get(accType)["Val"]
                    ):
                        balList.append(accEvtsList[i].account.balance)
            if balList:
                return balList
            else:
                return "No events found that match filter"
        else:
            return "No events of type: BUS_EVENT_TYPE_ACCOUNT found"

    return _FindAccountBalInEBus


@pytest.fixture(scope="module")
def GetTxfrBalListFromEBus():
    def _FindTxfrBalInEBus(eventsList=None, reference=None, fromAcct=None, toAcct=None):
        balList = []
        txfrEvtsList = [
            x
            for x in eventsList
            if x.type == conftest.busEventTypeDict.get("Txfer")["Val"]
        ]
        if txfrEvtsList:
            for i in range(0, len(txfrEvtsList)):
                for j in range(len(txfrEvtsList[i].transfer_responses.responses)):
                    for m in range(
                        0,
                        len(txfrEvtsList[i].transfer_responses.responses[j].transfers),
                    ):
                        if (
                            fromAcct is not None
                            and fromAcct
                            in txfrEvtsList[i]
                            .transfer_responses.responses[j]
                            .transfers[m]
                            .from_account
                            or toAcct is not None
                            and toAcct
                            in txfrEvtsList[i]
                            .transfer_responses.responses[j]
                            .transfers[m]
                            .to_account
                        ):
                            balList.append(
                                (
                                    txfrEvtsList[i]
                                    .transfer_responses.responses[j]
                                    .transfers[m]
                                    .reference,
                                    txfrEvtsList[i]
                                    .transfer_responses.responses[j]
                                    .transfers[m]
                                    .amount,
                                )
                            )
            if balList:
                return balList
            else:
                return "No events found that match filter"
        else:
            return "No events of type: " "BUS_EVENT_TYPE_TRANSFER_RESPONSES found"

    return _FindTxfrBalInEBus


@pytest.fixture(scope="module")
def GetOrderslListFromEBus():
    def _FindOrdersInEBus(
        eventsList=None,
        orderId=None,
    ):
        ordList = []
        ordEvtsList = [
            x
            for x in eventsList
            if x.type == conftest.busEventTypeDict.get("Order")["Val"]
        ]
        if ordEvtsList:
            for i in range(len(ordEvtsList)):
                if ordEvtsList[i].order.id == orderId:
                    ordList.append(
                        (
                            {
                                "status": vega_pb2.Order.Status.Name(
                                    ordEvtsList[i].order.status
                                )
                            },
                            {"version": ordEvtsList[i].order.version},
                        )
                    )
        return ordList

    return _FindOrdersInEBus


@pytest.fixture(scope="module")
def GetMDatalListFromEBus():
    def _FindMDataInEBus(
        eventsList=None,
        marketId=None,
        mdList=None,
    ):
        mdDict = {}
        mdEvtsList = [
            x
            for x in eventsList
            if x.type == conftest.busEventTypeDict.get("MarketData")["Val"]
        ]
        if mdEvtsList:
            for i in range(len(mdEvtsList)):
                if mdEvtsList[i].market_data.market == marketId:
                    for j, _ in enumerate(mdList):
                        mdDict[mdList[j]] = getattr(
                            mdEvtsList[i].market_data, mdList[j]
                        )
        return mdDict

    return _FindMDataInEBus


@pytest.fixture(scope="module")
def GetRiskFactorsFromEBus():
    def _FindRFInEBus(eventsList=None, marketId=None):
        rfDict = {}
        mdEvtsList = [
            x
            for x in eventsList
            if x.type == conftest.busEventTypeDict.get("RiskFactor")["Val"]
        ]
        if mdEvtsList:
            for i in range(len(mdEvtsList)):
                if mdEvtsList[i].risk_factor.market == marketId:
                    rfDict["short"] = mdEvtsList[i].risk_factor.short
                    rfDict["long"] = mdEvtsList[i].risk_factor.long
        return rfDict

    return _FindRFInEBus


@pytest.fixture(scope="module")
def EBusCheckAuctionExtension(grpc_stub_trd_data):
    def _EBusAuctionExt(evtstrm=None, marketId=None, reason=None):
        unspec = [conftest.auctionTriggerDict["Unspecified"]["Val"]]
        try:
            for evts in evtstrm:
                subEvents = evts.events
                for event in subEvents:
                    print(event)
                    if hasattr(event.auction, "leave"):
                        continue
                    if event.auction.market_id == marketId:
                        if reason is None:
                            assert (
                                event.auction.extension_trigger not in unspec
                            ), "unspecified trigger auction event"
                        else:
                            trig = conftest.auctionTriggerDict[reason]["Val"]
                            assert event.auction.extension_trigger == trig
            assert False, "no auction extension event"
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
                return "Not received auction end for market: {}".format(marketId)

    return _EBusAuctionExt


@pytest.fixture(scope="module")
def EBusCheckAuctionEnd(grpc_stub_trd_data):
    def _EBusAuction(evtstrm=None, marketId=None):
        try:
            for evts in evtstrm:
                subEvents = evts.events
                for event in subEvents:
                    print(event)
                    if (
                        hasattr(event.auction, "leave")
                        and event.auction.market_id == marketId
                    ):
                        if event.auction.leave:
                            return True
            assert False, "no auction leave event"
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
                return "Not received auction end for market: {}".format(marketId)

    return _EBusAuction


@pytest.fixture(scope="module")
def EBusMarketAccounts(grpc_stub_trd_data):
    def _EBusAccounts(
        evtstrm=None, marketId=None, asset=None, accType=None, balance=None
    ):
        try:
            for evts in evtstrm:
                subEvents = evts.events
                for event in subEvents:
                    # print(event)
                    if (
                        event.account.asset == asset
                        and event.account.market_id == marketId
                        and event.account.type
                        == conftest.accTypeDict.get(accType)["Name"]
                    ):
                        assert event.account.balance == balance
                        return True
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
                return "Balance for account not found on the event bus"

    return _EBusAccounts


@pytest.fixture(scope="module")
def EBusTrades(grpc_stub_trd_data, TradeStreamCheck):
    def _EBusTrades(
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

    return _EBusTrades


@pytest.fixture(scope="module")
def EBusGetAllEvents(grpc_stub_trd_data):
    def _EBusGetAllEvents(evtstrm=None, party=None):
        eventsList = []
        start = time.time()
        while True:
            time.sleep(1)
            elapsed = time.time() - start
            if elapsed > conftest.max_wait:
                break
            LOGGER.debug("%s secs elapsed" % (time.time() - start))
            try:
                events = next(evtstrm)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
                    continue
            for event in events.events:
                LOGGER.debug("Found event %s" % event)
                if party is not None:
                    if party not in MessageToJson(event, including_default_value_fields=True):
                        continue
                LOGGER.debug(event)
                eventsList.append(event)
        return eventsList
    return _EBusGetAllEvents


@pytest.fixture(scope="module")
def EBusGetMatchingEvents(grpc_stub_trd_data):
    def _EBusGetMatchingEvents(evtstrm=None, object=None, values=None, debug=False, towait = None):
        eventsList = []
        start = time.time()
        found_event = False
        if towait is not None:
            wait = towait
        else:
            wait = 60
        while not found_event:
            elapsed = time.time() - start
            if elapsed > wait:
                break
            LOGGER.debug("%s secs elapsed" % (time.time() - start))
            try:
                for events in evtstrm:
                    mismatch = False
                    for event in events.events:
                        try:
                            mtj = MessageToJson(getattr(event, object), including_default_value_fields=True)
                            LOGGER.info("event.id %s %s" % (event.id, json.dumps(mtj)))
                            jevent = json.loads(mtj)
                            mismatch = False
                            # LOGGER.info("Found event %s" % event)
                            if values is not None:
                                for k, v in values.items():
                                    if debug:
                                        LOGGER.info("%s %s %s" % (k, v, jevent[k]))
                                    if str(jevent[k]) != str(v):
                                        LOGGER.info("mismatch event %s with %s" % (str(jevent[k]), str(v)))
                                        mismatch = True
                                        break
                        except AttributeError as err:
                            continue

                        if not mismatch:
                            eventsList.append(event)
                            found_event = True
                            if values is not None:
                                LOGGER.info(f"matched event {event}")
                            break
                    if found_event:
                        break

            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
                    break

        return eventsList
    return _EBusGetMatchingEvents


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def CalcAssertTargetStakeForMarket(
    grpc_stub_trd_data, GetNetworkParams, GetRiskFactorsFromEBus, GetMDatalListFromEBus
):
    """
    Both calculates and/or asserts target stake
    based on the data from the event bus
    """

    async def _CalcTargetStakeForMarket(validate=False, busEvents=None, marketId=None):
        mdList = ["mark_price", "open_interest", "target_stake"]
        mdDict = GetMDatalListFromEBus(
            eventsList=busEvents,
            mdList=mdList,
            marketId=marketId,
        )
        rfdict = GetRiskFactorsFromEBus(eventsList=busEvents, marketId=marketId)
        resp = GetNetworkParams()
        scalFactVal = [
            x["value"]
            for x in resp["networkParameters"]
            if x["key"] == "market.stake.target.scalingFactor"
        ]
        ts = math.ceil(
            max(rfdict.get("short"), rfdict.get("long"))
            * int(scalFactVal[0])
            * int(mdDict.get("mark_price"))
            * mdDict.get("open_interest")
        )
        if validate:
            assert (int(mdDict.get("target_stake"))) == ts, (
                f"Expected target stake: {ts},"
                f" but got: {mdDict.get('target_stake')}"
            )
        return ts

    return _CalcTargetStakeForMarket


@pytest.fixture(scope="module")
def GetTradesForMarket(grpc_stub_trd_data):
    def _GetTradesForMarket(marketId):
        request = trd.TradesByMarketRequest(market_id=marketId)
        response = grpc_stub_trd_data.TradesByMarket(request)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        return jsons["trades"]

    return _GetTradesForMarket


@pytest.fixture(scope="module")
def FindTradeInEventBus(TradeStreamCheck):
    def _FindTradeInEventBus(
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
        tradesList = [
            x
            for x in trdsList
            if x.type == conftest.busEventTypeDict.get("Trade")["Val"]
        ]
        for i in range(0, len(tradesList)):
            if bOrdId:
                if tradesList[i].trade.buy_order == bOrdId:
                    if context["walletsPubKeys"][seller] == tradesList[i].trade.seller:
                        if TradeStreamCheck(
                            tradesList[i].trade,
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
                if tradesList[i].trade.sell_order == sOrdId:
                    if context["walletsPubKeys"][buyer] == tradesList[i].trade.buyer:
                        if TradeStreamCheck(
                            tradesList[i].trade,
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
            print(f"Unable to find trade with order id: {sOrdId}")
        elif bOrdId:
            print(f"Unable to find trade with order id: {bOrdId}")
        print(tradesList)
        return False

    return _FindTradeInEventBus


@pytest.fixture(scope="module")
def GetLPResponseData():
    def _GetLPResponseData(lp):
        assert (
            len(lp["liquidityProvisions"]) > 0
        ), "No Liquidity Provision returned by API"
        sellordIds = [
            y["orderId"] for y in [x for x in lp["liquidityProvisions"][0]["sells"]]
        ]
        buyordIds = [
            y["orderId"] for y in [x for x in lp["liquidityProvisions"][0]["buys"]]
        ]
        return {
            "sells": sellordIds,
            "buys": buyordIds,
            "status": lp["liquidityProvisions"][0]["status"],
        }

    return _GetLPResponseData


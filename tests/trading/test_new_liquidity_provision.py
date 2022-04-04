import time

import pytest
from pprint import pprint
from managers import layer
from modules.acctsMod import accountsMod
from modules.utils import utils
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from settings import busEventTypeDict
from tests import conftest
from modules.govMod import governMod

prep_data = layer.Prep_data()


@pytest.fixture(autouse=True, scope="function")
def setup(context):
    prep_data.traders(
        context, count=1, deposit=True, new_trader_set=True, trader_type="whales"
    )
    prep_data.traders(context, count=5, deposit=True, new_trader_set=True)
    prep_data.market(context, create_new=True)


def build_liquidity_dict(provider, commitment, fee, buy_shape, sell_shape):
    liqProvDict = dict()
    liqProvDict["provider"] = provider
    liqProvDict["commitment"] = commitment
    liqProvDict["fee"] = fee
    liqProvDict["bshape"] = buy_shape
    liqProvDict["shape"] = sell_shape
    return liqProvDict

# @pytest.mark.full
# def test_Deb(
#     context,
# ):
#     market = context["MarketID"]
#
#     expected_buys_pre_provision = [
#         {"numberOfOrders": "1", "price": "900", "volume": "5"},
#         {"numberOfOrders": "1", "price": "899", "volume": "1738"},
#         {"numberOfOrders": "1", "price": "100", "volume": "1"},
#     ]
#
#     expected_sells_pre_provision = [
#         {"numberOfOrders": "1", "price": "1200", "volume": "5"},
#         {"numberOfOrders": "1", "price": "1201", "volume": "1301"},
#         {"numberOfOrders": "1", "price": "100000", "volume": "1"},
#     ]
#
#     mdepth = marketsTrading.GetMarketDepth(marketId=market)
#     print("DEPTH is:")
#     pprint(mdepth)
#
#     lp = marketsTrading.GetLiqProvOrders(context,  marketId=market)
#     lpdict = marketsTrading.GetLPResponseData(lp)
#     print("LP are")
#     pprint(lp)
#     print("LP dict is")
#     pprint(lpdict)
#     market_orders = marketsTrading.GetOrdersByMarket(market).get("orders")
#     print("Market orders are")
#     pprint(market_orders)
#
#     marketsTrading.CheckMarketDepth(
#         marketId=market,
#         buydepth=expected_buys_pre_provision,
#         selldepth=expected_sells_pre_provision,
#     )


@pytest.mark.full
@pytest.mark.lpt
def test_NewLargeShapesProportions(
    context,
):
    """
    Provides Liquidity Provision with large shapes and proportions.
    LP Submission is accepted.
    A liquidity provisioning order must specify orders for both sides of the book (0038-OLIQ-002)
    """
    # Setup trader
    ruser = prep_data.traders(
        context, deposit=True, update_balance=True, trader_type="unique"
    )[0]
    pub_key = context["pubkeys"][ruser]

    market = context["MarketID"]

    orders = ordersMod.GetOrdersByParty(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]
    assert len(market_orders) == 8

    buy_shape = [
        [7, "bestBidPrice", 5],
        [7, "midPrice", 3],
    ]
    sell_shape = [
        [3, "bestOfferPrice", 5],
        [13, "midPrice", 7],
    ]

    result = ordersMod.ProvideLiquidity(
        context,
        marketId=market,
        trader=ruser,
        commitment=200000,
        fee="0.2",
        buyshape=buy_shape,
        sellshape=sell_shape,
    )

    assert result.get("txHash") != ""

    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        market, trader=pub_key, only_first=False, expected_events=4
    )

    assert len(lp_ob_orders) == 4
    assert (
        lp_ob_orders[0].get("price") == "895"
        and lp_ob_orders[0].get("side") == "SIDE_BUY"
    )
    assert (
        lp_ob_orders[1].get("price") == "1047"
        and lp_ob_orders[1].get("side") == "SIDE_BUY"
    )
    assert (
        lp_ob_orders[2].get("price") == "1205"
        and lp_ob_orders[2].get("side") == "SIDE_SELL"
    )
    assert (
        lp_ob_orders[3].get("price") == "1057"
        and lp_ob_orders[3].get("side") == "SIDE_SELL"
    )

    marketsTrading.CheckMarketData(marketId=market, state="Continuous")

    lp = marketsTrading.GetLiqProvOrders(context, partyId=ruser, marketId=market)
    lpdict = marketsTrading.GetLPResponseData(lp)
    while lp_ob_orders[3].get("id") not in lpdict.get("sells"):
        lp = marketsTrading.GetLiqProvOrders(context, partyId=ruser, marketId=market)
        lpdict = marketsTrading.GetLPResponseData(lp)

    orders = ordersMod.GetOrdersByParty(pub_key)["orders"]
    assert len(orders) == 4

    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]
    assert len(market_orders) == 12


@pytest.mark.full
@pytest.mark.lpt
def test_RepriceLPOrders(
    context,
):
    """
    Liquidity orders are repriced when reference price changes.
    All orders created by an LP commitment must be pegged orders (0038-OLIQ-003)
    """
    # Setup trader
    ruser = prep_data.traders(
        context, deposit=True, update_balance=True, trader_type="unique"
    )[0]
    pub_key = context["pubkeys"][ruser]

    market = context["MarketID"]
    traders = context["traders"]

    orders = ordersMod.GetOrdersByParty(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]

    assert len(market_orders) == 8

    buy_shape, sell_shape = [[2, "bestBidPrice", 5], [2, "midPrice", 5]], [
        [13, "bestOfferPrice", 5],
        [13, "midPrice", 5],
    ]
    result = ordersMod.ProvideLiquidity(
        context,
        marketId=market,
        trader=ruser,
        commitment=200000,
        fee="0.2",
        buyshape=buy_shape,
        sellshape=sell_shape,
    )
    assert result.get("txHash") != ""

    time.sleep(4)
    marketsTrading.CheckMarketData(marketId=market, state="Continuous")

    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]

    assert len(market_orders) == 12

    orders = ordersMod.GetOrdersByParty(pub_key)["orders"]

    assert len(orders) == 4

    # Now submit a limit order on each side
    order_profile_dict = [
        {
            "market": market,
            "size": 200,
            "price": 1400,
            "side": "Sell",
            "trader": traders[0],
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 200,
            "price": 1300,
            "side": "Buy",
            "trader": traders[1],
            "tforce": "GTC",
        },
    ]
    prep_data.pool_limit_orders(order_profile_dict)

    # Fetch and display LP orders and LP response
    lp = marketsTrading.GetLiqProvOrders(context, partyId=ruser, marketId=market)

    lpdict = marketsTrading.GetLPResponseData(lp)

    assert len(lpdict.get("buys")) == 2
    assert len(lpdict.get("sells")) == 2
    time.sleep(2)

    # Fetch and verify orders
    order = ordersMod.Get_Order_ById(lpdict.get("sells")[0])
    ordersMod.Verify_Order(
        context,
        order,
        marketId=market,
        partyId=ruser,
        price="1405",
        tif="GTC",
        status="Active",
        side="Sell",
        kind="Limit",
    )
    time.sleep(2)

    order = ordersMod.Get_Order_ById(lpdict.get("sells")[1])
    ordersMod.Verify_Order(
        context,
        order,
        marketId=market,
        partyId=ruser,
        price="1155",
        tif="GTC",
        status="Active",
        side="Sell",
        kind="Limit",
    )

    order = ordersMod.Get_Order_ById(lpdict.get("buys")[0])
    ordersMod.Verify_Order(
        context,
        order,
        marketId=market,
        partyId=ruser,
        price="895",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )

    order = ordersMod.Get_Order_ById(lpdict.get("buys")[1])
    ordersMod.Verify_Order(
        context,
        order,
        marketId=market,
        partyId=ruser,
        price="1145",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )


#@pytest.mark.skip("Failing test: https://github.com/vegaprotocol/system-tests/issues/665")
@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.lpt
def test_TradeLPOrder(
    context,
):
    """
    LP orders are traded during Cont. trading with the Market orders and LP orders are refreshed.
    Filled orders are replaced immediately to confirm to the LP commitment shapes (0038-OLIQ-004)
    """

    market = context["MarketID"]

    # Setup trader
    ruser = prep_data.traders(
        context, deposit=True, update_balance=True, trader_type="unique"
    )[0]
    pub_key = context["pubkeys"][ruser]

    traders = context["traders"]

    expected_buys_pre_provision = [
        {"numberOfOrders": "1", "price": "900", "volume": "5"},
        {"numberOfOrders": "1", "price": "899", "volume": "1738"},
        {"numberOfOrders": "1", "price": "100", "volume": "1"},
    ]

    expected_sells_pre_provision = [
        {"numberOfOrders": "1", "price": "1200", "volume": "5"},
        {"numberOfOrders": "1", "price": "1201", "volume": "1301"},
        {"numberOfOrders": "1", "price": "100000", "volume": "1"},
    ]

    #mdepth = marketsTrading.GetMarketDepth(marketId=market)
    #print("DEPTH is:")
    #pprint(mdepth)

    #lp = marketsTrading.GetLiqProvOrders(context, marketId=market)
    #lpdict = marketsTrading.GetLPResponseData(lp)
    #print("LP are")
    #pprint(lp)
    #print("LP dict is")
    #pprint(lpdict)
    #market_orders = marketsTrading.GetOrdersByMarket(market).get("orders")
    #print("Market orders are")
    #pprint(market_orders)

    marketsTrading.CheckMarketDepth(
        marketId=market,
        buydepth=expected_buys_pre_provision,
        selldepth=expected_sells_pre_provision,
    )

    # Get initial LP orders and check ruser does not have LP orders
    lp = marketsTrading.GetLiqProvOrders(context, marketId=market)
    assert len(lp.get("liquidityProvisions")[0].get("buys")) == 1
    assert len(lp.get("liquidityProvisions")[0].get("sells")) == 1
    lpdict_init = marketsTrading.GetLPResponseData(lp)

    assert "" not in lpdict_init.get("sells")
    assert "" not in lpdict_init.get("buys")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict_init.get("status")

    orders = ordersMod.GetOrdersByParty(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]

    assert len(market_orders) == 8

    expected_buys_pre_provision = [
        {"numberOfOrders": "1", "price": "900", "volume": "5"},
        {"numberOfOrders": "1", "price": "899", "volume": "1738"},
        {"numberOfOrders": "1", "price": "100", "volume": "1"},
    ]

    expected_sells_pre_provision = [
        {"numberOfOrders": "1", "price": "1200", "volume": "5"},
        {"numberOfOrders": "1", "price": "1201", "volume": "1301"},
        {"numberOfOrders": "1", "price": "100000", "volume": "1"},
    ]

    marketsTrading.CheckMarketDepth(
        marketId=market,
        buydepth=expected_buys_pre_provision,
        selldepth=expected_sells_pre_provision,
    )

    buy_shape, sell_shape = [[2, "bestBidPrice", 2]], [[13, "bestOfferPrice", 2]]
    result = ordersMod.ProvideLiquidity(
        context,
        marketId=market,
        trader=ruser,
        commitment=37000,
        fee="0.2",
        buyshape=buy_shape,
        sellshape=sell_shape,
    )
    # assert result hash is correct
    assert result.get("txHash") != ""
    time.sleep(5)

    expected_buys_post_provision = [
        {"numberOfOrders": "1", "price": "900", "volume": "5"},
        {"numberOfOrders": "1", "price": "899", "volume": "1738"},
        {"numberOfOrders": "1", "price": "898", "volume": "17"},
        {"numberOfOrders": "1", "price": "100", "volume": "1"},
    ]

    expected_sells_post_provision = [
        {"numberOfOrders": "1", "price": "1200", "volume": "5"},
        {"numberOfOrders": "1", "price": "1201", "volume": "1301"},
        {"numberOfOrders": "1", "price": "1202", "volume": "13"},
        {"numberOfOrders": "1", "price": "100000", "volume": "1"},
    ]

    marketsTrading.CheckMarketDepth(
        marketId=market,
        buydepth=expected_buys_post_provision,
        selldepth=expected_sells_post_provision,
    )

    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]

    assert len(market_orders) == 10

    marketsTrading.CheckMarketData(marketId=market, state="Continuous")
    # Get post LP-provision orders and check it went through
    lp = marketsTrading.GetLiqProvOrders(context, marketId=market)

    assert len(lp.get("liquidityProvisions")) == 2

    # Fetch LP response data and test for sell/buy orders
    lp = marketsTrading.GetLiqProvOrders(context, partyId=ruser, marketId=market)
    lpdict_post = marketsTrading.GetLPResponseData(lp)

    assert "" not in lpdict_post.get("sells")
    assert "" not in lpdict_post.get("buys")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict_post.get("status")

    market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    assert len(market_trades) == 1

    # Submit market order
    ord_ref, ord_id = ordersMod.market_order_submit(
        context, market=market, size=13, side="Sell", trader=traders[2], tforce="FOK"
    )
    time.sleep(8)

    mdepth = marketsTrading.GetMarketDepth(marketId=market)
    print("DEPTH after market order is:")
    pprint(mdepth)

    expected_buys_post_trade = [
        {"numberOfOrders": "1", "price": "100", "volume": "1"},
        {"numberOfOrders": "1", "price": "99", "volume": "15778"},
        {"numberOfOrders": "1", "price": "98", "volume": "152"},
    ]

    expected_sells_post_trade = [
        {"numberOfOrders": "1", "price": "1200", "volume": "5"},
        {"numberOfOrders": "1", "price": "1201", "volume": "1301"},
        {"numberOfOrders": "1", "price": "1202", "volume": "13"},
        {"numberOfOrders": "1", "price": "100000", "volume": "1"},
    ]

    marketsTrading.CheckMarketDepth(
        marketId=market,
        buydepth=expected_buys_post_trade,
        selldepth=expected_sells_post_trade,
    )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    assert len(market_trades) == 3

    test_trade = next(
        (t for t in market_trades if t["sellOrder"] == order_data["id"]), None
    )
    assert test_trade["price"] == "899"
    assert test_trade["size"] == "5"

    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]
    assert len(market_orders) == 11

    # Submit limit order on each side
    order_profile_dict = [
        {
            "market": market,
            "size": 1,
            "price": 1060,
            "side": "Sell",
            "trader": traders[1],
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 1,
            "price": 1050,
            "side": "Sell",
            "trader": traders[0],
            "tforce": "GTC",
        },
    ]
    prep_data.pool_limit_orders(order_profile_dict)

    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]
    assert len(market_orders) == 13
    # Check account balance
    assert (
        accountsMod.GetPartyAccountBal(
            context, ruser, "Bond", context["AssetID"], marketId=market
        )
        == 37000
    )

    # Fetch liquidity provision orders and test they exist and are active
    lp = marketsTrading.GetLiqProvOrders(context, partyId=ruser, marketId=market)
    assert len(lp.get("liquidityProvisions")[0].get("buys")) == 1
    assert len(lp.get("liquidityProvisions")[0].get("sells")) == 1

    lpdict = marketsTrading.GetLPResponseData(lp)

    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert len(lpdict.get("buys")) == 1
    assert len(lpdict.get("sells")) == 1
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")


#@pytest.mark.skip("Failing test: https://github.com/vegaprotocol/system-tests/issues/665")
@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.lpt
def test_CheckLPOrdersEffectOnOrderbook(
    context,
):
    """
    Order from liquidity provision and from normal order submission
    are correctly cumulated in order book's total size (0034-PROB-001)
    """
    market = context["MarketID"]

    order_profile_dict = [
        {
            "market": market,
            "size": 2,
            "price": 1000,
            "side": "Buy",
            "trader": context["traders"][0],
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 3,
            "price": 795,
            "side": "Buy",
            "trader": context["traders"][0],
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 4,
            "price": 1300,
            "side": "Sell",
            "trader": context["traders"][1],
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 2,
            "price": 1100,
            "side": "Sell",
            "trader": context["traders"][1],
            "tforce": "GTC",
        },
    ]
    prep_data.pool_limit_orders(order_profile_dict)

    buy_depth = [
        {"numberOfOrders": "1", "price": "1000", "volume": "2"},
        {"numberOfOrders": "1", "price": "999", "volume": "1564"},
        {"numberOfOrders": "1", "price": "900", "volume": "5"},
        {"numberOfOrders": "1", "price": "795", "volume": "3"},
        {"numberOfOrders": "1", "price": "100", "volume": "1"},
    ]

    sell_depth = [
        {"numberOfOrders": "1", "price": "1100", "volume": "2"},
        {"numberOfOrders": "1", "price": "1101", "volume": "1419"},
        {"numberOfOrders": "1", "price": "1200", "volume": "5"},
        {"numberOfOrders": "1", "price": "1300", "volume": "4"},
        {"numberOfOrders": "1", "price": "100000", "volume": "1"},
    ]

    marketsTrading.CheckMarketDepth(
        marketId=market, buydepth=buy_depth, selldepth=sell_depth
    )


#@pytest.mark.skip("Failing test: https://github.com/vegaprotocol/system-tests/issues/665")
@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.lpt
def test_CeaseLPBellowTargetStake(
    context,
):
    """
    Party tries to stops providing LP, but the request is Rejected as it is below the target stake threshold.
    If amending a commitment size would reduce the market's supplied liquidity below the target stake,
    the amendment will be rejected (see 0035 Liquidity Monitoring) (0038-OLIQ-005)
    """
    # Setup trader
    market = context["MarketID"]

    # Get initial LP orders and check ruser does not have LP orders
    stakeholder_type = (
        "valid_proposer",
        2,
        int(governMod.token_threshold(type="market")),
    )
    available_stakeholders = prep_data.stakeholders(
        context, stakeholder_type, force_new=False
    )

    ordersMod.cancel_traders_orders(context, [available_stakeholders[0][0]])
    time.sleep(3)

    buy_depth = [
        {"numberOfOrders": "1", "price": "900", "volume": "5"},
        {"numberOfOrders": "1", "price": "899", "volume": "1738"},
        {"numberOfOrders": "1", "price": "100", "volume": "1"},
    ]

    sell_depth = [
        {"numberOfOrders": "1", "price": "1200", "volume": "5"},
        {"numberOfOrders": "1", "price": "1201", "volume": "1301"},
        {"numberOfOrders": "1", "price": "100000", "volume": "1"},
    ]

    marketsTrading.CheckMarketDepth(
        marketId=market, buydepth=buy_depth, selldepth=sell_depth
    )

    buy_shape = [[2, "bestBidPrice", 5], [2, "midPrice", 5]]
    sell_shape = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]

    result = ordersMod.AmendLiquidity(
        context,
        marketId=market,
        fee=0.02,
        trader=available_stakeholders[0][0],
        commitment=2600,
        buyshape=buy_shape,
        sellshape=sell_shape,
    )
    assert result.get("txHash") != ""

    time.sleep(3)

    buy_depth = [
        {"numberOfOrders": "1", "price": "1045", "volume": "1"},
        {"numberOfOrders": "1", "price": "900", "volume": "5"},
        {"numberOfOrders": "1", "price": "895", "volume": "1"},
        {"numberOfOrders": "1", "price": "100", "volume": "1"},
    ]

    sell_depth = [
        {"numberOfOrders": "1", "price": "1055", "volume": "1"},
        {"numberOfOrders": "1", "price": "1200", "volume": "5"},
        {"numberOfOrders": "1", "price": "1205", "volume": "1"},
        {"numberOfOrders": "1", "price": "100000", "volume": "1"},
    ]

    marketsTrading.CheckMarketDepth(
        marketId=market, buydepth=buy_depth, selldepth=sell_depth
    )

    buy_shape = [[3, "bestBidPrice", 6], [3, "midPrice", 6]]
    sell_shape = [[12, "bestOfferPrice", 6], [14, "midPrice", 6]]

    result = ordersMod.AmendLiquidity(
        context,
        marketId=market,
        fee=0.02,
        trader=available_stakeholders[0][0],
        commitment=1600,
        buyshape=buy_shape,
        sellshape=sell_shape,
    )
    assert result.get("txHash") != ""
    time.sleep(3)

    buy_depth = [
        {"numberOfOrders": "1", "price": "1044", "volume": "1"},
        {"numberOfOrders": "1", "price": "900", "volume": "5"},
        {"numberOfOrders": "1", "price": "894", "volume": "1"},
        {"numberOfOrders": "1", "price": "100", "volume": "1"},
    ]

    sell_depth = [
        {"numberOfOrders": "1", "price": "1056", "volume": "1"},
        {"numberOfOrders": "1", "price": "1200", "volume": "5"},
        {"numberOfOrders": "1", "price": "1206", "volume": "1"},
        {"numberOfOrders": "1", "price": "100000", "volume": "1"},
    ]

    marketsTrading.CheckMarketDepth(
        marketId=market, buydepth=buy_depth, selldepth=sell_depth
    )

    result = ordersMod.AmendLiquidity(
        context,
        marketId=market,
        fee=0.02,
        trader=available_stakeholders[0][0],
        commitment=1348,
        buyshape=buy_shape,
        sellshape=sell_shape,
    )
    assert result.get("txHash") != ""

    time.sleep(3)

    marketsTrading.CheckMarketDepth(
        marketId=market, buydepth=buy_depth, selldepth=sell_depth
    )


# TODO:
# LP pegged volume is pushed inside price monitoring bounds(0034-PROB-002);

# LP pegged volume is pushed by Price Monitoring lower bound(0034-PROB-003);

# LP Volume being pushed by limit of Probability of Trading (capped at 1e-8)(0034-PROB-004).

# Probability of trading decreases away from the mid-price

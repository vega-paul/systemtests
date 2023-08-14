import logging

import pytest
from modules.acctsMod import accountsMod
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from tests import conftest
from modules.govMod import governMod
from modules.utils import utils
import settings


@pytest.fixture(autouse=True)
def setup(context):
    governMod.param_change(
        context,
        keyChange="market.liquidity.maximumLiquidityFeeFactorLevel",
        valChange="0.3",
    )
    marketsTrading.traders(context, count=5, deposit=True, new_trader_set=True)
    governMod.market(context, create_new=True, prefix="market_test_liquidity_provision")
    settings.context = context
    yield
    governMod.param_change(
        context,
        keyChange="market.liquidity.maximumLiquidityFeeFactorLevel",
        valChange="0.3",
    )


@pytest.mark.liquidity
@pytest.mark.full
def test_NewLargeShapesProportions(context, proposer):
    """
    Provides Liquidity Provision with large shapes and proportions.
    LP Submission is accepted.
    0038-OLIQ-003: A liquidity provisioning order must specify orders for both sides of the book () - Deprecated
    0038-OLIQ-012: In addition adjust market price range and see offsets are being adjusted accordingly - Deprecated
    0038-OLIQ-013: In addition adjust market price range and see offsets are being adjusted accordingly - Deprecated
    0044-LIME-001: Through the API, I can list all active liquidity providers for a market

    """
    # Setup trader
    ruser = marketsTrading.traders(
        context, deposit=True, update_balance=True, new_trader_set=True, trader_type="unique"
    )[0]
    pub_key = context["pubkeys"][ruser]

    market = context["market_test_liquidity_provision"]

    orders = ordersMod.orders_by_party(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    ordersMod.WaitForOrdersCount(market, 8)

    # buy_shape = [
    #    [7, "bestBidPrice", 5],
    #    [7, "midPrice", 3],
    # ]
    # sell_shape = [
    #    [3, "bestOfferPrice", 5],
    #    [13, "midPrice", 7],
    # ]

    liq_prov = LiquidityProvider(
        market_id=market,
        trader=ruser,
        commit_amount=200000,
        fee=0.2,
        ref="rejected_due_to_fee",
    )

    # result = liq_prov.ProvideLiquidity(
    #    context,
    #    marketId=market,
    #    trader=ruser,
    #    commitment=200000,
    #    fee="0.2",
    #    buyshape=buy_shape,
    #    sellshape=sell_shape,
    #    ref="rejected_due_to_fee",
    # )

    # assert result.get("txHash") != ""

    liq_prov.new_provision()

    order_profile_dict = [
        {
            "market": market,
            "size": 7,
            "price": 3,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 7,
            "price": 5,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 3,
            "price": 5,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 13,
            "price": 7,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
    ]

    liquidity_provision_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    orders_from_api = ordersMod.GetOrdersByParty(pubkey=context["pubkeys"][ruser])

    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        market, trader=pub_key, only_first=False, expected_events=4, status="STATUS_ACTIVE"
    )

    assert len(lp_ob_orders) == 4
    assert lp_ob_orders[0].get("price") == str(add_mprec("895")) and lp_ob_orders[0].get("side") == "SIDE_BUY"
    assert lp_ob_orders[1].get("price") == str(add_mprec("1047")) and lp_ob_orders[1].get("side") == "SIDE_BUY"
    assert lp_ob_orders[2].get("price") == str(add_mprec("1205")) and lp_ob_orders[2].get("side") == "SIDE_SELL"
    assert lp_ob_orders[3].get("price") == str(add_mprec("1057")) and lp_ob_orders[3].get("side") == "SIDE_SELL"

    lp_order_ids = [lp_ob_orders[i].get("id") for i in range(4)]

    marketsTrading.CheckMarketData(marketId=market, state="Continuous")
    lp = liq_prov.get_lp_orders_by_market()
    lpdict = marketsTrading.GetLPResponseData(lp)
    while lp_ob_orders[3].get("id") not in lpdict.get("sells"):
        lp = liq_prov.get_lp_orders_by_market()
        lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.WaitForOrdersCountByParty(pub_key, 4)
    ordersMod.WaitForOrdersCount(market, 12)

    """
    Through the API, I can list all active liquidity providers for a market (0044-LIME-001)
    """
    all_lp_for_market = liq_prov.get_lp_orders_by_market()

    assert (
        len([node.get("node").get("partyId") for node in all_lp_for_market.get("liquidityProvisions").get("edges")]) > 0
    )

    """
    Coverage for 0038-OLIQ-012 and 0038-OLIQ-013 - change the price range and see price adjustments to range
    """

    # decrease the price range from 1 -> 0.1

    _update = governMod.UpdateMarket(context, marketId=market, proposer=proposer, lp_price_range="0.1")
    _update.propose(proposer)

    # Now submit a limit order on each side to get the LP orders repriced
    traders = context["traders"]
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
    utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("1400", market)), "SIDE_SELL")

    # the mid price is 1352 (1347/1357) so the price range is 1216/1492 (0.9*1050, 1.1*1050)
    # as the lp price is pegged outside this range we expect it to be pegged at the min/max
    orders = marketsTrading.GetOrdersByMarket(marketId=market)
    lp_ob_orders = []
    for id in lp_order_ids:
        for order in orders:
            if order["id"] == id:
                lp_ob_orders.append(order)
                break

    assert len(lp_ob_orders) == 4
    # pegged to the best bid with offset 5 but adjusted to be within the range
    assert lp_ob_orders[0].get("price") == str(add_mprec("1295")) and lp_ob_orders[0].get("side") == "SIDE_BUY"
    # pegged to mid - within the price range, no adjustment
    assert lp_ob_orders[1].get("price") == str(add_mprec("1347")) and lp_ob_orders[1].get("side") == "SIDE_BUY"
    # pegged to the best offer with offset 5 but adjusted to be within the range
    assert lp_ob_orders[2].get("price") == str(add_mprec("1405")) and lp_ob_orders[2].get("side") == "SIDE_SELL"
    # pegged to mid - within the price range, no adjustment
    assert lp_ob_orders[3].get("price") == str(add_mprec("1357")) and lp_ob_orders[3].get("side") == "SIDE_SELL"

    # increase the price range from 0.1 -> 0.9
    _update = governMod.UpdateMarket(context, marketId=market, proposer=proposer, lp_price_range="0.9")
    _update.propose(proposer)

    # Now submit a limit order on each side
    order_profile_dict = [
        {
            "market": market,
            "size": 300,
            "price": 1405,
            "side": "Sell",
            "trader": traders[0],
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 300,
            "price": 1305,
            "side": "Buy",
            "trader": traders[1],
            "tforce": "GTC",
        },
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("1405", market)), "SIDE_SELL")

    # the mid price is 1052 (1047/1057) - as the lp price is pegged inside this range we expect it to be pegged at its level
    orders = marketsTrading.GetOrdersByMarket(marketId=market)
    lp_ob_orders = []
    for id in lp_order_ids:
        for order in orders:
            if order["id"] == id:
                lp_ob_orders.append(order)
                break

    assert len(lp_ob_orders) == 4
    # pegged to the best bid with offset 5 no adjustment
    assert lp_ob_orders[0].get("price") == str(add_mprec("1300")) and lp_ob_orders[0].get("side") == "SIDE_BUY"
    # pegged to mid - within the price range, no adjustment
    assert lp_ob_orders[1].get("price") == str(add_mprec("1349.5")) and lp_ob_orders[1].get("side") == "SIDE_BUY"
    # pegged to the best offer with offset 5 no adjustment
    assert lp_ob_orders[2].get("price") == str(add_mprec("1405")) and lp_ob_orders[2].get("side") == "SIDE_SELL"
    # pegged to mid - within the price range, no adjustment
    assert lp_ob_orders[3].get("price") == str(add_mprec("1359.5")) and lp_ob_orders[3].get("side") == "SIDE_SELL"


def add_mprec(amount, market=None, ovr=None):
    market = settings.context["market_test_liquidity_provision"] if market is None else market
    return marketsTrading.apply_market_precision(market=market, price=amount, market_precision=ovr)


def add_pprec(size, market=None):
    market = settings.context["market_test_liquidity_provision"] if market is None else market
    return marketsTrading.apply_position_precision(market=market, size=size)


def depth_prec(depth, market):
    result = []
    for entry in depth:
        if "price" in entry:
            entry["price"] = str(add_mprec(entry["price"], market))
        if "volume" in entry:
            entry["volume"] = str(add_pprec(entry["volume"]))
        result.append(entry)
    return result


@pytest.mark.liquidity
@pytest.mark.full
def test_RepriceLPOrders(
    context,
):
    """
    Liquidity orders are repriced when reference price changes. #
    0038-OLIQ-004: All orders created by an LP commitment must be pegged orders
    0013-ACCT-023: A bond account holds collateral to maintain collateral for Liquidity Providers.
    0013-ACCT-018: Each party that has placed a Liquidity Provision order will have one bond account per
    market they have provided liquidity to
    --- when submitted orders with different prices, changes teh reference price ---
    """
    # Setup trader
    ruser = marketsTrading.traders(
        context, deposit=True, update_balance=True, trader_type="unique", new_trader_set=True
    )[0]
    pub_key = context["pubkeys"][ruser]

    market = context["market_test_liquidity_provision"]
    traders = context["traders"]

    orders = ordersMod.orders_by_party(pub_key)["orders"]
    assert len(orders) == 0

    # Retrieve and check that NO Bond account exists for the party
    trader_bond_accounts = accountsMod.get_api_accounts(party_id=pub_key, type="Bond", asset=context["AssetID"])[
        "accounts"
    ]
    assert (
        len(trader_bond_accounts) == 0
    ), f"Expected 0 account for party, received {len(trader_bond_accounts)} accounts"

    # Check that market only has one order before submitting LP
    ordersMod.WaitForOrdersCount(market, 8)

    # buy_shape, sell_shape = [[2, "bestBidPrice", 5], [2, "midPrice", 5]], [
    #    [13, "bestOfferPrice", 5],
    #    [13, "midPrice", 5],
    # ]
    liq_prov = LiquidityProvider(
        market_id=market,
        trader=ruser,
        commit_amount=200000,
        fee=0.2,
        ref=utils.stringRand(10),
    )
    # result = liq_prov.ProvideLiquidity(
    #    context,
    #    marketId=market,
    #    trader=ruser,
    #    commitment=200000,
    #    fee="0.2",
    #    buyshape=buy_shape,
    #    sellshape=sell_shape,
    #    ref=utils.stringRand(10),
    # )
    # assert result.get("txHash") != ""

    liq_prov.new_provision()

    order_profile_dict = [
        {
            "market": market,
            "size": 2,
            "price": 5,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 2,
            "price": 5,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 13,
            "price": 5,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 13,
            "price": 5,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
    ]

    liquidity_provision_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    orders_from_api = ordersMod.GetOrdersByParty(pubkey=context["pubkeys"][ruser])

    marketsTrading.CheckMarketData(marketId=market, state="Continuous", wait=3)

    ordersMod.WaitForOrdersCount(market, 12)

    ordersMod.WaitForOrdersCountByParty(pub_key, 4)

    # Retrieve and check that one Bond account is created for the party / asset / market combination
    trader_bond_accounts = accountsMod.get_api_accounts(party_id=pub_key, type="Bond", asset=context["AssetID"])[
        "accounts"
    ]
    assert (
        len(trader_bond_accounts) == 1
    ), f"Expected 1 account for party, received {len(trader_bond_accounts)} accounts"
    assert trader_bond_accounts[0]["owner"] == pub_key
    assert trader_bond_accounts[0]["marketId"] == market
    assert trader_bond_accounts[0]["type"] == "ACCOUNT_TYPE_BOND"

    # Retrieve the Bond account balance and assert the value
    bond_balance_after_lp_orders = int(accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"]) or 0)
    assert bond_balance_after_lp_orders > 0, f"Expected Bond account balance > 0 , found {bond_balance_after_lp_orders}"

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
    utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    # Fetch and display LP orders and LP response
    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("1405", market)), "SIDE_SELL")

    lp = liq_prov.get_lp_orders_by_market()
    lpdict = marketsTrading.GetLPResponseData(lp)

    assert len(lpdict.get("buys")) == 2
    assert len(lpdict.get("sells")) == 2

    # Fetch and verify orders
    order = ordersMod.get_order_by_id(lpdict.get("sells")[0], all=True)
    latest_order = ordersMod.get_latest_order_by_id(order["id"])["order"]
    ordersMod.Verify_Order(
        context,
        latest_order,
        marketId=market,
        partyId=ruser,
        price="1405",
        tif="GTC",
        status="Active",
        side="Sell",
        kind="Limit",
    )

    order = ordersMod.get_order_by_id(lpdict.get("sells")[1])
    latest_order = ordersMod.get_latest_order_by_id(order["id"])["order"]
    ordersMod.Verify_Order(
        context,
        latest_order,
        marketId=market,
        partyId=ruser,
        price="1355",
        tif="GTC",
        status="Active",
        side="Sell",
        kind="Limit",
    )

    order = ordersMod.get_order_by_id(lpdict.get("buys")[0])
    ordersMod.Verify_Order(
        context,
        order,
        marketId=market,
        partyId=ruser,
        price="1295",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )

    order = ordersMod.get_order_by_id(lpdict.get("buys")[1])
    ordersMod.Verify_Order(
        context,
        order,
        marketId=market,
        partyId=ruser,
        price="1345",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )


@pytest.mark.skip(reason="this is failing in the overnigh run at line 385. to be investigated later")
@pytest.mark.liquidity
@pytest.mark.full
def test_TradeLPOrder(
    context,
):
    """
    LP orders are traded during Cont. trading with the Market orders and LP orders are refreshed.
    0038-OLIQ-005: Filled orders are replaced immediately to confirm to the LP commitment shapes
    --- reviewing behaviour --
    """

    market = context["market_test_liquidity_provision"]

    # Setup trader
    ruser = marketsTrading.traders(
        context, deposit=True, update_balance=True, new_trader_set=True, trader_type="unique"
    )[0]
    pub_key = context["pubkeys"][ruser]

    traders = context["traders"]

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("900", market)), "SIDE_BUY")

    expected_buys_pre_provision = depth_prec(
        [
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "1", "price": "899", "volume": "1838.56109"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
        ],
        market,
    )

    expected_sells_pre_provision = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "1201", "volume": "1357.19016"},
            {"numberOfOrders": "1", "price": "100_000", "volume": "1"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(
        marketId=market,
        buydepth=expected_buys_pre_provision,
        selldepth=expected_sells_pre_provision,
    )

    ordersMod.WaitForMarketTradesCount(market, 1)

    # Get initial LP orders and check ruser does not have LP orders
    liq_prov = LiquidityProvider(
        market_id=market,
        trader=ruser,
        commit_amount=0,
        fee=0.02,
        ref="lp order",
    )
    liq_prov.new_provision()
    # lp = liq_prov.GetLiqProvOrders(context, marketId=market)
    lp = liq_prov.get_lp_orders_by_market()
    assert len(lp.get("liquidityProvisions")["edges"][0]["node"].get("buys")) == 1
    assert len(lp.get("liquidityProvisions")["edges"][0]["node"].get("sells")) == 1
    lpdict_init = marketsTrading.GetLPResponseData(lp)

    assert "" not in lpdict_init.get("sells")
    assert "" not in lpdict_init.get("buys")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict_init.get("status")

    orders = ordersMod.orders_by_party(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    ordersMod.WaitForOrdersCount(market, 8)

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("900", market)), "SIDE_BUY")

    expected_buys_pre_provision = depth_prec(
        [
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "1", "price": "899", "volume": "1838.56109"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
        ],
        market,
    )

    expected_sells_pre_provision = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "1201", "volume": "1357.19016"},
            {"numberOfOrders": "1", "price": "100000", "volume": "1"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(
        marketId=market,
        buydepth=expected_buys_pre_provision,
        selldepth=expected_sells_pre_provision,
    )

    # buy_shape, sell_shape = [[2, "bestBidPrice", 2]], [[13, "bestOfferPrice", 2]]
    # result = liq_prov.ProvideLiquidity(
    #    context,
    #    marketId=market,
    #    trader=ruser,
    #    commitment=37000,
    #    fee="0.2",
    #    buyshape=buy_shape,
    #    sellshape=sell_shape,
    #    ref=utils.stringRand(10),
    # )

    # assert result hash is correct
    # assert result.get("txHash") != ""

    # create a liquidity provision using trader ruser
    liq_prov = LiquidityProvider(
        market_id=market, trader=ruser, commit_amount=37000, fee="0.2", ref="lp_provision_1", already_scaled=False
    )

    liq_prov.new_provision()

    order_profile_dict = [
        {
            "market": market,
            "size": 2,
            "price": 2,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 13,
            "price": 2,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 2,
            "price": 2,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 13,
            "price": 2,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
    ]

    liquidity_provision_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("900", market)), "SIDE_BUY")

    expected_buys_post_provision = depth_prec(
        [
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "1", "price": "899", "volume": "1838.56109"},
            {"numberOfOrders": "1", "price": "898", "volume": "18.51382"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
        ],
        market,
    )

    expected_sells_post_provision = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "1201", "volume": "1357.19016"},
            {"numberOfOrders": "1", "price": "1202", "volume": "13.43139"},
            {"numberOfOrders": "1", "price": "100000", "volume": "1"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(
        marketId=market,
        buydepth=expected_buys_post_provision,
        selldepth=expected_sells_post_provision,
    )

    marketsTrading.CheckMarketData(marketId=market, state="Continuous")
    # Get post LP-provision orders and check it went through

    lp = liq_prov.get_lp_orders_by_market()

    assert (
        len(lp.get("liquidityProvisions")["edges"][0]["node"]["sells"])
        + len(lp.get("liquidityProvisions")["edges"][0]["node"]["buys"])
        == 2
    )

    marketsTrading.CheckMarketOrdersCount(market, 10)

    # Fetch LP response data and test for sell/buy orders
    lp = liq_prov.get_lp_orders_by_market()
    lpdict_post = marketsTrading.GetLPResponseData(lp)

    assert "" not in lpdict_post.get("sells")
    assert "" not in lpdict_post.get("buys")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict_post.get("status")

    market_trades = ordersMod.WaitForMarketTradesCount(market, 1)
    assert market_trades[0]["price"] == str(add_mprec("976"))

    # Submit market order
    ord_ref, ord_id = ordersMod.market_order_submit(
        context, market=market, size=13, side="Sell", trader=traders[2], tforce="FOK"
    )

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("1200", market)), "SIDE_SELL")

    expected_buys_post_trade = depth_prec(
        [
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
            {"numberOfOrders": "1", "price": "99", "volume": "29640.23747"},
            {"numberOfOrders": "1", "price": "98", "volume": "723.03412"},
        ],
        market,
    )

    expected_sells_post_trade = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "1201", "volume": "1357.19016"},
            {"numberOfOrders": "1", "price": "1202", "volume": "13.43078"},
            {"numberOfOrders": "1", "price": "100000", "volume": "1"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(
        marketId=market,
        buydepth=expected_buys_post_trade,
        selldepth=expected_sells_post_trade,
    )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    market_trades = ordersMod.WaitForMarketTradesCount(market, 3)

    top_trade = list(
        filter(lambda x: x["price"] == str(add_mprec("900")) and x["size"] == str(add_pprec("5")), market_trades)
    )
    assert len(top_trade) == 1
    assert top_trade[0]["sellOrder"] == order_data["id"]

    bottom_trade = list(
        filter(lambda x: x["price"] == str(add_mprec("899")) and x["size"] == str(add_pprec("8")), market_trades)
    )
    assert len(bottom_trade) == 1
    assert bottom_trade[0]["sellOrder"] == order_data["id"]

    ordersMod.WaitForOrdersCount(market, 11)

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
    utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.WaitForOrdersCount(market, 13)

    ordersMod.WaitForMarketTradesCount(market, 3)

    # Check account balance
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"], marketId=market)
        == 37000000000000000000000
    )

    # Fetch liquidity provision orders and test they exist and are active
    lp = liq_prov.get_lp_orders_by_market()
    assert len(lp.get("liquidityProvisions")["edges"][0]["node"].get("buys")) == 1
    assert len(lp.get("liquidityProvisions")["edges"][0]["node"].get("sells")) == 1

    lpdict = marketsTrading.GetLPResponseData(lp)

    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert len(lpdict.get("buys")) == 1
    assert len(lpdict.get("sells")) == 1
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")


@pytest.mark.liquidity
@pytest.mark.full
def test_CheckLPOrdersEffectOnOrderbook(
    context,
):
    """
    0034-PROB-001: Order from liquidity provision and from normal order submission
    are correctly cumulated in order book's total size
    """
    market = context["market_test_liquidity_provision"]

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
    utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("1000", market)), "SIDE_BUY")

    buy_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1000", "volume": "2"},
            {"numberOfOrders": "1", "price": "999", "volume": "78.17818"},
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "1", "price": "795", "volume": "3"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
        ],
        market,
    )

    sell_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1100", "volume": "2"},
            {"numberOfOrders": "1", "price": "1101", "volume": "70.93552"},
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "1300", "volume": "4"},
            {"numberOfOrders": "1", "price": "100000", "volume": "1"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(marketId=market, buydepth=buy_depth, selldepth=sell_depth)


@pytest.mark.liquidity
@pytest.mark.full
def test_CeaseLPBellowTargetStake(
    context,
):
    """
    -- worth checking the behaviour with the new sla --
    Party tries to stops providing LP, but the request is Rejected as it is below the target stake threshold.
    If amending a commitment size would reduce the market's supplied liquidity below the target stake,
    the amendment will be rejected (see 0035 Liquidity Monitoring) (0038-OLIQ-006)
    """
    # Setup trader

    # Get initial LP orders and check ruser does not have LP orders
    stakeholder_type = (
        "valid_proposer",
        2,
        int(governMod.token_threshold(type="Market")),
    )
    available_stakeholders = networkMod.stakeholders(context, stakeholder_type, force_new=False)

    market = context["market_test_liquidity_provision"]
    liq_prov = LiquidityProvider(
        trader=available_stakeholders[0][0],
        market_id=market,
        commit_amount=1000,
        fee=0.02,
    )

    ordersMod.cancel_traders_orders(context, [available_stakeholders[0][0]])

    buy_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "1", "price": "899", "volume": "86.87431"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
        ],
        market,
    )

    sell_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "1201", "volume": "65.02915"},
            {"numberOfOrders": "1", "price": "100000", "volume": "1"},
        ],
        market,
    )

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("900", market)), "SIDE_BUY")

    marketsTrading.CheckMarketDepth(marketId=market, buydepth=buy_depth, selldepth=sell_depth)

    # buy_shape = [[2, "bestBidPrice", 5], [2, "midPrice", 5]]
    # sell_shape = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]

    liq_prov.amend_provision(
        commit_amount=2600,
        fee=0.02,
    )
    # result = liq_prov.AmendLiquidity(
    #    context=context,
    #    context,
    #     marketId=market,
    #    fee=0.02,
    #    trader=available_stakeholders[0][0],
    #    commitment=2600,
    # buyshape=buy_shape,
    # sellshape=sell_shape,
    # )
    # assert result.get("txHash") != ""

    order_profile_dict = [
        {
            "market": market,
            "size": 2,
            "price": 5,
            "side": "Buy",
            "trader": available_stakeholders[0][0],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 2,
            "price": 5,
            "side": "Buy",
            "trader": available_stakeholders[0][0],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 13,
            "price": 5,
            "side": "Sell",
            "trader": available_stakeholders[0][0],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 13,
            "price": 5,
            "side": "Sell",
            "trader": available_stakeholders[0][0],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
    ]

    liquidity_provision_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("899", market)), "SIDE_BUY")

    buy_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "1", "price": "899", "volume": "86.87431"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
        ],
        market,
    )

    sell_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "1201", "volume": "65.02915"},
            {"numberOfOrders": "1", "price": "100000", "volume": "1"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(marketId=market, buydepth=buy_depth, selldepth=sell_depth)

    # buy_shape = [[3, "bestBidPrice", 6], [3, "midPrice", 6]]
    # sell_shape = [[12, "bestOfferPrice", 6], [14, "midPrice", 6]]

    # result = liq_prov.AmendLiquidity(
    #    context,
    #    marketId=market,
    #    fee=0.02,
    #    trader=available_stakeholders[0][0],
    #    commitment=1600,
    #    buyshape=buy_shape,
    #    sellshape=sell_shape,
    # )
    # assert result.get("txHash") != ""

    liq_prov.amend_provision(
        commit_amount=1600,
        fee=0.02,
    )

    order_profile_dict = [
        {
            "market": market,
            "size": 3,
            "price": 6,
            "side": "Buy",
            "trader": available_stakeholders[0][0],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 3,
            "price": 6,
            "side": "Buy",
            "trader": available_stakeholders[0][0],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 12,
            "price": 6,
            "side": "Sell",
            "trader": available_stakeholders[0][0],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 14,
            "price": 6,
            "side": "Sell",
            "trader": available_stakeholders[0][0],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
    ]

    liquidity_provision_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("899", market)), "SIDE_BUY")

    buy_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "1", "price": "899", "volume": "86.87431"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
        ],
        market,
    )

    sell_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "1201", "volume": "65.02915"},
            {"numberOfOrders": "1", "price": "100000", "volume": "1"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(marketId=market, buydepth=buy_depth, selldepth=sell_depth)

    # result = liq_prov.AmendLiquidity(
    #    context,
    #    marketId=market,
    #    fee=0.02,
    #    trader=available_stakeholders[0][0],
    #    commitment=1348,
    #    buyshape=buy_shape,
    #    sellshape=sell_shape,
    # )
    # assert result.get("txHash") != ""

    liq_prov.amend_provision(commit_amount=1348, fee=0.02)

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("899", market)), "SIDE_BUY")

    buy_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "1", "price": "899", "volume": "86.87431"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(marketId=market, buydepth=buy_depth, selldepth=sell_depth)


@pytest.mark.liquidity
@pytest.mark.full
def test_max_fee_factor(
    context,
):
    """
    Changing the maximum liquidity fee should disallow submission of LP orders with
    fees larger than cutoff, whilst leaving existing ones unaffected (0044-LIME-006)

    new lime
    Change of market.liquidity.maximumLiquidityFeeFactorLevel will change the maximum liquidity fee factor.
    Any LP orders that have already been submitted are unaffected but any new submission or amendments
    must respect the new maximum (those that don't get rejected). (0044-LIME-006)
    """
    # Setup trader
    (ruser, ruser2) = marketsTrading.traders(
        context,
        count=2,
        deposit=True,
        update_balance=True,
        new_trader_set=True,
        trader_type="unique",
    )
    pub_key = context["pubkeys"][ruser]
    pub_key2 = context["pubkeys"][ruser2]

    market = context["market_test_liquidity_provision"]

    orders = ordersMod.orders_by_party(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    ordersMod.WaitForOrdersCount(market, 8)

    # buy_shape = [
    #    [1, "bestBidPrice", 1],
    #    [1, "midPrice", 1],
    #    [1, "midPrice", 2],
    # ]
    # sell_shape = [
    #    [1, "bestOfferPrice", 5],
    #    [1, "midPrice", 1],
    #    [1, "midPrice", 2],
    # ]

    #########################################################
    #         First place some orders with a high fee     #
    #########################################################

    # liq_prov = LiquidityProvider()
    # result = liq_prov.ProvideLiquidity(
    #    context,
    #    marketId=market,
    #    trader=ruser,
    #    commitment=200000,
    #    fee="0.1",
    #    buyshape=buy_shape,
    #    sellshape=sell_shape,
    #    ref=utils.stringRand(10),
    # )

    # assert result.get("txHash") != ""

    liq_prov = LiquidityProvider(
        market_id=market,
        trader=ruser,
        commit_amount=200000,
        fee="0.1",
        # buyshape=buy_shape,
        # sellshape=sell_shape,
        ref=utils.stringRand(10),
    )

    liq_prov.new_provision()

    order_profile_dict = [
        {
            "market": market,
            "size": 1,
            "price": 1,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 1,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 2,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 5,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 1,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 2,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
    ]

    lp_ob_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    lp_api_orders = liq_prov.get_lp_orders_by_market()

    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(market, trader=pub_key, only_first=False, expected_events=6)

    assert len(lp_ob_orders) == 6

    marketsTrading.CheckMarketData(marketId=market, state="Continuous")

    lp_pre = liq_prov.get_lp_orders_by_market()
    lp_pre_dict = marketsTrading.GetLPResponseData(lp_pre)

    assert len(lp_pre_dict.get("sells", {})) == 3
    assert len(lp_pre_dict.get("buys", {})) == 3

    #########################################################
    #    Lower the limit, check old orders still there      #
    #########################################################

    governMod.param_change(
        context,
        keyChange="market.liquidity.maximumLiquidityFeeFactorLevel",
        valChange="0.01",
    )

    lp_pre = liq_prov.get_lp_orders_by_market()
    lp_pre_dict = marketsTrading.GetLPResponseData(lp_pre)

    assert lp_pre_dict["status"] == "STATUS_ACTIVE"
    assert len(lp_pre_dict.get("sells", {})) == 3
    assert len(lp_pre_dict.get("buys", {})) == 3

    #########################################################
    #    Check new order of same shape is rejected          #
    #########################################################

    # result = liq_prov.ProvideLiquidity(
    #    context,
    #    marketId=market,
    #    trader=ruser2,
    #    commitment=200000,
    #    fee="0.1",
    #    buyshape=buy_shape,
    #    sellshape=sell_shape,
    #    ref=utils.stringRand(10),
    # )

    liq_prov = LiquidityProvider(
        market_id=market,
        trader=ruser2,
        commit_amount=200000,
        fee="0.1",
        ref=utils.stringRand(10),
    )
    liq_prov.new_provision()

    order_profile_dict = [
        {
            "market": market,
            "size": 1,
            "price": 1,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Rejected",
        },
        {
            "market": market,
            "size": 1,
            "price": 1,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Rejected",
        },
        {
            "market": market,
            "size": 1,
            "price": 2,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Rejected",
        },
        {
            "market": market,
            "size": 1,
            "price": 5,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Rejected",
        },
        {
            "market": market,
            "size": 1,
            "price": 1,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Rejected",
        },
        {
            "market": market,
            "size": 1,
            "price": 2,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Rejected",
        },
    ]

    lp_ob_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    # assert result.get("txHash") != ""
    lp_party_order = liq_prov.get_lp_orders_by_market_trader(max_wait=20, expected_count=1, live=False)
    assert lp_party_order["liquidityProvisions"]["edges"][0]["node"]["status"] == "STATUS_REJECTED"
    ordersMod.CheckLPOrderbookOrdersOnStream(market, trader=pub_key2, only_first=False, expected_events=0)

    #########################################################
    #       Check new order on the limit is fine            #
    #########################################################

    # result = liq_prov.ProvideLiquidity(
    #    context,
    #    marketId=market,
    #    trader=ruser2,
    #    commitment=200000,
    #    fee="0.01",
    #    buyshape=buy_shape,
    #    sellshape=sell_shape,
    #    ref=utils.stringRand(10),
    # )

    # assert result.get("txHash") != ""

    liq_prov = LiquidityProvider(
        market_id=market,
        trader=ruser2,
        commit_amount=200000,
        fee="0.1",
        ref=utils.stringRand(10),
    )
    liq_prov.new_provision()

    order_profile_dict = [
        {
            "market": market,
            "size": 1,
            "price": 1,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 1,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 2,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 5,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 1,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 2,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
    ]

    lp_ob_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        market, trader=pub_key2, only_first=False, expected_events=6
    )
    assert len(lp_ob_orders) == 6

    lp_pre = liq_prov.get_lp_orders_by_market_trader()
    lp_pre_dict = marketsTrading.GetLPResponseData(lp_pre)

    assert lp_pre_dict["status"] == "STATUS_ACTIVE"
    assert len(lp_pre_dict.get("sells", {})) == 3
    assert len(lp_pre_dict.get("buys", {})) == 3


@pytest.mark.liquidity
@pytest.mark.full
def test_max_shape_size_cutoff(
    context,
):
    """
    Changing the Maximum shape size should disallow submission of LP orders with
    shapes larger than cutoff, whilst leaving existing ones unaffected (0044-LIME-005)
    """
    # Setup trader
    (ruser, ruser2) = marketsTrading.traders(
        context,
        count=2,
        deposit=True,
        update_balance=True,
        new_trader_set=True,
        trader_type="unique",
    )
    pub_key = context["pubkeys"][ruser]
    pub_key2 = context["pubkeys"][ruser2]

    market = context["market_test_liquidity_provision"]

    orders = ordersMod.orders_by_party(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    ordersMod.WaitForOrdersCount(market, 8)

    buy_shape = [
        [1, "bestBidPrice", 1],
        [1, "midPrice", 1],
        [1, "midPrice", 2],
        [1, "midPrice", 3],
        [1, "midPrice", 4],
    ]
    sell_shape = [
        [1, "bestOfferPrice", 5],
        [1, "midPrice", 1],
        [1, "midPrice", 2],
        [1, "midPrice", 3],
        [1, "midPrice", 4],
        [1, "midPrice", 5],
        [1, "midPrice", 6],
    ]

    #########################################################
    #         First place some orders with a high limit     #
    #########################################################
    liq_prov = LiquidityProvider()
    result = liq_prov.ProvideLiquidity(
        context,
        marketId=market,
        trader=ruser,
        commitment=200000,
        fee="0.2",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10),
    )

    assert result.get("txHash") != ""

    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        market, trader=pub_key, only_first=False, expected_events=12, status="STATUS_ACTIVE"
    )

    assert len(lp_ob_orders) == 12

    assert lp_ob_orders[0].get("price") == str(add_mprec("899")) and lp_ob_orders[0].get("side") == "SIDE_BUY"
    assert lp_ob_orders[1].get("price") == str(add_mprec("1049")) and lp_ob_orders[1].get("side") == "SIDE_BUY"
    assert lp_ob_orders[2].get("price") == str(add_mprec("1048")) and lp_ob_orders[2].get("side") == "SIDE_BUY"
    assert lp_ob_orders[3].get("price") == str(add_mprec("1047")) and lp_ob_orders[3].get("side") == "SIDE_BUY"

    marketsTrading.CheckMarketData(marketId=market, state="Continuous")

    lp_pre = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=market)
    lp_pre_dict = marketsTrading.GetLPResponseData(lp_pre)

    assert len(lp_pre_dict.get("sells", {})) == 7
    assert len(lp_pre_dict.get("buys", {})) == 5

    #########################################################
    #    Lower the limit, check old orders still there      #
    #########################################################

    governMod.param_change(context, keyChange="market.liquidityProvision.shapes.maxSize", valChange="4")

    lp_pre = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=market)
    lp_pre_dict = marketsTrading.GetLPResponseData(lp_pre)

    assert len(lp_pre_dict.get("sells", {})) == 7
    assert len(lp_pre_dict.get("buys", {})) == 5

    #########################################################
    #    Check new order of same shape is rejected          #
    #########################################################

    result = liq_prov.ProvideLiquidity(
        context,
        marketId=market,
        trader=ruser2,
        commitment=200000,
        fee="0.2",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10),
    )

    assert result.get("txHash") != ""

    ordersMod.CheckLPOrderbookOrdersOnStream(market, trader=pub_key2, only_first=False, expected_events=0)

    lp_pre = liq_prov.GetLiqProvOrders(context, partyId=ruser2, marketId=market, live=False)
    assert len(lp_pre["liquidityProvisions"]["edges"]) == 1
    assert lp_pre["liquidityProvisions"]["edges"][0]["node"]["status"] == "STATUS_REJECTED"

    #########################################################
    #       Check new order on the limit is fine            #
    #########################################################

    result = liq_prov.ProvideLiquidity(
        context,
        marketId=market,
        trader=ruser2,
        commitment=200000,
        fee="0.2",
        buyshape=buy_shape[:2],
        sellshape=sell_shape[:2],
        ref=utils.stringRand(10),
    )

    assert result.get("txHash") != ""

    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        market, trader=pub_key2, only_first=False, expected_events=4
    )
    assert len(lp_ob_orders) == 4

    lp_pre = liq_prov.GetLiqProvOrders(context, partyId=ruser2, marketId=market)
    lp_pre_dict = marketsTrading.GetLPResponseData(lp_pre)

    assert len(lp_pre_dict.get("sells", {})) == 2
    assert len(lp_pre_dict.get("buys", {})) == 2


@pytest.mark.liquidity
@pytest.mark.full
>>>>>>> origin/sla-future-market-proposal
def test_liquidity_change_stake_to_ccy_volume_to_zero(
    context,
):
    """
    If market.liquidity.stakeToCcyVolume is set to 0.0 then the LP provision order places 0 volume on the book
    for the LP regardless of the shape submitted and regardless of the stake committed. (0044-LIME-011)

    # new lime
    #Change of market.liquidity.stakeToCcyVolume will change the liquidity obligation hence change the size of the LP orders on the order book. (0044-LIME-010)
    If market.liquidity.stakeToCcyVolume is set to 0.0, there is target stake of 1000
    and there are 3 LPs on the market with stake / fee bid submissions of 100, 0.01, 1000, 0.02 and 200, 0.03 then the liquidity fee is 0.02. (0044-LIME-012)
    """
    # Setup trader
    (ruser, ruser2) = marketsTrading.traders(
        context,
        count=2,
        deposit=True,
        update_balance=True,
        new_trader_set=True,
        trader_type="unique",
    )
    pub_key = context["pubkeys"][ruser]

    market = context["market_test_liquidity_provision"]

    orders = ordersMod.orders_by_party(pub_key)["orders"]
    assert len(orders) == 0

    # buy_shape = [
    #    [1, "bestBidPrice", 1],
    #    [1, "midPrice", 1],
    #    [1, "midPrice", 2],
    # ]
    # sell_shape = [
    #    [1, "bestOfferPrice", 5],
    #    [1, "midPrice", 1],
    #    [1, "midPrice", 2],
    # ]

    #########################################################
    #         Place orders with param value 0               #
    #########################################################
    governMod.param_change(context, keyChange="market.liquidity.stakeToCcyVolume", valChange="0")
    # liq_prov = LiquidityProvider()
    # result = liq_prov.ProvideLiquidity(
    #    context,
    #    marketId=market,
    #    trader=ruser,
    #    commitment=200000,
    #    fee="0.2",
    #    buyshape=buy_shape,
    #    sellshape=sell_shape,
    #    ref=utils.stringRand(10),
    # )

    # assert result.get("txHash") != ""

    liq_prov = LiquidityProvider(
        market_id=market,
        trader=ruser,
        commit_amount=200000,
        fee="0.1",
        ref=utils.stringRand(10),
    )

    liq_prov.new_provision()

    order_profile_dict = [
        {"market": market, "size": 100, "price": 1, "side": "Sell", "trader": ruser, "tforce": "GTC"},
        {"market": market, "size": 0.01, "price": 1, "side": "Sell", "trader": ruser, "tforce": "GTC"},
        {"market": market, "size": 1000, "price": 2, "side": "Buy", "trader": ruser, "tforce": "GTC"},
        {"market": market, "size": 0.02, "price": 5, "side": "Buy", "trader": ruser, "tforce": "GTC"},
        {"market": market, "size": 200, "price": 1, "side": "Buy", "trader": ruser, "tforce": "GTC"},
        {"market": market, "size": 0.03, "price": 2, "side": "Buy", "trader": ruser, "tforce": "GTC"},
    ]

    lp_ob_orders_2 = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    lp_api_orders_2 = liq_prov.get_lp_orders_by_market()
    maker_fee, liquidity_fee, infra_fee = marketsTrading.GetFeeFactorForMarket(marketId=market)

    assert liquidity_fee == 0.02

    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(market, trader=pub_key, only_first=False, expected_events=0)

    assert lp_ob_orders == []
    lp_orders = ordersMod.orders_by_party(pub_key)["orders"]
    for i in range(len(ordersMod.orders_by_party(pub_key)["orders"])):
        assert ordersMod.orders_by_party(pub_key)["orders"][i]["price"] == "0"
        assert ordersMod.orders_by_party(pub_key)["orders"][i]["status"] == "STATUS_STOPPED"


@pytest.mark.liquidity
@pytest.mark.full
def test_liquidity_change_stakeToCcyVolume(
    context,
):
    """
    Change of market.liquidity.stakeToCcyVolume will change the liquidity obligation
    hence change the size of the LP orders on the order book. (0044-LIME-010)

    """
    # Setup trader
    (ruser, ruser2) = marketsTrading.traders(
        context,
        count=2,
        deposit=True,
        update_balance=True,
        new_trader_set=True,
        trader_type="unique",
    )
    pub_key = context["pubkeys"][ruser]

    market = context["market_test_liquidity_provision"]

    orders = ordersMod.orders_by_party(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    ordersMod.WaitForOrdersCount(market, 8)

    # buy_shape = [
    #    [1, "bestBidPrice", 1],
    #    [1, "midPrice", 1],
    #    [1, "midPrice", 2],
    # ]
    # sell_shape = [
    #    [1, "bestOfferPrice", 5],
    #    [1, "midPrice", 1],
    #    [1, "midPrice", 2],
    # ]

    #########################################################
    #         First place some orders with one level        #
    #########################################################

    governMod.param_change(context, keyChange="market.liquidity.stakeToCcyVolume", valChange="1")
    # liq_prov = LiquidityProvider()
    # result = liq_prov.ProvideLiquidity(
    #    context,
    #    marketId=market,
    #    trader=ruser,
    #    commitment=200000,
    #    fee="0.2",
    #    buyshape=buy_shape,
    #    sellshape=sell_shape,
    #    ref=utils.stringRand(10),
    # )

    # assert result.get("txHash") != ""

    liq_prov = LiquidityProvider(
        market_id=market,
        trader=ruser,
        commit_amount=200000,
        fee="0.2",
        ref=utils.stringRand(10),
    )

    liq_prov.new_provision()

    order_profile_dict = [
        {
            "market": market,
            "size": 1,
            "price": 5,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 1,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 2,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 1,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 1,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 2,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
    ]
    lp_ob_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        market, trader=pub_key, only_first=False, expected_events=6, status="STATUS_ACTIVE"
    )

    assert len(lp_ob_orders) == 6

    expected = [
        ("899", "74.15648", "SIDE_BUY"),
        ("1049", "63.55259", "SIDE_BUY"),
        ("1048", "63.61324", "SIDE_BUY"),
        ("1205", "55.32504", "SIDE_SELL"),
    ]
    for i, (exp_price, exp_size, exp_side) in enumerate(expected):
        assert (
            lp_ob_orders[i].get("price") == str(add_mprec(exp_price))
            and lp_ob_orders[i].get("size") == str(add_pprec(exp_size))
            and lp_ob_orders[i].get("side") == exp_side
        )

    marketsTrading.CheckMarketData(marketId=market, state="Continuous")

    lp_pre = liq_prov.get_lp_orders_by_market()
    lp_pre_dict = marketsTrading.GetLPResponseData(lp_pre)

    assert len(lp_pre_dict.get("sells", {})) == 3
    assert len(lp_pre_dict.get("buys", {})) == 3

    ############################################################################
    #         Now Update the level of stakeToCcyVolume and prod the market     #
    ############################################################################

    governMod.param_change(context, keyChange="market.liquidity.stakeToCcyVolume", valChange="0.5")

    ordersMod.limit_order_submit(
        context, market, side="Buy", price=str(add_mprec("899")), trader=ruser2, tforce="GTC", already_scaled=True
    )
    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        market, trader=pub_key, only_first=False, expected_events=12, status="STATUS_ACTIVE"
    )[6:]

    assert len(lp_ob_orders) == 6

    expected = [
        ("899", "37.07824", "SIDE_BUY"),
        ("1049", "31.77630", "SIDE_BUY"),
        ("1048", "31.80662", "SIDE_BUY"),
        ("1205", "27.66252", "SIDE_SELL"),
    ]
    for i, (exp_price, exp_size, exp_side) in enumerate(expected):
        assert (
            lp_ob_orders[i].get("price") == str(add_mprec(exp_price))
            and lp_ob_orders[i].get("size") == str(add_pprec(exp_size))
            and lp_ob_orders[i].get("side") == exp_side
        )

    ############################################################################
    #                   Now back up and again prod the market                  #
    ############################################################################

    governMod.param_change(context, keyChange="market.liquidity.stakeToCcyVolume", valChange="1")

    ordersMod.limit_order_submit(
        context, market, side="Buy", price=str(add_mprec("899")), trader=ruser2, tforce="GTC", already_scaled=True
    )
    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        market, trader=pub_key, only_first=False, expected_events=18, status="STATUS_ACTIVE"
    )[12:]

    assert len(lp_ob_orders) == 6

    expected = [
        ("899", "74.15648", "SIDE_BUY"),
        ("1049", "63.55259", "SIDE_BUY"),
        ("1048", "63.61324", "SIDE_BUY"),
        ("1205", "55.32504", "SIDE_SELL"),
    ]
    for i, (exp_price, exp_size, exp_side) in enumerate(expected):
        assert (
            lp_ob_orders[i].get("price") == str(add_mprec(exp_price))
            and lp_ob_orders[i].get("size") == str(add_pprec(exp_size))
            and lp_ob_orders[i].get("side") == exp_side
        )


@pytest.mark.liquidity
@pytest.mark.full
def test_bond_penalty_parameter(
    context,
):
    """
    Changing the market.liquidity.bondPenaltyParameter changes the amount by which a
    liquidity provider is slashed if they are unable to cover margin (0044-LIME-003)

    Change of network parameter market.liquidity.bondPenaltyParameter will immediately
    change the amount by which the bond account will be 'slashed' when a liquidity provider
    has insufficient capital for Vega to make the transfers for their mark to market
    or other settlement movements, and/or margin requirements
    arising from their orders and open positions. (0044-LIME-003)

    """
    # Setup trader
    (ruser, ruser2, ruser3) = marketsTrading.traders(
        context,
        count=3,
        deposit=True,
        deposit_amount=10000,
        update_balance=True,
        new_trader_set=True,
        trader_type="unique",
    )
    pub_key = context["pubkeys"][ruser]

    market = context["market_test_liquidity_provision"]

    orders = ordersMod.orders_by_party(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    ordersMod.WaitForOrdersCount(market, 8)

    # buy_shape = [
    #    [1, "bestBidPrice", 10],
    #    [1, "bestBidPrice", 15],
    # ]
    # sell_shape = [
    #    [1, "bestOfferPrice", 10],
    #    [1, "bestOfferPrice", 15],
    # ]

    ############################################################################
    #                      First with default penalty                          #
    ############################################################################
    # liq_prov = LiquidityProvider()
    # liq_prov.ProvideLiquidity(
    #    context,
    #    marketId=market,
    #    trader=ruser,
    #    commitment=8000,
    #    fee="0.1",
    #    buyshape=buy_shape,
    #    sellshape=sell_shape,
    #    ref=utils.stringRand(10),
    # )

    # create a liquidity provision using trader ruser
    liq_prov = LiquidityProvider(
        market_id=market,
        trader=ruser,
        commit_amount=8000,
        fee="0.1",
        ref=utils.stringRand(10),
    )

    liq_prov.new_provision()

    order_profile_dict = [
        {
            "market": market,
            "size": 1,
            "price": 10,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 15,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 10,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 1,
            "price": 15,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
    ]

    liquidity_provision_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.CheckLPOrderbookOrdersOnStream(
        market, trader=context["pubkeys"][ruser], only_first=False, expected_events=4
    )

    # liq_prov.ProvideLiquidity(
    #    context,
    #    marketId=market,
    #    trader=ruser2,
    #    commitment=8000,
    #    fee="0.1",
    #    buyshape=buy_shape,
    #    sellshape=sell_shape,
    #    ref=utils.stringRand(10),
    # )

    liquidity_provision_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    ordersMod.CheckLPOrderbookOrdersOnStream(
        market, trader=context["pubkeys"][ruser2], only_first=False, expected_events=4
    )

    # Here ruser's margin req == 603546359105840765410
    ordersMod.limit_order_submit(
        context,
        market=context["market_test_liquidity_provision"],
        size=100,
        price=950,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        confirm_order=True,
        confirm_datanode=True,
        confirm_status=True,
    )
    # Now ruser's margin req == 6767390495844235709410, an increase of 6163844136738394944000
    # However they only had 1396453640894159234590 in their GENERAL account, meaning
    # a shortfall of 4767390495844235709410 needs to come from their BOND account.

    # At a penalty param of 0.1 this means a slashing amount of 476739049584423570941

    # The BOND account started at 8000000000000000000000 so is slashed down to 7523260950415576429059
    # because of the 0.1 slashing, and we end with a balance of 9523260950415576429059
    pre_change_lp1_bal = accountsMod.get_api_accounts(context["pubkeys"][ruser])["accounts"]

    governMod.param_change(context, keyChange="market.liquidity.bondPenaltyParameter", valChange="0.9")
    # Here ruser2's margin req == 603546359105840765410
    _, order_id = ordersMod.limit_order_submit(
        context,
        market=context["market_test_liquidity_provision"],
        size=100,
        price=950,
        side="Buy",
        trader=ruser2,
        tforce="GTC",
        confirm_order=True,
        confirm_datanode=True,
        confirm_status=True,
    )
    # Now ruser2's margin req == 6696191932220770509412, an increase of 6092645573114929744002
    # However they only had 1396453640894159234590 in their GENERAL account, meaning
    # a shortfall of 4696191932220770509412 needs to come from their BOND account.

    # At a penalty param of 0.9 this means a slashing amount of 4226572738998693458470

    # The BOND account started at 8000000000000000000000 so is slashed down to 3773427261001306541530
    # because of the 0.9 slashing (which is less than 4696191932220770509412)
    # Consequently this is all moved to MARGIN, and we end with a balance of 5773427261001306541530
    post_change_lp2_bal = accountsMod.get_api_accounts(context["pubkeys"][ruser2])["accounts"]

    assert sum(int(b["balance"]) for b in pre_change_lp1_bal) == 9572503161562683057660
    assert sum(int(b["balance"]) for b in post_change_lp2_bal) == 6157862336587874088997

@pytest.mark.liquidity
@pytest.mark.full
def test_lp_buy_shape_limits(
    context,
    traders,
    proposer,
):
    """
    Trying to submit invalid buy shape fails 0078-NWLI-006.
    Submitting a valid LP shape succeeds 0078-NWLI-005.
    Lowering the market.liquidityProvision.shapes.maxSize network parameter doesn't affect the existing orders, but a new LP order that exceeds
    it gets rejected 0078-NWLI-008.
    """
    # initialise the limit to 3
    governMod.param_change(context, keyChange="market.liquidityProvision.shapes.maxSize", valChange="3")
    # Setup traders
    (ruser, ruser2, ruser3) = traders[:3]
    pub_key = context["pubkeys"][ruser]
    pub_key2 = context["pubkeys"][ruser2]
    pub_key3 = context["pubkeys"][ruser3]

    # verify that we currently have one LP in the market
    _market = governMod.Market(context, proposer=proposer)
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id)
    liq_prov = LiquidityProvider()
    all_lp_for_market = liq_prov.GetLiqProvOrders(context, marketId=_market.id)
    assert (
        len([node.get("node").get("partyId") for node in all_lp_for_market.get("liquidityProvisions").get("edges")])
        == 1
    )

    # make sure we don't have orders for either of our traders yet
    for key in [pub_key, pub_key2, pub_key3]:
        orders = ordersMod.orders_by_party(key)["orders"]
        assert len(orders) == 0

    # try to provide liquidity with an invalid buy shape (too many orders > 3)
    buy_shape = [
        [1, "bestBidPrice", 10],
        [1, "bestBidPrice", 15],
        [1, "bestBidPrice", 20],
        [1, "bestBidPrice", 25],
    ]
    sell_shape = [
        [1, "bestOfferPrice", 10],
        [1, "bestOfferPrice", 15],
        [1, "bestOfferPrice", 20],
    ]

    # submit LP with invalid buy shape
    result = liq_prov.ProvideLiquidity(
        context,
        marketId=_market.id,
        trader=ruser,
        commitment=8000,
        fee="0.1",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10),
        error_msg="SIDE_BUY shape size exceed max (3)",
    )

    # the transaction will be added to a block
    assert result.get("txHash") != ""

    # check that no lp order has been created for our trader providing the LP above
    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        _market.id, trader=pub_key, only_first=False, expected_events=0
    )
    assert lp_ob_orders is None

    # check that the number of LPs in the market remains 2
    # the active LP and the rejected attempt with the invalid shape
    all_lp_for_market = liq_prov.GetLiqProvOrders(context, marketId=_market.id, live=False)
    assert sorted(
        [node.get("node").get("status") for node in all_lp_for_market.get("liquidityProvisions").get("edges")]
    ) == ["STATUS_ACTIVE", "STATUS_PENDING", "STATUS_REJECTED"]

    # now submit a valid shape
    buy_shape = buy_shape[:-1]
    result = liq_prov.ProvideLiquidity(
        context,
        marketId=_market.id,
        trader=ruser,
        commitment=8000,
        fee="0.1",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10),
    )

    # we expect to get 6 orders 3 per side
    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        _market.id, trader=pub_key, only_first=False, expected_events=6
    )
    assert len(lp_ob_orders) == 6

    # we expect to have now 2 LPs in the market + previous rejected
    all_lp_for_market = liq_prov.GetLiqProvOrders(context, marketId=_market.id, live=False)
    assert sorted(
        [node.get("node").get("status") for node in all_lp_for_market.get("liquidityProvisions").get("edges")]
    ) == ["STATUS_ACTIVE", "STATUS_ACTIVE", "STATUS_PENDING", "STATUS_REJECTED"]

    # increase the max to 4
    governMod.param_change(context, keyChange="market.liquidityProvision.shapes.maxSize", valChange="4")

    # submit lp by ruser2 with 4 buys shape, this time it's valid
    buy_shape = [
        [1, "bestBidPrice", 10],
        [1, "bestBidPrice", 15],
        [1, "bestBidPrice", 20],
        [1, "bestBidPrice", 25],
    ]

    result = liq_prov.ProvideLiquidity(
        context,
        marketId=_market.id,
        trader=ruser2,
        commitment=8000,
        fee="0.1",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10),
    )

    # we expect ruser2 to have placed 8 LP orders 4 per side
    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        _market.id, trader=pub_key2, only_first=False, expected_events=7
    )
    assert len(lp_ob_orders) == 7  # 4 buys 3 sells

    # we expect to have LPs from 3 parties now + rejected
    all_lp_for_market = liq_prov.GetLiqProvOrders(context, marketId=_market.id, live=False)
    assert sorted(
        [node.get("node").get("status") for node in all_lp_for_market.get("liquidityProvisions").get("edges")]
    ) == ["STATUS_ACTIVE", "STATUS_ACTIVE", "STATUS_ACTIVE", "STATUS_PENDING", "STATUS_REJECTED"]

    # decrease the max to 2
    governMod.param_change(context, keyChange="market.liquidityProvision.shapes.maxSize", valChange="2")

    # expect no changes in LP orders for either trader
    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        _market.id, trader=pub_key2, only_first=False, expected_events=7
    )
    assert len(lp_ob_orders) == 7
    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        _market.id, trader=pub_key, only_first=False, expected_events=6
    )
    assert len(lp_ob_orders) == 6

    # however we expect that trying to submit an LP with shape > 2 will now fail, lets try
    result = liq_prov.ProvideLiquidity(
        context,
        marketId=_market.id,
        trader=ruser3,
        commitment=8000,
        fee="0.1",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10),
        error_msg="SIDE_BUY shape size exceed max (2)",
    )

    # we expect ruser3 to have no lps in the market
    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        _market.id, trader=pub_key3, only_first=False, expected_events=0
    )
    assert lp_ob_orders is None


@pytest.mark.liquidity
@pytest.mark.full
def test_lp_sell_shape_limits(
    context,
    proposer,
    traders,
):
    """
    Trying to submit invalid sell shape fails 0078-NWLI-007.
    Submitting a valid LP shape succeeds 0078-NWLI-005.
    Lowering the market.liquidityProvision.shapes.maxSize network parameter doesn't affect the existing orders, but a new LP order that exceeds
    it gets rejected 0078-NWLI-008.
    """
    # initialise the limit to 3
    governMod.param_change(context, keyChange="market.liquidityProvision.shapes.maxSize", valChange="3")
    # Setup traders
    (ruser, ruser2, ruser3) = traders[:3]
    pub_key = context["pubkeys"][ruser]
    pub_key2 = context["pubkeys"][ruser2]
    pub_key3 = context["pubkeys"][ruser3]

    # verify that we currently have one LP in the market
    _market = governMod.Market(context, proposer=proposer)
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id)
    liq_prov = LiquidityProvider()
    all_lp_for_market = liq_prov.GetLiqProvOrders(context, marketId=_market.id)
    assert (
        len([node.get("node").get("partyId") for node in all_lp_for_market.get("liquidityProvisions").get("edges")])
        == 1
    )

    # make sure we don't have orders for either of our traders yet
    for key in [pub_key, pub_key2, pub_key3]:
        orders = ordersMod.orders_by_party(key)["orders"]
        assert len(orders) == 0

    # try to provide liquidity with an invalid sell shape (too many orders > 3)
    buy_shape = [
        [1, "bestBidPrice", 10],
        [1, "bestBidPrice", 15],
        [1, "bestBidPrice", 20],
    ]
    sell_shape = [
        [1, "bestOfferPrice", 10],
        [1, "bestOfferPrice", 15],
        [1, "bestOfferPrice", 20],
        [1, "bestOfferPrice", 25],
    ]

    # submit LP with invalid sell shape
    result = liq_prov.ProvideLiquidity(
        context,
        marketId=_market.id,
        trader=ruser,
        commitment=8000,
        fee="0.1",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10),
        error_msg="SIDE_SELL shape size exceed max (3)",
    )

    # check that no lp order has been created for our trader providing the LP above
    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        _market.id, trader=pub_key, only_first=False, expected_events=0
    )
    assert lp_ob_orders is None

    # check that the number of LPs in the market has increased from before
    # This is because although the LP in invalid , the LP orders are created
    all_lp_for_market = liq_prov.GetLiqProvOrders(context, marketId=_market.id, live=False)
    assert (
        len([node.get("node").get("partyId") for node in all_lp_for_market.get("liquidityProvisions").get("edges")])
        == 3
    )
    # Check and ensure that the LP provision from above has been REJECTED
    for node in all_lp_for_market.get("liquidityProvisions").get("edges"):
        if node.get("node").get("partyId") == pub_key:
            assert node.get("node").get("status") == "STATUS_REJECTED"

    # now submit a valid shape
    sell_shape = sell_shape[:-1]
    result = liq_prov.ProvideLiquidity(
        context,
        marketId=_market.id,
        trader=ruser,
        commitment=8000,
        fee="0.1",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10),
    )

    # the transaction will be included in a block
    assert result.get("txHash") != ""

    # we expect to get 6 orders 3 per side
    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        _market.id, trader=pub_key, only_first=False, expected_events=6
    )
    assert len(lp_ob_orders) == 6

    # we expect to have now 2 LPs in the market + 1 LP which is REJECTED
    all_lp_for_market = liq_prov.GetLiqProvOrders(context, marketId=_market.id, live=False)
    assert (
        len([node.get("node").get("partyId") for node in all_lp_for_market.get("liquidityProvisions").get("edges")])
        == 4
    )
    assert sorted(
        [node.get("node").get("status") for node in all_lp_for_market.get("liquidityProvisions").get("edges")]
    ) == ["STATUS_ACTIVE", "STATUS_ACTIVE", "STATUS_PENDING", "STATUS_REJECTED"]

    # increase the max to 4
    governMod.param_change(context, keyChange="market.liquidityProvision.shapes.maxSize", valChange="4")

    # submit lp by ruser2 with 4 buys shape, this time it's valid
    sell_shape = [
        [1, "bestOfferPrice", 10],
        [1, "bestOfferPrice", 15],
        [1, "bestOfferPrice", 20],
        [1, "bestOfferPrice", 25],
    ]

    result = liq_prov.ProvideLiquidity(
        context,
        marketId=_market.id,
        trader=ruser2,
        commitment=8000,
        fee="0.1",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10),
    )

    assert result.get("txHash") != ""

    # we expect ruser2 to have placed 8 LP orders 4 per side
    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        _market.id, trader=pub_key2, only_first=False, expected_events=7
    )
    assert len(lp_ob_orders) == 7  # 3 buys 4 sells

    # we expect to have LPs from 3 parties now + 1 LP which is REJECTED
    all_lp_for_market = liq_prov.GetLiqProvOrders(context, marketId=_market.id, live=False)
    assert (
        len([node.get("node").get("partyId") for node in all_lp_for_market.get("liquidityProvisions").get("edges")])
        == 5
    )

    # decrease the max to 2
    governMod.param_change(context, keyChange="market.liquidityProvision.shapes.maxSize", valChange="2")

    # expect no changes in LP orders for either trader
    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        _market.id, trader=pub_key2, only_first=False, expected_events=7
    )
    assert len(lp_ob_orders) == 7
    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        _market.id, trader=pub_key, only_first=False, expected_events=6
    )
    assert len(lp_ob_orders) == 6

    # however we expect that trying to submit an LP with shape > 2 will now fail, lets try
    buy_shape = [
        [1, "bestBidPrice", 10],
        [1, "bestBidPrice", 15],
    ]
    result = liq_prov.ProvideLiquidity(
        context,
        marketId=_market.id,
        trader=ruser3,
        commitment=8000,
        fee="0.1",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10),
        error_msg="SIDE_SELL shape size exceed max (2)",
    )

    # we expect ruser3 to have no lps in the market
    lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
        _market.id, trader=pub_key3, only_first=False, expected_events=0
    )

    assert lp_ob_orders is None
>>>>>>> origin/sla-future-market-proposal

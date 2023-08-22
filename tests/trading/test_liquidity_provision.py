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
    cancel_lps(context)


def cancel_lps(context):
    if "market_test_liquidity_provision" in context:
        logging.info("cancelling existing liquidity provisions and its open orders")
        lp = LiquidityProvider(market_id=context["market_test_liquidity_provision"])
        lp.cancel_market_lps()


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
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "1", "price": "795", "volume": "3"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
            {"numberOfOrders": "1", "price": "1", "volume": "390500"},
        ],
        market,
    )
    sell_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1100", "volume": "2"},
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "1300", "volume": "4"},
            {"numberOfOrders": "1", "price": "10000", "volume": "0.00001"},
            {"numberOfOrders": "1", "price": "100000", "volume": "1"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(marketId=market, buydepth=buy_depth, selldepth=sell_depth)


@pytest.mark.liquidity
@pytest.mark.full
def test_CeaseLPBellowTargetStake(context, trader):
    """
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
        sla_provider=trader,
        market_id=market,
        commit_amount=1000,
        fee=0.02,
    )
    liq_prov.new_provision()

    buy_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
            {"numberOfOrders": "1", "price": "1", "volume": "390500"},
        ],
        market,
    )

    sell_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "10000", "volume": "0.00001"},
            {"numberOfOrders": "1", "price": "100000", "volume": "1"},
        ],
        market,
    )

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("900", market)), "SIDE_BUY")

    marketsTrading.CheckMarketDepth(marketId=market, buydepth=buy_depth, selldepth=sell_depth)

    assert marketsTrading.get_market(marketId=market)["tradingMode"] == "TRADING_MODE_CONTINUOUS"

    liq_prov.amend_provision(commit_amount=2600, fee=0.02)

    order_profile_dict = [
        {
            "market": market,
            "size": 2,
            "price": 1000,
            "side": "Buy",
            "trader": context["traders"][0],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 3,
            "price": 899,
            "side": "Buy",
            "trader": context["traders"][0],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 4,
            "price": 1300,
            "side": "Sell",
            "trader": context["traders"][1],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 2,
            "price": 1100,
            "side": "Sell",
            "trader": context["traders"][1],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
    ]

    liquidity_provision_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("899", market)), "SIDE_BUY")

    buy_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1000", "volume": "2"},
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "1", "price": "899", "volume": "3"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
            {"numberOfOrders": "1", "price": "1", "volume": "390500"},
        ],
        market,
    )

    sell_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1100", "volume": "2"},
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "1300", "volume": "4"},
            {"numberOfOrders": "1", "price": "10000", "volume": "0.00001"},
            {"numberOfOrders": "1", "price": "100000", "volume": "1"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(marketId=market, buydepth=buy_depth, selldepth=sell_depth)
    liq_prov.already_scaled = False

    liq_prov.amend_provision(
        commit_amount=1600,
        fee=0.02,
    )

    order_profile_dict = [
        {
            "market": market,
            "size": 2,
            "price": 1000,
            "side": "Buy",
            "trader": context["traders"][0],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 3,
            "price": 899,
            "side": "Buy",
            "trader": context["traders"][0],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 4,
            "price": 1300,
            "side": "Sell",
            "trader": context["traders"][1],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 2,
            "price": 1100,
            "side": "Sell",
            "trader": context["traders"][1],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
    ]

    liquidity_provision_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("899", market)), "SIDE_BUY")

    buy_depth = depth_prec(
        [
            {"numberOfOrders": "2", "price": "1000", "volume": "4"},
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "2", "price": "899", "volume": "6"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
            {"numberOfOrders": "1", "price": "1", "volume": "390500"},
        ],
        market,
    )

    sell_depth = depth_prec(
        [
            {"numberOfOrders": "2", "price": "1100", "volume": "4"},
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "2", "price": "1300", "volume": "8"},
            {"numberOfOrders": "1", "price": "10000", "volume": "0.00001"},
            {"numberOfOrders": "1", "price": "100000", "volume": "1"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(marketId=market, buydepth=buy_depth, selldepth=sell_depth)

    liq_prov.amend_provision(commit_amount=1348, fee=0.02)

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("899", market)), "SIDE_BUY")

    buy_depth = depth_prec(
        [
            {"numberOfOrders": "2", "price": "1000", "volume": "4"},
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "2", "price": "899", "volume": "6"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
            {"numberOfOrders": "1", "price": "1", "volume": "390500"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(marketId=market, buydepth=buy_depth, selldepth=sell_depth)

    liq_prov.amend_provision(commit_amount=1, fee=0.02)

    liq_prov.wait_for_lp_status("STATUS_ACTIVE")


@pytest.mark.liquidity
@pytest.mark.full
def test_max_fee_factor(
    context,
):
    """
    Change of market.liquidity.maximumLiquidityFeeFactorLevel will change the maximum liquidity fee factor.
    Any LP orders that have already been submitted are unaffected but any new submission or amendments
    must respect the new maximum (those that don't get rejected). (0044-LIME-006)
    """
    # trader
    ruser = context["traders"][0]

    # market
    market = context["market_test_liquidity_provision"]

    liq_prov = LiquidityProvider(
        market_id=market,
        sla_provider=ruser,
        commit_amount=100_000,
        fee="0.1",
        ref=utils.stringRand(10),
    )
    # new liquidity provision
    liq_prov.new_provision()

    order_profile_dict_1 = [
        {
            "market": market,
            "size": 1,
            "price": 1000,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
        },
    ]

    lp_ob_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict_1)

    marketsTrading.CheckMarketData(marketId=market, state="Continuous")

    governMod.param_change(context, keyChange="market.liquidity.maximumLiquidityFeeFactorLevel", valChange="0.3")

    liq_prov.amend_provision(fee=0.6, error_msg="invalid liquidity provision fee")

    liq_prov.amend_provision(fee=0.3, error_msg="commitment submission not allowed")

    liq_prov.amend_provision(fee=0.2, commit_amount=100_000)

    # fill the old order and check the liquidity fee
    order_profile_dict_2 = [
        {
            "market": market,
            "size": 1,
            "price": 1000,
            "side": "Buy",
            "trader": context["traders"][1],
            "tforce": "GTC",
            "confirm_status": "Filled",
        },
    ]
    orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict_2)
    marketsTrading.wait_for_trade(marketId=market, ord1=orders[0][1])

    # old orders gets filled with new liquidity fee factor of 0.2*1000 scaled
    marketsTrading.get_trade_for_orders(orders=orders)[0]["sellerFee"]["liquidityFee"] == 0
    marketsTrading.get_trade_for_orders(orders=orders)[0]["buyerFee"]["liquidityFee"] == "200000000000000000000"

    # submit new set of orders and check the liquidity fee
    ordersMod.submit_limit_orders_to_pool(order_profile_dict_1)
    orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict_2)

    # new set of orders got filled with new liquidity fee factor of 0.2 *1000 scaled
    marketsTrading.get_trade_for_orders(orders=orders)[0]["sellerFee"]["liquidityFee"] == 0
    marketsTrading.get_trade_for_orders(orders=orders)[0]["buyerFee"]["liquidityFee"] == "200000000000000000000"

    # lp provision status is active
    liq_prov.wait_for_lp_status("STATUS_ACTIVE")


@pytest.mark.liquidity
@pytest.mark.full
def test_liquidity_change_stake_to_ccy_volume_to_zero(
    context,
):
    """
    Change of market.liquidity.stakeToCcyVolume will change the liquidity obligation
    hence change the size of the LP orders on the order book. (0044-LIME-010)
    """
    # Setup trader
    (ruser, ruser2, ruser3) = marketsTrading.traders(
        context,
        count=3,
        deposit=True,
        update_balance=True,
        new_trader_set=True,
        trader_type="unique",
    )
    pub_key = context["pubkeys"][ruser]

    market = context["market_test_liquidity_provision"]
    ordersMod.cancel_all_market_orders(context, market)

    maker_fee, liquidity_fee, infra_fee = marketsTrading.GetFeeFactorForMarket(marketId=market)

    assert liquidity_fee == 0.3

    governMod.param_change(context, keyChange="market.liquidity.stakeToCcyVolume", valChange="0")

    commitment_amount = 1000
    liq_prov = LiquidityProvider(
        market_id=market,
        sla_provider=ruser,
        commit_amount=commitment_amount,
        fee="0.1",
        ref=utils.stringRand(10),
    )

    liq_prov.new_provision()

    # market has low prices
    order_profile_dict = [
        {
            "market": market,
            "size": 100,
            "price": 0.01,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 1000,
            "price": 0.02,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 0.03,
            "price": 200,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 1,
            "price": 0.001,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 1000,
            "price": 0.03,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 400,
            "price": 0.02,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
        },
    ]

    ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    # pegged order submits orders with zero price
    oref_1, oid_1 = ordersMod.pegged_order_submit(
        context, market=market, size=1000, side="Buy", trader=ruser, tforce="GTC", pegRef="bestBidPrice", pegOffset=1
    )

    maker_fee, liquidity_fee, infra_fee = marketsTrading.GetFeeFactorForMarket(marketId=market)

    assert liquidity_fee == 0.1


@pytest.mark.liquidity
@pytest.mark.full
def test_liquidity_change_stakeToCcyVolume(
    context,
):
    """
    Change of market.liquidity.stakeToCcyVolume will change the liquidity obligation
    hence change the size of the LP orders on the order book. (0044-LIME-010)

    Negative scenario LP orders volumes are not changed by market.liquidity.stakeToCcyVolume
    anymore. When parameter gets changed it remains as before.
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

    governMod.param_change(context, keyChange="market.liquidity.stakeToCcyVolume", valChange="1")
    liq_prov = LiquidityProvider(
        market_id=market,
        sla_provider=ruser,
        commit_amount=200000,
        fee="0.2",
        ref=utils.stringRand(10),
    )

    liq_prov.new_provision()

    order_profile_dict = [
        {
            "market": market,
            "size": 55.32504,
            "price": 1205,
            "side": "Sell",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 74.15648,
            "price": 899,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 63.55259,
            "price": 1049,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market,
            "size": 63.61324,
            "price": 1048,
            "side": "Buy",
            "trader": ruser,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
    ]
    lp_ob_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    assert len(lp_ob_orders) == 4

    expected = [
        ("1205", "55.32504", "SIDE_SELL"),
        ("899", "74.15648", "SIDE_BUY"),
        ("1049", "63.55259", "SIDE_BUY"),
        ("1048", "63.61324", "SIDE_BUY"),
    ]
    count = 0
    for i, (exp_price, exp_size, exp_side) in enumerate(expected):
        assert (
            ordersMod.get_order_by_id(lp_ob_orders[count][1]).get("price") == str(add_mprec(exp_price))
            and ordersMod.get_order_by_id(lp_ob_orders[count][1]).get("size") == str(add_pprec(exp_size))
            and ordersMod.get_order_by_id(lp_ob_orders[count][1]).get("side") == exp_side
        )
        count += 1

    marketsTrading.CheckMarketData(marketId=market, state="Continuous")

    governMod.param_change(context, keyChange="market.liquidity.stakeToCcyVolume", valChange="0.5")

    ord_ref, ord_id = ordersMod.limit_order_submit(
        context, market, side="Buy", price=str(add_mprec("899")), trader=ruser2, tforce="GTC", already_scaled=True
    )

    governMod.param_change(context, keyChange="market.liquidity.stakeToCcyVolume", valChange="1")

    ordersMod.limit_order_submit(
        context, market, side="Buy", price=str(add_mprec("899")), trader=ruser2, tforce="GTC", already_scaled=True
    )

    expected = [
        ("1205", "55.32504", "SIDE_SELL"),
        ("899", "74.15648", "SIDE_BUY"),
        ("1049", "63.55259", "SIDE_BUY"),
        ("1048", "63.61324", "SIDE_BUY"),
    ]

    count = 0
    for i, (exp_price, exp_size, exp_side) in enumerate(expected):
        assert (
            ordersMod.get_order_by_id(lp_ob_orders[count][1]).get("price") == str(add_mprec(exp_price))
            and ordersMod.get_order_by_id(lp_ob_orders[count][1]).get("size") == str(add_pprec(exp_size))
            and ordersMod.get_order_by_id(lp_ob_orders[count][1]).get("side") == exp_side
        )
        count += 1


@pytest.mark.liquidity
@pytest.mark.full
@pytest.mark.parametrize("penalty", [("0.1", "0.5")])
def test_bond_penalty_parameter(context, penalty):
    """
    Change of network parameter market.liquidity.bondPenaltyParameter will immediately
    change the amount by which the bond account will be 'slashed' when a liquidity provider
    has insufficient capital for Vega to make the transfers for their mark to market
    or other settlement movements, and/or margin requirements
    arising from their orders and open positions. (0044-LIME-003)
    """
    governMod.param_change(context, keyChange="market.liquidityV2.bondPenaltyParameter", valChange=penalty[0])

    # setup market
    market = context["market_test_liquidity_provision"]

    orig_insurance_pool_balance = accountsMod.get_market_accounts(
        market_id=market, acct_type="Insurance", asset_id=context["AssetID"]
    )["balance"]

    ruser = submit_penalty_trades(context)[0]

    prev_balance = accountsMod.get_balances(traders=[ruser], type="Bond", market=market, asset=context["AssetID"])[0]
    prev_insurance_pool_balance = accountsMod.get_market_accounts(
        market_id=market, acct_type="Insurance", asset_id=context["AssetID"]
    )["balance"]

    # change the bondPenaltyParamaeter
    governMod.param_change(context, keyChange="market.liquidityV2.bondPenaltyParameter", valChange=penalty[1])

    ruser = submit_penalty_trades(context)[0]

    curr_balance = accountsMod.get_balances(traders=[ruser], type="Bond", market=market, asset=context["AssetID"])[0]
    current_insurance_pool_balance = accountsMod.get_market_accounts(
        market_id=market, acct_type="Insurance", asset_id=context["AssetID"]
    )["balance"]

    logging.info(
        f"orig {orig_insurance_pool_balance=} {prev_insurance_pool_balance=}" f"{current_insurance_pool_balance=}"
    )

    diff1 = int(prev_insurance_pool_balance) - int(orig_insurance_pool_balance)
    diff2 = int(current_insurance_pool_balance) - int(prev_insurance_pool_balance)

    assert diff2 > diff1
    assert diff2 == diff1 * 5  # five times original penalty
    assert prev_balance > curr_balance


def submit_penalty_trades(context):
    # Setup trader with deposit of 10_000
    (ruser, ruser2) = marketsTrading.traders(
        context,
        count=2,
        deposit=True,
        deposit_amount=10000,
        update_balance=True,
        new_trader_set=True,
        trader_type="unique",
    )

    # setup market
    market = context["market_test_liquidity_provision"]

    # create a liquidity provision using trader ruser
    liq_prov = LiquidityProvider(
        market_id=market,
        sla_provider=ruser,
        commit_amount=8000,
        fee="0.5",
        ref=utils.stringRand(10),
    )
    # create provision
    liq_prov.new_provision()

    # place bond slashing orders
    ord_ref, id = ordersMod.iceberg_order_submit(
        context,
        market=market,
        price=1000,
        size=100,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        peak_size="20",
        minimum_visible_size="1",
    )

    # place bond slashing orders
    ord_ref, id = ordersMod.iceberg_order_submit(
        context,
        market=market,
        price=1100,
        size=100,
        side="Sell",
        trader=ruser,
        tforce="GTC",
        peak_size="20",
        minimum_visible_size="1",
    )

    order_profile_dict = [
        {
            "market": market,
            "size": 1000,
            "price": 100,
            "side": "Sell",
            "trader": ruser2,
            "tforce": "GTC",
        },
    ]

    order_profile_dict = [
        {
            "market": market,
            "size": 1100,
            "price": 100,
            "side": "Buy",
            "trader": ruser2,
            "tforce": "GTC",
        },
    ]

    lp_ob_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.cancel_traders_orders(context, traders=[ruser, ruser2])

    return [ruser, ruser2]

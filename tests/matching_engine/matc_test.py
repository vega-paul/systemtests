import pytest

from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod


@pytest.mark.full
@pytest.mark.orderstatus
def test_FOK_order_is_stopped_if_not_completely_filled(context, traders):
    """
    If a complete fill is not possible the order is stopped without trading at all. (0068-MATC-010)
    """
    tr1, tr2 = traders[-2:]
    market = governMod.market(context, create_new=True, reset=True)

    order_profile_dict = [
        {"market": market, "size": 5, "price": 1000, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market, "size": 10, "price": 1000, "side": "Sell", "trader": tr2, "tforce": "FOK"},
    ]

    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    ordersMod.wait_for_order_status(order_ref=results[0][0], status="STATUS_ACTIVE")
    ordersMod.wait_for_order_status(order_ref=results[1][0], status="STATUS_STOPPED")


@pytest.mark.full
@pytest.mark.orderstatus
@pytest.mark.parametrize(
    "tif, timeout",
    [
        ("GTC", None),
        ("GFA", None),
        ("GTT", 300),
    ],
)
def test_self_trade_uncrosses_auction(context, tif, timeout, traders):
    """
    It is possible to self trade to uncross an auction. (0068-MATC-038)
    """
    tr1, tr2 = traders[-2:]
    market = governMod.market(context, create_new=True, prefix="wash_market", reset=True)
    ordersMod.reset_market(context, market, state_reqd="TRADING_MODE_MONITORING_AUCTION")
    marketsTrading.market_check(market, "TRADING_MODE_MONITORING_AUCTION")

    order_profile_dict = [
        # these two will self trade for trader tr1 and uncross the market
        {
            "market": market,
            "size": 10,
            "price": 1050,
            "side": "Buy",
            "trader": tr1,
            "tforce": tif,
            "expireInSecs": timeout,
        },
        {
            "market": market,
            "size": 10,
            "price": 950,
            "side": "Sell",
            "trader": tr1,
            "tforce": tif,
            "expireInSecs": timeout,
        },
        # these will stay on the order book so the market doesn't go into auction again
        {"market": market, "size": 10, "price": 111, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market, "size": 10, "price": 100_111, "side": "Sell", "trader": tr2, "tforce": "GTC"},
        {"market": market, "size": 5, "price": 911, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market, "size": 5, "price": 1211, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    # market should uncross and go continuous at this point
    ordersMod.wait_for_order_status(order_ref=results[0][0], status="STATUS_FILLED")
    ordersMod.wait_for_order_status(order_ref=results[1][0], status="STATUS_FILLED")

    marketsTrading.market_check(market)

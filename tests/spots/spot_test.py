import logging
import pytest
import settings
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.assetsMod import astsMod
from modules.spotMod import spotMod
from modules.utils import utils


@pytest.fixture(autouse=True)
def spot_setup():
    asset_dict = [{"asset_name": "base_asset"}, {"asset_name": "quote_asset"}]
    asset_workers = utils.submit_to_pool(settings.get_context(), astsMod.create_asset, asset_dict, send_context=True)
    settings.context["base_asset"] = asset_workers[0]
    settings.context["quote_asset"] = asset_workers[1]


@pytest.fixture(scope="function")
def spot_market(proposer):
    spot_proposal = spotMod.SpotMarketProposal()
    spot_proposal.propose(proposer)
    spot_market = spotMod.SpotMarket.from_proposal(spot_proposal)
    spot_market.reset_market()
    return spot_market.id  # returns market id


def get_spot_trader_set(context, buy_trd_deposit=100000, sell_trd_deposit=100000):
    """
    generate spot buy and sell traders
    """
    trader_buy = marketsTrading.traders(
        context,
        count=1,
        new_trader_set=True,
        deposit=True,
        trader_type="spot_traders",
        asset_to_deposit="quote_asset",
        deposit_amount=buy_trd_deposit,
    )[0]

    trader_sell = marketsTrading.traders(
        context,
        count=1,
        new_trader_set=True,
        deposit=True,
        trader_type="spot_traders",
        asset_to_deposit="base_asset",
        deposit_amount=sell_trd_deposit,
    )[0]
    return trader_sell, trader_buy


def deposit_trader(context, deposit_amount=None, trader=None, asset_name=None):
    # deposit to trader's account
    astsMod.deposit_asset(context, trader_id=trader, asset_id=context[asset_name], amount=deposit_amount)


@pytest.mark.spot
@pytest.mark.full
@pytest.mark.parametrize(
    "spot_order_vol_price", [(1, 100, 1, 100), (50000, 200, 50000, 200), (2, 1000000, 2, 1000000), (1, 1, 1, 1)]
)
def test_spot_market(context, spot_market, spot_order_vol_price):
    """
    create a spot market for base asset and quoted asset and submit a trade
    Create a Spot for any quote_asset / base_asset pair that are configured in Vega (0080-SPOT-001)
    """

    trader_sell, trader_buy = get_spot_trader_set(context, buy_trd_deposit=100000000, sell_trd_deposit=100000000)

    # sell trader places sell order
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=spot_order_vol_price[2],
        price=spot_order_vol_price[3],
        side="Sell",
        trader=trader_sell,
        tforce="GTC",
    )

    # buy trader places buy order
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=spot_order_vol_price[0],
        price=spot_order_vol_price[1],
        side="Buy",
        trader=trader_buy,
        tforce="GTC",
    )

    logging.info(
        f"spot order details {ord_id_buy=} {ord_id_sell=} {ord_ref_buy=} {ord_ref_sell=} against market {spot_market=}"
    )

    # submitted buy and sell orders are matched and filled against each other
    ordersMod.wait_for_order_status(order_ref=ord_ref_buy, status="STATUS_FILLED")
    ordersMod.wait_for_order_status(order_ref=ord_ref_sell, status="STATUS_FILLED")


@pytest.mark.spot
@pytest.mark.full
def test_submit_multiple_spot_orders(context, spot_market):
    """
    Create a Spot for any quote_asset / base_asset pair that are configured in Vega (0080-SPOT-001)
    multiple traders placing orders to spot market
    """

    trader_sell, trader_buy = get_spot_trader_set(context, buy_trd_deposit=200, sell_trd_deposit=200)
    auxiliary_seller1, auxiliary_buyer1 = get_spot_trader_set(context, buy_trd_deposit=300, sell_trd_deposit=300)
    auxiliary_seller2, auxiliary_buyer2 = get_spot_trader_set(context, buy_trd_deposit=400, sell_trd_deposit=400)

    order_profile_dict = [
        {"market": spot_market, "size": 1, "price": 100, "side": "Sell", "trader": trader_sell, "tforce": "GTC"},
        {"market": spot_market, "size": 1, "price": 100, "side": "Buy", "trader": trader_buy, "tforce": "GTC"},
        {
            "market": spot_market,
            "size": 2,
            "price": 100,
            "side": "Sell",
            "trader": auxiliary_seller1,
            "tforce": "GTC",
        },
        {"market": spot_market, "size": 2, "price": 100, "side": "Buy", "trader": auxiliary_buyer1, "tforce": "GTC"},
        {
            "market": spot_market,
            "size": 3,
            "price": 100,
            "side": "Sell",
            "trader": auxiliary_seller2,
            "tforce": "GTC",
        },
        {"market": spot_market, "size": 3, "price": 100, "side": "Buy", "trader": auxiliary_buyer2, "tforce": "GTC"},
    ]

    submit_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    for order in submit_orders:
        ordersMod.wait_for_order_status(order_ref=order[0], status="STATUS_FILLED")


@pytest.mark.spot
@pytest.mark.full
def test_amend_spot_order(context, spot_market):
    """
    order amend
    """
    spot_market = spot_market

    trader_sell, trader_buy = get_spot_trader_set(context, buy_trd_deposit=3000, sell_trd_deposit=3000)

    # trader_sell @ sell @ size 10 @ price 200
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=10,
        price=200,
        side="Sell",
        trader=trader_sell,
        tforce="GTC",
    )

    # trader_buy @ buy   @ size 10 @ price 100
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=10,
        price=100,
        side="Buy",
        trader=trader_buy,
        tforce="GTC",
    )

    # amend buy order by increasing the price and decreasing the size
    # trader_buy amends order @ buy @ size 8 @ price 200
    ordersMod.amend_order(
        context, market=spot_market, trader=trader_buy, orderId=ord_id_buy, price=200, sizeDelta=-2, status="Filled"
    )

    ordersMod.wait_for_order_status(order_ref=ord_ref_buy, status="STATUS_FILLED")
    ordersMod.wait_for_order_status(order_ref=ord_ref_sell, status="STATUS_ACTIVE")

    # trader_buy @ buy @ size 2 @ price 200
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=2,
        price=200,
        side="Buy",
        trader=trader_buy,
        tforce="GTC",
    )

    ordersMod.wait_for_order_status(order_ref=ord_ref_buy, status="STATUS_FILLED")
    ordersMod.wait_for_order_status(order_ref=ord_ref_sell, status="STATUS_FILLED")


@pytest.mark.spot
@pytest.mark.full
def test_spot_order_cancel(context, spot_market):
    """
    order cancel
    """

    trader_sell, trader_buy = get_spot_trader_set(context)

    # trader_sell @ sell @ size 10 @ price 200
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=10,
        price=200,
        side="Sell",
        trader=trader_sell,
        tforce="GTC",
    )

    # trader_buy @ buy   @ size 10 @ price 100
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=10,
        price=100,
        side="Buy",
        trader=trader_buy,
        tforce="GTC",
    )

    # trader_buy cancels the order
    ordersMod.cancel_order(context, orderId=ord_id_buy, trader=trader_buy, market=spot_market)
    ordersMod.wait_for_order_status(order_ref=ord_ref_buy, status="STATUS_CANCELLED")
    ordersMod.wait_for_order_status(order_ref=ord_ref_sell, status="STATUS_ACTIVE")

    # trader_sell cancels the order
    ordersMod.cancel_order(context, orderId=ord_id_sell, trader=trader_sell, market=spot_market)
    ordersMod.wait_for_order_status(order_ref=ord_ref_buy, status="STATUS_CANCELLED")
    ordersMod.wait_for_order_status(order_ref=ord_ref_sell, status="STATUS_CANCELLED")


@pytest.mark.spot
@pytest.mark.full
def test_insufficient_funds(context, spot_market):
    """
    Parties are unable to place orders they do not have the necessary funds for (0080-SPOT-005)
    """
    trader_sell, trader_buy = get_spot_trader_set(context, buy_trd_deposit=0, sell_trd_deposit=0)

    # sell trader places sell order
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=10,
        price=100,
        side="Sell",
        trader=trader_sell,
        tforce="GTC",
    )

    # buy trader places buy order
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=10,
        price=100,
        side="Buy",
        trader=trader_buy,
        tforce="GTC",
    )

    logging.info(
        f"spot order details {ord_id_buy=} {ord_id_sell=} {ord_ref_buy=} {ord_ref_sell=} against market {spot_market=}"
    )

    # submitted buy and sell orders are matched and filled against each other
    ordersMod.wait_for_order_status(order_ref=ord_ref_buy, status="STATUS_REJECTED")
    ordersMod.wait_for_order_status(order_ref=ord_ref_sell, status="STATUS_REJECTED")
    sell_ord_details = ordersMod.get_order_by_id(orderId=ord_id_sell)
    buy_ord_details = ordersMod.get_order_by_id(orderId=ord_id_buy)
    assert "insufficient_funds" in str(sell_ord_details)
    assert "insufficient_funds" in str(buy_ord_details)

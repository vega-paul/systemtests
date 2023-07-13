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

    traders = marketsTrading.trader_deposits(
        count=2,
        asset_to_deposit=["base_asset", "quote_asset"],
        trader_type="SPOT_TRADERS",
        deposit_amount=[
            spot_order_vol_price[0] * spot_order_vol_price[1] * 5,
            spot_order_vol_price[2] * spot_order_vol_price[3] * 5,
        ],
        new_trader_set=True,
    )

    # sell trader places sell order
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=spot_order_vol_price[2],
        price=spot_order_vol_price[3],
        side="Sell",
        trader=traders[0],
        tforce="GTC",
    )

    # buy trader places buy order
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=spot_order_vol_price[0],
        price=spot_order_vol_price[1],
        side="Buy",
        trader=traders[1],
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

    traders = marketsTrading.trader_deposits(
        count=2,
        deposit=True,
        trader_type="SPOT_TRADERS",
        asset_to_deposit=["base_asset", "quote_asset"],
        deposit_amount=[200, 200],
        new_trader_set=True,
    )
    auxiliary_set1 = marketsTrading.trader_deposits(
        count=2,
        deposit=True,
        asset_to_deposit=["base_asset", "quote_asset"],
        deposit_amount=[300, 300],
        new_trader_set=True,
    )
    auxiliary_set2 = marketsTrading.trader_deposits(
        count=2,
        deposit=True,
        asset_to_deposit=["base_asset", "quote_asset"],
        deposit_amount=[400, 400],
        new_trader_set=True,
    )

    order_profile_dict = [
        {"market": spot_market, "size": 1, "price": 100, "side": "Sell", "trader": traders[1], "tforce": "GTC"},
        {"market": spot_market, "size": 1, "price": 100, "side": "Buy", "trader": traders[0], "tforce": "GTC"},
        {
            "market": spot_market,
            "size": 2,
            "price": 100,
            "side": "Sell",
            "trader": auxiliary_set1[0],
            "tforce": "GTC",
        },
        {"market": spot_market, "size": 2, "price": 100, "side": "Buy", "trader": auxiliary_set1[1], "tforce": "GTC"},
        {
            "market": spot_market,
            "size": 3,
            "price": 100,
            "side": "Sell",
            "trader": auxiliary_set2[0],
            "tforce": "GTC",
        },
        {"market": spot_market, "size": 3, "price": 100, "side": "Buy", "trader": auxiliary_set2[1], "tforce": "GTC"},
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

    traders = marketsTrading.trader_deposits(
        count=2,
        deposit=True,
        trader_type="SPOT_TRADERS",
        asset_to_deposit=["base_asset", "quote_asset"],
        deposit_amount=[3000, 3000],
        new_trader_set=True,
    )

    # trader_sell @ sell @ size 10 @ price 200
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=10,
        price=200,
        side="Sell",
        trader=traders[0],
        tforce="GTC",
    )

    # trader_buy @ buy   @ size 10 @ price 100
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=10,
        price=100,
        side="Buy",
        trader=traders[1],
        tforce="GTC",
    )

    # amend buy order by increasing the price and decreasing the size
    # trader_buy amends order @ buy @ size 8 @ price 200
    ordersMod.amend_order(
        context, market=spot_market, trader=traders[1], orderId=ord_id_buy, price=200, sizeDelta=-2, status="Filled"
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
        trader=traders[1],
        tforce="GTC",
    )

    ordersMod.wait_for_order_status(order_ref=ord_ref_buy, status="STATUS_FILLED")
    ordersMod.wait_for_order_status(order_ref=ord_ref_sell, status="STATUS_FILLED")


@pytest.mark.spot
@pytest.mark.full
def test_spot_order_cancel(context, spot_market, spot_traders):
    """
    An order cancelled by orderID+marketID+partyID will be removed from the order book
    and an order update message will be emitted (0033-OCAN-001)
    """

    spot_traders = marketsTrading.trader_deposits(
        count=2,
        deposit=True,
        trader_type="SPOT_TRADERS",
        asset_to_deposit=["base_asset", "quote_asset"],
        deposit_amount=[3000, 3000],
        new_trader_set=True,
    )

    # trader_sell @ sell @ size 10 @ price 200
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=10,
        price=200,
        side="Sell",
        trader=spot_traders[0],
        tforce="GTC",
    )

    # trader_buy @ buy   @ size 10 @ price 100
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=10,
        price=100,
        side="Buy",
        trader=spot_traders[1],
        tforce="GTC",
    )

    # trader_buy cancels the order
    ordersMod.cancel_order(context, orderId=ord_id_buy, trader=spot_traders[1], market=spot_market)
    ordersMod.wait_for_order_status(order_ref=ord_ref_buy, status="STATUS_CANCELLED")
    ordersMod.wait_for_order_status(order_ref=ord_ref_sell, status="STATUS_ACTIVE")

    # trader_sell cancels the order
    ordersMod.cancel_order(context, orderId=ord_id_sell, trader=spot_traders[0], market=spot_market)
    ordersMod.wait_for_order_status(order_ref=ord_ref_buy, status="STATUS_CANCELLED")
    ordersMod.wait_for_order_status(order_ref=ord_ref_sell, status="STATUS_CANCELLED")


@pytest.mark.spot
@pytest.mark.full
def test_spot_no_funds_general_account(context, spot_market):
    """
    Parties are unable to place orders they do not have the necessary funds for (0080-SPOT-005)
    """

    asset_dict = [{"asset_name": "no_value_asset1"}, {"asset_name": "no_value_asset2"}]
    asset_workers = utils.submit_to_pool(settings.get_context(), astsMod.create_asset, asset_dict, send_context=True)
    settings.context["no_value_asset1"] = asset_workers[0]
    settings.context["no_value_asset2"] = asset_workers[1]

    traders = marketsTrading.trader_deposits(
        count=2,
        trader_type="SPOT_TRADERS_NO_FUNDS",
        asset_to_deposit=["no_value_asset1", "no_value_asset2"],
        deposit_amount=[0, 0],
        new_trader_set=True,
    )

    # sell trader places sell order
    sell_response = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=10,
        price=100,
        side="Sell",
        trader=traders[0],
        tforce="GTC",
        confirm_order=False,
    )

    assert "party has insufficient balance in asset" in utils.find_tx_errors(sell_response["txHash"])[0]
    ordersMod.wait_for_order_status(order_ref=ordersMod.last_order_ref, status="STATUS_REJECTED")

    ordersMod.cancel_all_market_orders(context, market=spot_market)

    buy_response = ordersMod.limit_order_submit(
        context,
        market=spot_market,
        size=10,
        price=100,
        side="Buy",
        trader=traders[1],
        tforce="GTC",
        confirm_order=False,
    )

    assert "party has insufficient balance in asset" in utils.find_tx_errors(buy_response["txHash"])[0]

    ordersMod.wait_for_order_status(order_ref=ordersMod.last_order_ref, status="STATUS_REJECTED")

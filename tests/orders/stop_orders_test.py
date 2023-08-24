import pytest
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.orderMod.ordersMod import limit_order_submit
from tests.API.graphql_test import *
import settings
import logging


@pytest.fixture(scope="function", autouse=True)
def stop_orders_test_setup(context):
    yield
    # Cancel the stop orders if any after each test
    ordersMod.cancel_all_stop_orders()


@pytest.mark.full
@pytest.mark.order_types
@pytest.mark.stop_orders
def test_stop_order_submit(context, market, traders):
    """
    STOP Orders submission
    API end points should be available to query stop orders with all relevant fields. (0014-ORDT-080)
    """
    # First place a stop order for a trader with no open orders or position
    # The stop order will be Rejected
    stop_ord_ref, stop_ord_id = ordersMod.stop_order_submit(
        market_id=market,
        price=1300,
        size=10,
        side="Sell",
        trader=context["traders"][1],
        tforce="FOK",
        expire_in_secs=300,
        rises_above_price=None,
        falls_below_price=None,
        confirm_status="Rejected",
        post_only=False,
        reduce_only=True,
    )

    stop_order = ordersMod.check_stop_order_by_id_and_status(stop_order_id=stop_ord_id[0], status="Rejected")

    # Place an order for a trader , for the stop order to be successful
    ordersMod.limit_order_submit(
        context,
        market=market,
        size=10,
        price=960,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
    )

    stop_ord_ref, stop_ord_id = ordersMod.stop_order_submit(
        market_id=market,
        price=1300,
        size=10,
        side="Sell",
        trader=context["traders"][1],
        tforce="FOK",
        expire_in_secs=300,
        rises_above_price=None,
        falls_below_price=None,
        post_only=False,
        reduce_only=True,
    )

    ordersMod.check_stop_order_by_id_and_status(stop_order_id=stop_ord_id[0], status="Pending")

    # Retrieve the stop orders using graphQl and assert the data
    stop_orders = apiMod.API.execute_graphql_query(stop_orders_query)
    ordersMod.assert_graphql_stop_order_fields(
        stop_orders=stop_orders,
        stop_order_id=stop_ord_id[0],
        expire_in_secs=300,
        expiry_strategy="Cancel",
        trigger_direction="TRIGGER_DIRECTION_RISES_ABOVE",
        trailing_percent=str(0.5),
        trigger_price=None,
        status="Pending",
        market_id=market,
        size=marketsTrading.apply_market_precision(market, 10),
        price=marketsTrading.apply_market_precision(market, 1300),
        side="Sell",
        party_id=settings.context["pubkeys"][context["traders"][1]],
        tforce="FOK",
        ord_ref=stop_ord_ref[0],
        ord_type="Limit",
    )

    ordersMod.stop_order_cancel(
        trader=context["traders"][1],
        stop_ord_id=stop_ord_id[0],
        market_id=market,
        confirm_status="Cancelled",
    )
    # Check and assert that the stop order is Cancelled
    ordersMod.check_stop_order_by_id_and_status(stop_order_id=stop_ord_id[0], status="Cancelled")


@pytest.mark.full
@pytest.mark.order_types
@pytest.mark.stop_orders
def test_stop_order_once_triggered_can_not_be_cancelled(context, market, traders):
    """
    Stop orders once triggered can not be cancelled. (0014-ORDT-078)
    """
    # First retrieve the positions if any for the trader
    party_position_open_volume = int(
        marketsTrading.get_position_size_for_market(party=context["traders"][0], market=market)
    )

    # If a position exists for the trader,then need to ensure that the stop order placed will reduce this position
    # Else , the stop order will be rejected
    stop_order_side = "Sell"
    if party_position_open_volume != 0:
        if party_position_open_volume > 0:
            stop_order_side = "Sell"
        else:
            stop_order_side = "Buy"
    else:
        # Place an order for a trader , for the stop order to be successful
        ordersMod.limit_order_submit(
            context,
            market=market,
            size=10,
            price=960,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )

    md = marketsTrading.get_market_data(marketId=market)
    logging.info(f"Market data before placing stop order is {md}")

    ord_ref, ord_id = ordersMod.stop_order_submit(
        falls_below=False,
        rises_above=True,
        market_id=market,
        price=980,
        size=10,
        side=stop_order_side,
        trader=context["traders"][0],
        tforce="FOK",
        rises_above_price=980,
        falls_below_price=None,
        falls_below_expiry_strategy="Submit",
        post_only=False,
        reduce_only=True,
    )

    # Check that the status of the above stop order is PENDING
    ordersMod.check_stop_order_by_id_and_status(stop_order_id=ord_id[0], status="Pending")

    # Now place 2 matching orders to produce a trade, move the price and trigger the above stop order
    order_profile_dict = [
        {
            "market": market,
            "size": 10,
            "price": 981,
            "side": "Buy",
            "trader": context["traders"][2],
            "tforce": "GTC",
            "confirm_order": True,
        },
        {
            "market": market,
            "size": 10,
            "price": 981,
            "side": "Sell",
            "trader": context["traders"][3],
            "tforce": "GTC",
            "confirm_order": True,
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    assert (
        len(marketsTrading.get_trade_for_orders(order_list, wait_time=20)) == 1
    ), f"Failed to confirm 1 trade from 2 orders submitted"

    # Now check that the stop order has been triggered
    logging.info(f"Fetching stop order for id {ord_id[0]}")
    ordersMod.check_stop_order_by_id_and_status(stop_order_id=ord_id[0], status="Triggered")

    # Now try and cancel the stop order
    # But since we are cancelling an already triggered stop order , the status of the stop order will still be Triggered
    ordersMod.stop_order_cancel(
        trader=context["traders"][0], market_id=market, stop_ord_id=ord_id[0], confirm_status="Triggered"
    )

    # Now once again check the status of the stop order - it should be Triggered
    ordersMod.check_stop_order_by_id_and_status(
        timeout=5, stop_order_id=ord_id[0], status="Triggered", wait_for_no_status_change=True
    )


@pytest.mark.full
@pytest.mark.order_types
@pytest.mark.stop_orders
def test_stop_order_post_only_true_rejected(context, market, traders):
    """
    Stop orders submitted with post_only=True are rejected. (0014-ORDT-074)
    """
    ordersMod.stop_order_submit(
        market_id=market,
        price=1300,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce="FOK",
        expire_in_secs=300,
        rises_above_price=150000000,
        falls_below_price=600,
        post_only=True,
        wallet_error_msg="order_submission.post_only (only valid for persistent orders, only valid for persistent orders)",
    )


@pytest.mark.full
@pytest.mark.order_types
@pytest.mark.stop_orders
@pytest.mark.parametrize(
    "order_param",
    [
        (0, 0.5, 600, 0.5, "stop_orders_submission.rises_below.trigger.price (must be positive)"),
        (-100, 0.5, 600, 0.5, "stop_orders_submission.rises_below.trigger.price (must be positive)"),
        (1200, 0.5, 0, 0.5, "stop_orders_submission.falls_below.trigger.price (must be positive)"),
        (1200, 0.5, -600, 0.5, "stop_orders_submission.falls_below.trigger.price (must be positive)"),
        (
            None,
            0,
            None,
            0.5,
            "stop_orders_submission.rises_below.trigger.trailing_percent_offset (must be between 0 and 1)",
        ),
        (
            None,
            -1,
            None,
            0.5,
            "stop_orders_submission.rises_below.trigger.trailing_percent_offset (must be between 0 and 1)",
        ),
        (
            None,
            0.5,
            None,
            0,
            "stop_orders_submission.falls_below.trigger.trailing_percent_offset (must be between 0 and 1)",
        ),
        (
            None,
            0.5,
            None,
            -0.5,
            "stop_orders_submission.falls_below.trigger.trailing_percent_offset (must be between 0 and 1)",
        ),
    ],
    indirect=True,
)
def test_stop_order_invalid_values_for_trigger_price_trailing_percentage_rejected(
    context, market, traders, order_param
):
    """
    Stop orders submitted with invalid values for trigger price (0, negative values)
    and trailing percentage (0, negative values) are rejected. (0014-ORDT-075)
    """
    ordersMod.stop_order_submit(
        market_id=market,
        price=1300,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce="FOK",
        expire_in_secs=300,
        rises_above_price=order_param[0],
        rises_above_trailing_percent=order_param[1],
        falls_below_price=order_param[2],
        falls_below_trailing_percent=order_param[3],
        reduce_only=True,
        wallet_error_msg=order_param[4],
    )


@pytest.mark.full
@pytest.mark.order_types
@pytest.mark.stop_orders
def test_stop_order_invalid_expiry_rejected(context, market, traders):
    """
    Stop orders submitted with expiry in the past are rejected. (0014-ORDT-076)
    """
    ordersMod.stop_order_submit(
        market_id=market,
        price=1300,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce="FOK",
        expire_in_secs=-300,
        rises_above_price=150000000,
        falls_below_price=600,
        confirm_status="Rejected",
        reduce_only=True,
    )


@pytest.mark.full
@pytest.mark.order_types
@pytest.mark.stop_orders
def test_stop_order_tif_gfa_rejected(context, market, traders):
    """
    GFA Stop orders submitted are rejected. (0014-ORDT-077)
    """
    ordersMod.stop_order_submit(
        market_id=market,
        price=1300,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce="GFA",
        expire_in_secs=300,
        rises_above_price=150000000,
        falls_below_price=600,
        reduce_only=True,
        wallet_error_msg="order_submission.reduce_only (only valid for non-persistent orders, only valid for non-persistent orders)",
    )


@pytest.mark.full
@pytest.mark.order_types
@pytest.mark.stop_orders
def test_stop_order_with_no_rises_above_and_no_falls_below_rejected(context, market, traders):
    """
    Stop Order with NO rises above and falls below is rejected.
    """
    ordersMod.stop_order_submit(
        falls_below=False,
        rises_above=False,
        market_id=market,
        price=1300,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce="FOK",
        expire_in_secs=300,
        rises_above_price=150000000,
        falls_below_price=600,
        reduce_only=True,
        wallet_error_msg="must have at least one of rises above or falls below",
    )

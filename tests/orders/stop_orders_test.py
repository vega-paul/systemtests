import time
import pytest
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.apiMod import apiMod
from modules.utils import utils
import settings
import logging


@pytest.mark.order_types
@pytest.mark.stop_orders
@pytest.mark.parametrize(
    "order_param",
    [
        ("FOK", 0, "Pending"),
    ],
    indirect=True,
)
def test_stop_order_once_triggered_can_not_be_cancelled(context, market, traders, order_param):
    """
    STOP Orders submission
    """
    # Place an order for a trader , for the stop order to be successful
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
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
        side="Sell",
        trader=context["traders"][0],
        tforce=order_param[0],
        expireInSecs=order_param[1],
        rises_above_price=980,
        falls_below_price=None,
        falls_below_expiry_strategy="Submit",
        confirm_order=False,
        confirm_datanode=True,
        confirm_status=order_param[2],
        post_only=False,
        reduce_only=True,
    )

    # Check that the status of the above stop order is PENDING
    stop_order = ordersMod.get_stop_order_by_id(stop_order_id=ord_id[0], status="Pending")

    # Now place 2 matching orders to produce a trade, move the price and trigger the above stop order
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=market,
        size=10,
        price=981,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTC",
    )

    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=market,
        size=10,
        price=981,
        side="Sell",
        trader=context["traders"][3],
        tforce="GTC",
    )

    # Now check that the stop order has been triggered
    logging.info(f"Fetching stop order for id {ord_id[0]}")
    stop_order = ordersMod.get_stop_order_by_id(stop_order_id=ord_id[0], status="Triggered")

    # Now try and cancel the stop order
    ordersMod.stop_order_cancel(trader=context["traders"][0], market_id=market, stop_ord_id=ord_id[0])

    # Now once again check the status of the stop order - it should be Triggered
    stop_order = ordersMod.get_stop_order_by_id(stop_order_id=ord_id[0], status="Triggered")


def test_get_stop_order(context):
    all_stop_orders = ordersMod.get_all_stop_orders(status="Cancelled", assert_response=False)
    stop_order = ordersMod.get_stop_order_by_id(assert_response=False)


@pytest.mark.order_types
@pytest.mark.stop_orders
@pytest.mark.parametrize(
    "order_param",
    [
        ("FOK", 300, True),
    ],
    indirect=True,
)
def test_stop_order_submit(context, market, traders, order_param):
    """
    STOP Orders submission
    """
    # Place an order for a trader , for the stop order to be successful
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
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

    ord_ref, id = ordersMod.stop_order_submit(
        context,
        market_id=market,
        price=1300,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce=order_param[0],
        expireInSecs=order_param[1],
        rises_above_price=None,
        falls_below_price=None,
        confirm_order=False,
        confirm_status=order_param[2],
        post_only=False,
        reduce_only=True,
    )

    time.sleep(3)
    ordersMod.stop_order_cancel(trader=context["traders"][0], market_id=market)
    logging.info("Finished ")
    time.sleep(5)


@pytest.mark.order_types
@pytest.mark.stop_orders
@pytest.mark.parametrize(
    "order_param",
    [
        ("FOK", 3000, True),
    ],
    indirect=True,
)
def test_stop_order_submit_api_bugs(context, market, traders, order_param):
    """
    STOP Orders submission
    """
    # Place an order for a trader , for the stop order to be successful
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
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

    ord_ref, id = ordersMod.stop_order_submit(
        context,
        market_id=market,
        price=1300,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce=order_param[0],
        expireInSecs=order_param[1],
        rises_above_price=None,
        falls_below_price=None,
        confirm_order=False,
        confirm_status=order_param[2],
        post_only=False,
        reduce_only=True,
    )

    ord_ref, id = ordersMod.stop_order_submit(
        context,
        market_id=market,
        price=1400,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce=order_param[0],
        expireInSecs=order_param[1],
        rises_above_price=None,
        falls_below_price=None,
        confirm_order=False,
        confirm_status=order_param[2],
        post_only=False,
        reduce_only=True,
    )

    ord_ref, id = ordersMod.stop_order_submit(
        context,
        market_id=market,
        price=1500,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce=order_param[0],
        expireInSecs=order_param[1],
        rises_above_price=None,
        falls_below_price=None,
        confirm_order=False,
        confirm_status=order_param[2],
        post_only=False,
        reduce_only=True,
    )

    # Retrieve the stop orders
    stop_orders_grpc = ordersMod.get_all_stop_orders(assert_response=False)
    logging.info(f"Stop orders retrieved via gRPC is {stop_orders_grpc}")

    # Try graphql
    stop_orders_graphql_query = "query AllStopOrders {stopOrders  {edges {node {id status }}}}"
    stop_orders_graphql = apiMod.API.execute_graphql_query(stop_orders_graphql_query)
    logging.info(f"Stop orders retrieved via graphql is {stop_orders_graphql}")

    # Try REST
    stop_orders_rest = apiMod.api.get_rest(
        rest_base_url=settings.get_base_url()["data_rest_url"], urls=["/api/v2/stoporders"]
    )
    logging.info(f"Stop orders retrieved via REST is {stop_orders_rest.text}")

    # Now try and fetch the individual stop order by ID
    stop_order_id = stop_orders_graphql["stopOrders"]["edges"][0]["node"]["id"]
    stop_order = ordersMod.get_stop_order_by_id(stop_order_id=stop_order_id, assert_response=False)
    ordersMod.assert_stop_order_fields(stop_order, root_element="order")
    logging.info(f"GetStopOrder Stop orders retrieved via gRPC is {stop_order}")


@pytest.mark.consensus_failure
@pytest.mark.parametrize(
    "order_param",
    [
        ("FOK", 30, True),
    ],
    indirect=True,
)
def test_stop_order_submit_triggering_bug_1(context, market, traders, order_param):
    """
    STOP Orders submission
    """
    # Place an order for a trader , for the stop order to be successful
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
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

    ord_ref, id = ordersMod.stop_order_submit(
        context,
        market_id=market,
        price=1300,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce=order_param[0],
        expireInSecs=order_param[1],
        rises_above_price=150000000,
        falls_below_price=600,
        confirm_order=False,
        confirm_status=order_param[2],
        post_only=False,
        reduce_only=True,
    )

    stop_order_events = utils.scan_events(settings.busEventTypeDict.get("StopOrder")["Name"], OnlyFirstOrder=False)
    logging.info(f" Stop Order events - {stop_order_events}")

    # Retrieve the stop orders
    stop_orders_grpc = ordersMod.get_all_stop_orders(status="Pending", assert_response=False)
    logging.info(f"Stop orders retrieved via gRPC is {stop_orders_grpc}")

    # Try graphql
    stop_orders_graphql_query = "query AllStopOrders {stopOrders  {edges {node {id}}}}"
    stop_orders_graphql = apiMod.API.execute_graphql_query(stop_orders_graphql_query)
    logging.info(f"Stop orders retrieved via graphql is {stop_orders_graphql}")

    # Try REST
    stop_orders_rest = apiMod.api.get_rest(
        rest_base_url=settings.get_base_url()["data_rest_url"], urls=["/api/v2/stoporders"]
    )
    logging.info(f"Stop orders retrieved via REST is {stop_orders_rest.text}")

    time.sleep(45)

    # Retrieve the stop orders
    stop_orders_grpc = ordersMod.get_all_stop_orders(status="Expired", assert_response=False)
    logging.info(f"Stop orders retrieved via gRPC is {stop_orders_grpc}")

    # Try graphql
    stop_orders_graphql_query = "query AllStopOrders {stopOrders  {edges {node {id status }}}}"
    stop_orders_graphql = apiMod.API.execute_graphql_query(stop_orders_graphql_query)
    logging.info(f"Stop orders retrieved via graphql is {stop_orders_graphql}")

    # Try REST
    stop_orders_rest = apiMod.api.get_rest(
        rest_base_url=settings.get_base_url()["data_rest_url"], urls=["/api/v2/stoporders"]
    )
    logging.info(f"Stop orders retrieved via REST is {stop_orders_rest.text}")


@pytest.mark.parametrize(
    "order_param",
    [
        ("FOK", 300, True),
    ],
    indirect=True,
)
def test_stop_order_submit_cancellation_bug(context, market, traders, order_param):
    """
    STOP Orders submission
    """
    # Place an order for a trader , for the stop order to be successful
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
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

    ord_ref, id = ordersMod.stop_order_submit(
        context,
        market_id=market,
        price=1300,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce=order_param[0],
        expireInSecs=order_param[1],
        rises_above_price=None,
        falls_below_price=None,
        confirm_order=False,
        confirm_status=order_param[2],
        post_only=False,
        reduce_only=True,
    )

    stop_order_events = utils.scan_events(settings.busEventTypeDict.get("StopOrder")["Name"], OnlyFirstOrder=False)
    logging.info(f" Stop Order events before cancellation - {stop_order_events}")

    time.sleep(3)
    ordersMod.stop_order_cancel(trader=context["traders"][0], market_id=market)
    logging.info("Finished ")
    time.sleep(5)

    stop_order_events = utils.scan_events(settings.busEventTypeDict.get("StopOrder")["Name"], OnlyFirstOrder=False)
    logging.info(f" Stop Order events after cancellation - {stop_order_events}")


@pytest.mark.full
@pytest.mark.order_types
@pytest.mark.stop_orders
def test_stop_order_post_only_true_rejected(context, market, traders):
    """
    Stop orders submitted with post_only=True are rejected. (0014-ORDT-074)
    """
    ord_ref, id = ordersMod.stop_order_submit(
        context,
        market_id=market,
        price=1300,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce="FOK",
        expireInSecs=300,
        rises_above_price=150000000,
        falls_below_price=600,
        confirm_order=True,
        confirm_status=True,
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
def test_stop_order_post_only_true_rejected(context, market, traders, order_param):
    """
    Stop orders submitted with invalid values for trigger price (0, negative values)
    and trailing percentage (0, negative values) are rejected. (0014-ORDT-075)
    """
    ord_ref, id = ordersMod.stop_order_submit(
        context,
        market_id=market,
        price=1300,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce="FOK",
        expireInSecs=300,
        rises_above_price=order_param[0],
        rises_above_trailing_percent=order_param[1],
        falls_below_price=order_param[2],
        falls_below_trailing_percent=order_param[3],
        confirm_order=True,
        confirm_status=True,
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
    ord_ref, id = ordersMod.stop_order_submit(
        context,
        market_id=market,
        price=1300,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce="FOK",
        expireInSecs=-300,
        rises_above_price=150000000,
        falls_below_price=600,
        confirm_order=True,
        confirm_status=True,
        reduce_only=True,
        wallet_error_msg="stop_orders_submission.falls_below.expires_at (must be positive), stop_orders_submission.rises_below.expires_at (must be positive)",
    )


@pytest.mark.full
@pytest.mark.order_types
@pytest.mark.stop_orders
def test_stop_order_tif_gfa_rejected(context, market, traders):
    """
    GFA Stop orders submitted are rejected. (0014-ORDT-077)
    """
    ord_ref, id = ordersMod.stop_order_submit(
        context,
        market_id=market,
        price=1300,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce="GFA",
        expireInSecs=300,
        rises_above_price=150000000,
        falls_below_price=600,
        confirm_order=True,
        confirm_status=True,
        reduce_only=True,
        wallet_error_msg="order_submission.reduce_only (only valid for non-persistent orders, only valid for non-persistent orders)",
    )

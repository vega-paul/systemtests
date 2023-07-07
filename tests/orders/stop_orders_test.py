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


@pytest.mark.consensus_failure
@pytest.mark.parametrize(
    "order_param",
    [
        ("FOK", 300, True),
        ("IOC", 200, True),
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
    time.sleep(10)


@pytest.mark.consensus_failure
@pytest.mark.parametrize(
    "order_param",
    [
        ("FOK", 300, True),
        ("IOC", 200, True),
    ],
    indirect=True,
)
def test_stop_order_submit_triggering_bug_2(context, market, traders, order_param):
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
    time.sleep(10)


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

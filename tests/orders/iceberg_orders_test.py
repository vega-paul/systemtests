import time
import pytest
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.utils import utils
import settings
import logging


@pytest.fixture(autouse=True, scope="module")
def setup(context):
    marketsTrading.traders(context, count=1, deposit=True, new_trader_set=True)
    governMod.market(context, create_new=True)


@pytest.mark.full
@pytest.mark.order_types
@pytest.mark.iceberg
@pytest.mark.parametrize(
    "order_param",
    [
        ("GTC", 0, True),
        ("GTT", 300, True),
        ("GFN", 0, True),
    ],
    indirect=True,
)
def test_iceberg_order_submit(context, market, order_param):
    """
    A persistent (GTC, GTT, GFA, GFN) iceberg order that is not crossed with the order book is included in the order book with order book volume == initial peak size. No trades are generated (0014-ORDT-007)
    API end points showing market-depth or price-level volume should include the full volume of iceberg orders (0014-ORDT-070)
    """
    total_size = 100
    peak_size = 10
    minimum_visible_size = 5
    price = 950

    market_volume_before_iceberg = marketsTrading.get_market_volume_for_price(
        market_id=market, price=marketsTrading.apply_market_precision(market, price)
    )

    ord_ref, id = ordersMod.iceberg_order_submit(
        context,
        market=market,
        price=price,
        size=total_size,
        side="Buy",
        trader=context["traders"][0],
        tforce=order_param[0],
        expireInSecs=order_param[1],
        confirm_order=True,
        confirm_status=order_param[2],
        peak_size=peak_size,
        minimum_visible_size=minimum_visible_size,
        post_only=False,
        reduce_only=False,
    )

    iceberg_order = ordersMod.Get_Order_ByRef(ord_ref)
    logging.info(iceberg_order["icebergOrder"])
    iceberg_details = iceberg_order["icebergOrder"]

    assert iceberg_order["size"] == str(marketsTrading.apply_position_precision(market, total_size))
    assert iceberg_order["remaining"] == str(marketsTrading.apply_position_precision(market, peak_size))
    assert iceberg_details["reservedRemaining"] == str(
        marketsTrading.apply_position_precision(market, (total_size - peak_size))
    )
    assert iceberg_details["peakSize"] == str(marketsTrading.apply_position_precision(market, peak_size))
    assert iceberg_details["minimumVisibleSize"] == str(
        marketsTrading.apply_position_precision(market, minimum_visible_size)
    )

    market_volume_after_iceberg = marketsTrading.get_market_volume_for_price(
        market_id=market, price=marketsTrading.apply_market_precision(market, price)
    )
    # Check if the updated volume includes the full volume of iceberg orders
    assert market_volume_after_iceberg == market_volume_before_iceberg + marketsTrading.apply_position_precision(
        market, total_size
    ), f"Total volume after placing iceberg orders is incorrect."


@pytest.mark.full
@pytest.mark.order_types
@pytest.mark.iceberg
@pytest.mark.parametrize(
    "order_param",
    [
        (True, True, "order_submission.post_only (cannot be true at the same time as order_submission.reduce_only)"),
        (True, False, None),
        (
            False,
            True,
            "order_submission.reduce_only (only valid for non-persistent orders, iceberg order must not be reduce-only)",
        ),
        (False, False, None),
    ],
    indirect=True,
)
def test_iceberg_order_execution_flags(context, order_param, market):
    """
    An iceberg post only order can be submitted (0014-ORDT-009)
    An iceberg reduce only order is rejected (0014-ORDT-010)
    A reduce-only iceberg order with any TIF is rejected with a valid error message (0014-ORDT-018)
    """
    total_size = 100
    peak_size = 10
    minimum_visible_size = 5

    post_only = order_param[0]
    reduce_only = order_param[1]
    error_message = order_param[2]

    ord_ref, id = ordersMod.iceberg_order_submit(
        context,
        market=market,
        price=950,
        size=total_size,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=300,
        confirm_order=True,
        peak_size=peak_size,
        minimum_visible_size=minimum_visible_size,
        post_only=post_only,
        reduce_only=reduce_only,
        wallet_error_msg=error_message,
    )

    if ord_ref:
        iceberg_order = ordersMod.Get_Order_ByRef(ord_ref)
        logging.info(iceberg_order["icebergOrder"])
        iceberg_details = iceberg_order["icebergOrder"]

        assert iceberg_order["size"] == str(marketsTrading.apply_position_precision(market, total_size))
        assert iceberg_order["remaining"] == str(marketsTrading.apply_position_precision(market, peak_size))
        assert iceberg_details["reservedRemaining"] == str(
            marketsTrading.apply_position_precision(market, (total_size - peak_size))
        )
        assert iceberg_details["peakSize"] == str(marketsTrading.apply_position_precision(market, peak_size))
        assert iceberg_details["minimumVisibleSize"] == str(
            marketsTrading.apply_position_precision(market, minimum_visible_size)
        )


@pytest.mark.full
@pytest.mark.order_types
@pytest.mark.iceberg
@pytest.mark.parametrize(
    "order_param",
    [
        ("IOC", 0, "order_submission.time_in_force (iceberg order must be a persistent order)"),
        ("FOK", 0, "order_submission.time_in_force (iceberg order must be a persistent order)"),
    ],
    indirect=True,
)
def test_iceberg_limit_order_with_non_persistent_tif(context, order_param, market):
    """
    An iceberg order with a non persistent TIF (IOC, FOK) is rejected with a valid error message (0014-ORDT-016)
    """
    total_size = 100
    peak_size = 10
    minimum_visible_size = 5

    tif = order_param[0]
    expiry = order_param[1]
    error_message = order_param[2]

    ord_ref, id = ordersMod.iceberg_order_submit(
        context,
        market=market,
        price=950,
        size=total_size,
        side="Buy",
        trader=context["traders"][0],
        tforce=tif,
        expireInSecs=expiry,
        confirm_order=True,
        peak_size=peak_size,
        minimum_visible_size=minimum_visible_size,
        post_only=False,
        reduce_only=False,
        wallet_error_msg=error_message,
    )


@pytest.mark.full
@pytest.mark.order_types
@pytest.mark.iceberg
@pytest.mark.parametrize(
    "order_param",
    [
        (
            "GTC",
            0,
            "order_submission.time_in_force (is expected to be of type FOK or IOC when order is of type MARKET)",
        ),
        (
            "GTT",
            9,
            "order_submission.time_in_force (is expected to be of type FOK or IOC when order is of type MARKET)",
        ),
        (
            "GFA",
            0,
            "order_submission.time_in_force (is expected to be of type FOK or IOC when order is of type MARKET)",
        ),
        (
            "GFN",
            0,
            "order_submission.time_in_force (is expected to be of type FOK or IOC when order is of type MARKET)",
        ),
        ("IOC", 0, "order_submission.time_in_force (iceberg order must be a persistent order)"),
        ("IOC", 0, "order_submission.time_in_force (iceberg order must be a persistent order)"),
    ],
    indirect=True,
)
def test_iceberg_market_order(context, order_param, market):
    """
    An iceberg market order with any TIF is rejected with a valid error message (0014-ORDT-017)
    """
    total_size = 100
    peak_size = 10
    minimum_visible_size = 5

    tif = order_param[0]
    expiry = order_param[1]
    error_message = order_param[2]

    ord_ref, id = ordersMod.iceberg_order_submit(
        context,
        market=market,
        price=950,
        ordtype="Market",
        size=total_size,
        side="Buy",
        trader=context["traders"][0],
        tforce=tif,
        expireInSecs=expiry,
        confirm_order=True,
        peak_size=peak_size,
        minimum_visible_size=minimum_visible_size,
        post_only=False,
        reduce_only=False,
        wallet_error_msg=error_message,
    )


@pytest.mark.full
@pytest.mark.order_types
@pytest.mark.iceberg
@pytest.mark.parametrize(
    "order_param",
    [
        (
            1000000,
            10000000,
            500000,
            "order_submission.iceberg_opts.peak_size (must be <= order_submission.size)",
        ),
        (10000000, 1000000, -1, "Value out of range:"),
        (10000000, -1, 500000, "Value out of range:"),
        (
            10000000,
            100000,
            500000,
            "order_submission.iceberg_opts.peak_size (must be >= order_submission.iceberg_opts.minimum_visible_size)",
        ),
    ],
    indirect=True,
)
def test_iceberg_order_size_validations(context, order_param, market):
    """
    An iceberg order with initial peak size greater than the total order size is rejected with a valid error message (0014-ORDT-020)
    An iceberg order with minimum peak size less than 0 is rejected with a valid error message (0014-ORDT-021)
    An iceberg order with minimum peak size greater than initial peak size is rejected with a valid error message (0014-ORDT-022)
    """
    total_size = order_param[0]
    peak_size = order_param[1]
    minimum_visible_size = order_param[2]
    error_message = order_param[3]

    ord_ref, id = ordersMod.iceberg_order_submit(
        context,
        market=market,
        price=95000000,
        size=total_size,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTT",
        expireInSecs=300,
        confirm_order=True,
        peak_size=peak_size,
        minimum_visible_size=minimum_visible_size,
        post_only=False,
        reduce_only=False,
        wallet_error_msg=error_message,
        already_scaled=True,
    )

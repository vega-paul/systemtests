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


@pytest.mark.order_types
@pytest.mark.iceberg
def test_iceberg_order_submit(context, market):
    """
    Submit iceberg order -
    """
    total_size = 100
    initial_peak_size = 10
    minimum_peak_size = 5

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
        initial_peak_size=initial_peak_size,
        minimum_peak_size=minimum_peak_size,
        post_only=False,
        reduce_only=False,
    )

    iceberg_order = ordersMod.Get_Order_ByRef(ord_ref)
    logging.info(iceberg_order["icebergOrder"])
    iceberg_details = iceberg_order["icebergOrder"]

    assert iceberg_order["size"] == str(marketsTrading.apply_position_precision(market, total_size))
    assert iceberg_order["remaining"] == str(marketsTrading.apply_position_precision(market, initial_peak_size))
    assert iceberg_details["reservedRemaining"] == str(
        marketsTrading.apply_position_precision(market, (total_size - initial_peak_size))
    )
    assert iceberg_details["initialPeakSize"] == str(marketsTrading.apply_position_precision(market, initial_peak_size))
    assert iceberg_details["minimumPeakSize"] == str(marketsTrading.apply_position_precision(market, minimum_peak_size))

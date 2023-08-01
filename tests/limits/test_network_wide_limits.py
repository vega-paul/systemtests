import logging

import pytest
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.utils import utils
from settings import PROPOSAL_BASE_TIME


@pytest.mark.full
@pytest.mark.market_data
def test_network_wide_limits(context, traders, proposer):
    """
    Ensure that no more than maxPeggedOrders can be active across all markets.
    Covers 0078-NWLI-001, 0078-NWLI-002, 0078-NWLI-003, 0078-NWLI-004
    """

    # discover pegged order count now and set NP accordingly to allow test to run
    # allow only 2 pegged orders across all markets

    three_traders = traders[:3]
    pub_keys = [context["pubkeys"][x] for x in three_traders]

    markets = [governMod.market(context, create_new=True, reset=True, continuous=True) for _ in three_traders]
    number_of_current_active_peggs = len(ordersMod.active_pegged_orders(markets))

    governMod.param_change(
        context, keyChange="limits.markets.maxPeggedOrders", valChange=str(number_of_current_active_peggs + 2)
    )

    # cancel all orders on traders to be used
    ordersMod.cancel_traders_orders(context, three_traders)

    # get the number of orders for all traders - all have none
    active_order_statuses = ["STATUS_ACTIVE", "STATUS_PARKED"]
    for k in pub_keys:
        orders = ordersMod.GetOrdersByParty(k)["orders"]
        for ord in orders:
            assert ord["status"] not in active_order_statuses, f"Found active order"

    # submit the first 2 pegged orders, expect success
    order_profile_dict = [
        {
            "market": markets[0],
            "pegOffset": 50,
            "pegRef": "bestBidPrice",
            "side": "Buy",
            "trader": three_traders[0],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": markets[1],
            "pegOffset": 100,
            "pegRef": "bestBidPrice",
            "side": "Buy",
            "trader": three_traders[1],
            "tforce": "GTC",
            "confirm_status": "Active",
        },
    ]
    [(_, ord_id1), (_, ord_id2)] = utils.submit_to_pool(context, ordersMod.pegged_order_submit, order_profile_dict)

    number_of_active_peggs = len(ordersMod.active_pegged_orders(markets))
    assert number_of_active_peggs == number_of_current_active_peggs + 2

    # submit another pegged order, expect failure
    order_profile_dict = [
        {
            "market": markets[2],
            "pegOffset": 150,
            "pegRef": "bestOfferPrice",
            "side": "Sell",
            "trader": three_traders[2],
            "tforce": "GTC",
            "confirm_order": False,
            "error_msg": "OrderError: too many pegged orders",
        }
    ]
    utils.submit_to_pool(context, ordersMod.pegged_order_submit, order_profile_dict)

    # now change the max pegged orders to allow one more
    number_of_active_peggs = len(ordersMod.active_pegged_orders(markets))
    governMod.param_change(
        context, keyChange="limits.markets.maxPeggedOrders", valChange=str(number_of_active_peggs + 1)
    )

    # submit another pegged order, expect success
    order_profile_dict = [
        {
            "market": markets[2],
            "pegOffset": 150,
            "pegRef": "bestOfferPrice",
            "side": "Sell",
            "trader": three_traders[2],
            "tforce": "GTC",
            "confirm_status": "Active",
        }
    ]
    utils.submit_to_pool(context, ordersMod.pegged_order_submit, order_profile_dict)

    # lets cancel the first pegged order from market[0] and add a new pegged order for markets[1]
    ordersMod.cancel_order(context, trader=three_traders[0], market=markets[0], orderId=ord_id1, confirm_cancel=True)

    order_profile_dict = [
        {
            "market": markets[1],
            "pegOffset": 150,
            "pegRef": "bestOfferPrice",
            "side": "Sell",
            "trader": traders[0],
            "tforce": "GTC",
            "confirm_status": "Active",
        }
    ]
    [(_, ord_id4)] = utils.submit_to_pool(context, ordersMod.pegged_order_submit, order_profile_dict)

    # decrease the limit number
    number_of_active_peggs = len(ordersMod.active_pegged_orders(markets))
    governMod.param_change(
        context, keyChange="limits.markets.maxPeggedOrders", valChange=str(number_of_active_peggs - 1)
    )

    # we're already above the limit so if we try to submit a new pegged order we don't expect it to go through
    # trader2 has 1 order, so lets try to submit a new one
    ordersMod.pegged_order_submit(
        context,
        market=markets[0],
        size=8,
        side="Buy",
        trader=three_traders[2],
        tforce="GTC",
        pegRef="bestBidPrice",
        pegOffset=0,
        confirm_order=False,
        error_msg="OrderError: too many pegged orders",
    )

    # cancel 2 orders
    ordersMod.cancel_order(context, trader=three_traders[1], market=markets[1], orderId=ord_id2, confirm_cancel=True)
    ordersMod.cancel_order(context, trader=three_traders[0], market=markets[1], orderId=ord_id4, confirm_cancel=True)

    number_of_active_peggs = len(ordersMod.active_pegged_orders(markets))
    current_limit = networkMod.get_network_param("limits.markets.maxPeggedOrders").network_parameter.value
    logging.info(
        f"After cancelling two pegged orders we now have {number_of_active_peggs} active pegged orders left on the book and {current_limit=}"
    )

    # now that we only have one active order we can submit another pegged order
    ordersMod.pegged_order_submit(
        context,
        market=markets[0],
        size=8,
        side="Buy",
        trader=three_traders[2],
        tforce="GTC",
        pegRef="bestBidPrice",
        pegOffset=12,
        confirm_order=True,
        confirm_status="Active",
    )

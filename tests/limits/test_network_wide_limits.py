import pytest
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.utils import utils
from settings import PROPOSAL_BASE_TIME


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/8933")
@pytest.mark.full
@pytest.mark.market_data
def test_network_wide_limits(context, traders, proposer):
    """
    Ensure that no more than maxPeggedOrders can be active across all markets.
    Covers 0078-NWLI-001, 0078-NWLI-002, 0078-NWLI-003, 0078-NWLI-004
    """
    # allow only 2 pegged orders across all markets
    governMod.param_change(context, keyChange="limits.markets.maxPeggedOrders", valChange="8")  # includes all LP pegs

    three_traders = traders[:3]
    pub_keys = [context["pubkeys"][x] for x in three_traders]

    markets = [governMod.market(context, create_new=True, reset=True, continuous=True) for _ in three_traders]

    # cancel all orders on traders to be used
    ordersMod.cancel_traders_orders(context, three_traders)

    # get the number of orders for all traders - all have none
    active_order_statuses = ["STATUS_ACTIVE", "STATUS_PARKED"]
    for k in pub_keys:
        orders = ordersMod.GetOrdersByParty(k)["orders"]
        for ord in orders:
            assert ord["status"] not in active_order_statuses, f"Found active order"

    number_of_active_peggs = ordersMod.active_pegged_orders(markets)
    assert len(number_of_active_peggs) == 6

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

    # now change the max pegged orders to 3
    governMod.param_change(context, keyChange="limits.markets.maxPeggedOrders", valChange="3")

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

    # at this point we have 3 pegged order (one per market)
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

    # decrease the number to 2 (we have 3 pegged orders active)
    governMod.param_change(context, keyChange="limits.markets.maxPeggedOrders", valChange="2")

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

import time

import pytest

from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.utils import utils
from settings import busEventTypeDict
import logging
from managers import layer

prep_data = layer.Prep_data()

context = {}


def add_mprec(amount, market=None, ovr=None):
    market = prep_data.context['MarketID'] if market is None else market
    return marketsTrading.apply_market_precision(market=market, price=amount, market_precision=ovr)


@pytest.fixture(autouse=True, scope='module')
def setup(context):
    prep_data.traders(context, count=3, deposit=True, new_trader_set=True)
    prep_data.market(context, create_new=True)
    prep_data.context = context['MarketID']
    prep_data.context = context
    return


@pytest.mark.full
@pytest.mark.order_types
def test_gtc_limit_order(
        context
):
    """
    Test to satisfy Acceptance Criteria - 0014-ORDT-001
    A GTC Limit Order not crossed with order book stays on the book as Active
    """
    # Reset the market
    ordersMod.reset_market(context, market=context["MarketID"])

    # Get Trades for Market to assert after the orders have been placed
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    no_of_market_trades = len(market_trades)
    logging.info(f"Number of trades for market is {no_of_market_trades}")

    # Submit a GTC Limit Order that doesn't cross with the order book
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=context["MarketID"],
                                               price=950,
                                               size=1,
                                               side="Buy",
                                               trader=context["traders"][0],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    # Check that the Order status is Active
    assert ordersMod.find_and_verify_order_event(context,
                                        market=context["MarketID"],
                                        trader=context["traders"][0],
                                        size=1,
                                        price=950,
                                        status="Active",
                                        ordRef=ord_ref,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )

    # Check that NO trades have been generated - this is ONLY an additional check
    # To satisfy the acceptance criteria
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    assert len(
        market_trades) == no_of_market_trades, f"Expected {no_of_market_trades} trades but received {len(market_trades)} trades"

    logging.info(f" A valid GTC Limit Order that's uncrossed with the book stays Active.")



@pytest.mark.full
@pytest.mark.order_types
def test_gtt_limit_order(
        context
):
    """
    Test to satisfy Acceptance Criteria - 0014-ORDT-001
    A GTT Limit Order not crossed with order book stays on the book as Active
    """
    # Reset the market
    ordersMod.reset_market(context, market=context["MarketID"])

    # Get Trades for Market to assert after the orders have been placed
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    no_of_market_trades = len(market_trades)
    logging.info(f"Number of trades for market is {no_of_market_trades}")

    # Submit a GTT Limit Order that doesn't cross with the order book
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=context["MarketID"],
                                               price=950,
                                               size=1,
                                               side="Buy",
                                               trader=context["traders"][0],
                                               tforce="GTT",
                                               expireInSecs=300,
                                               confirm_order=True
                                               )

    # Check that the Order status is Active
    assert ordersMod.find_and_verify_order_event(context,
                                        market=context["MarketID"],
                                        trader=context["traders"][0],
                                        size=1,
                                        price=950,
                                        status="Active",
                                        ordRef=ord_ref,
                                        tforce="GTT",
                                        ordtype="Limit"
                                        )

    # Check that NO trades have been generated - this is ONLY an additional check
    # To satisfy the acceptance criteria
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    assert len(
        market_trades) == no_of_market_trades, f"Expected {no_of_market_trades} trades but received {len(market_trades)} trades"

    logging.info(f" A valid GTT Limit Order that's uncrossed with the book stays Active.")



@pytest.mark.full
@pytest.mark.order_types
def test_gtt_limit_order_expiry(
        context
):
    """
    Test to satisfy Acceptance Criteria - 0014-ORDT-004
    A GTT Limit Order not crossed with order book stays on the book as Active
    and expires after the expiry time
    """
    # Reset the market
    ordersMod.reset_market(context, market=context["MarketID"])

    # Get Trades for Market to assert after the orders have been placed
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    no_of_market_trades = len(market_trades)
    logging.info(f"Number of trades for market is {no_of_market_trades}")

    # Retrieve and save key market data before placing the GTT Order
    start_best_bid_price = get_best_bid__price(marketId=context["MarketID"], expectedPrice="900")

    # Submit a GTT Limit Order that doesn't cross with the order book
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=context["MarketID"],
                                               price=955,
                                               size=1,
                                               side="Buy",
                                               trader=context["traders"][0],
                                               tforce="GTT",
                                               expireInSecs=10,
                                               confirm_order=True
                                               )

    # Check that the Order status is Active
    assert ordersMod.find_and_verify_order_event(context,
                                        market=context["MarketID"],
                                        trader=context["traders"][0],
                                        size=1,
                                        price=955,
                                        status="Active",
                                        ordRef=ord_ref,
                                        tforce="GTT",
                                        ordtype="Limit"
                                        )

    # Check that NO trades have been generated - this is ONLY an additional check
    # To satisfy the acceptance criteria
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    assert len(
        market_trades) == no_of_market_trades, f"Expected {no_of_market_trades} trades but received {len(market_trades)} trades"

    # Check that the Bid Price is updated based on the above order placed
    new_best_bid_price = get_best_bid__price(marketId=context["MarketID"], expectedPrice=add_mprec(955))
    # Assert that the Bid Price is updated to the price matching the Order we placed above
    assert new_best_bid_price == str(add_mprec(955))

    # Check that the Order status is Expired
    assert ordersMod.find_and_verify_order_event(context,
                                        market=context["MarketID"],
                                        trader=context["traders"][0],
                                        size=1,
                                        price=955,
                                        status="Expired",
                                        ordRef=ord_ref,
                                        tforce="GTT",
                                        ordtype="Limit"
                                        )

    # Check that the Bid Price is updated after the Order has expired
    updated_best_bid_price = get_best_bid__price(marketId=context["MarketID"], expectedPrice=start_best_bid_price)
    # Assert that the Bid Price is updated after the Order has expired
    assert updated_best_bid_price == start_best_bid_price



@pytest.mark.full
@pytest.mark.order_types
def test_aggressive_gtc_limit_order(
        context
):
    """
    Test to satisfy Acceptance Criteria - 0014-ORDT-002
    A GTC Limit Order that's crossed with order book creates a trade
    """
    # Reset the market
    ordersMod.reset_market(context, market=context["MarketID"])

    # Get Trades for Market to assert after the orders have been placed
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    no_of_market_trades = len(market_trades)
    logging.info(f"Number of trades for market is {no_of_market_trades}")

    # Submit a GTC Limit Order that doesn't cross with the order book
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=context["MarketID"],
                                               price=900,
                                               size=5,
                                               side="Sell",
                                               trader=context["traders"][0],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    # Check that the Order status is Active
    assert ordersMod.find_and_verify_order_event(context,
                                        market=context["MarketID"],
                                        trader=context["traders"][0],
                                        size=5,
                                        price=900,
                                        status="Filled",
                                        ordRef=ord_ref,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )

    # Check Trade Event to ensure Order has been filled and trade created
    check_trade_event(context, pubKey=context["traders"][0])

    # Another check to ensure trade has been created
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    assert len(
        market_trades) == no_of_market_trades + 1, f"Expected {no_of_market_trades + 1} trades but received {len(market_trades)} trades"

    logging.info(f" A valid GTC Limit Order that's crossed with the book is filled and trade generated.")



@pytest.mark.full
@pytest.mark.order_types
def test_aggressive_gtt_limit_order(
        context
):
    """
    Test to satisfy Acceptance Criteria - 0014-ORDT-002
    A GTT Limit Order that's crossed with order book creates a trade
    """
    # Reset the market
    ordersMod.reset_market(context, market=context["MarketID"])

    # Get Trades for Market to assert after the orders have been placed
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    no_of_market_trades = len(market_trades)
    logging.info(f"Number of trades for market is {no_of_market_trades}")

    # Submit a GTC Limit Order that doesn't cross with the order book
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=context["MarketID"],
                                               price=1200,
                                               size=5,
                                               side="Buy",
                                               trader=context["traders"][0],
                                               tforce="GTT",
                                               expireInSecs=300,
                                               confirm_order=True
                                               )

    # Check that the Order status is Active
    assert ordersMod.find_and_verify_order_event(context,
                                        market=context["MarketID"],
                                        trader=context["traders"][0],
                                        size=5,
                                        price=1200,
                                        status="Filled",
                                        ordRef=ord_ref,
                                        tforce="GTT",
                                        ordtype="Limit"
                                        )

    # Check Trade Event to ensure Order has been filled and trade created
    check_trade_event(context, pubKey=context["traders"][0])
    # Wait for trade to appear in data node.
    marketsTrading.WaitTradeByOrderId(id)

    # Another check to ensure trade has been created
    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID"])
    assert len(
        market_trades) == no_of_market_trades + 1, f"Expected {no_of_market_trades + 1} trades but received {len(market_trades)} trades"

    logging.info(f" A valid GTT Limit Order that's crossed with the book is filled and trade generated.")



@pytest.mark.full
@pytest.mark.order_types
def test_gtc_limit_order_partial_fill(
        context
):
    """
    Test to satisfy Acceptance Criteria - 0014-ORDT-003
    A GTT Limit Order that's partially filled creates a trade and the remaining volume
    is placed in the order book at the back of the queue
    """

    # Reset the market
    ordersMod.reset_market(context, market=context["MarketID"])

    # Place an Order for the market
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=context["MarketID"],
                                               price=960,
                                               size=125,
                                               side="Buy",
                                               trader=context["traders"][2],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    # Place another GTT order with volume greater than the above order for it to be
    # partially filled and the remaining volume to be placed on the book

    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=context["MarketID"],
                                               price=960,
                                               size=150,
                                               side="Sell",
                                               trader=context["traders"][0],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    # Check that the Order status is Active
    assert ordersMod.find_and_verify_order_event(context,
                                        market=context["MarketID"],
                                        trader=context["traders"][0],
                                        size=150,
                                        price=960,
                                        status="Active",
                                        ordRef=ord_ref,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )
    # Get the Order details
    order_details = marketsTrading.orderByMarketAndID(market_Id=context["MarketID"], ord_Id=id)
    logging.info(f"Order Details {order_details}")
    # Assert Order details
    assert int(order_details["order"]["size"]) == int(marketsTrading.apply_position_precision(market=context["MarketID"], size=150))
    assert int(order_details["order"]["remaining"]) == int(marketsTrading.apply_position_precision(market=context["MarketID"], size=25))
    assert order_details["order"]["status"] == "STATUS_ACTIVE"



@pytest.mark.full
@pytest.mark.order_types
def test_gtt_limit_order_partial_fill(
        context
):
    """
    Test to satisfy Acceptance Criteria - 0014-ORDT-003
    A GTT Limit Order that's partially filled creates  a trade and the remaining volume
    is placed in the order book at the back of the queue
    """

    # Reset the market
    ordersMod.reset_market(context, market=context["MarketID"])

    # Place an Order for the market
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=context["MarketID"],
                                               price=970,
                                               size=300,
                                               side="Buy",
                                               trader=context["traders"][2],
                                               tforce="GTT",
                                               confirm_order=True,
                                               expireInSecs=500
                                               )

    # Place another GTT order with volume greater than the above order for it to be
    # partially filled and the remaining volume to be placed on the book

    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=context["MarketID"],
                                               price=970,
                                               size=350,
                                               side="Sell",
                                               trader=context["traders"][0],
                                               tforce="GTT",
                                               confirm_order=True,
                                               expireInSecs=500
                                               )

    # Check that the Order status is Active
    assert ordersMod.find_and_verify_order_event(context,
                                        market=context["MarketID"],
                                        trader=context["traders"][0],
                                        size=350,
                                        price=970,
                                        status="Active",
                                        ordRef=ord_ref,
                                        tforce="GTT",
                                        ordtype="Limit"
                                        )
    # Get the Order details
    order_details = marketsTrading.orderByMarketAndID(market_Id=context["MarketID"], ord_Id=id)
    logging.info(f"Order Details {order_details}")
    # Assert Order details
    assert int(order_details["order"]["size"]) == int(marketsTrading.apply_position_precision(market=context["MarketID"], size=350))
    assert int(order_details["order"]["remaining"]) == int(marketsTrading.apply_position_precision(market=context["MarketID"], size=50))
    assert order_details["order"]["status"] == "STATUS_ACTIVE"



@pytest.mark.full
@pytest.mark.order_types
def test_gtt_limit_order_invalid_expiry(
        context
):
    """
    Test to satisfy Acceptance Criteria - 0014-ORDT-005
    A GTT order submitted at a time >= its expiry time is rejected.
    """
    # Reset the market
    ordersMod.reset_market(context, market=context["MarketID"])
    # Submit a GTT Limit Order with expiry in the past e.g. -300 secs
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=context["MarketID"],
                                               price=950,
                                               size=10,
                                               side="Buy",
                                               trader=context["traders"][2],
                                               tforce="GTT",
                                               expireInSecs=-300,
                                               confirm_order=True,
                                               confirm_status="Rejected",
                                               reason="ORDER_ERROR_INVALID_EXPIRATION_DATETIME"
                                               )

    # Check the Order Status and Rejection Reason
    assert ordersMod.find_and_verify_order_event(context,
                                        market=context["MarketID"],
                                        trader=context["traders"][2],
                                        size=10,
                                        price=950,
                                        status="Rejected",
                                        ordRef=ord_ref,
                                        tforce="GTT",
                                        ordtype="Limit",
                                        reason="ORDER_ERROR_INVALID_EXPIRATION_DATETIME"
                                        )
    logging.info(f" A GTT Limit Order with expiry in the past is Rejected.")


def check_trade_event(context, pubKey=None):
    evtBusTypeList = [busEventTypeDict.get("Trade")["Name"]]

    events = utils.scan_events(evts=evtBusTypeList,
                               tmout=time.time() + 10,
                               marketId=context["MarketID"],
                               pubkey=pubKey,
                               )
    # assert len(events) == 2, f"Expected 1 BUS_EVENT_TYPE_TRADE event, got {len(events)}"
    logging.info(f"Captured BUS_EVENT_TYPE_TRADE event: {events}")

def get_best_bid__price(marketId=None, expectedPrice=None):
    # Get the markPrice for the market
    now = time.time()
    best_bid_price = None
    while time.time() < now + 10:
        best_bid_price = str(marketsTrading.get_market_data(marketId=marketId, marketData="bestBidPrice"))
        if expectedPrice is not None and best_bid_price != str(expectedPrice):
            time.sleep(0.2)
            continue
        else:
            break
    logging.info(f"Mark price for Market ID {marketId}" is {best_bid_price})
    return best_bid_price


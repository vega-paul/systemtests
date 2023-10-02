import json
from operator import itemgetter
import time
import logging
import pytest
import dateutil.parser

from modules.assetsMod import astsMod
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.govMod import governMod
from modules.utils import tendermint, utils
import settings


def add_mprec(amount, market_id=None, ovr=None):
    market_id = settings.context["MarketID"] if market_id is None else market_id
    return marketsTrading.apply_market_precision(market=market_id, price=amount, market_precision=ovr)


def add_pprec(size, market_id=None):
    market_id = settings.context["MarketID"] if market_id is None else market_id
    return marketsTrading.apply_position_precision(market=market_id, size=size)


@pytest.fixture()
def marketId(context):
    return context["MarketID"]


@pytest.fixture(autouse=True, scope="module")
def auction_trading_setup(context):
    marketsTrading.traders(context, count=2, deposit=True)
    settings.context = context


@pytest.mark.parametrize(
    "order_param",
    (
        ["IOC", "ORDER_ERROR_CANNOT_SEND_IOC_ORDER_DURING_AUCTION"],
        ["FOK", "ORDER_ERROR_CANNOT_SEND_FOK_ORDER_DURING_AUCTION"],
        ["GFN", "ORDER_ERROR_CANNOT_SEND_GFN_ORDER_DURING_AN_AUCTION"],
    ),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.matching_engine
def test_AuctionLimitRejectedInAuction_IOC_FOK_GFN(context, auction_market, order_param, traders):
    """
    0068-MATC-021, 0026-AUCT-additional-tests
    Incoming orders have their status set to REJECTED and are not processed further

    Order reason of "ORDER_ERROR_GFN_ORDER_DURING_AN_AUCTION"
    when the market is in auction and a GFN order is sent in (0024-OSTA-013)

    Order reason of "ORDER_ERROR_CANNOT_SEND_FOK_ORDER_DURING_AUCTION"
    when trying to send a FOK order during auction (0024-OSTA-015)
    """

    ord_ref, id = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        price=1000,
        side="Buy",
        trader=traders[1],
        tforce=order_param[0],
        confirm_order=True,
        confirm_status="Rejected",
        reason=order_param[1],
    )


@pytest.mark.parametrize(
    "order_param",
    (["GTC"], ["GTT"], ["GFA"]),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.matching_engine
def test_AuctionMarketOrdersRejected_GTC_GTT_GFA(context, traders, auction_market, order_param):
    """
    0068-MATC-022
    GTC/GTT/GFA
    All MARKET orders are rejected.
    0024-OSTA-004
    """

    wallet_response = ordersMod.market_order_submit(
        context, market=auction_market, side="Buy", trader=traders[1], tforce=order_param[0]
    )

    assert "is expected to be of type FOK or IOC when order is of type MARKET" in wallet_response


@pytest.mark.parametrize(
    "order_param",
    (["GTC"], ["GTT"], ["GFA"]),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.matching_engine
def test_AuctionLimitOrdersBookedNoMatching_GTC_GTT_GFA(context, traders, auction_market, order_param):
    """
    0068-MATC-023, 0026-AUCT-004
    LIMIT orders are placed into the book and no matching takes place
    0024-OSTA-004
    """

    if order_param[0] == "GTT":
        expireInSecs = 60
    else:
        expireInSecs = None

    ord_ref, _ = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        side="Buy",
        price="980",
        trader=traders[1],
        tforce=order_param[0],
        expireInSecs=expireInSecs,
    )

    assert ordersMod.find_and_verify_order_event(
        context,
        market=auction_market,
        trader=traders[1],
        side="Buy",
        status="Active",
        ordRef=ord_ref,
        tforce=order_param[0],
        ordtype="Limit",
    )


@pytest.mark.parametrize(
    "order_param",
    (["GTC"], ["GTT"], ["GFA"]),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.matching_engine
def test_LimitOrdersBookedNoMatching_GTC_GTT_GFA(context, traders, order_param):
    """
    0068-MATC-024, 0026-AUCT-006
    The indicative price and volume values are updated after every change to the order book.
    As a user, I can get information about the trading mode of the market (through the market framework) (0026-AUCT-005)
    As a user, the market depth API provides the same data that would be sent during continuous trading (0026-AUCT-007)
    As an API user, I can identify if and why a market is in Auction, auction start and end times (0026-AUCT-008)
    """
    governMod.market(context, create_new=True)
    marketId = context["MarketID"]

    # Now that we have a market in Continuous trading mode
    # Get market data and assert the data elements to satisfy acceptance criteria
    market_data = marketsTrading.get_market_data(marketId=marketId)
    marketsTrading.check_market_response_elements(market_data=market_data)

    # Retrieve the market depth data and assert the data elements to satisfy acceptance criteria
    market_depth = marketsTrading.get_market_depth(marketId=marketId, wait_for_last_trade=True)
    marketsTrading.check_market_depth_response_elements(market_depth=market_depth)

    ordersMod.reset_market(context, market=context["MarketID"], state_reqd="TRADING_MODE_MONITORING_AUCTION")

    if order_param[0] == "GTT":
        expireInSecs = 60
    else:
        expireInSecs = None

    _ipb = marketsTrading.get_market_data(marketId=marketId, marketData="indicativePrice")
    _ivb = marketsTrading.get_market_data(marketId=marketId, marketData="indicativeVolume")

    assert int(_ipb) == 0
    assert int(_ivb) == 0

    ordersMod.limit_order_submit(
        context,
        market=marketId,
        side="Buy",
        price="1000",
        trader=traders[1],
        tforce=order_param[0],
        expireInSecs=expireInSecs,
    )

    ordersMod.limit_order_submit(
        context,
        market=marketId,
        side="Sell",
        price="1000",
        trader=traders[0],
        tforce=order_param[0],
        expireInSecs=expireInSecs,
    )

    marketsTrading.wait_for_market_data_update(
        market_id=marketId, param="indicativePrice", exp_value=str(add_mprec("1000"))
    )
    marketsTrading.wait_for_market_data_update(
        market_id=marketId, param="indicativeVolume", exp_value=str(add_pprec("1"))
    )

    marketsTrading.market_check(marketId=marketId, reqd_state="TRADING_MODE_MONITORING_AUCTION")

    # Now that we have a market in Auction mode
    # Get market data and assert the data elements to satisfy acceptance criteria
    market_data = marketsTrading.get_market_data(marketId=marketId)
    marketsTrading.check_market_response_elements(market_data=market_data, els=False)

    # # Retrieve the market depth data and assert the data elements to satisfy acceptance criteria
    market_depth = marketsTrading.get_market_depth(marketId=marketId, wait_for_last_trade=True)
    marketsTrading.check_market_depth_response_elements(market_depth=market_depth)


@pytest.mark.parametrize(
    "order_param",
    (
        ["GTC"],
        ["GTT"],
    ),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.matching_engine
def test_AuctionPeggedOrdersParked_GTC_GTT_GFA(context, traders, auction_market, order_param):
    """
    0068-MATC-025
    PEGGED orders are parked (and have their status set to PARKED).
    0024-OSTA-004
    """

    if order_param[0] == "GTT":
        expireInSecs = 60
    else:
        expireInSecs = None

    ord_ref, _ = ordersMod.pegged_order_submit(
        context,
        market=auction_market,
        side="Buy",
        trader=traders[1],
        tforce=order_param[0],
        expireInSecs=expireInSecs,
        pegOffset=1000,
        pegRef="bestBidPrice",
    )

    assert ordersMod.find_and_verify_order_event(
        context,
        market=auction_market,
        trader=traders[1],
        side="Buy",
        status="Parked",
        ordRef=ord_ref,
        tforce=order_param[0],
        ordtype="Limit",
    )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_PeggedParkedIntoAuction(context, traders, market):
    """
    0068-MATC-026
    When a market moves into an auction:
    All PEGGED orders are parked (and have their status set to PARKED).
    """

    ord_ref, _ = ordersMod.pegged_order_submit(
        context,
        market=market,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
        pegOffset=1,
        pegRef="bestOfferPrice",
    )

    assert ordersMod.find_and_verify_order_event(
        context,
        market=market,
        trader=traders[1],
        side="Sell",
        status="Active",
        ordRef=ord_ref,
        tforce="GTC",
        ordtype="Limit",
    )

    ordersMod.reset_market(context, market=market, state_reqd="TRADING_MODE_MONITORING_AUCTION", keep_orders=True)

    assert ordersMod.find_and_verify_order_event(
        context,
        market=market,
        trader=traders[1],
        side="Sell",
        status="Parked",
        ordRef=ord_ref,
        tforce="GTC",
        ordtype="Limit",
    )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_GFN_OrdersCancelledIntoAuction(context, traders, market):
    """
    0068-MATC-027
    0026-AUCT-015
    When a market moves into an auction:
    All GFN orders are cancelled..
    """

    ord_ref, _ = ordersMod.limit_order_submit(
        context, market=market, side="Sell", price=960, trader=traders[1], tforce="GFN"
    )

    ordersMod.reset_market(context, market=market, state_reqd="TRADING_MODE_MONITORING_AUCTION", keep_orders=True)

    assert ordersMod.find_and_verify_order_event(
        context,
        market=market,
        trader=traders[1],
        side="Sell",
        status="Cancelled",
        ordRef=ord_ref,
        tforce="GFN",
        ordtype="Limit",
    )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_GTC_GTT_OrdersActiveIntoAuction(context, market, traders):
    """
    0068-MATC-028
    When a market moves into an auction:
    All GTC/GTT orders remain on the book untouched.
    """

    ord_ref_GTT, o_gtt_id = ordersMod.limit_order_submit(
        context,
        market=market,
        side="Sell",
        price=960,
        trader=traders[1],
        tforce="GTT",
        expireInSecs=120,
    )
    ord_ref_GTC, o_gtc_id = ordersMod.limit_order_submit(
        context, market=market, side="Sell", price=960, trader=traders[0], tforce="GTC"
    )

    ordersMod.reset_market(context, market=market, state_reqd="TRADING_MODE_MONITORING_AUCTION", keep_orders=True)

    assert ordersMod.find_and_verify_order_event(
        context,
        market=market,
        trader=traders[1],
        side="Sell",
        status="Active",
        ordRef=ord_ref_GTT,
        tforce="GTT",
        ordtype="Limit",
    )
    assert ordersMod.find_and_verify_order_event(
        context,
        market=market,
        trader=traders[1],
        side="Sell",
        status="Active",
        ordRef=ord_ref_GTC,
        tforce="GTC",
        ordtype="Limit",
    )


@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_cancelActiveAndParkedOrdersInAuction(context, auction_market, traders):
    """
    0068-MATC-033
    Any persistent order that is currently ACTIVE or PARKED can be canceled.
    0024-OSTA-004
    """

    active_GFA, act_gfa_id = ordersMod.limit_order_submit(
        context, market=auction_market, side="Buy", price=960, trader=traders[0], tforce="GFA"
    )
    active_GTT, act_gtt_id = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        side="Buy",
        price=961,
        trader=traders[0],
        tforce="GTT",
        expireInSecs=120,
    )
    parked_ref, parked_id = ordersMod.pegged_order_submit(
        context,
        market=auction_market,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
        pegOffset=100,
        pegRef="bestBidPrice",
        confirm_status="Parked",
        confirm_datanode=True,
    )
    ordersMod.cancel_traders_orders(context, [traders[0]])

    assert ordersMod.find_and_verify_order_event(
        context,
        market=auction_market,
        trader=traders[0],
        side="Buy",
        status="Cancelled",
        ordRef=active_GTT,
        tforce="GTT",
        ordtype="Limit",
    )

    assert ordersMod.find_and_verify_order_event(
        context,
        market=auction_market,
        trader=traders[0],
        side="Buy",
        status="Cancelled",
        ordRef=active_GFA,
        tforce="GFA",
        ordtype="Limit",
    )
    assert ordersMod.find_and_verify_order_event(
        context,
        market=auction_market,
        trader=traders[0],
        side="Buy",
        status="Cancelled",
        ordRef=parked_ref,
        tforce="GTC",
        ordtype="Limit",
    )


@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_amend_price_persistent_orders_in_auction(context, auction_market, traders):
    """
    0068-MATC-034
    The price of any persistent order can be updated
    """
    _, GFA_id = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        side="Buy",
        price=960,
        trader=traders[0],
        tforce="GFA",
        confirm_order=True,
    )
    _, GTT_id = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        side="Buy",
        price=961,
        trader=traders[0],
        tforce="GTT",
        expireInSecs=120,
        confirm_order=True,
    )
    _, pegg_id = ordersMod.pegged_order_submit(
        context,
        market=auction_market,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
        pegOffset=100,
        pegRef="bestBidPrice",
        confirm_order=True,
    )

    ordersMod.amend_order(
        context,
        market=auction_market,
        trader=traders[0],
        orderId=GFA_id,
        price=971,
        confirm_amendment=True,
    )
    ordersMod.amend_order(context, auction_market, trader=traders[0], orderId=GTT_id, price=971)
    ordersMod.amend_order(
        context,
        market=auction_market,
        trader=traders[0],
        orderId=pegg_id,
        pegRef="bestBidPrice",
        pegOff=110,
        status="Parked",
    )


@pytest.mark.full
@pytest.mark.matching_engine
def test_amend_size_persistent_orders_in_auction(context, auction_market, traders):
    """
    0068-MATC-035
    The size of any persistent order can be updated
    """
    active_GFA, GFA_id = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        side="Buy",
        price=960,
        trader=traders[0],
        tforce="GFA",
        confirm_order=True,
    )
    active_GTT, GTT_id = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        side="Buy",
        price=961,
        trader=traders[0],
        tforce="GTT",
        expireInSecs=120,
        confirm_order=True,
    )
    parked_ref, pegg_id = ordersMod.pegged_order_submit(
        context,
        market=auction_market,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
        pegOffset=100,
        pegRef="bestBidPrice",
        confirm_order=True,
    )

    ordersMod.amend_order(
        context,
        market=auction_market,
        trader=traders[0],
        orderId=GFA_id,
        sizeDelta=2,
        confirm_amendment=True,
    )
    ordersMod.amend_order(
        context,
        market=auction_market,
        trader=traders[0],
        orderId=GTT_id,
        sizeDelta=2,
        confirm_amendment=True,
    )
    ordersMod.amend_order(
        context,
        market=auction_market,
        trader=traders[0],
        orderId=pegg_id,
        sizeDelta=2,
        status="Parked",
        confirm_amendment=True,
    )


@pytest.mark.full
@pytest.mark.matching_engine
def test_amend_tif_persistent_orders_in_auction(context, auction_market, traders):
    """
    0068-MATC-036
    Changing the TIF can only occur between GTC and GTT.
    Any attempt to amend to another TIF flag is rejected.
    A GTT must have an expiresAt value but a GTC must not have one.
    """
    active_GTC, GTC_id = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        side="Buy",
        price=960,
        trader=traders[0],
        tforce="GTC",
        confirm_order=True,
    )
    active_GTT, GTT_id = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        side="Buy",
        price=961,
        trader=traders[0],
        tforce="GTT",
        expireInSecs=120,
        confirm_order=True,
    )
    parked_ref, pegg_id = ordersMod.pegged_order_submit(
        context,
        market=auction_market,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
        pegOffset=100,
        pegRef="bestBidPrice",
        confirm_order=True,
    )

    ordersMod.amend_order(
        context,
        market=auction_market,
        trader=traders[0],
        orderId=GTC_id,
        timeInForce="GTT",
        expireInSecs=120,
        confirm_amendment=True,
    )
    ordersMod.amend_order(
        context,
        market=auction_market,
        trader=traders[0],
        orderId=GTT_id,
        timeInForce="GTC",
        confirm_amendment=True,
    )
    ordersMod.amend_order(
        context,
        market=auction_market,
        trader=traders[0],
        orderId=pegg_id,
        timeInForce="GTT",
        expireInSecs=120,
        status="Parked",
        confirm_amendment=True,
    )


@pytest.mark.full
@pytest.mark.matching_engine
def test_update_cancelled_orders_rejected_auction(context, auction_market, traders):
    """
    0068-MATC-037
    An update to an order that is not ACTIVE or PARKED (Stopped, Cancelled, Expired, Filled) will be rejected
    """

    limit_cancelled, limit_cancelled_id = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        side="Sell",
        price=960,
        trader=traders[1],
        tforce="GFN",
        confirm_status="Rejected",
    )

    limit_cancelled_id = ordersMod.find_and_verify_order_event(
        context,
        market=auction_market,
        trader=traders[1],
        side="Sell",
        status="Rejected",
        ordRef=limit_cancelled,
        tforce="GFN",
        ordtype="Limit",
        reason="ORDER_ERROR_CANNOT_SEND_GFN_ORDER_DURING_AN_AUCTION",
    )

    limit_expired, limit_expired_id = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        side="Sell",
        price=960,
        trader=traders[1],
        tforce="GTT",
        expireInSecs=-1,
        confirm_status="Rejected",
    )

    limit_expired_id = ordersMod.find_and_verify_order_event(
        context,
        market=auction_market,
        trader=traders[1],
        side="Sell",
        status="Rejected",
        ordRef=limit_expired,
        tforce="GTT",
        ordtype="Limit",
        reason="ORDER_ERROR_INVALID_EXPIRATION_DATETIME",
    )

    parked_ref, parked_id = ordersMod.pegged_order_submit(
        context,
        market=auction_market,
        side="Buy",
        trader=traders[1],
        tforce="GTC",
        pegOffset=1000,
        pegRef="bestBidPrice",
        confirm_status="Parked",
    )

    parked_id = ordersMod.find_and_verify_order_event(
        context,
        market=auction_market,
        trader=traders[1],
        side="Buy",
        status="Parked",
        ordRef=parked_ref,
        tforce="GTC",
        ordtype="Limit",
    )
    marketId = auction_market
    profile_dict = [
        {
            "market": marketId,
            "trader": traders[1],
            "orderId": limit_cancelled_id,
            "price": 971,
            "error_msg": "Invalid Order ID",
            "confirm_amendment": False,
        },
        {
            "market": marketId,
            "trader": traders[1],
            "orderId": limit_expired_id,
            "price": 971,
            "error_msg": "Invalid Order ID",
            "confirm_amendment": False,
        },
        {
            "market": marketId,
            "trader": traders[1],
            "orderId": parked_id,
            "pegOff": 110,
            "confirm_amendment": True,
            "status": "Parked",
        },
    ]
    utils.submit_to_pool(context, ordersMod.amend_order, profile_dict)
    profile_dict = [
        {
            "market": marketId,
            "trader": traders[1],
            "orderId": limit_cancelled_id,
            "sizeDelta": 2,
            "error_msg": "Invalid Order ID",
            "confirm_amendment": False,
        },
        {
            "market": marketId,
            "trader": traders[1],
            "orderId": limit_expired_id,
            "sizeDelta": 2,
            "error_msg": "Invalid Order ID",
            "confirm_amendment": False,
        },
        {
            "market": marketId,
            "trader": traders[1],
            "orderId": parked_id,
            "sizeDelta": 2,
            "confirm_amendment": True,
            "status": "Parked",
        },
    ]
    utils.submit_to_pool(context, ordersMod.amend_order, profile_dict)
    profile_dict = [
        {
            "market": marketId,
            "trader": traders[1],
            "orderId": limit_cancelled_id,
            "timeInForce": "GTT",
            "expireInSecs": 60,
            "error_msg": "Invalid Order ID",
            "confirm_amendment": False,
        },
        {
            "market": marketId,
            "trader": traders[1],
            "orderId": limit_expired_id,
            "timeInForce": "GFA",
            "wallet_error_msg": "cannot amend to time in force GFA",
            "confirm_amendment": False,
        },
        {
            "market": marketId,
            "trader": traders[1],
            "orderId": parked_id,
            "timeInForce": "GFA",
            "confirm_amendment": True,
            "status": "Parked",
            "wallet_error_msg": "cannot amend to time in force GFA",
        },
    ]
    utils.submit_to_pool(context, ordersMod.amend_order, profile_dict)


@pytest.mark.full
@pytest.mark.matching_engine
def test_create_new_market_opening_auction_duration(context, proposer):
    """
    Create a new market and check for Opening Auction and Opening Auction Duration
    """
    # Create a standard Market with the enactment time offset set to the auction call duration
    auction_call_duration = 30
    _market = governMod.Market(context, proposer, enactTimeOffset=auction_call_duration)
    _market.propose(proposer, state="Passed")

    expected_auction_start = _market.closing_time
    expected_auction_end = _market.enactment_time
    # Check if data node has been refreshed and the auction start time has been updated

    skip_at_end = issue_9552_workaround_auction_check(
        market_id=_market.id, expected_auction_start=expected_auction_start
    )
    skip_at_end = skip_at_end or issue_9552_workaround_auction_check(
        market_id=_market.id, expected_auction_start=expected_auction_end, param="auctionEnd"
    )

    # Now get the updated market data and assert the auction duration
    market_data = marketsTrading.get_market_data(marketId=_market.id)

    auction_open_time = int(market_data["auctionStart"])
    auction_close_time = int(market_data["auctionEnd"])

    # Time difference is in nanoseconds , so covert to seconds before checking
    auction_open_duration = (auction_close_time - auction_open_time) / 1000000000
    assert (
        auction_call_duration - _market.closeTimeOffset
    ) - auction_open_duration <= 5, (
        f"Auction duration not within tolerance of 5, duration is {auction_call_duration - auction_open_duration}"
    )

    if skip_at_end:
        pytest.skip("Marking test as skipped due to https://github.com/vegaprotocol/vega/issues/9574")


@pytest.mark.full
@pytest.mark.matching_engine
def test_create_new_market_rejected(context):
    """
    0026-AUCT-003
    Reject market proposal if the duration of the auction period at market creation is below the
    minimum auction period defined within the network
    """
    # Check and update as necessary the below network param to satisfy the test
    min_auction_duration = networkMod.return_network_param("market.auction.minimumDuration")
    if min_auction_duration != "30s":
        governMod.param_change(context, "market.auction.minimumDuration", "30s")

    proposer = context["valid_proposer"][0][0]
    # Create a new market which is rejected as the min auction duration is greater than the auction duration
    _market = governMod.Market(context, proposer)
    _market.propose(proposer, state="Rejected", proposal_exception_expected=True)

    # Retrieve the new market proposal and assert that the proposal is Rejected and the rejection reason
    assert "PROPOSAL_ERROR_OPENING_AUCTION_DURATION_TOO_SMALL" in _market.rejection_reason
    assert "proposal opening auction duration is too short" in _market.tx_error


def check_auction_leave_events_for_opening_auction(marketId, event_expected=True):
    # Retrieve the AUCTION events for Opening Auction from the Auction events
    ebus = utils.scan_events(settings.busEventTypeDict.get("Auction")["Name"], search_list=["leave"], marketId=marketId)
    if event_expected:
        assert len(ebus) > 0, f"Auction leave event not found when expected {marketId=}"
    else:
        assert len(ebus) == 0, f"Auction leave event found when not expected {marketId=}"

    for e in ebus:
        json_event = json.loads(e)
        logging.info(f"Event collected is {json_event}")
        assert json_event["auction"]["openingAuction"] is True
        assert json_event["auction"]["leave"] is True
        assert json_event["auction"]["trigger"] == "AUCTION_TRIGGER_OPENING"


def check_market_events_for_trading_mode(marketId, trading_mode):
    # Retrieve the MARKET events for Opening Auction
    ebus = utils.scan_events(
        settings.busEventTypeDict.get("MarketData")["Name"],
        search_list=[trading_mode],
        marketId=marketId,
        rows_reqd=1,
    )

    assert len(ebus) > 0, f"Event not found {marketId=} {trading_mode=}"

    for e in ebus:
        json_event = json.loads(e)
        logging.info(f"Event collected is {json_event}")
        assert json_event["marketData"]["marketTradingMode"] == trading_mode
        if trading_mode == "TRADING_MODE_OPENING_AUCTION":
            assert json_event["marketData"]["trigger"] == "AUCTION_TRIGGER_OPENING"


@pytest.mark.full
@pytest.mark.matching_engine
def test_opening_auction_opens(context, proposer):
    """
    0026-AUCT-017
    A market with default trading mode "continuous trading" will start with an opening auction.
    The opening auction will run from the close of voting on the market proposal (assumed to pass successfully) until:
        the enactment time assuming there are orders crossing on the book and liquidity is supplied.
    Here we test a market which has been validated, is past its enactment time will not move to continuous trading until
    liquidity is supplied and orders cross

    0028-GOVE-025
    A market that has been proposed and successfully voted through doesn't leave the opening auction until the enactment
    date/time is reached and until sufficient liquidity commitment has been made for the market. Sufficient means that
    it meets all the criteria set in liquidity monitoring.

    Note: 0028-GOVE-025 requires testing two things:
    1) that if we are past enactment and without sufficient liquidity, then we stay in an opening auction
    2) that if we have sufficient liquidity but are before enactment, then we stay in opening auction
    Here we test part 1.
    """

    _market = governMod.Market(context, proposer)
    _market.propose(proposer, state="Enacted")

    prop_timestamp = _market.event["proposal"]["timestamp"]
    expected_auction_start = _market.closing_time
    market_id = _market.id
    # Check if data node has been refreshed and the auction start time has been updated

    skip_at_end = issue_9552_workaround_auction_check(
        market_id=market_id, expected_auction_start=expected_auction_start
    )

    logging.info(f"Market Created is {market_id}")

    (trader1, trader2) = marketsTrading.traders(
        context, deposit=True, count=2, update_balance=True, new_trader_set=True, trader_type="unique"
    )
    # Check the AUCTION event stream for Opening Auction event for the market
    check_auction_leave_events_for_opening_auction(market_id, False)

    # Check the MARKET_DATA event stream for Opening Auction trading mode event for the market
    check_market_events_for_trading_mode(market_id, trading_mode="TRADING_MODE_OPENING_AUCTION")

    # submit order crossing, market will move to continuous trading
    order_profile_dict = [
        {"market": market_id, "size": 1, "price": 1000, "side": "Buy", "trader": trader1, "tforce": "GTC"},
        {"market": market_id, "size": 1, "price": 1000, "side": "Sell", "trader": trader2, "tforce": "GTC"},
    ]
    cross_order_submitted = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    for order in cross_order_submitted:
        ordersMod.wait_for_order_status(order_ref=order[0], status="STATUS_FILLED")

    check_market_events_for_trading_mode(market_id, trading_mode="TRADING_MODE_CONTINUOUS")

    if skip_at_end:
        pytest.skip("Marking test as skipped due to https://github.com/vegaprotocol/vega/issues/9574")


@pytest.mark.full
@pytest.mark.matching_engine
def test_opening_auction_opens_after_enactment(context, proposer):
    """
    0026-AUCT-017
    A market with default trading mode "continuous trading" will start with an opening auction.
    The opening auction will run from the close of voting on the market proposal (assumed to pass successfully) until:
        the enactment time assuming there are orders crossing on the book and liquidity is supplied.
    Here we test the market does not move to contiunous trading before enactment time even when liquidity is supplied
    and orders cross

    0028-GOVE-025
    A market that has been proposed and successfully voted through doesn't leave the opening auction until the enactment
    date/time is reached and until sufficient liquidity commitment has been made for the market. Sufficient means that
    it meets all the criteria set in liquidity monitoring.

    Note: 0028-GOVE-025 requires testing two things:
    1) that if we are past enactment and without sufficient liquidity, then we stay in an opening auction
    2) that if we have sufficient liquidity but are before enactment, then we stay in opening auction
    Here we test part 2.
    """

    enactTimeOffset = 55
    _market = governMod.Market(context, proposer, enactTimeOffset=enactTimeOffset, sla_submit=False)
    _market.propose(proposer, state="Passed")

    expected_auction_start = _market.closing_time
    market_id = _market.id
    # Check if data node has been refreshed and the auction start time has been updated
    skip_at_end = issue_9552_workaround_auction_check(
        market_id=market_id, expected_auction_start=expected_auction_start
    )

    logging.info(f"Market Created is {market_id}")

    (trader1, trader2) = marketsTrading.traders(
        context, deposit=True, count=2, update_balance=True, new_trader_set=True, trader_type="unique"
    )
    # Check the AUCTION event stream for Opening Auction event for the market
    check_auction_leave_events_for_opening_auction(market_id, False)

    # Check the MARKET_DATA event stream for Opening Auction trading mode event for the market
    check_market_events_for_trading_mode(market_id, trading_mode="TRADING_MODE_OPENING_AUCTION")

    LiquidityProvider(market_id=market_id).submit_sla()
    # submit order crossing, market should still stay in opening auction
    order_profile_dict = [
        {"market": market_id, "size": 1, "price": 1000, "side": "Buy", "trader": trader1, "tforce": "GTC"},
        {"market": market_id, "size": 1, "price": 1000, "side": "Sell", "trader": trader2, "tforce": "GTC"},
    ]
    cross_order_submitted = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    for order in cross_order_submitted:
        ordersMod.wait_for_order_status(order_ref=order[0], status="STATUS_ACTIVE")

    state = marketsTrading.get_market_data(marketId=_market.id, marketData="marketTradingMode")
    assert state == "TRADING_MODE_OPENING_AUCTION"

    # check the proposal isn't enacted yet, because if it is it happened too quickly we haven't
    # tested what we should
    state = governMod.GetProposalByID(market_id)["data"]["proposal"]["state"]
    assert state == "STATE_PASSED", f"proposal became enacted too soon"

    # wait for the market to become enacted, then check it enters continuous trading
    # and check that they happened within 1 second
    prop_event = utils.scan_events(
        settings.busEventTypeDict.get("Proposal")["Name"],
        ref=_market.ref,
        state="STATE_ENACTED",
        prop=_market.id,
        rows_reqd=1,
        tmout=time.time() + enactTimeOffset + 5,
    )

    # wait for trading mode to change
    market_event = utils.scan_events(
        settings.busEventTypeDict.get("MarketData")["Name"],
        search_list=["TRADING_MODE_CONTINUOUS"],
        marketId=_market.id,
        rows_reqd=1,
    )

    logging.info(f"prop_event: {prop_event}, market_event: {market_event}")
    assert len(prop_event) == 1
    assert len(market_event) == 1

    enacted_block = json.loads(prop_event[0])["id"].split("-")[0]
    update_block = json.loads(market_event[0])["id"].split("-")[0]

    # check the blocks they happen in is within 1 sec
    enacted_time = tendermint.block_details(enacted_block)["block"]["header"]["time"]
    update_time = tendermint.block_details(update_block)["block"]["header"]["time"]

    # the difference between enacted time and continuous mode time
    # expected to be between 0 and <2 seconds depending on block times
    diff = abs(dateutil.parser.parse(enacted_time) - dateutil.parser.parse(update_time))
    assert diff.seconds < 2, f"expected events to be within 2 seconds: {update_time} {enacted_time} "
    if skip_at_end:
        pytest.skip("Marking test as skipped due to https://github.com/vegaprotocol/vega/issues/9574")


def issue_9552_workaround_auction_check(expected_auction_start, market_id, param="auctionStart"):
    try:
        marketsTrading.wait_for_market_data_update(
            market_id=market_id, param=param, exp_value=str(expected_auction_start)
        )
    except AssertionError as e:
        auction_diff = abs(
            utils.nanoseconds_to_seconds(
                expected_auction_start - int(marketsTrading.get_market_data(market_id)["auctionStart"])
            )
        )
        if "Unable to match market param" in str(e) and auction_diff < 2:
            # It's all fine: https://github.com/vegaprotocol/vega/issues/9552
            logging.info(
                f"Ignoring auction discrepancy due to known issue: https://github.com/vegaprotocol/vega/issues/9552"
            )
            # Allow the rest of the test to run, but mark as skipped at the end so that we still fix this some time in
            # the future
            skip_at_end = True
        else:
            raise
    return skip_at_end


@pytest.mark.full
@pytest.mark.matching_engine
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/9279")
def test_opening_auction_too_much_target_stake_increase_lp(setup_market):
    """
    0026-AUCT-019:
    A market with default trading mode "continuous trading" will start with an opening auction.
    The opening auction will run from the close of voting on the market proposal (assumed to
    pass successfully) until:
        - past the enactment time if liquidity is supplied but the uncrossing volume will create
          open interest that is larger than what the supplied stake can support. It will only end if
            - more liquidity is committed
        Note: Open Interest is taken to mean its impact on Target Stake
        This test is to ensure Target Stake > Supplied Stake, market stays in opening auction
    """
    # setup market with
    #   - Target Stake = 2211600000000000000
    #   - Supplied Stake = 2000000000000000000
    _market, lp, submitted_orders = setup_market

    # increase commitment to match Target Stake
    lp.amend_provision(commit_amount=2.2116)

    check_auction_leave_events_for_opening_auction(_market.id, event_expected=True)
    check_market_events_for_trading_mode(_market.id, trading_mode="TRADING_MODE_CONTINUOUS")

    for order in submitted_orders:
        ordersMod.wait_for_order_status(order_ref=order[0], status="STATUS_FILLED")

    md = marketsTrading.get_market_data(marketId=_market.id)
    assert (
        md["suppliedStake"] >= md["targetStake"]
    ), f"Market cannot leave opening auction where supplied stake is less than target stake"


@pytest.mark.full
@pytest.mark.matching_engine
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/9279")
def test_opening_auction_too_much_target_stake_cancel_orders(setup_market):
    """
    0026-AUCT-020:
    A market with default trading mode "continuous trading" will start with an opening auction.
    The opening auction will run from the close of voting on the market proposal (assumed to
    pass successfully) until:
        - past the enactment time if liquidity is supplied but the uncrossing volume will create
          open interest that is larger than what the supplied stake can support. It will only end if
            - or if orders are cancelled such that the uncrossing volume will create open interest sufficiently small so that the original stake can support it.
        Note: Open Interest is taken to mean its impact on Target Stake
        This test is to ensure Target Stake > Supplied Stake, market stays in opening auction
    """
    # setup market with
    #   - Target Stake = 2211600000000000000
    #   - Supplied Stake = 2000000000000000000
    _market, _, submitted_orders = setup_market
    orders_list = []
    for order in submitted_orders:
        orders_list.append(ordersMod.get_order_by_id(order[1]))

    # cancel the first order to reduce Target Stake to 1105800000000000000
    # which less than supplied stake, moving the market to continuous trading
    sorted_orders = sorted(orders_list, key=itemgetter("side"))
    buy_oi = sorted_orders[0]["id"]
    partyId = sorted_orders[0]["partyId"]
    trader1 = utils.inverse_trader_lookup(settings.context, partyId)
    ordersMod.cancel_order(
        context=settings.context, market=_market.id, trader=trader1, orderId=buy_oi, confirm_cancel=True
    )

    check_auction_leave_events_for_opening_auction(_market.id, event_expected=True)
    check_market_events_for_trading_mode(_market.id, trading_mode="TRADING_MODE_CONTINUOUS")

    buy_cross_ref = sorted_orders[1]["reference"]
    sell_cross_ref = sorted_orders[2]["reference"]
    sell_active_ref = sorted_orders[3]["reference"]
    ordersMod.wait_for_order_status(order_ref=sell_active_ref, status="STATUS_ACTIVE")
    ordersMod.wait_for_order_status(order_ref=buy_cross_ref, status="STATUS_FILLED")
    ordersMod.wait_for_order_status(order_ref=sell_cross_ref, status="STATUS_FILLED")

    md = marketsTrading.get_market_data(marketId=_market.id)
    assert (
        md["suppliedStake"] >= md["targetStake"]
    ), f"Market cannot leave opening auction where supplied stake is less than target stake"


@pytest.fixture(scope="function")
def setup_market(context, proposer, traders):
    # This change ensures Target Stake does not scale so we can do a value for value
    # comparison with Supplied Stake
    governMod.param_change(
        context,
        proposer=proposer,
        voter=proposer,
        keyChange="market.liquidity.targetstake.triggering.ratio",
        valChange="1",
    )
    _market = governMod.Market(context, proposer, sla_submit=False)
    _market.propose(proposer)

    logging.info(f"Market Created is {_market.id}")
    lp_trader = traders[0]
    trader1 = traders[1]
    trader2 = traders[2]
    trader3 = traders[3]
    trader4 = traders[4]

    # Check the AUCTION event stream for Opening Auction event for the market
    check_auction_leave_events_for_opening_auction(_market.id, False)

    # Check the MARKET_DATA event stream for Opening Auction trading mode event for the market
    check_market_events_for_trading_mode(_market.id, trading_mode="TRADING_MODE_OPENING_AUCTION")

    lp = LiquidityProvider(market_id=_market.id, sla_provider=lp_trader, commit_amount=2, fee=0.015)
    lp.new_provision()

    # submit cross orders to create Target Stake of 2211600000000000000
    # market will stay in opening auction because Target Stake > supplied stake of 2000000000000000000
    order_profile_dict = [
        {"market": _market.id, "size": 200000, "price": 0.00002, "side": "Buy", "trader": trader1, "tforce": "GTC"},
        {"market": _market.id, "size": 200000, "price": 0.00002, "side": "Sell", "trader": trader2, "tforce": "GTC"},
        {"market": _market.id, "size": 200000, "price": 0.00002, "side": "Buy", "trader": trader3, "tforce": "GTC"},
        {"market": _market.id, "size": 200000, "price": 0.00002, "side": "Sell", "trader": trader4, "tforce": "GTC"},
    ]
    submitted_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    # check market is still in opening auction
    check_auction_leave_events_for_opening_auction(_market.id, event_expected=False)

    for order in submitted_orders:
        ordersMod.wait_for_order_status(order_ref=order[0], status="STATUS_ACTIVE")

    return _market, lp, submitted_orders


@pytest.mark.full
@pytest.mark.matching_engine
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/9279")
def test_opening_auction_doesnt_open_with_no_lp(context, proposer):
    """
    0026-AUCT-018
    A market with default trading mode "continuous trading" will start with an opening auction.
    The opening auction will run from the close of voting on the market proposal (assumed to pass successfully) until:
      - past the enactment time if there is no liquidity supplied. The auction won't end until sufficient liquidity is committed.
    """
    # This change ensures Target Stake does not scale so we can do a value for value
    # comparison with Supplied Stake
    governMod.param_change(
        context,
        proposer=proposer,
        voter=proposer,
        keyChange="market.liquidity.targetstake.triggering.ratio",
        valChange="1",
    )
    _market = governMod.Market(context, proposer, sla_submit=False)
    _market.propose(proposer)

    logging.info(f"Market Created is {_market.id}")

    (trader1, trader2, lp_trader) = marketsTrading.traders(
        context, deposit=True, count=3, update_balance=True, new_trader_set=True, trader_type="no_lp_orders"
    )

    # Check the AUCTION event stream does not emit the leave field for Opening Auction event for the market
    check_auction_leave_events_for_opening_auction(_market.id, False)

    # Check the MARKET_DATA event stream for Opening Auction trading mode event for the market
    check_market_events_for_trading_mode(_market.id, trading_mode="TRADING_MODE_OPENING_AUCTION")

    # submit order cross, market should stay in opening auction
    cross_order_profile_dict = [
        {"market": _market.id, "size": 1, "price": 1000, "side": "Buy", "trader": trader1, "tforce": "GTC"},
        {"market": _market.id, "size": 1, "price": 1000, "side": "Sell", "trader": trader2, "tforce": "GTC"},
    ]
    cross_orders_submitted = ordersMod.submit_limit_orders_to_pool(cross_order_profile_dict)
    for order in cross_orders_submitted:
        ordersMod.wait_for_order_status(order_ref=order[0], status="STATUS_ACTIVE")

    # check its still in opening auction
    state = marketsTrading.get_market_data(marketId=_market.id, marketData="marketTradingMode")
    assert state == "TRADING_MODE_OPENING_AUCTION"

    # lp commitment
    lp = LiquidityProvider(market_id=_market.id, sla_provider=lp_trader)
    lp.new_provision()
    lp.wait_for_lp_state()

    check_auction_leave_events_for_opening_auction(_market.id, True)
    check_market_events_for_trading_mode(_market.id, trading_mode="TRADING_MODE_CONTINUOUS")
    for order in cross_orders_submitted:
        ordersMod.wait_for_order_status(order_ref=order[0], status="STATUS_FILLED")


@pytest.mark.full
@pytest.mark.matching_engine
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/9279")
@pytest.mark.parametrize(
    "order_param",
    [
        ("Buy", 960, "Sell", 1000, "Sell", 960, "bestBidPrice"),
        ("Buy", 960, "Buy", 1000, "Sell", 1000, "bestOfferPrice"),
    ],
)
def test_opening_auction_no_bid_ask(context, proposer, order_param):
    """
    A market with default trading mode "continuous trading" will start with an opening auction.
    The opening auction will run from the close of voting on the market proposal (assumed to pass successfully) until:
        past the enactment time if there are orders crossing on the book and liquidity is supplied but after the auction uncrossing we will not have:

        0026-AUCT-021
        - best bid; it will still open

        0026-AUCT-022
        - or best ask; it will still open
    """
    (trader1, trader2, lp_trader) = marketsTrading.traders(
        context, deposit=True, count=3, update_balance=True, new_trader_set=True, trader_type="no_bid_ask"
    )
    _market = governMod.Market(context, proposer, sla_submit=False)
    _market.propose(proposer)
    asset = _market.assetId

    logging.info(f"Market Created is {_market.id}")

    # Check the AUCTION event stream for Opening Auction event for the market
    check_auction_leave_events_for_opening_auction(_market.id, False)

    # Check the MARKET_DATA event stream for Opening Auction trading mode event for the market
    check_market_events_for_trading_mode(_market.id, trading_mode="TRADING_MODE_OPENING_AUCTION")

    # supply liquidity provision
    lp = LiquidityProvider(market_id=_market.id, asset_id=asset, sla_provider=lp_trader)
    lp.new_provision()

    # submit orders that do not cross, market should stay in opening auction
    order_profile_dict = [
        {
            "market": _market.id,
            "size": 1,
            "price": order_param[1],
            "side": order_param[0],
            "trader": trader1,
            "tforce": "GTC",
        },
        {
            "market": _market.id,
            "size": 1,
            "price": order_param[3],
            "side": order_param[2],
            "trader": trader1,
            "tforce": "GTC",
        },
    ]
    submitted_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    # check market is still in opening auction
    check_market_events_for_trading_mode(_market.id, trading_mode="TRADING_MODE_OPENING_AUCTION")

    #  which of the submitted_orders will trade?
    if order_param[6] == "bestBidPrice":
        ord1 = submitted_orders[0][1]
    else:
        ord1 = submitted_orders[1][1]

    # cross with a previous order
    _, ord2 = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        side=order_param[4],
        price=order_param[5],
        trader=trader2,
        tforce="GTC",
        confirm_order=True,
    )

    # wait for trade
    marketsTrading.wait_for_trade(marketId=_market.id, ord1=ord1, ord2=ord2)

    check_market_events_for_trading_mode(_market.id, trading_mode="TRADING_MODE_CONTINUOUS")

    price = marketsTrading.get_market_data(marketId=_market.id, marketData=order_param[6])
    assert price == 0, f"Expecting {order_param[6]}==0"

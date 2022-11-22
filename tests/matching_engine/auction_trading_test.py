import json
import logging
import pytest

from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.govMod import governMod
from modules.utils import utils
from modules.assetsMod.astsMod import scale_to_asset_decimal_places
import settings


def add_mprec(amount, market=None, ovr=None):
    market = settings.context['MarketID'] if market is None else market
    return marketsTrading.apply_market_precision(market=market, price=amount, market_precision=ovr)


def add_pprec(size, market=None):
    market = settings.context['MarketID'] if market is None else market
    return marketsTrading.apply_position_precision(market=market, size=size)


def add_aprec(bal, asset=None):
    asset = settings.context['AssetID'] if asset is None else asset
    return scale_to_asset_decimal_places(asset=asset, amount=bal)


@pytest.fixture()
def marketId(context):
    return context["MarketID"]


@pytest.fixture(autouse=True, scope='module')
def auction_trading_setup(context):
    min_auction_duration = networkMod.return_network_param("market.auction.minimumDuration")
    if min_auction_duration != "2s":
        reset_network_param = True
        governMod.param_change(context, "market.auction.minimumDuration", "2s")

    marketsTrading.traders(context, count=2, deposit=True)
    governMod.market(context)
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
def test_AuctionLimitRejectedInAuction_IOC_FOK_GFN(
        context, order_param

):
    """
    0068-MATC-021, 0026-AUCT-additional-tests
    Incoming orders have their status set to REJECTED and are not processed further

    Order reason of "ORDER_ERROR_GFN_ORDER_DURING_AN_AUCTION"
    when the market is in auction and a GFN order is sent in (0024-OSTA-013)

    Order reason of "ORDER_ERROR_CANNOT_SEND_FOK_ORDER_DURING_AUCTION"
    when trying to send a FOK order during auction (0024-OSTA-015)
    """
    ordersMod.reset_market(context, market=context["MarketID"],
                           state_reqd='TRADING_MODE_MONITORING_AUCTION')
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=context["MarketID"],
                                               price=1000,
                                               side="Buy",
                                               trader=context["traders"][1],
                                               tforce=order_param[0],
                                               confirm_order=True,
                                               confirm_status="Rejected",
                                               reason=order_param[1])

    # assert ordersMod.find_and_verify_order_event(context,
    #                                              market=context["MarketID"],
    #                                              trader=context["traders"][1],
    #                                              side='Buy',
    #                                              status="Rejected",
    #                                              ordRef=ord_ref,
    #                                              tforce=order_param[0],
    #                                              ordtype="Limit"
    #                                              )


@pytest.mark.parametrize(
    "order_param",
    (
            ["GTC"],
            ["GTT"],
            ["GFA"]
    ),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.matching_engine
def test_AuctionMarketOrdersRejected_GTC_GTT_GFA(
        context, order_param

):
    """
    0068-MATC-022
    GTC/GTT/GFA
    All MARKET orders are rejected.
    0024-OSTA-004
    """
    ordersMod.reset_market(context, market=context["MarketID"],
                           state_reqd='TRADING_MODE_MONITORING_AUCTION')

    wallet_response = ordersMod.market_order_submit(context,
                                                    market=context["MarketID"],
                                                    side="Buy",
                                                    trader=context["traders"][1],
                                                    tforce=order_param[0])

    assert "is expected to be of type FOK or IOC when order is of type MARKET" in wallet_response


@pytest.mark.parametrize(
    "order_param",
    (
            ["GTC"],
            ["GTT"],
            ["GFA"]
    ),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.matching_engine
def test_AuctionLimitOrdersBookedNoMatching_GTC_GTT_GFA(
        context, order_param

):
    """
    0068-MATC-023, 0026-AUCT-004
    LIMIT orders are placed into the book and no matching takes place
    0024-OSTA-004
    """
    ordersMod.reset_market(context, market=context["MarketID"],
                           state_reqd='TRADING_MODE_MONITORING_AUCTION')

    if order_param[0] == "GTT":
        expireInSecs = 60
    else:
        expireInSecs = None

    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=context["MarketID"],
                                                   side="Buy",
                                                   price='980',
                                                   trader=context["traders"][1],
                                                   tforce=order_param[0],
                                                   expireInSecs=expireInSecs)

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=context["MarketID"],
                                                 trader=context["traders"][1],
                                                 side='Buy',
                                                 status="Active",
                                                 ordRef=ord_ref,
                                                 tforce=order_param[0],
                                                 ordtype="Limit"
                                                 )


@pytest.mark.parametrize(
    "order_param",
    (
            ["GTC"],
            ["GTT"],
            ["GFA"]
    ),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.matching_engine
def test_LimitOrdersBookedNoMatching_GTC_GTT_GFA(
        context, order_param

):
    """
    0068-MATC-024, 0026-AUCT-006
    The indicative price and volume values are updated after every change to the order book.
    As a user, I can get information about the trading mode of the market (through the market framework) (0026-AUCT-005)
    As a user, the market depth API provides the same data that would be sent during continuous trading (0026-AUCT-007)
    As an API user, I can identify if and why a market is in Auction, auction start and end times (0026-AUCT-008)
    """
    governMod.market(context, create_new=True)

    # Now that we have a market in Continuous trading mode
    # Get market data and assert the data elements to satisfy acceptance criteria
    market_data = marketsTrading.get_market_data(marketId=context["MarketID"])
    marketsTrading.check_market_response_elements(market_data=market_data)

    # Retrieve the market depth data and assert the data elements to satisfy acceptance criteria
    market_depth = marketsTrading.get_market_depth(marketId=context["MarketID"], wait_for_last_trade=True)
    marketsTrading.check_market_depth_response_elements(market_depth=market_depth)

    ordersMod.reset_market(context, market=context["MarketID"],
                           state_reqd='TRADING_MODE_MONITORING_AUCTION')

    if order_param[0] == "GTT":
        expireInSecs = 60
    else:
        expireInSecs = None

    _ipb = marketsTrading.get_market_data(marketId=context["MarketID"], marketData='indicativePrice')
    _ivb = marketsTrading.get_market_data(marketId=context["MarketID"], marketData='indicativeVolume')

    assert int(_ipb) == 0
    assert int(_ivb) == 0

    ord_ref, ord_id2 = ordersMod.limit_order_submit(context,
                                                   market=context["MarketID"],
                                                   side="Buy",
                                                   price='1000',
                                                   trader=context["traders"][1],
                                                   tforce=order_param[0],
                                                   expireInSecs=expireInSecs)

    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=context["MarketID"],
                                                   side="Sell",
                                                   price='1000',
                                                   trader=context["traders"][0],
                                                   tforce=order_param[0],
                                                   expireInSecs=expireInSecs)

    marketsTrading.wait_for_market_data_update(market_id=context["MarketID"], param='indicativePrice',
                                               exp_value=str(add_mprec("1000")))
    marketsTrading.wait_for_market_data_update(market_id=context["MarketID"], param='indicativeVolume',
                                               exp_value=str(add_pprec("1")))

    marketsTrading.market_check(marketId=context["MarketID"],
                                reqd_state='TRADING_MODE_MONITORING_AUCTION')

    # Now that we have a market in Auction mode
    # Get market data and assert the data elements to satisfy acceptance criteria
    market_data = marketsTrading.get_market_data(marketId=context["MarketID"])
    marketsTrading.check_market_response_elements(market_data=market_data)

    # # Retrieve the market depth data and assert the data elements to satisfy acceptance criteria
    market_depth = marketsTrading.get_market_depth(marketId=context["MarketID"], wait_for_last_trade=True)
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
def test_AuctionPeggedOrdersParked_GTC_GTT_GFA(
        context, order_param

):
    """
    0068-MATC-025
    PEGGED orders are parked (and have their status set to PARKED).
    0024-OSTA-004
    """
    ordersMod.reset_market(context, market=context["MarketID"],
                           state_reqd='TRADING_MODE_MONITORING_AUCTION')

    if order_param[0] == "GTT":
        expireInSecs = 60
    else:
        expireInSecs = None

    ord_ref, ord_id = ordersMod.pegged_order_submit(context,
                                                    market=context["MarketID"],
                                                    side="Buy",
                                                    trader=context["traders"][1],
                                                    tforce=order_param[0],
                                                    expireInSecs=expireInSecs,
                                                    pegOffset=1000,
                                                    pegRef='bestBidPrice')

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=context["MarketID"],
                                                 trader=context["traders"][1],
                                                 side='Buy',
                                                 status="Parked",
                                                 ordRef=ord_ref,
                                                 tforce=order_param[0],
                                                 ordtype="Limit"
                                                 )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_PeggedParkedIntoAuction(
        context

):
    """
    0068-MATC-026
    When a market moves into an auction:
    All PEGGED orders are parked (and have their status set to PARKED).
    """
    ordersMod.reset_market(context, market=context["MarketID"])

    ord_ref, ord_id = ordersMod.pegged_order_submit(context,
                                                    market=context["MarketID"],
                                                    side="Sell",
                                                    trader=context["traders"][1],
                                                    tforce="GTC",
                                                    pegOffset=1000,
                                                    pegRef='bestOfferPrice')

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=context["MarketID"],
                                                 trader=context["traders"][1],
                                                 side='Sell',
                                                 status="Active",
                                                 ordRef=ord_ref,
                                                 tforce="GTC",
                                                 ordtype="Limit"
                                                 )

    ordersMod.reset_market(context, market=context["MarketID"],
                           state_reqd='TRADING_MODE_MONITORING_AUCTION',
                           keep_orders=True)

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=context["MarketID"],
                                                 trader=context["traders"][1],
                                                 side='Sell',
                                                 status="Parked",
                                                 ordRef=ord_ref,
                                                 tforce="GTC",
                                                 ordtype="Limit"
                                                 )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_GFN_OrdersCancelledIntoAuction(
        context

):
    """
    0068-MATC-027
    0026-AUCT-015
    When a market moves into an auction:
    All GFN orders are cancelled..
    """
    ordersMod.reset_market(context, market=context["MarketID"])

    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=context["MarketID"],
                                                   side="Sell",
                                                   price=960,
                                                   trader=context["traders"][1],
                                                   tforce='GFN')

    ordersMod.reset_market(context, market=context["MarketID"],
                           state_reqd='TRADING_MODE_MONITORING_AUCTION',
                           keep_orders=True)

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=context["MarketID"],
                                                 trader=context["traders"][1],
                                                 side='Sell',
                                                 status="Cancelled",
                                                 ordRef=ord_ref,
                                                 tforce='GFN',
                                                 ordtype="Limit"
                                                 )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_GTC_GTT_OrdersActiveIntoAuction(
        context

):
    """
    0068-MATC-028
    When a market moves into an auction:
    All GTC/GTT orders remain on the book untouched.
    """
    ordersMod.reset_market(context, market=context["MarketID"])

    ord_ref_GTT, o_gtt_id = ordersMod.limit_order_submit(context,
                                                         market=context["MarketID"],
                                                         side="Sell",
                                                         price=960,
                                                         trader=context["traders"][1],
                                                         tforce="GTT",
                                                         expireInSecs=120)
    ord_ref_GTC, o_gtc_id = ordersMod.limit_order_submit(context,
                                                         market=context["MarketID"],
                                                         side="Sell",
                                                         price=960,
                                                         trader=context["traders"][0],
                                                         tforce="GTC")

    ordersMod.reset_market(context, market=context["MarketID"],
                           state_reqd='TRADING_MODE_MONITORING_AUCTION',
                           keep_orders=True)

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=context["MarketID"],
                                                 trader=context["traders"][1],
                                                 side='Sell',
                                                 status="Active",
                                                 ordRef=ord_ref_GTT,
                                                 tforce="GTT",
                                                 ordtype="Limit"
                                                 )
    assert ordersMod.find_and_verify_order_event(context,
                                                 market=context["MarketID"],
                                                 trader=context["traders"][1],
                                                 side='Sell',
                                                 status="Active",
                                                 ordRef=ord_ref_GTC,
                                                 tforce="GTC",
                                                 ordtype="Limit"
                                                 )


@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_cancelActiveAndParkedOrdersInAuction(
        context

):
    """
    0068-MATC-033
    Any persistent order that is currently ACTIVE or PARKED can be canceled.
    0024-OSTA-004
    """
    ordersMod.reset_market(context, market=context["MarketID"],
                           state_reqd='TRADING_MODE_MONITORING_AUCTION')

    active_GFA, act_gfa_id = ordersMod.limit_order_submit(context,
                                                          market=context["MarketID"],
                                                          side="Buy",
                                                          price=960,
                                                          trader=context["traders"][0],
                                                          tforce="GFA")
    active_GTT, act_gtt_id = ordersMod.limit_order_submit(context,
                                                          market=context["MarketID"],
                                                          side="Buy",
                                                          price=961,
                                                          trader=context["traders"][0],
                                                          tforce="GTT",
                                                          expireInSecs=120)
    parked_ref, parked_id = ordersMod.pegged_order_submit(context,
                                                          market=context["MarketID"],
                                                          side='Buy',
                                                          trader=context["traders"][0],
                                                          tforce='GTC',
                                                          pegOffset=100,
                                                          pegRef='bestBidPrice',
                                                          confirm_status='Parked',
                                                          confirm_datanode=True)
    cancel_response = ordersMod.cancel_traders_orders(context, traders=[context["traders"][0]])

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=context["MarketID"],
                                                 trader=context["traders"][0],
                                                 side='Buy',
                                                 status="Cancelled",
                                                 ordRef=active_GTT,
                                                 tforce="GTT",
                                                 ordtype="Limit"
                                                 )

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=context["MarketID"],
                                                 trader=context["traders"][0],
                                                 side='Buy',
                                                 status="Cancelled",
                                                 ordRef=active_GFA,
                                                 tforce="GFA",
                                                 ordtype="Limit"
                                                 )
    assert ordersMod.find_and_verify_order_event(context,
                                                 market=context["MarketID"],
                                                 trader=context["traders"][0],
                                                 side='Buy',
                                                 status="Cancelled",
                                                 ordRef=parked_ref,
                                                 tforce="GTC",
                                                 ordtype="Limit"
                                                 )


@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_amend_price_persistent_orders_in_auction(
        context

):
    """
    0068-MATC-034
    The price of any persistent order can be updated
    """
    ordersMod.reset_market(context, market=context["MarketID"],
                           state_reqd='TRADING_MODE_MONITORING_AUCTION')
    active_GFA, GFA_id = ordersMod.limit_order_submit(context,
                                                      market=context["MarketID"],
                                                      side="Buy",
                                                      price=960,
                                                      trader=context["traders"][0],
                                                      tforce="GFA",
                                                      confirm_order=True)
    active_GTT, GTT_id = ordersMod.limit_order_submit(context,
                                                      market=context["MarketID"],
                                                      side="Buy",
                                                      price=961,
                                                      trader=context["traders"][0],
                                                      tforce="GTT",
                                                      expireInSecs=120,
                                                      confirm_order=True)
    parked_ref, pegg_id = ordersMod.pegged_order_submit(context,
                                                        market=context["MarketID"],
                                                        side='Buy',
                                                        trader=context["traders"][0],
                                                        tforce='GTC',
                                                        pegOffset=100,
                                                        pegRef='bestBidPrice',
                                                        confirm_order=True)

    ordersMod.amend_order(context, market=context["MarketID"], trader=context["traders"][0], orderId=GFA_id,
                          price=971, confirm_amendment=True)
    ordersMod.amend_order(context, market=context["MarketID"], trader=context["traders"][0], orderId=GTT_id,
                          price=971)
    ordersMod.amend_order(context, market=context["MarketID"], trader=context["traders"][0], orderId=pegg_id,
                          pegRef='bestBidPrice', pegOff=110, status="Parked")


@pytest.mark.full
@pytest.mark.matching_engine
def test_amend_size_persistent_orders_in_auction(
        context

):
    """
    0068-MATC-035
    The size of any persistent order can be updated
    """
    ordersMod.reset_market(context, market=context["MarketID"],
                           state_reqd='TRADING_MODE_MONITORING_AUCTION')
    active_GFA, GFA_id = ordersMod.limit_order_submit(context,
                                                      market=context["MarketID"],
                                                      side="Buy",
                                                      price=960,
                                                      trader=context["traders"][0],
                                                      tforce="GFA",
                                                      confirm_order=True)
    active_GTT, GTT_id = ordersMod.limit_order_submit(context,
                                                      market=context["MarketID"],
                                                      side="Buy",
                                                      price=961,
                                                      trader=context["traders"][0],
                                                      tforce="GTT",
                                                      expireInSecs=120,
                                                      confirm_order=True)
    parked_ref, pegg_id = ordersMod.pegged_order_submit(context,
                                                        market=context["MarketID"],
                                                        side='Buy',
                                                        trader=context["traders"][0],
                                                        tforce='GTC',
                                                        pegOffset=100,
                                                        pegRef='bestBidPrice',
                                                        confirm_order=True)

    ordersMod.amend_order(context, market=context["MarketID"], trader=context["traders"][0], orderId=GFA_id,
                          sizeDelta=2, confirm_amendment=True)
    ordersMod.amend_order(context, market=context["MarketID"], trader=context["traders"][0], orderId=GTT_id,
                          sizeDelta=2, confirm_amendment=True)
    ordersMod.amend_order(context, market=context["MarketID"], trader=context["traders"][0], orderId=pegg_id,
                          sizeDelta=2, status="Parked", confirm_amendment=True)


@pytest.mark.full
@pytest.mark.matching_engine
def test_amend_tif_persistent_orders_in_auction(
        context

):
    """
    0068-MATC-036
    Changing the TIF can only occur between GTC and GTT.
    Any attempt to amend to another TIF flag is rejected.
    A GTT must have an expiresAt value but a GTC must not have one.
    """
    ordersMod.reset_market(context, market=context["MarketID"],
                           state_reqd='TRADING_MODE_MONITORING_AUCTION')
    active_GTC, GTC_id = ordersMod.limit_order_submit(context,
                                                      market=context["MarketID"],
                                                      side="Buy",
                                                      price=960,
                                                      trader=context["traders"][0],
                                                      tforce="GTC",
                                                      confirm_order=True)
    active_GTT, GTT_id = ordersMod.limit_order_submit(context,
                                                      market=context["MarketID"],
                                                      side="Buy",
                                                      price=961,
                                                      trader=context["traders"][0],
                                                      tforce="GTT",
                                                      expireInSecs=120,
                                                      confirm_order=True)
    parked_ref, pegg_id = ordersMod.pegged_order_submit(context,
                                                        market=context["MarketID"],
                                                        side='Buy',
                                                        trader=context["traders"][0],
                                                        tforce='GTC',
                                                        pegOffset=100,
                                                        pegRef='bestBidPrice',
                                                        confirm_order=True)

    ordersMod.amend_order(context, market=context["MarketID"], trader=context["traders"][0], orderId=GTC_id,
                          timeInForce="GTT", expireInSecs=120, confirm_amendment=True)
    ordersMod.amend_order(context, market=context["MarketID"], trader=context["traders"][0], orderId=GTT_id,
                          timeInForce="GTC", confirm_amendment=True)
    ordersMod.amend_order(context, market=context["MarketID"], trader=context["traders"][0], orderId=pegg_id,
                          timeInForce="GTT", expireInSecs=120, status='Parked', confirm_amendment=True)


@pytest.mark.full
@pytest.mark.matching_engine
def test_update_cancelled_orders_rejected_auction(
        context, marketId

):
    """
    0068-MATC-037
    An update to an order that is not ACTIVE or PARKED (Stopped, Cancelled, Expired, Filled) will be rejected
    """
    ordersMod.reset_market(context, market=context["MarketID"],
                           state_reqd='TRADING_MODE_MONITORING_AUCTION')

    limit_cancelled, limit_cancelled_id = ordersMod.limit_order_submit(context,
                                                                       market=context["MarketID"],
                                                                       side="Sell",
                                                                       price=960,
                                                                       trader=context["traders"][1],
                                                                       tforce='GFN',
                                                                       confirm_status="Rejected")

    limit_cancelled_id = ordersMod.find_and_verify_order_event(context,
                                                               market=context["MarketID"],
                                                               trader=context["traders"][1],
                                                               side='Sell',
                                                               status="Rejected",
                                                               ordRef=limit_cancelled,
                                                               tforce='GFN',
                                                               ordtype="Limit",
                                                               reason='ORDER_ERROR_CANNOT_SEND_GFN_ORDER_DURING_AN_AUCTION'
                                                               )

    limit_expired, limit_expired_id = ordersMod.limit_order_submit(context,
                                                                   market=context["MarketID"],
                                                                   side="Sell",
                                                                   price=960,
                                                                   trader=context["traders"][1],
                                                                   tforce='GTT',
                                                                   expireInSecs=-1,
                                                                   confirm_status="Rejected")

    limit_expired_id = ordersMod.find_and_verify_order_event(context,
                                                             market=context["MarketID"],
                                                             trader=context["traders"][1],
                                                             side='Sell',
                                                             status="Rejected",
                                                             ordRef=limit_expired,
                                                             tforce='GTT',
                                                             ordtype="Limit",
                                                             reason="ORDER_ERROR_INVALID_EXPIRATION_DATETIME"
                                                             )

    parked_ref, parked_id = ordersMod.pegged_order_submit(context,
                                                          market=context["MarketID"],
                                                          side="Buy",
                                                          trader=context["traders"][1],
                                                          tforce="GTC",
                                                          pegOffset=1000,
                                                          pegRef='bestBidPrice',
                                                          confirm_status="Parked")

    parked_id = ordersMod.find_and_verify_order_event(context,
                                                      market=context["MarketID"],
                                                      trader=context["traders"][1],
                                                      side='Buy',
                                                      status="Parked",
                                                      ordRef=parked_ref,
                                                      tforce="GTC",
                                                      ordtype="Limit"
                                                      )
    profile_dict = [
        {'market': marketId, 'trader': context['traders'][1], 'orderId': limit_cancelled_id, 'price': 971,
         'error_msg': "Invalid Order ID", 'confirm_amendment': False},
        {'market': marketId, 'trader': context['traders'][1], 'orderId': limit_expired_id, 'price': 971,
         'error_msg': "Invalid Order ID", 'confirm_amendment': False},
        {'market': marketId, 'trader': context['traders'][1], 'orderId': parked_id, 'pegOff': 110,
         'confirm_amendment': True, 'status': 'Parked'}]
    utils.submit_to_pool(context, ordersMod.amend_order, profile_dict)
    profile_dict = [
        {'market': marketId, 'trader': context['traders'][1], 'orderId': limit_cancelled_id, 'sizeDelta': 2,
         'error_msg': "Invalid Order ID", 'confirm_amendment': False},
        {'market': marketId, 'trader': context['traders'][1], 'orderId': limit_expired_id, 'sizeDelta': 2,
         'error_msg': "Invalid Order ID", 'confirm_amendment': False},
        {'market': marketId, 'trader': context['traders'][1], 'orderId': parked_id, 'sizeDelta': 2,
         'confirm_amendment': True, 'status': 'Parked'}]
    utils.submit_to_pool(context, ordersMod.amend_order, profile_dict)
    profile_dict = [
        {'market': marketId, 'trader': context['traders'][1], 'orderId': limit_cancelled_id, 'timeInForce': 'GTT',
         'expireInSecs': 60,
         'error_msg': "Invalid Order ID", 'confirm_amendment': False},
        {'market': marketId, 'trader': context['traders'][1], 'orderId': limit_expired_id, 'timeInForce': 'GFA',
         'wallet_error_msg': "cannot amend to time in force GFA", 'confirm_amendment': False},
        {'market': marketId, 'trader': context['traders'][1], 'orderId': parked_id, 'timeInForce': 'GFA',
         'confirm_amendment': True, 'status': 'Parked',
         'wallet_error_msg': "cannot amend to time in force GFA"}]
    utils.submit_to_pool(context, ordersMod.amend_order, profile_dict)


@pytest.mark.full
@pytest.mark.matching_engine
def test_create_new_market_opening_auction(context):
    """
    As a user, I can configure a market through the market configuration to use auction mode
    """
    # Create a standard Market
    governMod.market(context=context, create_new=True, continuous=False)
    market_id = context["MarketID"]
    logging.info(f"Market Created is {market_id}")

    # Check the AUCTION event stream for Opening Auction event for the market
    check_auction_events_for_opening_auction(context)

    # Check the MARKET_DATA event stream for Opening Auction trading mode event for the market
    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    # Retrieve the market details from grpc api and check the details
    # This is calling MarketByIDRequest gRPC method
    # Returns tradingMode which is set to TRADING_MODE_OPENING_AUCTION
    market_details = marketsTrading.get_market(marketId=market_id)
    assert market_details["tradingMode"] == "TRADING_MODE_OPENING_AUCTION"


@pytest.mark.full
@pytest.mark.matching_engine
def test_create_new_market_opening_auction_duration(context):
    """
    Create a new market and check for Opening Auction and Opening Auction Duration
    """
    # Create a standard Market with the enactment time offset set to the auction call duration
    auction_call_duration = 30
    proposer = context["valid_proposer"][0][0]
    _market = governMod.Market(context, proposer, enactTimeOffset=auction_call_duration)
    _market.propose(proposer,
                    state='Passed')

    expected_auction_start = _market.event['proposal']['timestamp']
    expected_auction_end = _market.event['proposal']['terms']['enactmentTimestamp']
    # Check if data node has been refreshed and the auction start time has been updated

    marketsTrading.wait_for_market_data_update(market_id=_market.id,
                                               param="auctionStart",
                                               exp_value=str(expected_auction_start))

    # Now get the updated market data and assert the auction duration
    market_data = marketsTrading.get_market_data(marketId=_market.id)

    auction_open_time = int(market_data["auctionStart"])
    auction_close_time = int(market_data["auctionEnd"])

    # Time difference is in nanoseconds , so covert to seconds before checking
    auction_open_duration = (auction_close_time - auction_open_time) / 1000000000
    assert auction_call_duration - auction_open_duration <= 5, f"Auction duration not within tolerance of 5, duration is {auction_call_duration - auction_open_duration}"


@pytest.mark.full
@pytest.mark.matching_engine
def test_create_new_market_rejected(context):
    """
    0026-AUCT-003
    Reject market proposal if the duration of the auction period at market creation is below the
    minimum auction period defined within the network
    """
    # Check and update as necessary the below network param to satisfy the test
    reset_network_param = False
    min_auction_duration = networkMod.return_network_param("market.auction.minimumDuration")
    if min_auction_duration != "30s":
        reset_network_param = True
        governMod.param_change(context, "market.auction.minimumDuration", "30s")

    proposer = context['valid_proposer'][0][0]
    # Create a new market which is rejected as the min auction duration is greater than the auction duration
    _market = governMod.Market(context, proposer)
    _market.propose(proposer, state="Rejected",
                    proposal_exception_expected=True)

    # Retrieve the new market proposal and assert that the proposal is Rejected and the rejection reason
    assert 'PROPOSAL_ERROR_OPENING_AUCTION_DURATION_TOO_SMALL' in _market.rejection_reason
    assert 'proposal opening auction duration is too short' in _market.tx_error


def check_auction_events_for_opening_auction(context):
    # Retrieve the AUCTION events for Opening Auction from the Auction events
    ebus = utils.scan_events(settings.busEventTypeDict.get("Auction")["Name"],
                             search_list=["leave"],
                             marketId=context["MarketID"])

    for e in ebus:
        json_event = json.loads(e)
        logging.info(f"Event collected is {json_event}")
        assert json_event["auction"]["openingAuction"] is True
        assert json_event["auction"]["leave"] is True
        assert json_event["auction"]["trigger"] == "AUCTION_TRIGGER_OPENING"


def check_market_events_for_trading_mode(context, trading_mode):
    # Retrieve the MARKET events for Opening Auction
    ebus = utils.scan_events(settings.busEventTypeDict.get("MarketData")["Name"],
                             search_list=[trading_mode],
                             marketId=context["MarketID"],
                             rows_reqd=1)

    for e in ebus:
        json_event = json.loads(e)
        logging.info(f"Event collected is {json_event}")
        assert json_event["marketData"]["marketTradingMode"] == trading_mode
        if trading_mode == "TRADING_MODE_OPENING_AUCTION":
            assert json_event["marketData"]["trigger"] == "AUCTION_TRIGGER_OPENING"



@pytest.mark.full
@pytest.mark.matching_engine
def test_opening_auction_opens(context):
    """
    0026-AUCT-009
    A market which has been validated, is past it's enactment time and has sufficient traders/liquidity
    """

    _market = governMod.Market(context, context["valid_proposer"][0][0])
    _market.propose(context["valid_proposer"][0][0],
                    state='Enacted')

    expected_auction_start = _market.event['proposal']['timestamp']
    market_id = _market.id
    # Check if data node has been refreshed and the auction start time has been updated

    marketsTrading.wait_for_market_data_update(market_id=market_id,
                                                             param="auctionStart",
                                                             exp_value=str(expected_auction_start))

    logging.info(f"Market Created is {market_id}")

    (trader1, trader2, trader3) = marketsTrading.traders(
        context, deposit=True, count=3, update_balance=True, new_trader_set=True, trader_type="unique"
    )
    # Check the AUCTION event stream for Opening Auction event for the market
    check_auction_events_for_opening_auction(context)

    # Check the MARKET_DATA event stream for Opening Auction trading mode event for the market
    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Buy",
        price=960,
        trader=trader1,
        tforce="GTC",
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Buy",
        price=1000,
        trader=trader1,
        tforce="GTC",
    )

    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Sell",
        price=1000,
        trader=trader2,
        tforce="GTC",
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Sell",
        price=1200,
        trader=trader1,
        tforce="GTC",
        confirm_order=True,
        confirm_datanode=True,
    )
    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_CONTINUOUS")


@pytest.mark.full
@pytest.mark.matching_engine
def test_opening_auction_opens_after_enactment(context):
    """
    0026-AUCT-009
    A market which has been validated, has sufficient orders/liquidity but is not eyst past it's enactment time does
    not open.
    """
    _market = governMod.Market(context, context["valid_proposer"][0][0], enactTimeOffset=30)
    _market.propose(context["valid_proposer"][0][0],
                    state='Passed')

    expected_auction_start = _market.event['proposal']['timestamp']
    market_id = _market.id
    # Check if data node has been refreshed and the auction start time has been updated

    marketsTrading.wait_for_market_data_update(market_id=market_id,
                                                             param="auctionStart",
                                                             exp_value=str(expected_auction_start))

    logging.info(f"Market Created is {market_id}")

    (trader1, trader2, trader3) = marketsTrading.traders(
        context, deposit=True, count=3, update_balance=True, new_trader_set=True, trader_type="unique"
    )
    # Check the AUCTION event stream for Opening Auction event for the market
    check_auction_events_for_opening_auction(context)

    # Check the MARKET_DATA event stream for Opening Auction trading mode event for the market
    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Buy",
        price=960,
        trader=trader1,
        tforce="GTC",
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Buy",
        price=1000,
        trader=trader1,
        tforce="GTC",
    )

    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Sell",
        price=1000,
        trader=trader2,
        tforce="GTC",
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Sell",
        price=1200,
        trader=trader1,
        tforce="GTC",
        confirm_order=True
    )

    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")


@pytest.mark.full
@pytest.mark.matching_engine
def test_opening_auction_no_lp_doesnt_open(context):
    """
    0026-AUCT-010
    A market with no Liquidity commitment does not leave opening auction
    """

    _market = governMod.Market(context, context["valid_proposer"][0][0], enactTimeOffset=30)
    _market.propose(context["valid_proposer"][0][0],
                    state='Passed')

    expected_auction_start = _market.event['proposal']['timestamp']
    market_id = _market.id
    # Check if data node has been refreshed and the auction start time has been updated

    marketsTrading.wait_for_market_data_update(market_id=market_id,
                                                             param="auctionStart",
                                                             exp_value=str(expected_auction_start))

    logging.info(f"Market Created is {market_id}")

    (trader1, trader2, trader3) = marketsTrading.traders(
        context, deposit=True, count=3, update_balance=True, new_trader_set=True, trader_type="unique"
    )
    # Check the AUCTION event stream for Opening Auction event for the market
    check_auction_events_for_opening_auction(context)

    # Check the MARKET_DATA event stream for Opening Auction trading mode event for the market
    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    ordersMod.CancelLiquidity(context, context["valid_proposer"][0][0], market_id)

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Buy",
        price=960,
        trader=trader1,
        tforce="GTC",
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Buy",
        price=1000,
        trader=trader1,
        tforce="GTC",
    )

    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Sell",
        price=1000,
        trader=trader2,
        tforce="GTC",
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Sell",
        price=1200,
        trader=trader1,
        tforce="GTC",
        confirm_order=True
    )

    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    buy_shape = [
        [7, "bestBidPrice", 5],
        [7, "midPrice", 3],
    ]
    sell_shape = [
        [3, "bestOfferPrice", 5],
        [13, "midPrice", 7],
    ]

    ordersMod.ProvideLiquidity(
        context,
        marketId=market_id,
        trader=trader3,
        commitment=200000,
        fee="0.2",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10)
    )
    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_CONTINUOUS")



@pytest.mark.full
@pytest.mark.matching_engine
def test_opening_auction_too_much_opening_volume_increase_lp(context):
    """
    0026-AUCT-011
    A market where there is not enough liquidity to meet the opening interest will not open.
    The market will open if sufficient liquidity is staked.
    """
    _market = governMod.Market(context, context["valid_proposer"][0][0], enactTimeOffset=30)
    _market.propose(context["valid_proposer"][0][0],
                    state='Passed')

    expected_auction_start = _market.event['proposal']['timestamp']
    market_id = _market.id
    # Check if data node has been refreshed and the auction start time has been updated

    marketsTrading.wait_for_market_data_update(market_id=market_id,
                                                             param="auctionStart",
                                                             exp_value=str(expected_auction_start))

    logging.info(f"Market Created is {market_id}")

    (trader1, trader2, trader3) = marketsTrading.traders(
        context, deposit=True, count=3, update_balance=True, new_trader_set=True, trader_type="unique"
    )
    # Check the AUCTION event stream for Opening Auction event for the market
    check_auction_events_for_opening_auction(context)

    # Check the MARKET_DATA event stream for Opening Auction trading mode event for the market
    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    ordersMod.CancelLiquidity(context, context["valid_proposer"][0][0], market_id)

    buy_shape = [
        [7, "bestBidPrice", 5],
        [7, "midPrice", 3],
    ]
    sell_shape = [
        [3, "bestOfferPrice", 5],
        [13, "midPrice", 7],
    ]

    result = ordersMod.ProvideLiquidity(
        context,
        marketId=market_id,
        trader=context["valid_proposer"][0][0],
        commitment=100,
        fee="0.2",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10)
    )
    assert result.get("txHash") != ""

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Buy",
        price=960,
        trader=trader1,
        tforce="GTC",
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Buy",
        price=1000,
        trader=trader1,
        size = 20,
        tforce="GTC",
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Sell",
        price=1000,
        size = 20,
        trader=trader2,
        tforce="GTC",
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Sell",
        price=1200,
        trader=trader1,
        tforce="GTC",
        confirm_order=True
    )

    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    result = ordersMod.ProvideLiquidity(
        context,
        marketId=market_id,
        trader=context["valid_proposer"][0][0],
        commitment=10000,
        fee="0.2",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10)
    )
    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_CONTINUOUS")


@pytest.mark.full
@pytest.mark.matching_engine
def test_opening_auction_too_much_opening_volume_decrease_match(context):
    """
    0026-AUCT-012
    A market where there is not enough liquidity to meet the opening interest will not open.
    The market will open if sufficient orders are placed such that there will be a best bid after auction
    """
    _market = governMod.Market(context, context["valid_proposer"][0][0], enactTimeOffset=30)
    _market.propose(context["valid_proposer"][0][0],
                    state='Passed')

    expected_auction_start = _market.event['proposal']['timestamp']
    market_id = _market.id
    # Check if data node has been refreshed and the auction start time has been updated

    marketsTrading.wait_for_market_data_update(market_id=market_id,
                                                             param="auctionStart",
                                                             exp_value=str(expected_auction_start))

    logging.info(f"Market Created is {market_id}")

    (trader1, trader2) = marketsTrading.traders(
        context, deposit=True, count=2, update_balance=True, new_trader_set=True, trader_type="unique"
    )
    # Check the AUCTION event stream for Opening Auction event for the market
    check_auction_events_for_opening_auction(context)

    # Check the MARKET_DATA event stream for Opening Auction trading mode event for the market
    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    ordersMod.CancelLiquidity(context, context["valid_proposer"][0][0], market_id)

    buy_shape = [
        [7, "bestBidPrice", 5],
        [7, "midPrice", 3],
    ]
    sell_shape = [
        [3, "bestOfferPrice", 5],
        [13, "midPrice", 7],
    ]

    ordersMod.ProvideLiquidity(
        context,
        marketId=market_id,
        trader=context["valid_proposer"][0][0],
        commitment=100,
        fee="0.2",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10)
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Buy",
        price=960,
        trader=trader1,
        tforce="GTC",
    )

    _, to_shrink_id = ordersMod.limit_order_submit(context,
        market=market_id,
        side="Buy",
        price=1000,
        trader=trader1,
        size = 20,
        tforce="GTC",
        confirm_order=True
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Sell",
        price=1000,
        size = 20,
        trader=trader2,
        tforce="GTC",
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Sell",
        price=1200,
        trader=trader1,
        tforce="GTC",
        confirm_order=True
    )

    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    ordersMod.amend_order(context, market_id, trader=trader1, orderId=to_shrink_id, sizeDelta=-19.9, confirm_amendment=True)
    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_CONTINUOUS")

@pytest.mark.full
@pytest.mark.matching_engine
def test_opening_auction_no_best_bid(context):
    """
    0026-AUCT-013
    A market where there is no best bid after an opening auction will not open
    The market will open if sufficient orders are cancelled such that open interest can now be covered.
    """
    _market = governMod.Market(context, context["valid_proposer"][0][0], enactTimeOffset=30)
    _market.propose(context["valid_proposer"][0][0],
                    state='Passed')

    expected_auction_start = _market.event['proposal']['timestamp']
    market_id = _market.id
    # Check if data node has been refreshed and the auction start time has been updated

    marketsTrading.wait_for_market_data_update(market_id=market_id,
                                                             param="auctionStart",
                                                             exp_value=str(expected_auction_start))

    logging.info(f"Market Created is {market_id}")

    (trader1, trader2) = marketsTrading.traders(
        context, deposit=True, count=2, update_balance=True, new_trader_set=True, trader_type="unique"
    )
    # Check the AUCTION event stream for Opening Auction event for the market
    check_auction_events_for_opening_auction(context)

    # Check the MARKET_DATA event stream for Opening Auction trading mode event for the market
    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    ordersMod.CancelLiquidity(context, context["valid_proposer"][0][0], market_id)

    buy_shape = [
        [7, "bestBidPrice", 5],
        [7, "midPrice", 3],
    ]
    sell_shape = [
        [3, "bestOfferPrice", 5],
        [13, "midPrice", 7],
    ]

    ordersMod.ProvideLiquidity(
        context,
        marketId=market_id,
        trader=context["valid_proposer"][0][0],
        commitment=100,
        fee="0.2",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10)
    )
    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Buy",
        price=960,
        trader=trader1,
        tforce="GTC",
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Buy",
        price=1000,
        trader=trader1,
        size = 20,
        tforce="GTC",
        confirm_order=True
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Sell",
        price=1000,
        size = 20,
        trader=trader2,
        tforce="GTC",
    )

    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Sell",
        price=1200,
        trader=trader1,
        tforce="GTC",
        confirm_order=True
    )

    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_CONTINUOUS")


@pytest.mark.full
@pytest.mark.matching_engine
def test_opening_auction_no_best_ask(context):
    """
    0026-AUCT-014
    A market where there is no best ask after an opening auction will not open
    The market will open if sufficient orders are placed such that there will be a best ask after auction
    """
    _market = governMod.Market(context, context["valid_proposer"][0][0], enactTimeOffset=30)
    _market.propose(context["valid_proposer"][0][0],
                    state='Passed')

    expected_auction_start = _market.event['proposal']['timestamp']
    market_id = _market.id
    # Check if data node has been refreshed and the auction start time has been updated

    marketsTrading.wait_for_market_data_update(market_id=market_id,
                                                             param="auctionStart",
                                                             exp_value=str(expected_auction_start))

    logging.info(f"Market Created is {market_id}")

    (trader1, trader2) = marketsTrading.traders(
        context, deposit=True, count=2, update_balance=True, new_trader_set=True, trader_type="unique"
    )
    # Check the AUCTION event stream for Opening Auction event for the market
    check_auction_events_for_opening_auction(context)

    # Check the MARKET_DATA event stream for Opening Auction trading mode event for the market
    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    ordersMod.CancelLiquidity(context, context["valid_proposer"][0][0], market_id)

    buy_shape = [
        [7, "bestBidPrice", 5],
        [7, "midPrice", 3],
    ]
    sell_shape = [
        [3, "bestOfferPrice", 5],
        [13, "midPrice", 7],
    ]

    ordersMod.ProvideLiquidity(
        context,
        marketId=market_id,
        trader=context["valid_proposer"][0][0],
        commitment=100,
        fee="0.2",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10)
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Buy",
        price=1000,
        trader=trader1,
        size = 20,
        tforce="GTC",
        confirm_order=True
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Sell",
        price=1000,
        size = 20,
        trader=trader2,
        tforce="GTC",
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Sell",
        price=1200,
        trader=trader1,
        tforce="GTC",
        confirm_order=True
    )

    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Buy",
        price=960,
        trader=trader1,
        tforce="GTC",
    )
    check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_CONTINUOUS")

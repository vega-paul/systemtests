import pytest
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
import settings
from modules.utils import utils


def add_mprec(amount, market=None, ovr=None):
    market = settings.context['MarketID'] if market is None else market
    return marketsTrading.apply_market_precision(market=market, price=amount, market_precision=ovr)


@pytest.fixture(autouse=True, scope='module')
def setup(context):

    o_trs = marketsTrading.traders(context, count=3, deposit=True, new_trader_set=True,
                                   trader_type='order_status_traders')
    low_trs = marketsTrading.traders(context, count=1, deposit=True, deposit_amount=1, new_trader_set=False,
                                     trader_type='order_status_traders_low')
    # Must cancel traders' orders between tests
    context.setdefault('cancel_traders', []).extend(o_trs)
    context['cancel_traders'].extend(low_trs)
    governMod.market(context, create_new=True, prefix='order_status_market', reset=True)
    marketsTrading.context = context
    yield
    context['cancel_traders'] = [t for t in context['cancel_traders'] if t not in o_trs and t not in low_trs]


@pytest.mark.parametrize('filled, resulting_status', [
    (False, "STATUS_STOPPED"),
    (True, "STATUS_FILLED")])
@pytest.mark.full
@pytest.mark.orderstatus
def test_FOK_status(context, filled, resulting_status):
    """
    Status table below is replicated and each is tested by at least one scenario
    Fill or Or Kill (0024-OSTA-001)
    Time In Force	Filled	Resulting status
    FOK	No	Stopped
    FOK	Yes	Filled
    """
    tif = 'FOK'
    market_id = context['order_status_market']
    tr1 = context['order_status_traders'][0]
    tr2 = context['order_status_traders'][1]

    if filled:
        ordersMod.limit_order_submit(context,
                                     market=market_id,
                                     size=1,
                                     price=960,
                                     side="Buy",
                                     trader=tr1,
                                     tforce="GTC",
                                     confirm_status=True
                                     )

    order_profile_dict = [{"market": market_id, 'size': 1, 'price': 960, 'side': 'Sell', 'trader': tr2, 'tforce': tif}]
    results = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ref, id = results[0]
    ordersMod.wait_for_order_status(ref, resulting_status)


@pytest.mark.parametrize('filled, resulting_status, system', [
    ("False", "STATUS_STOPPED", False),
    ("Partial", "STATUS_PARTIALLY_FILLED", False),
    ("True", "STATUS_FILLED", False),
    ("False", "STATUS_REJECTED", True)])
@pytest.mark.full
@pytest.mark.orderstatus
def test_IOC_status(context, filled, resulting_status, system):
    """
    Status table below is replicated and each is tested by at least one scenario
    Immediate Or Cancel (0024-OSTA-002)
    Time In Force	Filled	Resulting status
    IOC	No	Stopped
    IOC	Partial	Partially Filled
    IOC	Yes	Filled
    """
    tif = 'IOC'
    ref = 'test_IOC_status_'
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, submit_liquidity=True, traders=context['order_status_traders'])
    tr1 = context['order_status_traders'][0]
    tr2 = context['order_status_traders'][1]
    tr3 = context['order_status_traders'][2]
    tr2_low = context['order_status_traders_low'][0]

    if filled == 'False':
        if not system:
            # nothing to match at price so STOPPED
            ref, id = ordersMod.limit_order_submit(context,
                                                   market=market_id,
                                                   price=950,
                                                   side="Buy",
                                                   trader=tr1,
                                                   tforce="GTC",
                                                   confirm_order=True
                                                   )

            ord_ref, ioc_id = ordersMod.limit_order_submit(context,
                                                           market=market_id,
                                                           price=960,
                                                           side="Sell",
                                                           trader=tr2,
                                                           tforce="IOC",
                                                           confirm_status="Stopped",
                                                           ord_ref=ref + 'IOC_no_matching_price'
                                                           )
        else:
            # IOC trader has low balance so immediately STOPPED
            ref, id = ordersMod.limit_order_submit(context,
                                                   market=market_id,
                                                   price=930,
                                                   side="Sell",
                                                   size=3,
                                                   trader=tr1,
                                                   tforce='GTC',
                                                   confirm_order=True,
                                                   ord_ref=ref + tif + "_GTC_low_bal"
                                                   )
            ord_ref, ord_id = ordersMod.market_order_submit(context,
                                                            market=market_id,
                                                            size=1,
                                                            side="Sell",
                                                            trader=tr2_low,
                                                            tforce="IOC")

    elif filled == 'Partial':
        # IOC ORDER cannot match all size so PARTIAL
        ref, id = ordersMod.limit_order_submit(context,
                                               market=market_id,
                                               price=930,
                                               side="Sell",
                                               size=3,
                                               trader=tr1,
                                               tforce='GTC',
                                               confirm_order=True,
                                               ord_ref=ref + tif + "_low_bal"
                                               )
        ord_ref, ord_id = ordersMod.market_order_submit(context,
                                                        market=market_id,
                                                        size=2000,
                                                        side="Sell",
                                                        trader=tr2,
                                                        tforce="IOC")
    elif filled == 'True':
        marketsTrading.market_check(market_id)
        ref, id = ordersMod.limit_order_submit(context,
                                               market=market_id,
                                               price=999,
                                               side="Buy",
                                               size=10,
                                               trader=tr3,
                                               tforce='GTC',
                                               confirm_order=True,
                                               ord_ref=ref + tif + "_GTC_fodder"
                                               )
        # IOC order matches price/size with GTC so FILLS
        ref, id = ordersMod.limit_order_submit(context,
                                               market=market_id,
                                               price=999,
                                               side="Sell",
                                               size=1,
                                               trader=tr2,
                                               tforce='GTC',
                                               confirm_order=True,
                                               ord_ref=ref + tif + "_GTC"
                                               )
        marketsTrading.market_check(market_id)
        ord_ref, ord_id = ordersMod.market_order_submit(context,
                                                        market=market_id,
                                                        size=1,
                                                        side="Buy",
                                                        trader=tr1,
                                                        tforce="IOC")
    ordersMod.CheckOrderStatus(order_ref=ord_ref, status=resulting_status)


@pytest.mark.parametrize('filled, resulting_status', [
    (False, "STATUS_ACTIVE"),
    (False, "STATUS_REJECTED"),
    (False, "STATUS_CANCELLED"),
    ("Partial", "STATUS_ACTIVE"),
    ("Partial", "STATUS_CANCELLED"),
    ("Partial", "STATUS_REJECTED"),
    (True, "STATUS_FILLED")])
@pytest.mark.full
@pytest.mark.orderstatus
def test_GTC_status(context, filled, resulting_status):
    """
    Status table below is replicated and each is tested by at least one scenario
    Good ’Til Cancelled (0024-OSTA-003)
    Time In Force	Filled	Cancelled by user	Stopped by system	Resulting status
    GTC	No	No	No	Active
    GTC	No	No	Yes	Stopped
    GTC	No	Yes	No	Cancelled
    GTC	Partial	No	No	Active
    GTC	Partial	Yes	No	Cancelled
    GTC	Partial	No	Yes	Stopped
    GTC	Yes	No	No	Filled
    """

    tif = 'GTC'
    ref = 'test_GTC_status_'
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], submit_liquidity=True)
    tr1 = context['order_status_traders'][0]
    tr2 = context['order_status_traders'][1]
    tr3 = context['order_status_traders'][2]
    tr2_low = context['order_status_traders_low'][0]
    order_profile_dict = []

    if 'ACTIVE' in resulting_status:
        if filled == 'Partial':
            ref = ordersMod.limit_order_submit(context, market_id, 'Sell', 1100, tr1, tif, 10, ord_ref='to_partially_fill')[0]
            _,_ = ordersMod.limit_order_submit(context, market_id, 'Buy', 1100, tr2, tif, 1)
        else:
            ref = ordersMod.limit_order_submit(context, market_id, 'Sell', 1098, tr1, tif, 10, ord_ref='to_remain_active')[0]
    if 'REJECTED' in resulting_status:
        if filled == 'Partial':
            _,_ = ordersMod.limit_order_submit(context, market_id, 'Sell', 998, tr1, tif, 1, ord_ref='stopped_partial_not_filled_sell')
            ref,_ = ordersMod.limit_order_submit(context, market_id, 'Buy', 998, tr2_low, tif, 10, ord_ref='stopped_partial_not_filled_buy')
        else:
            ref,_ = ordersMod.limit_order_submit(context, market_id, 'Sell', 998, tr2_low, tif, 1, ord_ref='stopped_not_filled_sell')
    if 'CANCELLED' in resulting_status:
        if filled == 'Partial':
            ref, id = ordersMod.limit_order_submit(context, market_id, 'Sell', 1000, tr1, tif, 10, ord_ref='to_partially_fill_then_cancel')
            _,_ = ordersMod.limit_order_submit(context, market_id, 'Buy', 1000, tr2, tif, 1)
        else:
            ref,id = ordersMod.limit_order_submit(context, market_id, 'Sell', 1098, tr1, tif, 10, ord_ref='user_cancellation')
        ordersMod.cancel_order(context, market_id, tr1, id, confirm_cancel=True)
    if 'FILLED' in resulting_status:
        _,_ = ordersMod.limit_order_submit(context, market_id, 'Sell', 998, tr3, tif, 1, ord_ref='sell_filled')
        ref = ordersMod.limit_order_submit(context, market_id, 'Buy', 998, tr2, tif, 1, ord_ref='buy_filled')[0]
    ordersMod.wait_for_order_status(order_ref=ref, status=resulting_status)


@pytest.mark.parametrize('filled, resulting_status', [
    ("Partial", "STATUS_STOPPED"),
    (True, "STATUS_PARTIALLY_FILLED")])
@pytest.mark.full
@pytest.mark.orderstatus
def test_wash_trade_status(context, filled, resulting_status):
    """
    If, during continuous trading, an order would be filled or partially filled
    with an existing order from the same party aka "wash" trade, the order is rejected.
    The reason for rejection should be clear on the order status: "rejected to prevent a wash trade". (0024-OSTA-005)
    """
    tif = 'GTC'
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], submit_liquidity=True)
    tr1 = context['order_status_traders'][0]

    if filled == 'Partial':
        ref_buy, buy_rejected_partial_wash_trade_id = ordersMod.limit_order_submit(context, market_id, 'Buy', 1100, tr1,
                                                                                   tif, 1,
                                                                                   ord_ref='buy_rejected_partial_wash_trade')
        ref_sell, sell_rejected_partial_wash_trade_id = ordersMod.limit_order_submit(context, market_id, 'Sell', 1100,
                                                                                     tr1, tif, 10,
                                                                                     ord_ref='sell_rejected_partial_wash_trade')
        ordersMod.wait_for_order_status(order_ref=ref_sell, status=resulting_status, timeout=20)
    if filled == True:
        ref_buy, buy_rejected_wash_trade_id = ordersMod.limit_order_submit(context, market_id, 'Buy', 900, tr1, tif,
                                                                           10, ord_ref='buy_rejected_wash_trade')
        ref_sell, sell_rejected_wash_trade_id = ordersMod.limit_order_submit(context, market_id, 'Sell', 900, tr1, tif,
                                                                            10, ord_ref='sell_rejected_wash_trade')
        ordersMod.wait_for_order_status(order_ref=ref_sell, status=resulting_status, timeout=20)


@pytest.mark.full
@pytest.mark.orderstatus
def test_wash_trade_existing_fills_status(context):
    """
    Any existing fills that happen before the wash trade is identified will be kept.
    The orders should be both "partially filled" and "rejected to prevent wash trade" (0024-OSTA-006)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'])
    tr1 = context['order_status_traders'][0]
    tr2 = context['order_status_traders'][1]
    tr3 = context['order_status_traders'][2]

    order_profile_dict = [
        {"market": market_id, 'size': 10, 'price': 1101, 'side': 'Buy', 'trader': tr2, 'tforce': 'GTC', 'ord_ref':'buy_filled_trade'},
        {"market": market_id, 'size': 10, 'price': 1099, 'side': 'Sell', 'trader': tr3, 'tforce': 'GTC', 'ord_ref':'sell_filled_trade'},
        {"market": market_id, 'size': 10, 'price': 1000, 'side': 'Buy', 'trader': tr1, 'tforce': 'GTC', 'ord_ref':'buy_rejected_wash_trade'},
        {"market": market_id, 'size': 10, 'price': 1000, 'side': 'Sell', 'trader': tr1, 'tforce': 'GTC', 'ord_ref':'sell_rejected_wash_trade'},
    ]
    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.wait_for_order_status(order_ref=results[0][0], status="STATUS_FILLED")
    ordersMod.wait_for_order_status(order_ref=results[1][0], status="STATUS_FILLED")


@pytest.mark.parametrize('tforce, rejection_reason', [
    ("IOC", "ORDER_ERROR_CANNOT_SEND_IOC_ORDER_DURING_AUCTION"),
    ])
@pytest.mark.full
@pytest.mark.orderstatus
def test_wash_trade_during_auction_uncrossing(context, tforce, rejection_reason):
    """
    Wash trading is allowed on auction uncrossing. (0024-OSTA-008)

    Order reason of "ORDER_ERROR_CANNOT_SEND_IOC_ORDER_DURING_AUCTION"
    when trying to send an IOC order during auction (0024-OSTA-014)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd = "TRADING_MODE_MONITORING_AUCTION")
    tr1 = context['order_status_traders'][0]

    order_profile_dict = [
        {"market": market_id, 'size': 10, 'price': 1000, 'side': 'Buy', 'trader': tr1, 'tforce': tforce,
         'ord_ref': 'cannot_send_ioc'},
        {"market": market_id, 'size': 10, 'price': 1000, 'side': 'Buy', 'trader': tr1, 'tforce': 'GTC', 'ord_ref':'buy_allowed_wash_trade'},
        {"market": market_id, 'size': 10, 'price': 1000, 'side': 'Sell', 'trader': tr1, 'tforce': 'GTC', 'ord_ref':'sell_allowed_wash_trade'},
    ]
    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.wait_for_order_status(order_ref=results[0][0], status="STATUS_REJECTED")
    ordersMod.wait_for_order_reason(order_ref=results[0][0], reason=rejection_reason)
    ordersMod.wait_for_order_status(order_ref=results[1][0], status="STATUS_ACTIVE")
    ordersMod.wait_for_order_status(order_ref=results[2][0], status="STATUS_ACTIVE")


@pytest.mark.parametrize('tforce, rejection_reason, state_reqd', [
    ("GFN", "ORDER_ERROR_CANNOT_SEND_GFN_ORDER_DURING_AN_AUCTION", "TRADING_MODE_MONITORING_AUCTION"),
    ("FOK", "ORDER_ERROR_CANNOT_SEND_FOK_ORDER_DURING_AUCTION", "TRADING_MODE_MONITORING_AUCTION"),
    ("GFA", "ORDER_ERROR_CANNOT_SEND_GFA_ORDER_DURING_CONTINUOUS_TRADING", "TRADING_MODE_CONTINUOUS"),
    ])
@pytest.mark.full
@pytest.mark.orderstatus
def test_send_order_during_auction(context, tforce, rejection_reason, state_reqd):
    """
    Order reason of "ORDER_ERROR_GFN_ORDER_DURING_AN_AUCTION"
    when the market is in auction and a GFN order is sent in (0024-OSTA-013)

    Order reason of "ORDER_ERROR_CANNOT_SEND_FOK_ORDER_DURING_AUCTION"
    when trying to send a FOK order during auction (0024-OSTA-015)

    Order reason of "ORDER_ERROR_GFA_ORDER_DURING_CONTINUOUS_TRADING"
    when trying to send a GFA order during normal trading (0024-OSTA-016)

    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd=state_reqd)
    tr1 = context['order_status_traders'][0]

    order_profile_dict = [
        {"market": market_id, 'size': 10, 'price': 1000, 'side': 'Buy', 'trader': tr1, 'tforce': tforce,
         'ord_ref': 'cannot_send_' + tforce},
    ]

    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.wait_for_order_status(order_ref=results[0][0], status="STATUS_REJECTED")
    ordersMod.wait_for_order_reason(order_ref=results[0][0], reason=rejection_reason)


@pytest.mark.parametrize('tforce, rejection_reason, state_reqd', [
    ("Unspecified", "ORDER_ERROR_INVALID_TYPE", "TRADING_MODE_CONTINUOUS"),
    ])
@pytest.mark.full
@pytest.mark.orderstatus
def test_invalid_order_type(context, tforce, rejection_reason, state_reqd):
    """
    Order reason of "ORDER_ERROR_INVALID_TYPE" when trying to send an order
    with a non-valid order type (0024-OSTA-019)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd=state_reqd)
    tr1 = context['order_status_traders'][0]

    order_profile_dict = [
        {"market": market_id, 'size': 10, 'price': 1000, 'side': 'Buy', 'trader': tr1, 'tforce': tforce,
         'ord_ref': 'cannot_send_' + tforce},
    ]

    #this is for the invalid order type
    with pytest.raises(Exception, match="is required"):
        ordersMod.submit_limit_orders_to_pool(order_profile_dict)


@pytest.mark.parametrize('tforce, rejection_reason, state_reqd', [
    ("GTC", "ORDER_ERROR_INVALID_MARKET_ID", "TRADING_MODE_CONTINUOUS"),
    ])
@pytest.mark.full
@pytest.mark.orderstatus
def test_invalid_market_id(context, tforce, rejection_reason, state_reqd):
    """
    Order reason of "ORDER_ERROR_INVALID_MARKET_ID" when sending an order with an invalid market ID (0024-OSTA-020)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd=state_reqd)
    tr1 = context['order_status_traders'][0]

    order_profile_dict = [
        {"market": '99999999999999', 'size': 10, 'price': 1000, 'side': 'Buy', 'trader': tr1, 'tforce': tforce,
         'ord_ref': 'cannot_send_' + tforce},
    ]

    #this is for the invalid market id
    with pytest.raises(Exception, match="Failed to retrieve markets using GetMarket"):
        ordersMod.submit_limit_orders_to_pool(order_profile_dict)


@pytest.mark.parametrize('tforce, rejection_reason, state_reqd', [
    ("GTC", "ORDER_ERROR_MUST_BE_GTT_OR_GTC", "TRADING_MODE_CONTINUOUS"),
    ("GTT", "ORDER_ERROR_MUST_BE_GTT_OR_GTC", "TRADING_MODE_CONTINUOUS"),
    ])
@pytest.mark.full
@pytest.mark.orderstatus
def test_pegged_order_gtc_or_gtt(context, tforce, rejection_reason, state_reqd):
    """
    Order reason of "ORDER_ERROR_MUST_BE_GTT_OR_GTC" pegged order must be either GTC or GTT (0024-OSTA-022)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd=state_reqd)
    tr1 = context['order_status_traders'][0]

    with pytest.raises(AssertionError, match="is expected to have a time in force of type GTT, GTC or GFN when the order is pegged"):
        ordersMod.pegged_order_submit(context,
                                             market=market_id,
                                             size=10,
                                             side="Sell",
                                             trader=tr1,
                                             tforce="FOK",
                                             pegRef="bestOfferPrice",
                                             pegOffset=10,
                                             ord_ref='peggedNotGTTorGTC'
                                             )

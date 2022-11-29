import json

import pytest

from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad.marketsTrading import wait_for_market_terminated
from modules.networkMod import networkMod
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
    context['cancel_traders'].extend(o_trs)
    context['cancel_traders'].extend(low_trs)
    governMod.market(context, create_new=True, prefix='order_status_market', reset=True)
    marketsTrading.context = context
    yield
    context['cancel_traders'] = [t for t in context['cancel_traders'] if t not in o_trs and t not in low_trs]


@pytest.fixture(autouse=True, scope='module')
def dsrm_available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return networkMod.stakeholders(context, stakeholder_type, force_new=False)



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


@pytest.mark.parametrize('filled, resulting_status, reason', [
    ("Partial", "STATUS_STOPPED", "ORDER_ERROR_SELF_TRADING"),
    (True, "STATUS_PARTIALLY_FILLED", "ORDER_ERROR_SELF_TRADING")])
@pytest.mark.full
@pytest.mark.orderstatus
def test_wash_trade_status(context, filled, resulting_status, reason):
    """
    If, during continuous trading, an order would be filled or partially filled
    with an existing order from the same party aka "wash" trade, the order is rejected.
    The reason for rejection should be clear on the order status: "rejected to prevent a wash trade". (0024-OSTA-005)

    Order reason of "ORDER_ERROR_SELF_TRADING"
    when the order would match with one from the same user while not in auction (0024-OSTA-029)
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
    if filled == True:
        ref_buy, buy_rejected_wash_trade_id = ordersMod.limit_order_submit(context, market_id, 'Buy', 900, tr1, tif,
                                                                           10, ord_ref='buy_rejected_wash_trade')
        ref_sell, sell_rejected_wash_trade_id = ordersMod.limit_order_submit(context, market_id, 'Sell', 900, tr1, tif,
                                                                            10, ord_ref='sell_rejected_wash_trade')

    ordersMod.wait_for_order_status(order_ref=ref_sell, status=resulting_status, timeout=20)
    assert ordersMod.Get_Order_ByRef(ref_sell)['reason'] == reason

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

    order_profile_dict = [
        {"market": market_id, 'size': 10, 'price': 1000, 'side': 'Buy', 'trader': tr1, 'tforce': 'GTC', 'ord_ref':'buy_partially_filled_trade'},
        {"market": market_id, 'size': 5, 'price': 1000, 'side': 'Sell', 'trader': tr2, 'tforce': 'GTC', 'ord_ref':'sell_filled_trade_vol_5'},
        {"market": market_id, 'size': 3, 'price': 1000, 'side': 'Sell', 'trader': tr2, 'tforce': 'GTC', 'ord_ref':'sell_filled_trade_vol_3'},
        {"market": market_id, 'size': 2, 'price': 1000, 'side': 'Sell', 'trader': tr1, 'tforce': 'GTC', 'ord_ref':'sell_self_trade_vol_2'},
    ]
    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.wait_for_order_status(order_ref=results[0][0], status="STATUS_ACTIVE")
    ordersMod.wait_for_order_status(order_ref=results[1][0], status="STATUS_FILLED")
    ordersMod.wait_for_order_status(order_ref=results[2][0], status="STATUS_FILLED")
    ordersMod.wait_for_order_status(order_ref=results[3][0], status="STATUS_STOPPED")
    assert ordersMod.Get_Order_ByRef(results[3][0])['reason'] == 'ORDER_ERROR_SELF_TRADING'


@pytest.mark.full
@pytest.mark.orderstatus
@pytest.mark.test_wash_trade_fok_order
def test_wash_trade_fok_order(context):
    """
    FOK rules still apply for wash trading so if a wash trade
    is identified before the full amount of the order is complete, the order will be stopped and nothing filled.
    (0024-OSTA-007)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'])
    tr1 = context['order_status_traders'][0]
    tr2 = context['order_status_traders'][1]

    order_profile_dict = [
        {"market": market_id, 'size': 10, 'price': 1000, 'side': 'Buy', 'trader': tr1, 'tforce': 'FOK', 'ord_ref':'buy_partially_filled_trade'},
        {"market": market_id, 'size': 5, 'price': 1000, 'side': 'Sell', 'trader': tr2, 'tforce': 'FOK', 'ord_ref':'sell_filled_trade_vol_5'},
        {"market": market_id, 'size': 3, 'price': 1000, 'side': 'Sell', 'trader': tr2, 'tforce': 'FOK', 'ord_ref':'sell_filled_trade_vol_3'},
        {"market": market_id, 'size': 2, 'price': 1000, 'side': 'Sell', 'trader': tr1, 'tforce': 'FOK', 'ord_ref':'sell_self_trade_vol_2'},
    ]
    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.wait_for_order_status(order_ref=results[0][0], status="STATUS_STOPPED")
    ordersMod.wait_for_order_status(order_ref=results[1][0], status="STATUS_STOPPED")
    ordersMod.wait_for_order_status(order_ref=results[2][0], status="STATUS_STOPPED")
    ordersMod.wait_for_order_status(order_ref=results[3][0], status="STATUS_STOPPED")


@pytest.mark.full
@pytest.mark.orderstatus
def test_wash_trade_during_auction_uncrossing(context):
    """
    Wash trading is allowed on auction uncrossing. (0024-OSTA-008)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd="TRADING_MODE_MONITORING_AUCTION")
    tr1 = context['order_status_traders'][0]

    order_profile_dict = [
        {"market": market_id, 'size': 10, 'price': 1000, 'side': 'Buy', 'trader': tr1, 'tforce': 'GTC', 'ord_ref':'buy_allowed_wash_trade'},
        {"market": market_id, 'size': 10, 'price': 1000, 'side': 'Sell', 'trader': tr1, 'tforce': 'GTC', 'ord_ref':'sell_allowed_wash_trade'},
    ]
    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.wait_for_order_status(order_ref=results[0][0], status="STATUS_ACTIVE")
    ordersMod.wait_for_order_status(order_ref=results[1][0], status="STATUS_ACTIVE")

@pytest.mark.full
@pytest.mark.orderstatus
def test_ioc_order_during_auction(context):
    """
    Order reason of "ORDER_ERROR_CANNOT_SEND_IOC_ORDER_DURING_AUCTION"
    when trying to send an IOC order during auction (0024-OSTA-014)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd="TRADING_MODE_MONITORING_AUCTION")
    tr1 = context['order_status_traders'][0]

    ordersMod.limit_order_submit(context=context, market=market_id,
                                 side='Buy', price=1000, trader=tr1,
                                 tforce='IOC',
                                 size=10, ord_ref='ioc_order_during_auction')
    ordersMod.find_and_verify_order_event(context,
                                          market=market_id,
                                          trader=tr1,
                                          size=10,
                                          price=1000,
                                          status="Rejected",
                                          reason='ORDER_ERROR_CANNOT_SEND_IOC_ORDER_DURING_AUCTION',
                                          ordRef='ioc_order_during_auction',
                                          tforce='IOC',
                                          ordtype="Limit")



@pytest.mark.full
@pytest.mark.orderstatus
def test_send_order_during_auction(context):
    """
    Order reason of "ORDER_ERROR_GFA_ORDER_DURING_CONTINUOUS_TRADING"
    when trying to send a GFA order during normal trading (0024-OSTA-016)

    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd='TRADING_MODE_CONTINUOUS')
    tr1 = context['order_status_traders'][0]

    order_profile_dict = [
        {"market": market_id, 'size': 10, 'price': 1000, 'side': 'Buy', 'trader': tr1, 'tforce': 'GFA',
         'ord_ref': 'cannot_send_GFA'},
    ]

    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.wait_for_order_status(order_ref=results[0][0], status="STATUS_REJECTED")
    assert ordersMod.Get_Order_ByRef(results[0][0])['reason'] == 'ORDER_ERROR_CANNOT_SEND_GFA_ORDER_DURING_CONTINUOUS_TRADING'


@pytest.mark.full
@pytest.mark.orderstatus
def test_gtt_expiry_before_creation(context):
    """
    Order reason of "ORDER_ERROR_INVALID_EXPIRATION_DATETIME"
    when sending a GTT with the expiry is before the creation time (0024-OSTA-017)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd='TRADING_MODE_CONTINUOUS')
    tr1 = context['order_status_traders'][0]

    ordersMod.limit_order_submit(context=context, market=market_id,
                                                    side='Buy', price=1000, trader=tr1,
                                                    tforce='GTT',
                                                    expireInSecs = -1,
                                                    size=10, ord_ref='gtt_expiry_before_creation',
                                                    confirm_order=True)
    ordersMod.find_and_verify_order_event(context,
                                          market=market_id,
                                          trader=tr1,
                                          size=10,
                                          price=1000,
                                          status="Rejected",
                                          reason='ORDER_ERROR_INVALID_EXPIRATION_DATETIME',
                                          ordRef='gtt_expiry_before_creation',
                                          tforce='GTT',
                                          ordtype="Limit")


@pytest.mark.full
@pytest.mark.orderstatus
def test_invalid_order_type(context):
    """
    Order reason of "ORDER_ERROR_INVALID_TYPE" when trying to send an order
    with a non-valid order type (0024-OSTA-019)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd='TRADING_MODE_CONTINUOUS')
    tr1 = context['order_status_traders'][0]

    wallet_response = ordersMod.limit_order_submit(context=context, market=market_id,
                                                    side='Buy', price=1000, trader=tr1,
                                                    tforce='Unspecified', size=10, ord_ref='buy_rejected_invalid_type',
                                                    confirm_order=False)
    assert 'order_submission.time_in_force' and 'is required' in wallet_response


@pytest.mark.full
@pytest.mark.orderstatus
def test_invalid_market_id(context):
    """
    Order reason of "ORDER_ERROR_INVALID_MARKET_ID" when sending an order with an invalid market ID (0024-OSTA-020)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd="TRADING_MODE_CONTINUOUS")
    tr1 = context['order_status_traders'][0]

    wallet_response = ordersMod.limit_order_submit(context=context, market='99999999999999',
                                 side='Buy', price=1000, trader=tr1,
                                 tforce='GTC', size=10, ord_ref='buy_rejected_invalid_market',
                                 confirm_order=False, already_scaled=True)
    assert 'order_submission.market_id' and 'should be a valid vega ID' in wallet_response


@pytest.mark.full
@pytest.mark.orderstatus
def test_pegged_market_order(context):
    """
        Order reason of "ORDER_ERROR_MUST_BE_LIMIT_ORDER" when sending a pegged order that is not a LIMIT order
    (0024-OSTA-021)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd='TRADING_MODE_CONTINUOUS')
    tr1 = context['order_status_traders'][0]
    wallet_response = ordersMod.pegged_order_submit(context,
                                                    market=market_id,
                                                    size=10,
                                                    side="Sell",
                                                    trader=tr1,
                                                    tforce="GTC",
                                                    pegRef="bestOfferPrice",
                                                    pegOffset=10,
                                                    ord_ref='pegged_market_order_not_allowed',
                                                    confirm_order=False,
                                                    ordtype='Market'
                                                    )
    assert 'is expected to be an order of type LIMIT when the order is pegged' in wallet_response


@pytest.mark.parametrize('tforce, rejection_reason, state_reqd', [
    ("FOK", "ORDER_ERROR_MUST_BE_GTT_OR_GTC", "TRADING_MODE_CONTINUOUS"),
    ("IOC", "ORDER_ERROR_MUST_BE_GTT_OR_GTC", "TRADING_MODE_CONTINUOUS"),
    ("GFA", "ORDER_ERROR_MUST_BE_GTT_OR_GTC", "TRADING_MODE_CONTINUOUS"),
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

    wallet_response = ordersMod.pegged_order_submit(context,
                                        market=market_id,
                                        size=10,
                                        side="Sell",
                                        trader=tr1,
                                        tforce=tforce,
                                        pegRef="bestOfferPrice",
                                        pegOffset=10,
                                        ord_ref='peggedNotGTTorGTC',
                                        confirm_order=False
                                        )
    assert 'is expected to have a time in force of type GTT, GTC or GFN when the order is pegged' in wallet_response


@pytest.mark.full
@pytest.mark.orderstatus
def test_pegged_order_wo_reference_price(context):
    """
    Order reason of "ORDER_ERROR_WITHOUT_REFERENCE_PRICE" pegged order must have a reference field (0024-OSTA-023)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd='TRADING_MODE_CONTINUOUS')
    tr1 = context['order_status_traders'][0]
    wallet_response = ordersMod.pegged_order_submit(context,
                                                    market=market_id,
                                                    size=10,
                                                    side="Sell",
                                                    trader=tr1,
                                                    tforce="GTC",
                                                    pegRef="Unspecified",
                                                    pegOffset=10,
                                                    ord_ref='pegged_order_wo_reference_price',
                                                    confirm_order=False,
                                                    )
    assert 'order_submission.pegged_order.reference' and 'is required' in wallet_response


@pytest.mark.full
@pytest.mark.orderstatus
def test_buy_pegged_order_ask_price(context):
    """
    Order reason of "ORDER_ERROR_BUY_CANNOT_REFERENCE_BEST_ASK_PRICE" buy pegged order cannot reference the ask price
    (0024-OSTA-024)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd='TRADING_MODE_CONTINUOUS')
    tr1 = context['order_status_traders'][0]
    wallet_response = ordersMod.pegged_order_submit(context,
                                                    market=market_id,
                                                    size=10,
                                                    side="Buy",
                                                    trader=tr1,
                                                    tforce="GTC",
                                                    pegRef="bestOfferPrice",
                                                    pegOffset=10,
                                                    ord_ref='pegged_order_wo_reference_price',
                                                    confirm_order=False,
                                                    )
    assert 'order_submission.pegged_order.reference' and 'cannot have a reference of type BEST_ASK when on BUY side' in wallet_response


@pytest.mark.parametrize('side, peg_ref , reference_type, error_side', [
    ("Buy", "bestOfferPrice", "BEST_ASK", "BUY"),
    ("Sell", "bestBidPrice", "BEST_BID", "SELL")])
@pytest.mark.full
@pytest.mark.orderstatus
def test_buy_pegged_order_offset(context, side, peg_ref, reference_type, error_side):
    """
    Order reason of "ORDER_ERROR_SELL_CANNOT_REFERENCE_BEST_BID_PRICE" sell pegged order cannot reference the bid price
    (0024-OSTA-026)
    """

    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd='TRADING_MODE_CONTINUOUS')
    tr1 = context['order_status_traders'][0]
    wallet_response = ordersMod.pegged_order_submit(context,
                                                    market=market_id,
                                                    size=10,
                                                    side=side,
                                                    trader=tr1,
                                                    tforce="GTC",
                                                    pegRef=peg_ref,
                                                    pegOffset=10,
                                                    ord_ref=side + '_pegged_order_offset_cannot_reference_' + peg_ref,
                                                    confirm_order=False,
                                                    )
    assert 'order_submission.pegged_order.reference' and 'cannot have a reference of type ' + reference_type + ' when on ' + error_side + ' side' in wallet_response


@pytest.mark.parametrize('side, peg_ref, pegOffset', [
    ("Buy", "midPrice", 0),
    ("Sell", "midPrice", 0),
])
@pytest.mark.full
@pytest.mark.orderstatus
def test_buy_pegged_order_with_offset_greater_than_zero_mid(context, side, peg_ref, pegOffset):
    """
    Order reason of "ORDER_ERROR_OFFSET_MUST_BE_GREATER_THAN_ZERO" pegged order offset must be >0
    when referencing MID price (0024-OSTA-025)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd='TRADING_MODE_CONTINUOUS')
    tr1 = context['order_status_traders'][0]
    wallet_response = ordersMod.pegged_order_submit(context,
                                                    market=market_id,
                                                    size=10,
                                                    side=side,
                                                    trader=tr1,
                                                    tforce="GTC",
                                                    pegRef=peg_ref,
                                                    pegOffset=pegOffset,
                                                    ord_ref=side + '_pegged_order_offset_greater_than_zero' + peg_ref,
                                                    confirm_order=False,
                                                    )
    assert 'order_submission.pegged_order.offset' and 'must be positive' in wallet_response

@pytest.mark.parametrize('side, peg_ref, pegOffset', [
    ("Buy", "bestBidPrice", -1),
    ("Sell", "bestOfferPrice", -1),
])
@pytest.mark.full
@pytest.mark.orderstatus
def test_buy_pegged_order_with_offset_greater_than_zero_bid_offer(context, side, peg_ref, pegOffset):
    """
    Order reason of "ORDER_ERROR_OFFSET_MUST_BE_GREATER_THAN_ZERO" pegged order offset must be >0
    when referencing MID price (0024-OSTA-025)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd='TRADING_MODE_CONTINUOUS')
    tr1 = context['order_status_traders'][0]
    wallet_response = ordersMod.pegged_order_submit(context,
                                                    market=market_id,
                                                    size=10,
                                                    side=side,
                                                    trader=tr1,
                                                    tforce="GTC",
                                                    pegRef=peg_ref,
                                                    pegOffset=pegOffset,
                                                    ord_ref=side + '_pegged_order_offset_greater_than_zero' + peg_ref,
                                                    confirm_order=False,
                                                    )
    assert 'order_submission.pegged_order.offset' and 'must be positive or zero' in wallet_response


@pytest.mark.skip("this needs fixing: https://github.com/vegaprotocol/vega/issues/6951")
@pytest.mark.full
@pytest.mark.orderstatus
def test_insufficient_asset_balance_not_enough_asset(context):
    """
    Order reason of "ORDER_ERROR_INSUFFICIENT_ASSET_BALANCE"
    user does not have enough of the asset or does not have an account at all (0024-OSTA-027)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders_low'], state_reqd='TRADING_MODE_CONTINUOUS')
    tr1 = context['order_status_traders_low'][0]
    wallet_response = ordersMod.limit_order_submit(context=context, market=market_id,
                                                   side='Buy', price=1000, trader=tr1,
                                                   tforce='GTC', size=10, ord_ref='not_enough_asset_balance',
                                                   confirm_order=True)
    assert 'not_enough_asset_balance' in wallet_response
    ordersMod.find_and_verify_order_event(context,
                                          market=market_id,
                                          trader=tr1,
                                          size=10,
                                          price=1000,
                                          status="Rejected",
                                          reason='ORDER_ERROR_MARGIN_CHECK_FAILED',
                                          ordRef='not_enough_asset_balance',
                                          tforce='GTC',
                                          ordtype="Limit")


@pytest.mark.full
@pytest.mark.orderstatus
def test_insufficient_asset_balance_not_enough_collateral(context):
    """
    Order reason of "ORDER_ERROR_MARGIN_CHECK_FAILED" is given if a new order is placed
    and the user does not have enough collateral to cover the initial margin requirements (0024-OSTA-011)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders_low'], state_reqd='TRADING_MODE_CONTINUOUS')
    tr1 = context['order_status_traders_low'][0]
    wallet_response = ordersMod.limit_order_submit(context=context, market=market_id,
                                                   side='Buy', price=1000, trader=tr1,
                                                   tforce='GTC', size=10, ord_ref='margin_check_failed',
                                                   confirm_order=False)
    assert 'margin_check_failed' in wallet_response
    ordersMod.find_and_verify_order_event(context,
                                          market=market_id,
                                          trader=tr1,
                                          size=10,
                                          price=1000,
                                          status="Rejected",
                                          reason='ORDER_ERROR_MARGIN_CHECK_FAILED',
                                          ordRef='margin_check_failed',
                                          tforce='GTC',
                                          ordtype="Limit")


@pytest.mark.full
@pytest.mark.orderstatus
def test_insufficient_asset_balance_not_enough_margin(context):
    """
    Order reason of "ORDER_ERROR_INSUFFICIENT_ASSET_BALANCE"
    is given if a position is closed out because they do now have enough margin to cover the position (0024-OSTA-010)
    """
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'], state_reqd='TRADING_MODE_CONTINUOUS')
    tr1 = context['order_status_traders_low'][0]
    wallet_response = ordersMod.limit_order_submit(context=context, market=market_id,
                                                   side='Buy', price=1000, trader=tr1,
                                                   tforce='GTC', size=10, ord_ref='not_enough_asset_balance',
                                                   confirm_order=True)
    assert 'not_enough_asset_balance' in wallet_response
    ordersMod.find_and_verify_order_event(context,
                                          market=market_id,
                                          trader=tr1,
                                          size=10,
                                          price=1000,
                                          status="Rejected",
                                          reason='ORDER_ERROR_MARGIN_CHECK_FAILED',
                                          ordRef='not_enough_asset_balance',
                                          tforce='GTC',
                                          ordtype="Limit")


@pytest.mark.skip("this needs fixing: https://github.com/vegaprotocol/vega/issues/6951")
@pytest.mark.full
@pytest.mark.orderstatus
def test_missing_general_account(context):
    """
    Order reason of "ORDER_ERROR_MISSING_GENERAL_ACCOUNT"
    user does not have a general account with the asset required for the market
    """
    traders_wo_general_account = marketsTrading.traders(context, count=1, asset_to_deposit='dummy_asset', deposit_amount=1, trader_type='trader_wo_general_account')
    trader_wo_general_account = traders_wo_general_account[0]

    tr1 = context['order_status_traders'][0]

    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id, traders=tr1, state_reqd='TRADING_MODE_CONTINUOUS')

    wallet_response = ordersMod.limit_order_submit(context=context, market=market_id,
                                                   side='Buy', price=1000, trader=trader_wo_general_account,
                                                   tforce='GTC', size=10, ord_ref='not_enough_asset_balance',
                                                   confirm_order=True)
    assert 'not_enough_asset_balance' in wallet_response
    ordersMod.find_and_verify_order_event(context,
                                          market=market_id,
                                          trader=tr1,
                                          size=10,
                                          price=1000,
                                          status="Rejected",
                                          reason='ORDER_ERROR_INSUFFICIENT_ASSET_BALANCE',
                                          ordRef='not_enough_asset_balance',
                                          tforce='GTC',
                                          ordtype="Limit")


@pytest.mark.full
@pytest.mark.orderstatus
def test_order_market_closed(context, proposer):
    """
    Order reason of "ORDER_ERROR_MARKET_CLOSED" when trying to send an order when the market is closed (0024-OSTA-018)
    """
    tr1 = context['order_status_traders'][0]

    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement",
                              settlement_condition="GtThanEqual",
                              settlement_value="130",
                              termination_key_name="oracle.test.termination",
                              termination_value="True"
                              )

    _market = governMod.Market(context, proposer=proposer, oracle=oracle)
    _market.propose(proposer, state="Enacted")

    ordersMod.reset_market(context, _market.id, keep_orders=True)

    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)

    ordersMod.limit_order_submit(context=context, market=_market.id,
                                                   side='Buy', price=1000, trader=tr1,
                                                   tforce='GTC', size=10, ord_ref='market_closed',
                                                   confirm_order=True)
    ordersMod.find_and_verify_order_event(context,
                                          market=_market.id,
                                          trader=tr1,
                                          size=10,
                                          price=1000,
                                          status="Rejected",
                                          reason='ORDER_ERROR_MARKET_CLOSED',
                                          ordRef='market_closed',
                                          tforce='GTC',
                                          ordtype="Limit")
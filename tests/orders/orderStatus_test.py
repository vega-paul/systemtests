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

    marketsTrading.traders(context, count=3, deposit=True, new_trader_set=True, trader_type='order_status_traders')
    marketsTrading.traders(context, count=1, deposit=True, deposit_amount=1, new_trader_set=False,
                           trader_type='order_status_traders_low')
    governMod.market(context, create_new=True, prefix='order_status_market', reset=True)
    marketsTrading.context = context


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


@pytest.mark.parametrize('filled, user_cancelled, system_stopped, resulting_status', [
    (False, False, False, "STATUS_ACTIVE"),
    (False, False, True, "STATUS_REJECTED"),
    (False, True, False, "STATUS_CANCELLED"),
    ("Partial", False, False, "STATUS_ACTIVE"),
    ("Partial", True, False, "STATUS_CANCELLED"),
    ("Partial", False, True, "STATUS_REJECTED"),
    (True, False, False, "STATUS_FILLED")])
@pytest.mark.full
@pytest.mark.orderstatus
def test_GTC_status(context, filled, user_cancelled, system_stopped, resulting_status):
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
    ordersMod.reset_market(context, market_id, traders=context['order_status_traders'])
    tr1 = context['order_status_traders'][0]
    tr2 = context['order_status_traders'][1]
    tr3 = context['order_status_traders'][2]
    tr2_low = context['order_status_traders_low'][0]
    order_profile_dict = []

    if 'ACTIVE' in resulting_status:
        if filled == 'Partial':
            order_profile_dict.append(
                {"market": market_id, 'size': 10, 'price': 998, 'side': 'Sell', 'trader': tr1, 'tforce': tif})
            order_profile_dict.append(
                {"market": market_id, 'size': 1, 'price': 998, 'side': 'Buy', 'trader': tr2, 'tforce': tif})
        else:
            order_profile_dict.append(
                {"market": market_id, 'size': 10, 'price': 1098, 'side': 'Sell', 'trader': tr1, 'tforce': tif})
        results = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
        ref, id = results[0]
    if 'REJECTED' in resulting_status:
        if filled == 'Partial':
            order_profile_dict.append(
                {"market": market_id, 'size': 1, 'price': 998, 'side': 'Sell', 'trader': tr1, 'tforce': tif,
                 'ord_ref': 'stopped_partial_not_filled_sell'})
            order_profile_dict.append(
                {"market": market_id, 'size': 10, 'price': 998, 'side': 'Buy', 'trader': tr2_low, 'tforce': tif,
                 'ord_ref': 'stopped_partial_not_filled_buy'})
            results = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
            ref, id = results[1]
        else:
            order_profile_dict.append(
                {"market": market_id, 'size': 1, 'price': 998, 'side': 'Sell', 'trader': tr2_low, 'tforce': tif,
                 'ord_ref': 'stopped_not_filled_sell'})
            results = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
            ref, id = results[0]
    if 'CANCELLED' in resulting_status:
        if user_cancelled:
            order_profile_dict.append(
                {"market": market_id, 'size': 10, 'price': 1098, 'side': 'Sell', 'trader': tr1, 'tforce': tif})
            results = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
            ref, id = results[0]
            ordersMod.cancel_order(context, market_id, tr1, id, confirm_cancel=True)
    if 'FILLED' in resulting_status:
        order_profile_dict.append(
            {"market": market_id, 'size': 1, 'price': 998, 'side': 'Sell', 'trader': tr3, 'tforce': tif,
             'ord_ref': 'sell_filled'})
        order_profile_dict.append(
            {"market": market_id, 'size': 1, 'price': 998, 'side': 'Buy', 'trader': tr2, 'tforce': tif,
             'ord_ref': 'buy_filled'})
        results = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
        ref, id = results[1]
    ordersMod.CheckOrderStatus(order_ref=ref, status=resulting_status)

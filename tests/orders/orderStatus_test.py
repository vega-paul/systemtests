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
    prep_data.traders(context, count=2, deposit=True, new_trader_set=True, trader_type='order_status_traders')
    prep_data.traders(context, count=1, deposit=True, deposit_amount=1, new_trader_set=False,
                      trader_type='order_status_traders_low')
    prep_data.market(context, create_new=True, prefix='order_status_market', reset=True)
    prep_data.context = context


@pytest.mark.parametrize('filled, resulting_status', [
    (False, "STATUS_STOPPED"),
    (True, "STATUS_FILLED")])
@pytest.mark.full
@pytest.mark.orderstatus
def test_FOK_status(context, tif, filled, resulting_status):
    """
    Status table below is replicated and each is tested by at least one scenario (0024-OSTA-001)
    Fill or Or Kill
    Time In Force	Filled	Resulting status
    FOK	No	Stopped
    FOK	Yes	Filled
    """
    order_profile_dict = []
    tif = 'FOK'
    market_id = context['order_status_market']
    tr1 = context['order_status_traders'][0]
    tr2 = context['order_status_traders'][1]
    passive_row = {"market": market_id, 'size': 1, 'price': 970, 'side': 'Sell', 'trader': tr1, 'tforce': tif}
    order_profile_dict.append(passive_row)

    if filled:
        order_profile_dict = [
            {"market": market_id, 'size': 1, 'price': 960, 'side': 'Buy', 'trader': tr1, 'tforce': 'GTC'},
            {"market": market_id, 'size': 1, 'price': 960, 'side': 'Sell', 'trader': tr2, 'tforce': tif}]

    results = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ref, id = results[0]
    ordersMod.CheckOrderStatus(order_ref=ref, status=resulting_status)


@pytest.mark.parametrize('filled, resulting_status, system', [
    ("False", "STATUS_STOPPED", False),
    ("Partial", "STATUS_PARTIALLY_FILLED", False),
    ("True", "STATUS_FILLED", False),
    ("False", "STATUS_REJECTED", True)])
@pytest.mark.full
@pytest.mark.orderstatus
def test_IOC_status(context, filled, resulting_status, system):
    """
    Status table below is replicated and each is tested by at least one scenario (0024-OSTA-001)
    Immediate Or Cancel
    Time In Force	Filled	Resulting status
    IOC	No	Stopped
    IOC	Partial	Partially Filled
    IOC	Yes	Filled
    """
    tif = 'IOC'
    ref = 'test_IOC_status_'
    market_id = context['order_status_market']
    ordersMod.reset_market(context, market_id)
    tr1 = context['order_status_traders'][0]
    tr2 = context['order_status_traders'][1]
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
                                                               confirm_status="Stopped"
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
        # IOC ORDER cannot mtch all size so PARTIAL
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
        # IOC order matches price/size with GTC so FILLS
        ref, id = ordersMod.limit_order_submit(context,
                                               market=market_id,
                                               price=999,
                                               side="Sell",
                                               size=3,
                                               trader=tr2,
                                               tforce='GTC',
                                               confirm_order=True,
                                               ord_ref=ref + tif + "_GTC"
                                               )
        ord_ref, ord_id = ordersMod.market_order_submit(context,
                                                        market=market_id,
                                                        size=3,
                                                        side="Buy",
                                                        trader=tr1,
                                                        tforce="IOC")
    ordersMod.CheckOrderStatus(order_ref=ord_ref, status=resulting_status)

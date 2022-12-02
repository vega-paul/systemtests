import json
import time
import uuid

import pytest
from google.protobuf.json_format import MessageToJson

from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.utils import utils
import logging

from settings import busEventTypeDict


def get_network_param_int_value(network_param: networkMod.get_network_param) -> int:
    """Parse the network param response and get the int value"""
    param = json.loads(MessageToJson(network_param, including_default_value_fields=True))
    param_value = param['networkParameter']['value']
    return int(param_value.split('s')[0])


def wait_for_mtm_timestamp_to_be(market, value, timeout):
    now = time.time()
    while time.time() <= now + timeout:
        try:
            market_data = marketsTrading.get_market_data(market)
            mtm_timestamp = int(int(market_data["nextMarkToMarket"]) / 10 ** 9)
            if mtm_timestamp == value:
                return
        except:
            time.sleep(3)
    assert mtm_timestamp >= value, "Expect MTM timestamp not found"


@pytest.mark.parametrize('frequency', [
    40,
    60
])
def test_mtm_frequency(context, proposer, frequency):
    """
    0009-MRKP-007
    If network.markPriceUpdateMaximumFrequency>0 then out of a sequence of transactions with the same time-stamp the
    last transaction that results in one or more trades causes the mark price to change to the value of the last trade
    and only the last trade but only provided that at least network.markPriceUpdateMaximumFrequency has elapsed since
    the last update.
    0009-MRKP-008
    A transaction out of a sequence of transactions with the same time stamp which isn't the last trade-causing
    transaction will not result in a mark price change.
    """
    tr1, tr2 = marketsTrading.traders(context, count=2, new_trader_set=True)
    # create a new continuous market, since we're interfering with network params
    new_market = governMod.Market(context, proposer)
    new_market.propose(proposer)
    market = new_market.id
    ordersMod.reset_market(context, market)

    # record the current value for markPriceUpdateMaximumFrequency for calculation purposes
    default_frequency = get_network_param_int_value(networkMod.get_network_param("network.markPriceUpdateMaximumFrequency"))

    logging.info(f'Adjusting markPriceUpdateMaximumFrequency network param to: {frequency} seconds')
    proposal = governMod.NetworkParam(context, keyChange='network.markPriceUpdateMaximumFrequency',
                                      valChange=f'{str(frequency)}s')
    proposal.propose(proposer)
    # record the new value for markPriceUpdateMaximumFrequency for calculation purposes
    updated_frequency = get_network_param_int_value(networkMod.get_network_param("network.markPriceUpdateMaximumFrequency"))
    assert updated_frequency == frequency

    delta = updated_frequency - default_frequency

    # check nextMTM time
    mdata1 = marketsTrading.get_market_data(market)
    mtm_timestamp_after_change = int(int(mdata1["nextMarkToMarket"])/10**9)

    # after some time passes, see it's been updated to exactly delta seconds
    wait_for_mtm_timestamp_to_be(market,
                                 mtm_timestamp_after_change+delta,
                                 timeout=frequency)

    # setup data for MRKP-008
    price_to_be_ignored = 100000000
    price_to_be_considered = 108000000
    common_size = 20000000

    # place two orders that will generate trades and move the mark price
    ord_ref1, id_1 = ordersMod.limit_order_submit(context,
                                                  market=market,
                                                  side="Sell",
                                                  size=common_size,
                                                  price=price_to_be_considered,
                                                  trader=tr1,
                                                  tforce="GTC",
                                                  confirm_order=True,
                                                  already_scaled=True)
    ord_ref2, id_2 = ordersMod.limit_order_submit(context,
                                                  market=market,
                                                  side="Sell",
                                                  size=common_size,
                                                  price=price_to_be_ignored,
                                                  trader=tr1,
                                                  tforce="GTC",
                                                  confirm_order=True,
                                                  already_scaled=True)

    # place same timestamp matching orders via batch instructions
    # this order will match first, as per the batch sequence
    ord_ref3 = f"{uuid.uuid4()}"
    order3 = ordersMod.create_order_request(
        marketId=market,
        price=str(price_to_be_ignored),
        side="Buy",
        size=common_size,
        tif="GTC",
        ordType="Limit",
        ordRef=ord_ref3)

    # this order will match second, changing the mark price
    ord_ref4 = f"{uuid.uuid4()}"
    order4 = ordersMod.create_order_request(
        marketId=market,
        price=str(price_to_be_considered),
        side="Buy",
        size=common_size,
        tif="GTC",
        ordType="Limit",
        ordRef=ord_ref4)

    # submit both matching orders as a batch transaction, to get the same timestamp for MRKP-008
    ordersMod.batch_transaction_submit(
        context,
        trader=tr2,
        create_orders=[order3, order4])

    for order_ref in [ord_ref1, ord_ref2, ord_ref3, ord_ref4]:
        ordersMod.wait_for_order_status(order_ref, 'STATUS_FILLED')

    mdata2 = marketsTrading.get_market_data(market)
    next_mtm_timestamp_after_trade = int(int(mdata2["nextMarkToMarket"])/10**9)

    # check we still have an old mark price
    assert mdata2["markPrice"] != str(price_to_be_considered)
    # allow for mark price to change after MTM is reached
    wait_for_mtm_timestamp_to_be(market,
                                 next_mtm_timestamp_after_trade + frequency,
                                 timeout=frequency)
    # time.sleep(frequency)
    mdata3 = marketsTrading.get_market_data(market)
    # make sure the mark price reflects the last trade of the two above
    assert mdata3["markPrice"] == str(price_to_be_considered)

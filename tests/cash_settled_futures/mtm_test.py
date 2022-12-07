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


@pytest.mark.full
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

    governMod.param_change(context, 'network.markPriceUpdateMaximumFrequency', valChange=f'{str(frequency)}s', proposer=proposer)
    # record the new value for markPriceUpdateMaximumFrequency for calculation purposes
    updated_frequency = get_network_param_int_value(networkMod.get_network_param("network.markPriceUpdateMaximumFrequency"))
    assert updated_frequency == frequency

    delta = updated_frequency - default_frequency

    # check nextMTM time
    mdata1 = marketsTrading.get_market_data(market)
    mtm_timestamp_after_change = int(int(mdata1["nextMarkToMarket"])/10**9)

    # after some time passes, see it's been updated to exactly delta seconds
    marketsTrading.wait_for_mtm_timestamp_to_be(market,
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
    marketsTrading.wait_for_mtm_timestamp_to_be(market,
                                 next_mtm_timestamp_after_trade + frequency,
                                 timeout=frequency)
    mdata3 = marketsTrading.get_market_data(market)
    # make sure the mark price reflects the last trade of the two above
    assert mdata3["markPrice"] == str(price_to_be_considered)


@pytest.mark.full
def test_mtm_behavior(context, proposer):
    """
    0009-MRKP-002
    The mark price must be set when the market leaves opening auction
    0009-MRKP-003
    If network.markPriceUpdateMaximumFrequency=0s then any transaction that results in one or more trades causes the
    mark price to change to the value of the last trade and only the last trade
    0009-MRKP-004
    A transaction that doesn't result in a trade does not cause the mark price to change.
    0009-MRKP-006
    The mark price must be using market decimal place setting
    """
    tr1, tr2, tr3 = marketsTrading.traders(context, count=3, new_trader_set=True)
    # create a new pending market, and make sure it has no mark price

    market = governMod.market(context, create_new=True, continuous=False)
    mdata0 = marketsTrading.get_market_data(market)
    # make sure there is no info for MTM yet
    assert mdata0["markPrice"] == "0"
    assert mdata0['lastTradedPrice'] == ""

    ordersMod.reset_market(context, market)

    # MRKP-002: immediately verify a markPrice is established after market uncrossing
    mdata = marketsTrading.get_market_data(market)
    assert int(mdata["markPrice"]) > 0
    # update mtm frequency param to 0
    governMod.param_change(context, 'network.markPriceUpdateMaximumFrequency', valChange='0s', proposer=proposer)
    # record the new value for markPriceUpdateMaximumFrequency for calculation purposes
    updated_frequency = get_network_param_int_value(networkMod.get_network_param("network.markPriceUpdateMaximumFrequency"))
    assert updated_frequency == 0

    # setup a couple of trades in specific order
    price_to_be_ignored = 1000_00000
    price_to_be_considered = 1080_00000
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
    # place the matching orders for the ones above
    ord_ref3, id_3 = ordersMod.limit_order_submit(context,
                                                  market=market,
                                                  side="Buy",
                                                  size=common_size,
                                                  price=price_to_be_ignored,
                                                  trader=tr2,
                                                  tforce="GTC",
                                                  confirm_order=True,
                                                  already_scaled=True)
    ordersMod.wait_for_order_status(ord_ref3, 'STATUS_FILLED')

    ord_ref4, id_4 = ordersMod.limit_order_submit(context,
                                                  market=market,
                                                  side="Buy",
                                                  size=common_size,
                                                  price=price_to_be_considered,
                                                  trader=tr2,
                                                  tforce="GTC",
                                                  confirm_order=True,
                                                  already_scaled=True)
    marketsTrading.wait_for_trade(market, id_1, id_4)

    # MRKP-003: wait for the block to end and check mark price is updated to the second trade
    marketsTrading.wait_for_market_data_update(market_id=market,
                                               param="markPrice",
                                               exp_value=str(price_to_be_considered))
    # MRKP-004: place one order with no match, which will not generate a trade
    ord_ref0, id_0 = ordersMod.limit_order_submit(context,
                                                  market=market,
                                                  side="Sell",
                                                  size=3,
                                                  price=3080,
                                                  trader=tr3,
                                                  tforce="GTC",
                                                  confirm_order=True)
    ordersMod.wait_for_order_status(ord_ref0, 'STATUS_ACTIVE')

    # wait and make sure mark price didn't change
    marketsTrading.wait_for_market_data_update(market_id=market,
                                               param="markPrice",
                                               exp_value=str(price_to_be_considered))

    scan_event_call = utils.scan_events(busEventTypeDict.get("Trade")["Name"],
                                        marketId=market,
                                        search_list=[
                                            f'"price":"{str(price_to_be_considered)}","size":"{str(common_size)}"'],
                                        rows_reqd=1)
    scan_event_call2 = utils.scan_events(busEventTypeDict.get("MarketData")["Name"],
                                         marketId=market,
                                        search_list=[
                                            f'"markPrice":"{str(price_to_be_considered)}"'],
                                        rows_reqd=1)

    # make sure the update happened next block after the trade is confirmed
    trade_block = get_block_number(scan_event_call[0])
    mtm_update_block = get_block_number(scan_event_call2[0])

    assert mtm_update_block-trade_block == 1


def get_block_number(event_string: str):
    substring = event_string.split('-')[0]
    block_no_digits = [i for i in substring if i.isdigit()]
    block_no = int("".join(block_no_digits))
    return block_no

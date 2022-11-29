import json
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


def get_network_param_int_value(network_param):
    param = json.loads(MessageToJson(network_param, including_default_value_fields=True))
    param_value = param['networkParameter']['value']
    return int(param_value.split('s')[0])


# @pytest.mark.parametrize('frequency, future_mtm_price', [
#     # (100, 115000000),
#     # (80, 116000000),
#     # (50, 117000000),
#     (60, 118000000)
# ])
# @pytest.mark.full
# @pytest.mark.mtm


@pytest.fixture(scope='module')
def params_for_mtm_frequency(context, proposer,
                             # frequency,
                             #      future_mtm_price
                             ):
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
    frequency = 60
    future_mtm_price = 118000000

    # set some traders and a new market
    tr1, tr2 = marketsTrading.traders(context, count=2, new_trader_set=True)
    # create a continuous market
    new_market = governMod.Market(context, proposer)
    new_market.propose(proposer)
    market = new_market.id
    ordersMod.reset_market(context, market)

    # record the current value for markPriceUpdateMaximumFrequency for calculation purposes
    default_frequency = get_network_param_int_value(networkMod.get_network_param("network.markPriceUpdateMaximumFrequency"))
    mdata1 = marketsTrading.get_market_data(market)
    next_mtm_timestamp_before_change = int(int(mdata1["nextMarkToMarket"])/10**9)

    # set the network param to desired value
    logging.info(f'Adjusting markPriceUpdateMaximumFrequency network param to: {frequency} seconds')
    proposal = governMod.NetworkParam(context, keyChange='network.markPriceUpdateMaximumFrequency',
                                      valChange=f'{str(frequency)}s')
    proposal.propose(proposer)
    # record the new value for markPriceUpdateMaximumFrequency for calculation purposes
    updated_frequency = get_network_param_int_value(networkMod.get_network_param("network.markPriceUpdateMaximumFrequency"))

    mdata2 = marketsTrading.get_market_data(market)
    next_mtm_timestamp_after_change = int(int(mdata2["nextMarkToMarket"])/10**9)

    # setup data for MRKP-008
    price_to_be_ignored = 100000000
    price_to_be_considered = future_mtm_price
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

    # submit both matching orders as a batch transcation, to get the same timestamp for MRKP-008
    ordersMod.batch_transaction_submit(
        context,
        trader=tr2,
        create_orders=[order3, order4])

    for order_ref in [ord_ref1, ord_ref2, ord_ref3, ord_ref4]:
        ordersMod.wait_for_order_status(order_ref, 'STATUS_FILLED')

    mdata3 = marketsTrading.get_market_data(market)
    next_mtm_timestamp_after_trade = int(int(mdata3["nextMarkToMarket"])/10**9)

    # get the events for the trade changing the MTM and the MTM itself
    trade_event = utils.get_first_event_on_stream(
        scan_event_call=utils.scan_events(busEventTypeDict.get("Trade")["Name"],
                                          search_list=[
                                              f'"price":"{str(price_to_be_considered)}","size":"{str(common_size)}"'],
                                          rows_reqd=1, tmout=frequency),
        timeout=frequency+5)
    updated_mtm_event = utils.get_first_event_on_stream(
        scan_event_call=utils.scan_events(busEventTypeDict.get("MarketData")["Name"],
                                          search_list=[
                                              f'"markPrice":"{str(price_to_be_considered)}"'],
                                          rows_reqd=1, tmout=frequency),
        timeout=frequency+5)
    # get the timestamps from both events
    trade_dict = json.loads(trade_event)
    mtm_dict = json.loads(updated_mtm_event)
    trade_timestamp_stream = int(int(trade_dict["trade"]["timestamp"]) / 10 ** 9)
    updated_mtm_timestamp_in_stream = int(int(mtm_dict["marketData"]["nextMarkToMarket"]) / 10 ** 9)

    # debug block, to delete later
    logging.info(f'FREQUENCY BEFORE CHANGE: {default_frequency}')
    logging.info(f'FREQUENCY AFTER CHANGE: {updated_frequency}')
    logging.info(f'mtm before change: {next_mtm_timestamp_before_change}')
    logging.info(f'mtm after change: {next_mtm_timestamp_after_change}')
    logging.info(f'mtm after trades: {next_mtm_timestamp_after_trade}')
    logging.info(f'TRADE TIMESTAMP: {trade_timestamp_stream}')
    logging.info(f'MTM_TIMESTAMP: {updated_mtm_timestamp_in_stream}')

    # pass the above values to test for different things
    return default_frequency, updated_frequency, next_mtm_timestamp_before_change, next_mtm_timestamp_after_change, next_mtm_timestamp_after_trade, trade_timestamp_stream, updated_mtm_timestamp_in_stream

@pytest.mark.debugmode
def test_frequency_delta_is_correctly_applied_to_next_timestamp(params_for_mtm_frequency):
    default_frequency, updated_frequency, next_mtm_timestamp_before_change, next_mtm_timestamp_after_change = params_for_mtm_frequency[:4]
    value_delta = updated_frequency - default_frequency
    diff = next_mtm_timestamp_after_change - next_mtm_timestamp_before_change
    assert diff == value_delta, f'Expected a difference of {value_delta} seconds, got {diff}'

@pytest.mark.debugmode
def test_mtm_is_updated_correctly_after_trade(params_for_mtm_frequency):
    _, updated_frequency, _, next_mtm_timestamp_after_change, next_mtm_timestamp_after_trade, _, _ = params_for_mtm_frequency
    diff = next_mtm_timestamp_after_trade - next_mtm_timestamp_after_change
    assert diff == updated_frequency, f'Expected a difference of {updated_frequency} seconds, got {diff}'

@pytest.mark.debugmode
def test_next_mtm_timestamp_is_the_same_on_api_and_event_bus(params_for_mtm_frequency):
    _, _, _, _, next_mtm_timestamp_after_trade, trade_timestamp_stream, updated_mtm_timestamp_in_stream = params_for_mtm_frequency

    assert trade_timestamp_stream < next_mtm_timestamp_after_trade
    assert next_mtm_timestamp_after_trade == updated_mtm_timestamp_in_stream, f"Mismatch by {abs(next_mtm_timestamp_after_trade - updated_mtm_timestamp_in_stream)} seconds"

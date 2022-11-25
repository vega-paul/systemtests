import time
import uuid

import pytest

from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.utils import utils
import logging

from settings import busEventTypeDict


@pytest.mark.parametrize('frequency, future_mtm_price', [
    (100, 115000000),
    (80, 116000000),
    (50, 117000000),
    (40, 118000000)
])
@pytest.mark.full
@pytest.mark.mtm
def test_mtm_price_changes_to_last_trade_after_network_param_time_elapsed(context, proposer, frequency,
                                                                          future_mtm_price):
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
    # set some traders and a new market
    tr1, tr2 = marketsTrading.traders(context, count=2, new_trader_set=True)
    # create a continuous market
    new_market = governMod.Market(context, proposer)
    new_market.propose(proposer)

    market = new_market.id
    ordersMod.reset_market(context, market)
    # logging.info(f'net params: {networkMod.GetNetworkParams()}')


    mdata1 = marketsTrading.get_market_data(market)
    next_mtm_timestamp_before_change = mdata1["nextMarkToMarket"]
    logging.info(f'\nTime now: {time.time()}\nmtm before change: {next_mtm_timestamp_before_change}')

    # set the network param to desired value
    logging.info(f'Adjusting markPriceUpdateMaximumFrequency network param to: {frequency} seconds')
    proposal = governMod.NetworkParam(context, keyChange='network.markPriceUpdateMaximumFrequency',
                                      valChange=f'{str(frequency)}s')
    proposal.propose(proposer)

    mdata2 = marketsTrading.get_market_data(market)
    next_mtm_timestamp_after_change = mdata2["nextMarkToMarket"]
    logging.info(f'\nTime now: {time.time()}\nmtm after change: {next_mtm_timestamp_after_change}')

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
    next_mtm_timestamp_after_trade = mdata3["nextMarkToMarket"]
    logging.info(f'\nTime now: {time.time()}\nmtm after trades: {next_mtm_timestamp_after_trade}')

    expected_block_delta = frequency + 1 if frequency == 0 else frequency

    # get the events for the trade changing the MTM and the MTM itself
    trade_event = utils.get_first_event_on_stream(
        scan_event_call=utils.scan_events(busEventTypeDict.get("Trade")["Name"],
                                          search_list=[
                                              f'"price":"{str(price_to_be_considered)}","size":"{str(common_size)}"'],
                                          rows_reqd=1),
        timeout=frequency)
    logging.info(f'TRADE: {trade_event}')
    updated_mtm_event = utils.get_first_event_on_stream(
        scan_event_call=utils.scan_events(busEventTypeDict.get("MarketData")["Name"],
                                          search_list=[
                                              f'"markPrice":"{str(price_to_be_considered)}"'],
                                          rows_reqd=1),
        timeout=frequency)

    logging.info(f'MTM_EVENT: {updated_mtm_event}')


# 60:
# Time now:          1669385664.409277
# mtm before change: 1669385668 012058000
# Time now:          1669385680.548026
# mtm after change:  1669385684 326367000
# Time now:          1669385685.305959
# mtm after trades:  1669385739 326367000
#
# Time now:         1669385805.74808
# mtm before change:1669385809 505554000
# Time now:         1669385821.618431
# mtm after change: 1669385825 416519000
# Time now:         1669385826.167521
# mtm after trades: 1669385860 416519000

# 50
# Time now:         1669386843.63549
# mtm before change:1669386847 311832000
# Time now:         1669386859 .7830038
# mtm after change: 1669386863 616735000
# Time now:         1669386864 .196994
# mtm after trades: 1669386908 616735000
# "trade timestamp":1669386863 055534000
#"mtmupd timestamp":1669386761 302147000
#
# 1669386921 501876000
# 1669386937 279185000
# 1669386972 279185000
# 1669386936 622187000
# 1669386761 302147000
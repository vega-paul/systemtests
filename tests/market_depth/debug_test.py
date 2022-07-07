import asyncio
import json
import logging
import time

from google.protobuf.json_format import MessageToJson
import pytest
from concurrent.futures import ThreadPoolExecutor
from managers import layer
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod

prep_data = layer.Prep_data()


@pytest.mark.market_depth
@pytest.mark.asyncio
async def test_depth_streams_with_orders_within_100ms(context):
    _executor = ThreadPoolExecutor(3)
    traders = prep_data.traders(context, 2)
    market_id = prep_data.market(context)

    mdstrm = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)
    mdstrm_upd = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_update_sub, market_id)

    order_profile_dict = [
        {"market": market_id, 'size': 3, 'price': 1069, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
        {"market": market_id, 'size': 3, 'price': 444, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
        #     # {"market": market_id, 'size': 3, 'price': 555, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
        #     # {"market": market_id, 'size': 3, 'price': 1300, 'side': 'Sell', 'trader': traders[1], 'tforce': 'GTC'},
        #     # {"market": market_id, 'size': 3, 'price': 1333, 'side': 'Sell', 'trader': traders[1], 'tforce': 'GTC'},
        #     # {"market": market_id, 'size': 3, 'price': 1533, 'side': 'Sell', 'trader': traders[1], 'tforce': 'GTC'},
    ]
    prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    # now let's collect non-repeated data from streams
    messages = []
    updates = []
    try:
        for snapshot, upd in zip(mdstrm, mdstrm_upd):
            message = MessageToJson(snapshot)
            message = json.loads(message)
            if message not in messages:  # store only new values
                messages.append(message)
            update = MessageToJson(upd)
            update = json.loads(update)
            if update not in updates:  # store only new values
                updates.append(update)
    except Exception as e:
        logging.info(f'\nMARKET DEPTH MESSAGES\n{messages}\nMARKET DEPTH UPDATES\n{updates}')


# sample output data for debug purposes
# MARKET DEPTH MESSAGES
# [{'marketDepth': {'marketId': '241e574fc20eb593f8e6c07968d72ecc40bffa510af8c5da39f8d36467c88b47', 'buy': [{'price': '90000000', 'numberOfOrders': '1', 'volume': '500000'}, {'price': '89900000', 'numberOfOrders': '1', 'volume': '182785527'}, {'price': '10000000', 'numberOfOrders': '1', 'volume': '100000'}], 'sell': [{'price': '120000000', 'numberOfOrders': '1', 'volume': '500000'}, {'price': '120100000', 'numberOfOrders': '1', 'volume': '137282686'}, {'price': '10000000000', 'numberOfOrders': '1', 'volume': '100000'}], 'sequenceNumber': '1657112070416779038'}}, {'marketDepth': {'marketId': '241e574fc20eb593f8e6c07968d72ecc40bffa510af8c5da39f8d36467c88b47', 'buy': [{'price': '106900000', 'numberOfOrders': '1', 'volume': '300000'}, {'price': '106800000', 'numberOfOrders': '1', 'volume': '154764311'}, {'price': '90000000', 'numberOfOrders': '1', 'volume': '500000'}, {'price': '10000000', 'numberOfOrders': '1', 'volume': '100000'}], 'sell': [{'price': '120000000', 'numberOfOrders': '1', 'volume': '500000'}, {'price': '120100000', 'numberOfOrders': '1', 'volume': '135720924'}, {'price': '10000000000', 'numberOfOrders': '1', 'volume': '100000'}], 'sequenceNumber': '1657112074925790039'}}, {'marketDepth': {'marketId': '241e574fc20eb593f8e6c07968d72ecc40bffa510af8c5da39f8d36467c88b47', 'buy': [{'price': '106900000', 'numberOfOrders': '1', 'volume': '300000'}, {'price': '106800000', 'numberOfOrders': '1', 'volume': '154764311'}, {'price': '90000000', 'numberOfOrders': '1', 'volume': '500000'}, {'price': '44400000', 'numberOfOrders': '1', 'volume': '300000'}, {'price': '10000000', 'numberOfOrders': '1', 'volume': '100000'}], 'sell': [{'price': '120000000', 'numberOfOrders': '1', 'volume': '500000'}, {'price': '120100000', 'numberOfOrders': '1', 'volume': '135720924'}, {'price': '10000000000', 'numberOfOrders': '1', 'volume': '100000'}], 'sequenceNumber': '1657112074925790062'}}]
# MARKET DEPTH UPDATES
# [{'update': {'marketId': '241e574fc20eb593f8e6c07968d72ecc40bffa510af8c5da39f8d36467c88b47', 'sequenceNumber': '1657112070416779038', 'previousSequenceNumber': '1657112070416779038'}}, {'update': {'marketId': '241e574fc20eb593f8e6c07968d72ecc40bffa510af8c5da39f8d36467c88b47', 'buy': [{'price': '106900000', 'numberOfOrders': '1', 'volume': '300000'}, {'price': '89900000'}, {'price': '106800000', 'numberOfOrders': '1', 'volume': '154764311'}], 'sell': [{'price': '120100000'}, {'price': '120100000', 'numberOfOrders': '1', 'volume': '135720924'}], 'sequenceNumber': '1657112074925790039', 'previousSequenceNumber': '1657112070416779038'}}, {'update': {'marketId': '241e574fc20eb593f8e6c07968d72ecc40bffa510af8c5da39f8d36467c88b47', 'buy': [{'price': '44400000', 'numberOfOrders': '1', 'volume': '300000'}, {'price': '106800000'}, {'price': '106800000', 'numberOfOrders': '1', 'volume': '154764311'}], 'sell': [{'price': '120100000'}, {'price': '120100000', 'numberOfOrders': '1', 'volume': '135720924'}], 'sequenceNumber': '1657112074925790062', 'previousSequenceNumber': '1657112074925790039'}}, {'update': {'marketId': '241e574fc20eb593f8e6c07968d72ecc40bffa510af8c5da39f8d36467c88b47', 'sequenceNumber': '1657112074925790062', 'previousSequenceNumber': '1657112074925790062'}}]


@pytest.mark.market_depth
@pytest.mark.asyncio
async def test_depth_streams_with_orders_placed_at_a_second_distance(context):
    _executor = ThreadPoolExecutor(3)
    traders = prep_data.traders(context, 2)
    market_id = prep_data.market(context)

    mdstrm = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)
    mdstrm_upd = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_update_sub, market_id)

    for price in [1069, 444]:
        ord_ref1, ord_id1 = ordersMod.limit_order_submit(
            context,
            market=market_id,
            size=1,
            price=price,
            side="Buy",
            trader=traders[0],
            tforce="GTC",
            expireInSecs=None
        )
        time.sleep(1)

    # now let's collect non-repeated data from streams
    messages = []
    updates = []
    try:
        for snapshot, upd in zip(mdstrm, mdstrm_upd):
            message = MessageToJson(snapshot)
            message = json.loads(message)
            if message not in messages:  # store only new values
                messages.append(message)
            update = MessageToJson(upd)
            update = json.loads(update)
            if update not in updates:  # store only new values
                updates.append(update)
    except Exception as e:
        logging.info(f'\nMARKET DEPTH MESSAGES\n{messages}\nMARKET DEPTH UPDATES\n{updates}')


# sample output data for debug purposes
# MARKET DEPTH MESSAGES
# [{'marketDepth': {'marketId': '241e574fc20eb593f8e6c07968d72ecc40bffa510af8c5da39f8d36467c88b47', 'buy': [{'price': '106900000', 'numberOfOrders': '1', 'volume': '300000'}, {'price': '106800000', 'numberOfOrders': '1', 'volume': '154764311'}, {'price': '90000000', 'numberOfOrders': '1', 'volume': '500000'}, {'price': '44400000', 'numberOfOrders': '1', 'volume': '300000'}, {'price': '10000000', 'numberOfOrders': '1', 'volume': '100000'}], 'sell': [{'price': '120000000', 'numberOfOrders': '1', 'volume': '500000'}, {'price': '120100000', 'numberOfOrders': '1', 'volume': '135720924'}, {'price': '10000000000', 'numberOfOrders': '1', 'volume': '100000'}], 'sequenceNumber': '1657112074925790062'}}, {'marketDepth': {'marketId': '241e574fc20eb593f8e6c07968d72ecc40bffa510af8c5da39f8d36467c88b47', 'buy': [{'price': '106900000', 'numberOfOrders': '2', 'volume': '400000'}, {'price': '106800000', 'numberOfOrders': '1', 'volume': '154764311'}, {'price': '90000000', 'numberOfOrders': '1', 'volume': '500000'}, {'price': '44400000', 'numberOfOrders': '1', 'volume': '300000'}, {'price': '10000000', 'numberOfOrders': '1', 'volume': '100000'}], 'sell': [{'price': '120000000', 'numberOfOrders': '1', 'volume': '500000'}, {'price': '120100000', 'numberOfOrders': '1', 'volume': '135720924'}, {'price': '10000000000', 'numberOfOrders': '1', 'volume': '100000'}], 'sequenceNumber': '1657112083344415038'}}, {'marketDepth': {'marketId': '241e574fc20eb593f8e6c07968d72ecc40bffa510af8c5da39f8d36467c88b47', 'buy': [{'price': '106900000', 'numberOfOrders': '2', 'volume': '400000'}, {'price': '106800000', 'numberOfOrders': '1', 'volume': '154764311'}, {'price': '90000000', 'numberOfOrders': '1', 'volume': '500000'}, {'price': '44400000', 'numberOfOrders': '2', 'volume': '400000'}, {'price': '10000000', 'numberOfOrders': '1', 'volume': '100000'}], 'sell': [{'price': '120000000', 'numberOfOrders': '1', 'volume': '500000'}, {'price': '120100000', 'numberOfOrders': '1', 'volume': '135720924'}, {'price': '10000000000', 'numberOfOrders': '1', 'volume': '100000'}], 'sequenceNumber': '1657112086146614046'}}]
# MARKET DEPTH UPDATES
# [{'update': {'marketId': '241e574fc20eb593f8e6c07968d72ecc40bffa510af8c5da39f8d36467c88b47', 'sequenceNumber': '1657112074925790062', 'previousSequenceNumber': '1657112074925790062'}}, {'update': {'marketId': '241e574fc20eb593f8e6c07968d72ecc40bffa510af8c5da39f8d36467c88b47', 'buy': [{'price': '106900000', 'numberOfOrders': '2', 'volume': '400000'}, {'price': '106800000'}, {'price': '106800000', 'numberOfOrders': '1', 'volume': '154764311'}], 'sell': [{'price': '120100000'}, {'price': '120100000', 'numberOfOrders': '1', 'volume': '135720924'}], 'sequenceNumber': '1657112083344415038', 'previousSequenceNumber': '1657112074925790062'}}, {'update': {'marketId': '241e574fc20eb593f8e6c07968d72ecc40bffa510af8c5da39f8d36467c88b47', 'sequenceNumber': '1657112083344415038', 'previousSequenceNumber': '1657112083344415038'}}, {'update': {'marketId': '241e574fc20eb593f8e6c07968d72ecc40bffa510af8c5da39f8d36467c88b47', 'buy': [{'price': '44400000', 'numberOfOrders': '2', 'volume': '400000'}, {'price': '106800000'}, {'price': '106800000', 'numberOfOrders': '1', 'volume': '154764311'}], 'sell': [{'price': '120100000'}, {'price': '120100000', 'numberOfOrders': '1', 'volume': '135720924'}], 'sequenceNumber': '1657112086146614046', 'previousSequenceNumber': '1657112083344415038'}}, {'update': {'marketId': '241e574fc20eb593f8e6c07968d72ecc40bffa510af8c5da39f8d36467c88b47', 'sequenceNumber': '1657112086146614046', 'previousSequenceNumber': '1657112086146614046'}}]


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_depth
async def test_xxx(context):
    """0039-MKTD-001 - The market depth builder must be able to handle all available order types"""
    traders = prep_data.traders(context, 2)
    market_id = prep_data.market(context, create_new=True)  # new market each time to keep test assertions test independent

    # async block
    _executor = ThreadPoolExecutor(3)
    mdstrm = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)
    mdstrm_upd = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_update_sub, market_id)

    # move to auction immediately for GFA
    ordersMod.reset_market(context, market_id, keep_orders=True, state_reqd='TRADING_MODE_MONITORING_AUCTION')

    depth = marketsTrading.get_marketDepth(market_id)
    buy_depth = len(depth['buy'])
    sell_depth = len(depth['sell'])

    # CREATE orders to increase depth on book
    ord_ref1, ord_id1 = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=11,
        price=1115,
        side="Buy",
        trader=traders[0],
        tforce='GFA',
        expireInSecs=None
    )

    # place non matching order on the other side
    ord_ref2, ord_id2 = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=20,
        price=1400,
        side="Sell",
        trader=traders[1],
        tforce='GFA',
        expireInSecs=None
    )

    # make sure orders are on the book
    depth = marketsTrading.get_marketDepth(market_id)
    buy_gfa_depth = len(depth['buy'])
    sell_gfa_depth = len(depth['sell'])
    assert buy_depth == buy_gfa_depth - 1
    assert sell_depth == sell_gfa_depth - 1

    # make sure the orders are cancelled when moving back to regular trading
    ordersMod.reset_market(context, market_id, keep_orders=True)

    ordersMod.find_and_verify_order_event(context,
                                          market=context["MarketID"],
                                          trader=context["traders"][0],
                                          size=11,
                                          price=1115,
                                          status="Cancelled",
                                          ordRef=ord_ref1,
                                          tforce='GFA',
                                          ordtype="Limit")
    ordersMod.find_and_verify_order_event(context,
                                          market=context["MarketID"],
                                          trader=context["traders"][0],
                                          size=20,
                                          price=1400,
                                          status="Cancelled",
                                          ordRef=ord_ref2,
                                          tforce='GFA',
                                          ordtype="Limit")


    # now let's collect non-repeated data from streams
    messages = []
    updates = []
    try:
        for snapshot, upd in zip(mdstrm, mdstrm_upd):
            message = MessageToJson(snapshot)
            message = json.loads(message)
            if message not in messages:  # store only new values
                messages.append(message)
            update = MessageToJson(upd)
            update = json.loads(update)
            if update not in updates:  # store only new values
                updates.append(update)
    except Exception as e:
        logging.info(f'\nMARKET DEPTH MESSAGES\n{messages}\nMARKET DEPTH UPDATES\n{updates}')

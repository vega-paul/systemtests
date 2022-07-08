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

#todo: remove this file after issues are fixed


@pytest.mark.market_depth_zohar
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
        {"market": market_id, 'size': 3, 'price': 654, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
        {"market": market_id, 'size': 3, 'price': 1444, 'side': 'Sell', 'trader': traders[1], 'tforce': 'GTC'},
        {"market": market_id, 'size': 3, 'price': 454, 'side': 'Sell', 'trader': traders[1], 'tforce': 'GTC'},
        {"market": market_id, 'size': 3, 'price': 454, 'side': 'Sell', 'trader': traders[1], 'tforce': 'GTC'}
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





import asyncio
import json
import logging

import grpc
import pytest
from concurrent.futures import ThreadPoolExecutor

from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.marketTrad.streams import Stream
from modules.orderMod.ordersMod import get_order_by_id
from modules.utils.enums import OrderSide
from google.protobuf.json_format import MessageToJson


@pytest.mark.asyncio
async def test_market_data_stream(context, proposer):
    """
    Observe market data
    """
    market = governMod.Market(context, proposer)
    market.propose(proposer)
    market_id = market.id

    _executor = ThreadPoolExecutor()
    stream = await asyncio.get_event_loop().run_in_executor(_executor, Stream.orders, market_id)
    # stream2 = await asyncio.get_event_loop().run_in_executor(_executor, Stream.orders, True)
    ordersMod.reset_market(context, market_id)
    a = 0
    try:
        for i in stream:
            mdata_out = json.loads(MessageToJson(i))
            logging.info(f'STREAM ORDERS DATA {a} {mdata_out}')
            a+=1

    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
            return False
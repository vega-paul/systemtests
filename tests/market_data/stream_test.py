import asyncio
import json
import logging

import grpc
import pytest
from concurrent.futures import ThreadPoolExecutor

import settings
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.marketTrad.streams import Stream
from modules.orderMod.ordersMod import get_order_by_id
from modules.utils import utils
from modules.utils.enums import OrderSide
from google.protobuf.json_format import MessageToJson

from modules.vegacapsule.network import Network


@pytest.mark.asyncio
async def test_streams(context, proposer):
    """
    Observe stream data
    """
    _executor = ThreadPoolExecutor()

    market = governMod.Market(context, proposer)
    market.propose(proposer)
    market_id = market.id
    stream1 = await asyncio.get_event_loop().run_in_executor(_executor, Stream.event_bus, None, market_id, context['pubkeys'][proposer])

    ordersMod.reset_market(context, market_id)

    counter = 0

    try:
        for i in stream1:
            data1 = json.loads(MessageToJson(i))
            logging.info(f'streaming message {counter} {data1}')
            counter += 1

    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
            return False

import asyncio
import json
import logging
from typing import List

import grpc
import pytest
from concurrent.futures import ThreadPoolExecutor

import settings
from modules.govMod import governMod
from modules.marketTrad import marketsTrading, streams
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.marketTrad.streams import Stream
from modules.orderMod.ordersMod import get_order_by_id
from modules.utils import utils
from modules.utils.enums import OrderSide
from google.protobuf.json_format import MessageToJson

from modules.vegacapsule.network import Network

executor = ThreadPoolExecutor()


@pytest.fixture()
def market_id_for_streams(context, proposer):
    market = governMod.Market(context, proposer)
    market.propose(proposer)
    return market.id


@pytest.mark.full
@pytest.mark.asyncio
async def test_orders_stream(context, market_id_for_streams):
    market_id = market_id_for_streams
    party_id = None
    exclude_liquidity = None

    stream = await asyncio.get_event_loop().run_in_executor(
        executor, Stream.orders, market_id, party_id, exclude_liquidity
    )
    ordersMod.reset_market(context, market_id)
    assert len(streams.get_distinct_data(stream)) > 0

    # # todo: exclude_liquidity doesn't work
    # assert False


@pytest.mark.full
@pytest.mark.asyncio
async def test_market_data_stream(context, market_id_for_streams):
    market_id = market_id_for_streams

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.market_data, market_id)
    ordersMod.reset_market(context, market_id)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_positions_stream(context, market_id_for_streams):
    market_id = market_id_for_streams
    party_id = None

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.positions, party_id, market_id)
    ordersMod.reset_market(context, market_id)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_market_depth_stream(context, market_id_for_streams):
    market_id = market_id_for_streams

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.market_depth, market_id)

    ordersMod.reset_market(context, market_id)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_market_depth_updates_stream(context, market_id_for_streams):
    market_id = market_id_for_streams

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.market_depth_updates, market_id)

    ordersMod.reset_market(context, market_id)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_trades_stream(context, market_id_for_streams):
    market_id = market_id_for_streams
    party_id = None

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.trades, market_id, party_id)

    ordersMod.reset_market(context, market_id)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_margin_levels_stream(context, market_id_for_streams):
    market_id = market_id_for_streams
    party_id = None

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.margin_levels, party_id, market_id)

    ordersMod.reset_market(context, market_id)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_liquidity_provisions_stream(context, market_id_for_streams):
    market_id = market_id_for_streams
    party_id = None

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.liquidity_provisions, market_id, party_id)

    ordersMod.reset_market(context, market_id)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_event_bus_stream(context, market_id_for_streams):
    market_id = market_id_for_streams
    party_id = None
    batch_size = None

    stream = await asyncio.get_event_loop().run_in_executor(
        executor, Stream.event_bus, type, market_id, party_id, batch_size
    )

    ordersMod.reset_market(context, market_id)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_accounts_stream(context, market_id_for_streams):
    market_id = market_id_for_streams
    party_id = None
    asset = None

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.accounts, market_id, party_id, asset, type)

    ordersMod.reset_market(context, market_id)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_ledger_movements_stream(context, market_id_for_streams):
    market_id = market_id_for_streams

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.ledger_movements)

    ordersMod.reset_market(context, market_id)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.asyncio
async def test_governance_stream(context):
    party_id = None  # TODO what kind of trader do we need here?

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.governance, party_id)
    # TODO what do we generate here?
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.asyncio
async def test_governance_stream(context):
    party_id = None
    node_id = None
    # TODO register a validator node id

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.delegations, party_id, node_id)

    # TODO self delegate here
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.asyncio
async def test_votes_stream(context):
    party_id = None  # TODO what kind of trader do we need here?
    proposal_id = None  # TODO what kind of proposal should this be? UpdateMarket maybe?

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.votes, party_id, proposal_id)
    # TODO what do we generate here?

    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.asyncio
async def test_governance_stream(context):
    party_id = None  # TODO what kind of trader do we need here?
    asset_id = None

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.rewards, asset_id, party_id)
    # TODO what do we do here? creating trades and waiting for epochs or more?

    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.asyncio
async def test_candle_data_stream(context):
    candle_id = None  # TODO where do I get this from?

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.candle_data, candle_id)
    # TODO what do we do here? creating trades and waiting for epochs or more?

    assert len(streams.get_distinct_data(stream)) > 0

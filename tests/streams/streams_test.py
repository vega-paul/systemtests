import asyncio
import logging

import pytest
from concurrent.futures import ThreadPoolExecutor

from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.streamsMod import streams
from modules.orderMod import ordersMod
from modules.streamsMod.streams import Stream
from modules.utils import utils

executor = ThreadPoolExecutor()

pytestmark = pytest.mark.streamz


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

    # todo: exclude_liquidity doesn't work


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
async def test_liquidity_provisions_stream(context, market_id_for_streams, proposer):
    market_id = market_id_for_streams
    party_id = None

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.liquidity_provisions, market_id, party_id)
    ordersMod.reset_market(context, market_id)

    ordersMod.ProvideLiquidity(
        context,
        market_id,
        proposer,
        commitment=1_000_000,
        fee=0.005,
        already_scaled=True,
        buyshape=[[1, "bestBidPrice", 0]],
        sellshape=[[1, "bestOfferPrice", 0]],
    )

    assert len(streams.get_distinct_data(stream)) > 0, "No liquidity provisions on the stream"


@pytest.mark.full
@pytest.mark.asyncio
async def test_event_bus_stream(context, market_id_for_streams):
    market_id = market_id_for_streams
    party_id = None
    batch_size = None
    type = None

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
    type = None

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


@pytest.mark.full
@pytest.mark.asyncio
async def test_delegations_stream(context):
    party_id = None
    n, _, _ = utils.wait_for_node_types(2, 0, 0)
    node_id = n[0]["id"]

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.delegations, party_id, node_id)
    networkMod.self_delegate(context, node_id, tokens_to_stake=500, tokens_to_delegate=20)

    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_votes_stream(context, proposer, market_id_for_streams):
    party_id = context["pubkeys"][proposer]  # is this party good for votes?
    market_id = market_id_for_streams
    proposal_id = None

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.votes, party_id, proposal_id)

    upd = governMod.UpdateMarket(context, market_id, proposer, oracle_settlement_value="800")
    upd.propose(proposer)

    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.asyncio
async def test_rewards_stream(context):
    party_id = None  # TODO what kind of trader do we need here?
    asset_id = None

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.rewards, asset_id, party_id)
    # TODO what do we do here? creating trades and waiting for epochs or more?

    assert len(streams.get_distinct_data(stream)) > 0


# @pytest.mark.asyncio
def test_candle_data_stream(context, market_id_for_streams):
    market_id = market_id_for_streams
    cdata = marketsTrading.list_candle_data(candle_id=1)
    logging.info(f'CANDLES: {cdata}')

    # candle_id = None  # TODO where do I get this from?
    #
    # stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.candle_data, candle_id)
    # # TODO what do we do here? creating trades and waiting for epochs or more?

    # assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.asyncio
async def test_governance_stream(context, proposer):
    party_id = context["pubkeys"][proposer]
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.governance, party_id)

    market = governMod.Market(context, proposer)
    market.propose(proposer)

    assert len(streams.get_distinct_data(stream)) > 0

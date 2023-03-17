import asyncio
import logging
import time

import pytest
from concurrent.futures import ThreadPoolExecutor

from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.streamsMod import streams
from modules.orderMod import ordersMod
from modules.streamsMod.streams import Stream, CandleDuration
from modules.utils import utils
from settings import busEventTypeDict

executor = ThreadPoolExecutor()


@pytest.fixture()
def market_id_for_streams(context, proposer):
    market = governMod.Market(context, proposer)
    market.propose(proposer)
    return market.id


@pytest.mark.full
@pytest.mark.asyncio
async def test_orders_stream(context, market_id_for_streams):
    party_id = None
    exclude_liquidity = None

    stream = await asyncio.get_event_loop().run_in_executor(
        executor, Stream.orders, market_id_for_streams, party_id, exclude_liquidity
    )
    ordersMod.reset_market(context, market_id_for_streams)
    assert len(streams.get_distinct_data(stream)) > 0

    # todo: exclude_liquidity doesn't work


@pytest.mark.full
@pytest.mark.asyncio
async def test_market_data_stream(context, market_id_for_streams):
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.market_data, market_id_for_streams)
    ordersMod.reset_market(context, market_id_for_streams)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_positions_stream(context, market_id_for_streams):
    party_id = None
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.positions, party_id, market_id_for_streams)
    ordersMod.reset_market(context, market_id_for_streams)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_market_depth_stream(context, market_id_for_streams):
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.market_depth, market_id_for_streams)
    ordersMod.reset_market(context, market_id_for_streams)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_market_depth_updates_stream(context, market_id_for_streams):
    stream = await asyncio.get_event_loop().run_in_executor(
        executor, Stream.market_depth_updates, market_id_for_streams
    )
    ordersMod.reset_market(context, market_id_for_streams)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_trades_stream(context, market_id_for_streams):
    party_id = None
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.trades, market_id_for_streams, party_id)
    ordersMod.reset_market(context, market_id_for_streams)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_margin_levels_stream(context, market_id_for_streams):
    party_id = None
    stream = await asyncio.get_event_loop().run_in_executor(
        executor, Stream.margin_levels, party_id, market_id_for_streams
    )
    ordersMod.reset_market(context, market_id_for_streams)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_accounts_stream(context, market_id_for_streams):
    party_id = None
    asset = None
    type = None
    stream = await asyncio.get_event_loop().run_in_executor(
        executor, Stream.accounts, market_id_for_streams, party_id, asset, type
    )
    ordersMod.reset_market(context, market_id_for_streams)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_ledger_movements_stream(context, market_id_for_streams):
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.ledger_movements)
    ordersMod.reset_market(context, market_id_for_streams)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_delegations_stream(context):
    party_id = None
    n, _, _ = utils.wait_for_node_types(2, 0, 0)
    node_id = n[0]["id"]
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.delegations, party_id, node_id)

    # generate some activity on the stream by delegating to the node
    networkMod.self_delegate(context, node_id, tokens_to_stake=500, tokens_to_delegate=20)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
async def test_votes_stream(context, proposer, market_id_for_streams):
    party_id = context["pubkeys"][proposer]
    proposal_id = None
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.votes, party_id, proposal_id)

    upd = governMod.UpdateMarket(context, market_id_for_streams, proposer, oracle_settlement_value="800")
    upd.propose(proposer)

    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.asyncio
async def test_rewards_stream(context, market_id_for_streams):
    party_id = None
    asset_id = None
    tr1, tr2 = marketsTrading.traders(context, count=2)

    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.rewards, asset_id, party_id)
    # get market into continuous state, create a trade and wait an epoch to get infra rewards paid out

    ordersMod.reset_market(context, market_id_for_streams)
    first_trade = [
        {"market": market_id_for_streams, "size": 200, "price": 998, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market_id_for_streams, "size": 200, "price": 998, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, first_trade)
    utils.pause_until_new_epoch()

    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.asyncio
async def test_governance_stream(context, proposer):
    """Propose a market to generate activity through the governance stream"""
    party_id = context["pubkeys"][proposer]
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.governance, party_id)

    market = governMod.Market(context, proposer)
    market.propose(proposer)

    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
@pytest.mark.streamz
async def test_candle_data_stream(context, market_id_for_streams, traders):
    # prepare a couple of traders to generate some trades on the market
    tr1, tr2 = marketsTrading.traders(context, count=2)
    # set a 60 minute candle
    candle_id = streams.get_candle_id(market_id_for_streams, CandleDuration.MIN_1)
    ordersMod.reset_market(context, market_id_for_streams)

    # now that market is uncrossed, subscribe to candle updates
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.candle_data, candle_id)

    # create a trade and wait half a candle
    first_trade = [
        {"market": market_id_for_streams, "size": 200, "price": 998, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market_id_for_streams, "size": 200, "price": 998, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, first_trade)
    time.sleep(30)
    # create a second trade and wait half a candle
    second_trade = [
        {"market": market_id_for_streams, "size": 400, "price": 1080, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market_id_for_streams, "size": 400, "price": 1080, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, second_trade)
    time.sleep(30)

    # we should now have valid data for minimum one candle, through the stream
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
@pytest.mark.streamz
async def test_event_bus_stream(context, market_id_for_streams):
    party_id = None
    batch_size = None
    event_type = busEventTypeDict.get("All")["Name"]
    stream = await asyncio.get_event_loop().run_in_executor(
        executor, Stream.event_bus, event_type, market_id_for_streams, party_id, batch_size
    )
    ordersMod.reset_market(context, market_id_for_streams)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
@pytest.mark.streamz
async def test_liquidity_provisions_stream(context, market_id_for_streams, proposer):
    party_id = None
    stream = await asyncio.get_event_loop().run_in_executor(
        executor, Stream.liquidity_provisions, market_id_for_streams, party_id
    )
    ordersMod.reset_market(context, market_id_for_streams)
    ordersMod.ProvideLiquidity(
        context,
        market_id_for_streams,
        proposer,
        commitment=1_000_000,
        fee=0.005,
        already_scaled=True,
        buyshape=[[1, "bestBidPrice", 0]],
        sellshape=[[1, "bestOfferPrice", 0]],
    )

    assert len(streams.get_distinct_data(stream)) > 0, "No liquidity provisions on the stream"

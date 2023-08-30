import asyncio
import logging
import time

import pytest
from concurrent.futures import ThreadPoolExecutor

from modules.govMod import governMod
from modules.lpMod import liqProvMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.oraclesMod import oracleMod
from modules.rewardMod import rewardMod
from modules.streamsMod import streams
from modules.orderMod import ordersMod
from modules.streamsMod.streams import Stream, CandleDuration
from modules.utils import utils
from settings import busEventTypeDict

executor = ThreadPoolExecutor()


@pytest.fixture()
def stream_traders(context):
    return marketsTrading.traders(context, count=2, trader_type="stream_traders")


@pytest.mark.full
@pytest.mark.asyncio
@pytest.mark.grpc_streams
async def test_orders_stream(context, auction_market, stream_traders):
    tr1, tr2 = stream_traders
    party_id = utils.trader_lookup(tr1)
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.orders, auction_market, party_id)

    first_trade = [
        {"market": auction_market, "size": 1, "price": 900, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": auction_market, "size": 1, "price": 850, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, first_trade)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
@pytest.mark.grpc_streams
# @pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/8322")
async def test_market_data_stream(context, market, stream_traders):
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.market_data, market)

    # force change mark price
    tr1, tr2 = stream_traders
    first_trade = [
        {"market": market, "size": 1, "price": 900, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market, "size": 1, "price": 850, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, first_trade)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
@pytest.mark.grpc_streams
async def test_positions_stream(context, market):
    party_id = None  # all positions returned
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.positions, party_id, market)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
@pytest.mark.grpc_streams
async def test_market_depth_updates_streams(context, market, stream_traders):
    # perform depth update
    tr1, tr2 = stream_traders
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.market_depth_updates, market)
    # create new price/volume depth
    first_trade = [
        {"market": market, "size": 1, "price": 950, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market, "size": 1, "price": 950, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, first_trade)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
@pytest.mark.grpc_streams
async def test_market_depth_stream(context, market, stream_traders):
    tr1, tr2 = stream_traders
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.market_depth, market)
    # create new price/volume depth
    first_trade = [
        {"market": market, "size": 1, "price": 950, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market, "size": 1, "price": 950, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, first_trade)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
@pytest.mark.grpc_streams
async def test_trades_stream(context, market, stream_traders):
    tr1, tr2 = stream_traders
    party_id = utils.trader_lookup(tr1)
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.trades, market, party_id)
    # create new price/volume depth
    first_trade = [
        {"market": market, "size": 1, "price": 950, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market, "size": 1, "price": 950, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, first_trade)

    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
@pytest.mark.grpc_streams
async def test_margin_levels_stream(context, market, stream_traders):
    tr1, tr2 = stream_traders
    party_id = utils.trader_lookup(tr1)
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.margin_levels, party_id, market)
    first_trade = [
        {"market": market, "size": 1, "price": 998, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market, "size": 1, "price": 998, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, first_trade)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
@pytest.mark.grpc_streams
async def test_accounts_stream(context, market):
    party_id = None
    asset = None
    type = None
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.accounts, market, party_id, asset, type)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
@pytest.mark.grpc_streams
async def test_ledger_movements_stream(context, market, stream_traders):
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.ledger_movements)
    tr1, tr2 = stream_traders
    first_trade = [
        {"market": market, "size": 1, "price": 998, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market, "size": 1, "price": 998, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, first_trade)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
@pytest.mark.grpc_streams
async def test_votes_stream(context, proposer, market):
    party_id = context["pubkeys"][proposer]
    proposal_id = None
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.votes, party_id, proposal_id)

    data_sources = oracleMod.DataSource()
    data_sources.external_term_spec(public_key=party_id)
    data_sources.external_settle_spec(public_key=party_id, filter_value=800)
    upd = governMod.UpdateMarket(context, market, proposer, data_sources=data_sources)
    upd.propose(proposer)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.asyncio
@pytest.mark.grpc_streams
async def test_governance_stream(context, proposer):
    """Propose a market to generate activity through the governance stream"""
    party_id = context["pubkeys"][proposer]
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.governance, party_id)
    market = governMod.Market(context, proposer)
    market.propose(proposer)
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
@pytest.mark.grpc_streams
async def test_candle_data_stream(context, market, stream_traders):
    # prepare a couple of traders to generate some trades on the market
    tr1, tr2 = stream_traders
    # set a 60 minute candle
    candle_id = streams.get_candle_id(market, CandleDuration.MIN_1)

    # now that market is uncrossed, subscribe to candle updates
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.candle_data, candle_id, 12)

    # create a trade and wait half a candle
    first_trade = [
        {"market": market, "size": 1, "price": 998, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market, "size": 1, "price": 998, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, first_trade)
    # create a second trade and wait half a candle
    second_trade = [
        {"market": market, "size": 1, "price": 1080, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market, "size": 1, "price": 1080, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, second_trade)

    # we should now have valid data for minimum one candle, through the stream
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.full
@pytest.mark.asyncio
@pytest.mark.grpc_streams
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/8041")
async def test_event_bus_stream(context, market):
    party_id = None
    batch_size = None
    event_type = busEventTypeDict.get("All")["Name"]
    stream = await asyncio.get_event_loop().run_in_executor(
        executor, Stream.event_bus, event_type, market, party_id, batch_size
    )
    assert len(streams.get_distinct_data(stream)) > 0


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2541")
@pytest.mark.full
@pytest.mark.asyncio
@pytest.mark.grpc_streams
async def test_liquidity_provisions_stream(context, market, stream_traders):
    party_id = None
    _, tr2 = stream_traders
    stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.liquidity_provisions, market, party_id)
    liq_prov = liqProvMod.LiquidityProvider()
    liq_prov.ProvideLiquidity(
        context,
        market,
        tr2,
        commitment=30000,
        fee=0.005,
        already_scaled=False,
        buyshape=[[1, "bestBidPrice", 0]],
        sellshape=[[1, "bestOfferPrice", 0]],
    )

    assert len(streams.get_distinct_data(stream)) > 0, "No liquidity provisions on the stream"

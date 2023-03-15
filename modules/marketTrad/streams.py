import json
import math
import time
from decimal import Decimal
from functools import reduce
from typing import Tuple, List

import grpc
import requests
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson

from decorators import timefunc
from modules import exceptionHandler
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.walletMod import walletsMod
from data_node.api.v2 import trading_data_pb2 as trd_v2
from modules.apiMod import apiMod
from modules.assetsMod import astsMod
from types import SimpleNamespace
from settings import *

api = apiMod.get_api()


class Stream:
    """
    This class contains all methods for available streams
    """

    @staticmethod
    def market_depth(market_id, timeout=30):
        request = trd_v2.ObserveMarketsDepthRequest(market_ids=[market_id])
        return api.grpc_stub_trd_data_v2.ObserveMarketsDepth(request, timeout=timeout)

    @staticmethod
    def market_depth_updates(market_id, timeout=30):
        request = trd_v2.ObserveMarketsDepthUpdatesRequest(market_ids=[market_id])
        return api.grpc_stub_trd_data_v2.ObserveMarketsDepthUpdates(request, timeout=timeout)

    @staticmethod
    def market_data(market_id, timeout=30):
        request = trd_v2.ObserveMarketsDataRequest(market_ids=[market_id])
        return api.grpc_stub_trd_data_v2.ObserveMarketsData(request, timeout=timeout)

    @staticmethod
    def accounts(market_id=None, party_id=None, asset=None, type=None, timeout=30):
        request = trd_v2.ObserveAccountsRequest(market_id=market_id, party_id=party_id, asset=asset, type=type)
        return api.grpc_stub_trd_data_v2.ObserveAccounts(request, timeout=timeout)

    @staticmethod
    def orders(market_id=None, party_id=None, exclude_liquidity=None, timeout=30):
        # todo: exclude_liquidity switch doesn't seem to work
        request = trd_v2.ObserveOrdersRequest(
            market_id=market_id, party_id=party_id, exclude_liquidity=exclude_liquidity
        )
        return api.grpc_stub_trd_data_v2.ObserveOrders(request, timeout=timeout)

    @staticmethod
    def positions(party_id=None, market_id=None, timeout=30):
        request = trd_v2.ObservePositionsRequest(party_id=party_id, market_id=market_id)
        return api.grpc_stub_trd_data_v2.ObservePositions(request, timeout=timeout)

    @staticmethod
    def candle_data(candle_id, timeout=30):
        # todo find candle id
        request = trd_v2.ObserveCandleDataRequest(candle_id=candle_id)
        return api.grpc_stub_trd_data_v2.ObserveMarketsData(request, timeout=timeout)

    @staticmethod
    def votes(party_id=None, proposal_id=None, timeout=30):
        # todo figure out how to get the proposal_id for this one
        request = trd_v2.ObserveVotesRequest(party_id=party_id, proposal_id=proposal_id)
        return api.grpc_stub_trd_data_v2.ObserveVotes(request, timeout=timeout)

    @staticmethod
    def trades(market_id=None, party_id=None, timeout=30):
        request = trd_v2.ObserveTradesRequest(market_id=market_id, party_id=party_id)
        return api.grpc_stub_trd_data_v2.ObserveTrades(request, timeout=timeout)

    @staticmethod
    def margin_levels(party_id=None, market_id=None, timeout=30):
        request = trd_v2.ObserveMarginLevelsRequest(party_id=party_id, market_id=market_id)
        return api.grpc_stub_trd_data_v2.ObserveMarginLevels(request, timeout=timeout)

    @staticmethod
    def rewards(asset_id=None, party_id=None, timeout=30):
        request = trd_v2.ObserveRewardsRequest(asset_id=asset_id, party_id=party_id)
        return api.grpc_stub_trd_data_v2.ObserveRewards(request, timeout=timeout)

    @staticmethod
    def liquidity_provisions(market_id=None, party_id=None, timeout=30):
        # todo this returns nothing. figure why
        #     stream1 = await asyncio.get_event_loop().run_in_executor(_executor, Stream.liquidity_provisions, market_id, proposer)
        #     ordersMod.reset_market(context, market_id)
        #
        #     ordersMod.ProvideLiquidity(
        #         context,
        #         market.id,
        #         proposer,
        #         commitment=1_000_000,
        #         fee=0.005,
        #         already_scaled=True,
        #         buyshape=[[1, "bestBidPrice", 0]],
        #         sellshape=[[1, "bestOfferPrice", 0]],
        #     )
        request = trd_v2.ObserveLiquidityProvisionsRequest(market_id=market_id, party_id=party_id)
        return api.grpc_stub_trd_data_v2.ObserveLiquidityProvisions(request, timeout=timeout)

    @staticmethod
    def governance(party_id=None, timeout=30):
        # todo: figure what governance returns
        request = trd_v2.ObserveGovernanceRequest(party_id=party_id)
        return api.grpc_stub_trd_data_v2.ObserveGovernance(request, timeout=timeout)

    @staticmethod
    def delegations(party_id=None, node_id=None, timeout=30):
        # todo using node_id returns nothing.
        # full test
        #     _executor = ThreadPoolExecutor()
        #     n, _, _ = utils.wait_for_node_types(2, 0, 0)
        #     stream1 = await asyncio.get_event_loop().run_in_executor(_executor, Stream.delegations, None, n[0]["id"])
        #
        #     market = governMod.Market(context, proposer)
        #     market.propose(proposer)
        #     market_id = market.id
        #     ordersMod.reset_market(context, market_id)
        #
        #     networkMod.self_delegate(context, n[0]["id"], tokens_to_stake=500, tokens_to_delegate=20)
        #
        #     counter = 0
        #
        #     try:
        #         for i in stream1:
        #             data1 = json.loads(MessageToJson(i))
        #             logging.info(f'streaming message {counter} {data1}')
        #             counter += 1
        #
        #     except grpc.RpcError as e:
        #         if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
        #             return False
        request = trd_v2.ObserveDelegationsRequest(party_id=party_id, node_id=node_id)
        return api.grpc_stub_trd_data_v2.ObserveDelegations(request, timeout=timeout)

    @staticmethod
    def event_bus(type=None, market_id=None, party_id=None, batch_size=None, timeout=30):
        # todo market id returns nothing
        request = trd_v2.ObserveEventBusRequest(
            type=type, market_id=market_id, party_id=party_id, batch_size=batch_size
        )
        return api.grpc_stub_trd_data_v2.ObserveEventBus(request, timeout=timeout)

    @staticmethod
    def ledger_movements(timeout=30):
        request = trd_v2.ObserveLedgerMovementsRequest()
        return api.grpc_stub_trd_data_v2.ObserveLedgerMovements(request, timeout=timeout)


def get_distinct_data(stream_run) -> List[dict]:
    """
    Convert stream data object to json and return all unique messages after the deadline is hit.

    Usage:
        executor = ThreadPoolExecutor()
        stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.REQUIRED_STREAMING_ENDPOPINT, arguments)
        stream_data = get_distinct_data(stream)
    """
    stream_data = []
    try:
        for i in stream_run:
            data = json.loads(MessageToJson(i))
            if data not in stream_data:
                logging.info(f"New stream message received:{data}")
                stream_data.append(data)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
            return stream_data

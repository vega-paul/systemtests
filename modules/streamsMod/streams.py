import json
import math
import time
from decimal import Decimal
from enum import Enum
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
    GRPC available streams
    """

    @staticmethod
    def market_depth(market_id, timeout=10):
        market_ids = [market_id] if not isinstance(market_id, list) else market_id
        request = trd_v2.ObserveMarketsDepthRequest(market_ids=market_ids)
        return api.grpc_stub_trd_data_v2.ObserveMarketsDepth(request, timeout=timeout)

    @staticmethod
    def market_depth_updates(market_id, timeout=10):
        market_ids = [market_id] if not isinstance(market_id, list) else market_id
        request = trd_v2.ObserveMarketsDepthUpdatesRequest(market_ids=market_ids)
        return api.grpc_stub_trd_data_v2.ObserveMarketsDepthUpdates(request, timeout=timeout)

    @staticmethod
    def market_data(market_id, timeout=10):
        market_ids = [market_id] if not isinstance(market_id, list) else market_id
        request = trd_v2.ObserveMarketsDataRequest(market_ids=market_ids)
        return api.grpc_stub_trd_data_v2.ObserveMarketsData(request, timeout=timeout)

    @staticmethod
    def accounts(market_id=None, party_id=None, asset=None, type=None, timeout=10):
        request = trd_v2.ObserveAccountsRequest(market_id=market_id, party_id=party_id, asset=asset, type=type)
        return api.grpc_stub_trd_data_v2.ObserveAccounts(request, timeout=timeout)

    @staticmethod
    def orders(market_ids=None, party_ids=None, exclude_liquidity=False, timeout=10):
        # todo: exclude_liquidity switch doesn't seem to work
        market_ids = [market_ids] if not isinstance(market_ids, list) else market_ids
        party_ids = [party_ids] if not isinstance(party_ids, list) else party_ids
        request = trd_v2.ObserveOrdersRequest(
            market_ids=market_ids, party_ids=party_ids, exclude_liquidity=exclude_liquidity
        )
        return api.grpc_stub_trd_data_v2.ObserveOrders(request, timeout=timeout)

    @staticmethod
    def positions(party_id=None, market_id=None, timeout=10):
        request = trd_v2.ObservePositionsRequest(party_id=party_id, market_id=market_id)
        return api.grpc_stub_trd_data_v2.ObservePositions(request, timeout=timeout)

    @staticmethod
    def candle_data(candle_id, timeout=10):
        request = trd_v2.ObserveCandleDataRequest(candle_id=candle_id)
        return api.grpc_stub_trd_data_v2.ObserveCandleData(request, timeout=timeout)

    @staticmethod
    def votes(party_id=None, proposal_id=None, timeout=10):
        request = trd_v2.ObserveVotesRequest(party_id=party_id, proposal_id=proposal_id)
        return api.grpc_stub_trd_data_v2.ObserveVotes(request, timeout=timeout)

    @staticmethod
    def trades(market_ids=None, party_ids=None, timeout=10):
        request = trd_v2.ObserveTradesRequest(market_ids=[market_ids], party_ids=[party_ids])
        return api.grpc_stub_trd_data_v2.ObserveTrades(request, timeout=timeout)

    @staticmethod
    def margin_levels(party_id=None, market_id=None, timeout=10):
        request = trd_v2.ObserveMarginLevelsRequest(party_id=party_id, market_id=market_id)
        return api.grpc_stub_trd_data_v2.ObserveMarginLevels(request, timeout=timeout)

    @staticmethod
    def rewards(asset_id=None, party_id=None, timeout=10):
        request = trd_v2.ObserveRewardsRequest(asset_id=asset_id, party_id=party_id)
        return api.grpc_stub_trd_data_v2.ObserveRewardsResponse(request, timeout=timeout)

    @staticmethod
    def liquidity_provisions(market_id=None, party_id=None, timeout=10):
        request = trd_v2.ObserveLiquidityProvisionsRequest(market_id=market_id, party_id=party_id)
        return api.grpc_stub_trd_data_v2.ObserveLiquidityProvisions(request, timeout=timeout)

    @staticmethod
    def governance(party_id=None, timeout=10):
        request = trd_v2.ObserveGovernanceRequest(party_id=party_id)
        return api.grpc_stub_trd_data_v2.ObserveGovernance(request, timeout=timeout)

    @staticmethod
    def delegations(party_id=None, node_id=None, timeout=10):
        request = trd_v2.ObserveDelegationsRequest(party_id=party_id, node_id=node_id)
        return api.grpc_stub_trd_data_v2.ObserveDelegations(request, timeout=timeout)

    @staticmethod
    def event_bus(type, market_id=None, party_id=None, batch_size=None, timeout=10):
        # todo market id returns nothing
        request = trd_v2.ObserveEventBusRequest(
            type=type, market_id=market_id, party_id=party_id, batch_size=batch_size
        )
        return api.grpc_stub_trd_data_v2.ObserveEventBus(request, timeout=timeout)

    @staticmethod
    def ledger_movements(timeout=10):
        request = trd_v2.ObserveLedgerMovementsRequest()
        return api.grpc_stub_trd_data_v2.ObserveLedgerMovements(request, timeout=timeout)

    @staticmethod
    def export_ledger_entries(party_id=None, asset_id=None, date_range=None, timeout=10):
        request = trd_v2.ExportLedgerEntriesRequest(
            party_id=party_id, asset_id=asset_id, date_range=date_range
        )
        return api.grpc_stub_trd_data_v2.ExportLedgerEntries(request, timeout=timeout)


    @staticmethod
    def export_network_history(from_block=None, to_block=None, table=None, timeout=10):
        request = trd_v2.ExportNetworkHistoryRequest(
            from_block=from_block, to_block=to_block, table=table)
        return api.grpc_stub_trd_data_v2.ExportNetworkHistory(request, timeout=timeout)




def get_distinct_data(stream_run, wait_for=10) -> List[dict]:
    """
    Convert stream data object to json and return all unique messages after the deadline is hit.

    Usage:
        executor = ThreadPoolExecutor()
        stream = await asyncio.get_event_loop().run_in_executor(executor, Stream.REQUIRED_STREAMING_ENDPOPINT, arguments)
        stream_data = get_distinct_data(stream)
    """
    stream_data = []
    now = time.time()
    while now+wait_for>time.time():

        try:
            for i in stream_run:
                data = json.loads(MessageToJson(i))
                if data not in stream_data:
                    logging.info(f"New stream message received:{data}")
                    stream_data.append(data)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
                return stream_data
    return stream_data


class CandleDuration:
    MIN_1 = "1_minute"
    MIN_5 = "5_minutes"
    MIN_15 = "15_minutes"
    HRS_1 = "1_hour"
    HRS_6 = "6_hours"
    ONE_BLOCK = "block"
    ONE_DAY = "1_day"


def get_candle_id(market_id, duration: CandleDuration):
    prefix = "trades_candle"
    return "_".join([prefix, duration, market_id])

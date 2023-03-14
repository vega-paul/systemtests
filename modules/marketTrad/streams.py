import json
import math
import time
from decimal import Decimal
from functools import reduce
from typing import Tuple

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

    # @staticmethod
    # def accounts(market_id, party_id, asset, type, timeout=30):
    #     request = trd_v2.ObserveAccountsRequest(?????)
    #     return api.grpc_stub_trd_data_v2.ObserveAccounts(request, timeout=timeout)

    @staticmethod
    def orders(market_id=None, party_id=None, exclude_liquidity=None, timeout=30):
        request = trd_v2.ObserveOrdersRequest(market_id, party_id, exclude_liquidity)
        return api.grpc_stub_trd_data_v2.ObserveOrders(request, timeout=timeout)

    # @staticmethod
    # def positions(party_id, market_id, timeout=30):
    #     request = trd_v2.ObservePositionsRequest(?????)
    #     return api.grpc_stub_trd_data_v2.ObservePositions(request, timeout=timeout)
    #
    # @staticmethod
    # def candle_data(candle_id, timeout=30):
    #     request = trd_v2.ObserveCandleDataRequest(candle_id)
    #     return api.grpc_stub_trd_data_v2.ObserveMarketsData(request, timeout=timeout)
    #
    # @staticmethod
    # def votes(party_id, proposal_id, timeout=30):
    #     request = trd_v2.ObserveVotesRequest(????)
    #     return api.grpc_stub_trd_data_v2.ObserveVotes(request, timeout=timeout)
    #
    # @staticmethod
    # def trades(market_id, party_id, timeout=30):
    #     request = trd_v2.ObserveTradesRequest(?????)
    #     return api.grpc_stub_trd_data_v2.ObserveTrades(request, timeout=timeout)
    #
    # @staticmethod
    # def margin_levels(party_id, market_id, timeout=30):
    #     request = trd_v2.ObserveMarginLevelsRequest(?????)
    #     return api.grpc_stub_trd_data_v2.ObserveMarginLevels(request, timeout=timeout)
    #
    # @staticmethod
    # def rewards(asset_id, party_id, timeout=30):
    #     request = trd_v2.ObserveRewardsRequest(??????)
    #     return api.grpc_stub_trd_data_v2.ObserveRewards(request, timeout=timeout)
    #
    # @staticmethod
    # def liquidity_provisions(market_id, party_id, timeout=30):
    #     request = trd_v2.ObserveLiquidityProvisionsRequest(??????)
    #     return api.grpc_stub_trd_data_v2.ObserveLiquidityProvisions(request, timeout=timeout)
    #
    # @staticmethod
    # def governance(party_id, timeout=30):
    #     request = trd_v2.ObserveGovernanceRequest(party_id)
    #     return api.grpc_stub_trd_data_v2.ObserveGovernance(request, timeout=timeout)
    #
    # @staticmethod
    # def delegations(party_id, node_id, timeout=30):
    #     request = trd_v2.ObserveDelegationsRequest(?????)
    #     return api.grpc_stub_trd_data_v2.ObserveDelegations(request, timeout=timeout)
    #
    # @staticmethod
    # def event_bus(type, market_id, party_id, batch_size, timeout=30):
    #     request = trd_v2.ObserveEventBusRequest(??????)
    #     return api.grpc_stub_trd_data_v2.ObserveEventBus(request, timeout=timeout)

    @staticmethod
    def ledger_movements(timeout=30):
        request = trd_v2.ObserveLedgerMovementsRequest()
        return api.grpc_stub_trd_data_v2.ObserveLedgerMovements(request, timeout=timeout)



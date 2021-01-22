import grpc
import json
import random
import string
import queue
from google.protobuf.json_format import MessageToJson
from google.protobuf.empty_pb2 import Empty
from concurrent.futures import ThreadPoolExecutor
import logging
import sys
import pytest
from pytest_reportportal import RPLogger, RPLogHandler

from proto import (
    governance as gov,
    vega as vega_pb2,
    events_pb2 as events,
    markets_pb2 as markets
)
from proto.api import (
    trading as trd,
    trading_grpc
)

pytest_plugins = 'CoreTesting.modules.orderMod.ordersMod', \
                 'CoreTesting.modules.walletMod.walletsMod', \
                 'CoreTesting.modules.govMod.governMod', \
                 'CoreTesting.modules.marketTrad.marketsTrading', \
                 'CoreTesting.modules.acctsMod.accountsMod', \
                 'CoreTesting.modules.assetsMod.astsMod', \
                 'CoreTesting.modules.gQLRestMod.gqlRestFixtures'

_executor = ThreadPoolExecutor(2)
vt_req = trd.VegaTimeResponse()
max_wait = 40

# def pytest_terminal_summary(terminalreporter, exitstatus, config):
#     terminalreporter.section('Failed tests')
#     failures = [report.nodeid.split('::')[-1]
#                 for report in terminalreporter.stats.get('failed', [])]
#     terminalreporter.write('\n'.join(failures) + '\n')
#
#
# def pytest_unconfigure(config):
#     # ---called after test run, just before exiting---
#     print("Last run: %s" % datetime.now().strftime("%b %d %H:%M"))


ENVS = {
    "devnet": {
        "grpc_node": "n04.d.vega.xyz:3002",
        "gql_node": "https://n04.d.vega.xyz:3004/query",
        "walletserver": "https://wallet.d.vega.xyz",
        "faucetserver": "https://faucet.d.vega.xyz",
        "walletpass": "123"
    },
    "stagnet": {
        "grpc_node": "n03.s.vega.xyz:3002",
        "gql_node": "https://n04.s.vega.xyz:3004/query",
        "walletserver": "https://wallet.s.vega.xyz",
        "faucetserver": "https://faucet.s.vega.xyz",
        "walletpass": "123"
    },
    "local": {
        "grpc_node": "127.0.0.1:3002",
        "rest_url": "http://127.0.0.1:3003",
        "gql_node": "http://127.0.0.1:3004/query",
        "walletserver": "http://127.0.0.1:1789",
        "faucetserver": "http://127.0.0.1:1790",
        "walletpass": "Password1$"
    }
}

ENV = "local"

walletsPubKeys = {}
orders = {}
good_pass = ENVS[ENV]['walletpass']
bad_pass = "Iambad1$"

statusDict = {
    'Invalid': {'Val': vega_pb2.Order.Status.STATUS_INVALID,
                'Name': vega_pb2.Order.Status.Name(
                    vega_pb2.Order.Status.STATUS_INVALID)},
    'Stopped': {'Val': vega_pb2.Order.Status.STATUS_STOPPED,
                'Name': vega_pb2.Order.Status.Name(
                    vega_pb2.Order.Status.STATUS_STOPPED)},
    'Active': {'Val': vega_pb2.Order.Status.STATUS_ACTIVE,
               'Name': vega_pb2.Order.Status.Name(
                   vega_pb2.Order.Status.STATUS_ACTIVE)},
    'Expired': {'Val': vega_pb2.Order.Status.STATUS_EXPIRED,
                'Name': vega_pb2.Order.Status.Name(
                    vega_pb2.Order.Status.STATUS_EXPIRED)},
    'Cancelled': {'Val': vega_pb2.Order.Status.STATUS_CANCELLED,
                  'Name': vega_pb2.Order.Status.Name(
                      vega_pb2.Order.Status.STATUS_CANCELLED)},
    'Filled': {'Val': vega_pb2.Order.Status.STATUS_FILLED,
               'Name': vega_pb2.Order.Status.Name(
                   vega_pb2.Order.Status.STATUS_FILLED)},
    'Rejected': {'Val': vega_pb2.Order.Status.STATUS_REJECTED,
                 'Name': vega_pb2.Order.Status.Name(
                     vega_pb2.Order.Status.STATUS_REJECTED)},
    'PartiallyFilled': {
        'Val': vega_pb2.Order.Status.STATUS_PARTIALLY_FILLED,
        'Name': vega_pb2.Order.Status.Name(
            vega_pb2.Order.Status.STATUS_PARTIALLY_FILLED)},
    'Parked': {'Val': vega_pb2.Order.Status.STATUS_PARKED,
               'Name': vega_pb2.Order.Status.Name(
                   vega_pb2.Order.Status.STATUS_PARKED)},
}

# statusDict = {
#     'Invalid': vega_pb2.Order.Status.Name(
#         vega_pb2.Order.Status.Value('STATUS_INVALID')
#     ),
#     'Active': vega_pb2.Order.Status.Name(
#         vega_pb2.Order.Status.Value('STATUS_ACTIVE')
#     ),
#     'Expired': vega_pb2.Order.Status.Name(
#         vega_pb2.Order.Status.Value('STATUS_EXPIRED')
#     ),
#     'Cancelled': vega_pb2.Order.Status.Name(
#         vega_pb2.Order.Status.Value('STATUS_CANCELLED')
#     ),
#     'Stopped': vega_pb2.Order.Status.Name(
#         vega_pb2.Order.Status.Value('STATUS_STOPPED')
#     ),
#     'Filled': vega_pb2.Order.Status.Name(
#         vega_pb2.Order.Status.Value('STATUS_FILLED')
#     ),
#     'Rejected': vega_pb2.Order.Status.Name(
#         vega_pb2.Order.Status.Value('STATUS_REJECTED')
#     ),
#     'PartiallyFilled': vega_pb2.Order.Status.Name(
#         vega_pb2.Order.Status.Value(
#             'STATUS_PARTIALLY_FILLED')
#     ),
#     'Parked': vega_pb2.Order.Status.Name(
#         vega_pb2.Order.Status.Value('STATUS_PARKED')
#     )
# }

orderTypeDict = {
    'Unspecified': {'Val': vega_pb2.Order.Type.TYPE_UNSPECIFIED,
                    'Name': vega_pb2.Order.Type.Name(
                        vega_pb2.Order.Type.TYPE_UNSPECIFIED
                    )},
    'Limit': {'Val': vega_pb2.Order.Type.TYPE_LIMIT,
              'Name': vega_pb2.Order.Type.Name(
                  vega_pb2.Order.Type.TYPE_LIMIT
              )},
    'Market': {'Val': vega_pb2.Order.Type.TYPE_MARKET,
               'Name': vega_pb2.Order.Type.Name(
                   vega_pb2.Order.Type.TYPE_MARKET
               )},
    'Network': {'Val': vega_pb2.Order.Type.TYPE_NETWORK,
                'Name': vega_pb2.Order.Type.Name(
                    vega_pb2.Order.Type.TYPE_NETWORK
                )},
}

# orderTypeDict = {
#     'Unspecified': vega_pb2.Order.Type.Name(
#         vega_pb2.Order.Status.Value('TYPE_UNSPECIFIED')
#     ),
#     'Limit': vega_pb2.Order.Type.Name(
#         vega_pb2.Order.Status.Value('TYPE_LIMIT')
#     ),
#     'Market': vega_pb2.Order.Type.Name(
#         vega_pb2.Order.Status.Value('TYPE_MARKET')
#     ),
#     'Network': vega_pb2.Order.Type.Name(
#         vega_pb2.Order.Status.Value('TYPE_NETWORK')
#     )
# }

peggOrdRef = {
    'Unspecified': {'Val': vega_pb2.PEGGED_REFERENCE_UNSPECIFIED,
                    'Name': vega_pb2.PeggedReference.Name(
                        vega_pb2.PEGGED_REFERENCE_UNSPECIFIED)},
    'midPrice': {'Val': vega_pb2.PEGGED_REFERENCE_MID,
                 'Name': vega_pb2.PeggedReference.Name(
                     vega_pb2.PEGGED_REFERENCE_MID)},
    'bestBidPrice': {'Val': vega_pb2.PEGGED_REFERENCE_BEST_BID,
                     'Name': vega_pb2.PeggedReference.Name(
                         vega_pb2.PEGGED_REFERENCE_BEST_BID)},
    'bestOfferPrice': {'Val': vega_pb2.PEGGED_REFERENCE_BEST_ASK,
                       'Name': vega_pb2.PeggedReference.Name(
                           vega_pb2.PEGGED_REFERENCE_BEST_ASK)},
}

tifDict = {
    'Unspecified': {'Val': vega_pb2.Order.TimeInForce.TIF_UNSPECIFIED,
                    'Name': vega_pb2.Order.TimeInForce.Name(
                        vega_pb2.Order.TimeInForce.TIF_UNSPECIFIED)},
    'GTC': {'Val': vega_pb2.Order.TimeInForce.TIF_GTC,
            'Name': vega_pb2.Order.TimeInForce.Name(
                vega_pb2.Order.TimeInForce.TIF_GTC)},
    'GTT': {'Val': vega_pb2.Order.TimeInForce.TIF_GTT,
            'Name': vega_pb2.Order.TimeInForce.Name(
                vega_pb2.Order.TimeInForce.TIF_GTT)},
    'IOC': {'Val': vega_pb2.Order.TimeInForce.TIF_IOC,
            'Name': vega_pb2.Order.TimeInForce.Name(
                vega_pb2.Order.TimeInForce.TIF_IOC)},
    'FOK': {'Val': vega_pb2.Order.TimeInForce.TIF_FOK,
            'Name': vega_pb2.Order.TimeInForce.Name(
                vega_pb2.Order.TimeInForce.TIF_FOK)},
    'GFA': {'Val': vega_pb2.Order.TimeInForce.TIF_GFA,
            'Name': vega_pb2.Order.TimeInForce.Name(
                vega_pb2.Order.TimeInForce.TIF_GFA)},
    'GFN': {'Val': vega_pb2.Order.TimeInForce.TIF_GFN,
            'Name': vega_pb2.Order.TimeInForce.Name(
                vega_pb2.Order.TimeInForce.TIF_GFN)},
}

# tifStrD = {
#     'Unspecified': vega_pb2.Order.TimeInForce.Name(0),
#     'GTC': vega_pb2.Order.TimeInForce.Name(1),
#     'GTT': vega_pb2.Order.TimeInForce.Name(2),
#     'IOC': vega_pb2.Order.TimeInForce.Name(3),
#     'FOK': vega_pb2.Order.TimeInForce.Name(4),
#     'GFA': vega_pb2.Order.TimeInForce.Name(5),
#     'GFN': vega_pb2.Order.TimeInForce.Name(6)
# }

sideDict = {
    'Unspecified': {'Val': vega_pb2.Side.SIDE_UNSPECIFIED,
                    'Name': vega_pb2.Side.Name(
                        vega_pb2.Side.SIDE_UNSPECIFIED)},
    'Buy': {'Val': vega_pb2.Side.SIDE_BUY,
            'Name': vega_pb2.Side.Name(
                vega_pb2.Side.SIDE_BUY)},
    'Sell': {'Val': vega_pb2.Side.SIDE_SELL,
             'Name': vega_pb2.Side.Name(
                 vega_pb2.Side.SIDE_SELL)},
}

# sideStrD = {
#     'Unspecified': vega_pb2.Side.Name(0),
#     'Buy': vega_pb2.Side.Name(1),
#     'Sell': vega_pb2.Side.Name(2)
# }

tradeTypeDict = {
    'Unspecified': {'Val': vega_pb2.Trade.Type.TYPE_UNSPECIFIED,
                    'Name': vega_pb2.Trade.Type.Name(
                        vega_pb2.Trade.Type.TYPE_UNSPECIFIED)},
    'Default': {'Val': vega_pb2.Trade.Type.TYPE_DEFAULT,
                'Name': vega_pb2.Trade.Type.Name(
                    vega_pb2.Trade.Type.TYPE_DEFAULT)},
    'CloseOutGood': {
        'Val': vega_pb2.Trade.Type.TYPE_NETWORK_CLOSE_OUT_GOOD,
        'Name': vega_pb2.Trade.Type.Name(
            vega_pb2.Trade.Type.TYPE_NETWORK_CLOSE_OUT_GOOD)},
    'CloseOutBad': {
        'Val': vega_pb2.Trade.Type.TYPE_NETWORK_CLOSE_OUT_BAD,
        'Name': vega_pb2.Trade.Type.Name(
            vega_pb2.Trade.Type.TYPE_NETWORK_CLOSE_OUT_BAD)}
}

# tradeTypeStrD = {
#     'Unspecified': vega_pb2.Trade.Type.Name(0),
#     'Default': vega_pb2.Trade.Type.Name(1),
#     'CloseOutGood': vega_pb2.Trade.Type.Name(2),
#     'CloseOutBad': vega_pb2.Trade.Type.Name(3)
# }

tradingModeDict = {
    'Unspecified': {
        'Val': markets.Market.TradingMode.TRADING_MODE_UNSPECIFIED,
        'Name': markets.Market.TradingMode.Name(
            markets.Market.TradingMode.TRADING_MODE_UNSPECIFIED)},
    'Continuous': {
        'Val': markets.Market.TradingMode.TRADING_MODE_CONTINUOUS,
        'Name': markets.Market.TradingMode.Name(
            markets.Market.TradingMode.TRADING_MODE_CONTINUOUS)},
    'BatchAuction': {
        'Val':
            markets.Market.TradingMode.TRADING_MODE_BATCH_AUCTION,
        'Name': markets.Market.TradingMode.Name(
            markets.Market.TradingMode.TRADING_MODE_BATCH_AUCTION)},
    'OpenAuction': {
        'Val':
            markets.Market.TradingMode.TRADING_MODE_OPENING_AUCTION,
        'Name': markets.Market.TradingMode.Name(
            markets.Market.TradingMode.TRADING_MODE_OPENING_AUCTION)},
    'MonitorAuction':
        {
            'Val': markets.Market.TradingMode.TRADING_MODE_MONITORING_AUCTION,
            'Name': markets.Market.TradingMode.Name(
                markets.Market.TradingMode.TRADING_MODE_MONITORING_AUCTION)}
}

# tradingModeStrD = {
#     'Unspecified': markets.Market.TradingMode.Name(0),
#     'Continuous': markets.Market.TradingMode.Name(1),
#     'BatchAuction': markets.Market.TradingMode.Name(2),
#     'OpenAuction': markets.Market.TradingMode.Name(3),
#     'MonitorAuction': markets.Market.TradingMode.Name(4)
# }

marketStateDict = {
    'Unspecified': {'Val': markets.Market.State.STATE_UNSPECIFIED,
                    'Name': markets.Market.State.Name(
                        markets.Market.State.STATE_UNSPECIFIED)},
    'Proposed': {'Val': markets.Market.State.STATE_PROPOSED,
                 'Name': markets.Market.State.Name(
                     markets.Market.State.STATE_PROPOSED)},
    'Rejected': {'Val': markets.Market.State.STATE_REJECTED,
                 'Name': markets.Market.State.Name(
                     markets.Market.State.STATE_REJECTED)},
    'Pending': {'Val': markets.Market.State.STATE_PENDING,
                'Name': markets.Market.State.Name(
                    markets.Market.State.STATE_PENDING)},
    'Cancelled': {'Val': markets.Market.State.STATE_CANCELLED,
                  'Name': markets.Market.State.Name(
                      markets.Market.State.STATE_CANCELLED)},
    'Active': {'Val': markets.Market.State.STATE_ACTIVE,
               'Name': markets.Market.State.Name(
                   markets.Market.State.STATE_ACTIVE)},
    'Suspended': {'Val': markets.Market.State.STATE_SUSPENDED,
                  'Name': markets.Market.State.Name(
                      markets.Market.State.STATE_SUSPENDED)},
    'Closed': {'Val': markets.Market.State.STATE_CLOSED,
               'Name': markets.Market.State.Name(
                   markets.Market.State.STATE_CLOSED)},
    'Terminated': {'Val': markets.Market.State.STATE_TRADING_TERMINATED,
                   'Name': markets.Market.State.Name(
                       markets.Market.State.STATE_TRADING_TERMINATED)},
    'Settled': {'Val': markets.Market.State.STATE_SETTLED,
                'Name': markets.Market.State.Name(
                    markets.Market.State.STATE_SETTLED)},
}

# marketStateStrD = {
#     'Unspecified': markets.Market.State.Name(0),
#     'Proposed': markets.Market.State.Name(1),
#     'Rejected': markets.Market.State.Name(2),
#     'Pending': markets.Market.State.Name(3),
#     'Cancelled': markets.Market.State.Name(4),
#     'Active': markets.Market.State.Name(5),
#     'Suspended': markets.Market.State.Name(6),
#     'Closed': markets.Market.State.Name(7),
#     'Terminated': markets.Market.State.Name(8),
#     'Settled': markets.Market.State.Name(9)
# }

auctionTriggerDict = {
    'Unspecified': {
        'Val':
            vega_pb2.AUCTION_TRIGGER_UNSPECIFIED,
        'Name': vega_pb2.AuctionTrigger.Name(
            vega_pb2.AUCTION_TRIGGER_UNSPECIFIED)},
    'Batch': {
        'Val': vega_pb2.AUCTION_TRIGGER_BATCH,
        'Name': vega_pb2.AuctionTrigger.Name(
            vega_pb2.AUCTION_TRIGGER_BATCH)},
    'Opening': {
        'Val': vega_pb2.AUCTION_TRIGGER_OPENING,
        'Name': vega_pb2.AuctionTrigger.Name(
            vega_pb2.AUCTION_TRIGGER_OPENING)},
    'Price': {
        'Val': vega_pb2.AUCTION_TRIGGER_PRICE,
        'Name': vega_pb2.AuctionTrigger.Name(
            vega_pb2.AUCTION_TRIGGER_PRICE)},
    'Liquidity': {
        'Val': vega_pb2.AUCTION_TRIGGER_LIQUIDITY,
        'Name': vega_pb2.AuctionTrigger.Name(
            vega_pb2.AUCTION_TRIGGER_LIQUIDITY)},
}

# auctionTriggerStrD = {
#     'Unspecified': vega_pb2.AuctionTrigger.Name(0),
#     'Batch': vega_pb2.AuctionTrigger.Name(1),
#     'Opening': vega_pb2.AuctionTrigger.Name(2),
#     'Price': vega_pb2.AuctionTrigger.Name(3),
#     'Liquidity': vega_pb2.AuctionTrigger.Name(4)
# }

accTypeDict = {
    'Unspecified': {'Val': vega_pb2.AccountType.ACCOUNT_TYPE_UNSPECIFIED,
                    'Name': vega_pb2.AccountType.Name(
                        vega_pb2.AccountType.ACCOUNT_TYPE_UNSPECIFIED)},
    'Insurance': {'Val': vega_pb2.AccountType.ACCOUNT_TYPE_INSURANCE,
                  'Name': vega_pb2.AccountType.Name(
                      vega_pb2.ACCOUNT_TYPE_INSURANCE)},
    'Settlement': {'Val': vega_pb2.AccountType.ACCOUNT_TYPE_SETTLEMENT,
                   'Name': vega_pb2.AccountType.Name(
                       vega_pb2.ACCOUNT_TYPE_SETTLEMENT)},
    'Margin': {'Val': vega_pb2.AccountType.ACCOUNT_TYPE_MARGIN,
               'Name': vega_pb2.AccountType.Name(
                   vega_pb2.ACCOUNT_TYPE_MARGIN)},
    'General': {'Val': vega_pb2.AccountType.ACCOUNT_TYPE_GENERAL,
                'Name': vega_pb2.AccountType.Name(
                    vega_pb2.ACCOUNT_TYPE_GENERAL)},
    'Infra': {'Val': vega_pb2.AccountType.ACCOUNT_TYPE_FEES_INFRASTRUCTURE,
              'Name': vega_pb2.AccountType.Name(
                  vega_pb2.ACCOUNT_TYPE_FEES_INFRASTRUCTURE)},
    'Liquidity': {'Val': vega_pb2.AccountType.ACCOUNT_TYPE_FEES_LIQUIDITY,
                  'Name': vega_pb2.AccountType.Name(
                      vega_pb2.ACCOUNT_TYPE_FEES_LIQUIDITY)},
    'Maker': {'Val': vega_pb2.AccountType.ACCOUNT_TYPE_FEES_MAKER,
              'Name': vega_pb2.AccountType.Name(
                  vega_pb2.ACCOUNT_TYPE_FEES_MAKER)},
}

# accTypeDict = {
#     'Unspecified': vega_pb2.AccountType.Name(0),
#     'Insurance': vega_pb2.AccountType.Name(1),
#     'Settlement': vega_pb2.AccountType.Name(2),
#     'Margin': vega_pb2.AccountType.Name(3),
#     'General': vega_pb2.AccountType.Name(4),
#     'Infra': vega_pb2.AccountType.Name(5),
#     'Liquidity': vega_pb2.AccountType.Name(6),
#     'Maker': vega_pb2.AccountType.Name(7)
# }

txferTypeDict = {
    'Unspecified': {'Val': vega_pb2.TransferType.TRANSFER_TYPE_UNSPECIFIED,
                    'Name': vega_pb2.TransferType.Name(
                        vega_pb2.TRANSFER_TYPE_UNSPECIFIED)},
    'MarginLow': {'Val': vega_pb2.TransferType.TRANSFER_TYPE_MARGIN_LOW,
                  'Name': vega_pb2.TransferType.Name(
                      vega_pb2.TRANSFER_TYPE_MARGIN_LOW)},
    'MarginHigh': {'Val': vega_pb2.TransferType.TRANSFER_TYPE_MARGIN_HIGH,
                   'Name': vega_pb2.TransferType.Name(
                       vega_pb2.TRANSFER_TYPE_MARGIN_HIGH)},
    'PayMakerFee': {'Val': vega_pb2.TransferType.TRANSFER_TYPE_MAKER_FEE_PAY,
                    'Name': vega_pb2.TransferType.Name(
                        vega_pb2.TRANSFER_TYPE_MAKER_FEE_PAY)},
    'RecMakerFee': {
        'Val': vega_pb2.TransferType.TRANSFER_TYPE_MAKER_FEE_RECEIVE,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_MAKER_FEE_RECEIVE)},
    'InfraPayFee': {
        'Val': vega_pb2.TransferType.TRANSFER_TYPE_INFRASTRUCTURE_FEE_PAY,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_INFRASTRUCTURE_FEE_PAY)},
    'InfraDistFee': {
        'Val':
            vega_pb2.TransferType.TRANSFER_TYPE_INFRASTRUCTURE_FEE_DISTRIBUTE,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_INFRASTRUCTURE_FEE_DISTRIBUTE)},
    'LiqPayFee': {
        'Val': vega_pb2.TransferType.TRANSFER_TYPE_LIQUIDITY_FEE_PAY,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_LIQUIDITY_FEE_PAY)},
    'MtMLoss': {
        'Val': vega_pb2.TransferType.TRANSFER_TYPE_MTM_LOSS,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_MTM_LOSS)},
    'MtMWin': {
        'Val': vega_pb2.TransferType.TRANSFER_TYPE_MTM_WIN,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_MTM_WIN)},
    'Confiscated': {
        'Val':
            vega_pb2.TransferType.TRANSFER_TYPE_MARGIN_CONFISCATED,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_MARGIN_CONFISCATED)},
    'Win': {'Val': vega_pb2.TransferType.TRANSFER_TYPE_WIN,
            'Name': vega_pb2.TransferType.Name(
                vega_pb2.TRANSFER_TYPE_WIN)},
    'Loss': {'Val': vega_pb2.TransferType.TRANSFER_TYPE_LOSS,
             'Name': vega_pb2.TransferType.Name(
                 vega_pb2.TRANSFER_TYPE_LOSS)},
    'BondLow': {
        'Val': vega_pb2.TRANSFER_TYPE_BOND_LOW,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_BOND_LOW)},
    'BondHigh': {
        'Val': vega_pb2.TRANSFER_TYPE_BOND_HIGH,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_BOND_HIGH)},
    'BondSlashing': {
        'Val': vega_pb2.TRANSFER_TYPE_BOND_SLASHING,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_BOND_SLASHING)},
}

# txferTypeDict = {
#     'Unspecified': vega_pb2.TransferType.Name(0),
#     'MarginLow': vega_pb2.TransferType.Name(6),
#     'MarginHigh': vega_pb2.TransferType.Name(7),
#     'PayMakerFee': vega_pb2.TransferType.Name(9),
#     'RecMakerFee': vega_pb2.TransferType.Name(10),
#     'InfraPayFee': vega_pb2.TransferType.Name(11),
#     'InfraDistFee': vega_pb2.TransferType.Name(12),
#     'LiqPayFee': vega_pb2.TransferType.Name(13),
#     'MtMLoss': vega_pb2.TransferType.Name(4),
#     'MtMWin': vega_pb2.TransferType.Name(5),
#     'Confiscated': vega_pb2.TransferType.Name(8),
#     'Win': vega_pb2.TransferType.Name(2),
#     'Loss': vega_pb2.TransferType.Name(1)
# }

proposalStateDict = {
    'Unspecified': {
        'Val': gov.Proposal.STATE_UNSPECIFIED,
        'Name':
            gov.Proposal.State.Name(gov.Proposal.STATE_UNSPECIFIED)},

    'Failed': {'Val': gov.Proposal.STATE_FAILED,
               'Name':
                   gov.Proposal.State.Name(gov.Proposal.STATE_FAILED)},
    'Open': {'Val': gov.Proposal.State.STATE_OPEN,
             'Name':
                 gov.Proposal.State.Name(gov.Proposal.STATE_OPEN)},
    'Passed': {'Val': gov.Proposal.State.STATE_PASSED,
               'Name':
                   gov.Proposal.State.Name(gov.Proposal.STATE_PASSED)},
    'Rejected': {'Val': gov.Proposal.State.STATE_REJECTED,
                 'Name':
                     gov.Proposal.State.Name(gov.Proposal.STATE_REJECTED)},
    'Declined': {'Val': gov.Proposal.State.STATE_DECLINED,
                 'Name':
                     gov.Proposal.State.Name(gov.Proposal.STATE_DECLINED)},
    'Enacted': {'Val': gov.Proposal.State.STATE_ENACTED,
                'Name':
                    gov.Proposal.State.Name(gov.Proposal.STATE_ENACTED)},
}

# proposalStateStrD = {
#     'Unspecified': gov.Proposal.State.Name(0),
#     'Failed': gov.Proposal.State.Name(1),
#     'Open': gov.Proposal.State.Name(2),
#     'Passed': gov.Proposal.State.Name(3),
#     'Rejected': gov.Proposal.State.Name(4),
#     'Declined': gov.Proposal.State.Name(5),
#     'Enacted': gov.Proposal.State.Name(6)
# }

proposalVoteDict = {
    'Unspecified': {'Val': gov.Vote.Value.VALUE_UNSPECIFIED,
                    'Name': gov.Vote.Value.Name(
                        gov.Vote.Value.VALUE_UNSPECIFIED)},
    'No': {'Val': gov.Vote.Value.VALUE_NO,
           'Name': gov.Vote.Value.Name(
               gov.Vote.Value.VALUE_NO)},
    'Yes': {'Val': gov.Vote.Value.VALUE_YES,
            'Name': gov.Vote.Value.Name(
                gov.Vote.Value.VALUE_YES)},
    'NO': {'Val': gov.Vote.Value.VALUE_NO,
           'Name': gov.Vote.Value.Name(
               gov.Vote.Value.VALUE_NO)},
    'YES': {'Val': gov.Vote.Value.VALUE_YES,
            'Name': gov.Vote.Value.Name(
                gov.Vote.Value.VALUE_YES)},
}

# proposalVoteStrD = {
#     'UNSPECIFIED': gov.Vote.Value.Name(0),
#     'NO': gov.Vote.Value.Name(1),
#     'YES': gov.Vote.Value.Name(2)
# }

orderErrorDict = {
    'MarginCheckFailed':
        {
            'Val': vega_pb2.OrderError.ORDER_ERROR_MARGIN_CHECK_FAILED,
            'Name': vega_pb2.OrderError.Name(
                vega_pb2.ORDER_ERROR_MARGIN_CHECK_FAILED)},
    'InvalidMarketId':
        {'Val': vega_pb2.OrderError.ORDER_ERROR_INVALID_MARKET_ID,
         'Name': vega_pb2.OrderError.Name(
             vega_pb2.ORDER_ERROR_INVALID_MARKET_ID)},
    'InvalidExpiryDateTime':
        {'Val': vega_pb2.OrderError.ORDER_ERROR_INVALID_EXPIRATION_DATETIME,
         'Name': vega_pb2.OrderError.Name(
             vega_pb2.ORDER_ERROR_INVALID_EXPIRATION_DATETIME)},
    'SelfTrading':
        {'Val': vega_pb2.OrderError.ORDER_ERROR_SELF_TRADING,
         'Name': vega_pb2.OrderError.Name(
             vega_pb2.ORDER_ERROR_SELF_TRADING)},
    'InsufficientFeeFunds':
        {'Val': vega_pb2.OrderError.ORDER_ERROR_INSUFFICIENT_FUNDS_TO_PAY_FEES,
         'Name': vega_pb2.OrderError.Name(
             vega_pb2.ORDER_ERROR_INSUFFICIENT_FUNDS_TO_PAY_FEES)},
    'IncorrectMarketType':
        {'Val': vega_pb2.OrderError.ORDER_ERROR_INCORRECT_MARKET_TYPE,
         'Name': vega_pb2.OrderError.Name(
             vega_pb2.ORDER_ERROR_INCORRECT_MARKET_TYPE)},
    'InvalidTimeInForce':
        {'Val': vega_pb2.OrderError.ORDER_ERROR_INVALID_TIME_IN_FORCE,
         'Name': vega_pb2.OrderError.Name(
             vega_pb2.ORDER_ERROR_INVALID_TIME_IN_FORCE)},
    'GFNDuringAuction':
        {'Val': vega_pb2.OrderError.ORDER_ERROR_GFN_ORDER_DURING_AN_AUCTION,
         'Name': vega_pb2.OrderError.Name(
             vega_pb2.ORDER_ERROR_GFN_ORDER_DURING_AN_AUCTION)},
    'GFADuringContinuous': {
        'Val': vega_pb2.OrderError.
            ORDER_ERROR_GFA_ORDER_DURING_CONTINUOUS_TRADING,
        'Name': vega_pb2.OrderError.Name(
            vega_pb2.ORDER_ERROR_GFA_ORDER_DURING_CONTINUOUS_TRADING)},
    'NoAmendGFAorGFN':
        {'Val': vega_pb2.OrderError.ORDER_ERROR_CANNOT_AMEND_TO_GFA_OR_GFN,
         'Name': vega_pb2.OrderError.Name(
             vega_pb2.ORDER_ERROR_CANNOT_AMEND_TO_GFA_OR_GFN)},
    'IOCDuringAuction':
        {'Val': vega_pb2.OrderError.
            ORDER_ERROR_CANNOT_SEND_IOC_ORDER_DURING_AUCTION,
         'Name': vega_pb2.OrderError.Name(
             vega_pb2.ORDER_ERROR_CANNOT_SEND_IOC_ORDER_DURING_AUCTION)},
    'FOKDuringAuction':
        {'Val': vega_pb2.OrderError.
            ORDER_ERROR_CANNOT_SEND_FOK_ORDER_DURING_AUCTION,
         'Name': vega_pb2.OrderError.Name(
             vega_pb2.ORDER_ERROR_CANNOT_SEND_FOK_ORDER_DURING_AUCTION)},
    'InsufficientAssets':
        {'Val': vega_pb2.OrderError.ORDER_ERROR_INSUFFICIENT_ASSET_BALANCE,
         'Name': vega_pb2.OrderError.Name(
             vega_pb2.ORDER_ERROR_INSUFFICIENT_ASSET_BALANCE)},

}

# orderErrorStrD = {
#     'MarginCheckFailed':
#         vega_pb2.OrderError.Name(14),
#     'InvalidMarketId':
#         vega_pb2.OrderError.Name(1),
#     'InvalidExpiryDateTime':
#         vega_pb2.OrderError.Name(7),
#     'SelfTrading':
#         vega_pb2.OrderError.Name(20),
#     'InsufficientFeeFunds':
#         vega_pb2.OrderError.Name(21),
#     'IncorrectMarketType':
#         vega_pb2.OrderError.Name(22),
#     'InvalidTimeInForce':
#         vega_pb2.OrderError.Name(23),
#     'GFNDuringAuction':
#         vega_pb2.OrderError.Name(24),
#     'GFADuringContinuous':
#         vega_pb2.OrderError.Name(25),
#     'NoAmendGFAorGFN':
#         vega_pb2.OrderError.Name(30),
#     'IOCDuringAuction':
#         vega_pb2.OrderError.Name(32),
#     'FOKDuringAuction':
#         vega_pb2.OrderError.Name(33),
#     'InsufficientAssets':
#         vega_pb2.OrderError.Name(43)
# }

proposalErrDict = {
    'CloseTimeTooSoon':
        {
            'Val': gov.ProposalError.PROPOSAL_ERROR_CLOSE_TIME_TOO_SOON,
            'Name': gov.ProposalError.Name(
                gov.PROPOSAL_ERROR_CLOSE_TIME_TOO_SOON)},
    'CloseTimeTooLate':
        {'Val': gov.ProposalError.PROPOSAL_ERROR_CLOSE_TIME_TOO_LATE,
         'Name': gov.ProposalError.Name(
             gov.PROPOSAL_ERROR_CLOSE_TIME_TOO_LATE)},
    'EnactTimeTooSoon':
        {'Val': gov.ProposalError.PROPOSAL_ERROR_ENACT_TIME_TOO_SOON,
         'Name': gov.ProposalError.Name(
             gov.PROPOSAL_ERROR_ENACT_TIME_TOO_SOON)},
    'EnactTimeTooLate':
        {'Val': gov.ProposalError.PROPOSAL_ERROR_ENACT_TIME_TOO_LATE,
         'Name': gov.ProposalError.Name(
             gov.PROPOSAL_ERROR_CLOSE_TIME_TOO_LATE)},
    'InsufficientTokens':
        {'Val': gov.ProposalError.PROPOSAL_ERROR_INSUFFICIENT_TOKENS,
         'Name': gov.ProposalError.Name(
             gov.PROPOSAL_ERROR_INSUFFICIENT_TOKENS)},
    'InvalidInstrumentSecurity':
        {'Val': gov.ProposalError.PROPOSAL_ERROR_INVALID_INSTRUMENT_SECURITY,
         'Name': gov.ProposalError.Name(
             gov.PROPOSAL_ERROR_INVALID_INSTRUMENT_SECURITY)},
    'NoProduct': {'Val': gov.ProposalError.PROPOSAL_ERROR_NO_PRODUCT,
                  'Name': gov.ProposalError.Name(
                      gov.PROPOSAL_ERROR_NO_PRODUCT)},
    'UnsupportedProduct':
        {'Val': gov.ProposalError.PROPOSAL_ERROR_UNSUPPORTED_PRODUCT,
         'Name': gov.ProposalError.Name(
             gov.PROPOSAL_ERROR_UNSUPPORTED_PRODUCT)},
    'InvalidFutureTimestamp':
        {'Val': gov.ProposalError.
            PROPOSAL_ERROR_INVALID_FUTURE_PRODUCT_TIMESTAMP,
         'Name': gov.ProposalError.Name(
             gov.PROPOSAL_ERROR_INVALID_FUTURE_PRODUCT_TIMESTAMP)},
    'MaturityPassed':
        {'Val': gov.ProposalError.PROPOSAL_ERROR_PRODUCT_MATURITY_IS_PASSED,
         'Name': gov.ProposalError.Name(
             gov.PROPOSAL_ERROR_PRODUCT_MATURITY_IS_PASSED)},
    'NoTradingMode':
        {'Val': gov.ProposalError.PROPOSAL_ERROR_NO_TRADING_MODE,
         'Name': gov.ProposalError.Name(
             gov.PROPOSAL_ERROR_NO_TRADING_MODE)},
    'NonSupportedTradingMode':
        {'Val': gov.ProposalError.PROPOSAL_ERROR_UNSUPPORTED_TRADING_MODE,
         'Name': gov.ProposalError.Name(
             gov.PROPOSAL_ERROR_UNSUPPORTED_TRADING_MODE)},
    'NodeValidationFail':
        {'Val': gov.ProposalError.PROPOSAL_ERROR_NODE_VALIDATION_FAILED,
         'Name': gov.ProposalError.Name(
             gov.PROPOSAL_ERROR_NODE_VALIDATION_FAILED)},
    'MissingBuiltinAsset':
        {'Val': gov.ProposalError.PROPOSAL_ERROR_MISSING_BUILTIN_ASSET_FIELD,
         'Name': gov.ProposalError.Name(
             gov.PROPOSAL_ERROR_MISSING_BUILTIN_ASSET_FIELD)},
    'MissingERC20Address':
        {
        'Val':
        gov.ProposalError.PROPOSAL_ERROR_MISSING_ERC20_CONTRACT_ADDRESS,
        'Name':
        gov.ProposalError.Name(
                    gov.PROPOSAL_ERROR_MISSING_ERC20_CONTRACT_ADDRESS)},
    'InvalidAsset':
        {'Val': gov.ProposalError.PROPOSAL_ERROR_INVALID_ASSET,
         'Name': gov.ProposalError.Name(
             gov.PROPOSAL_ERROR_INVALID_ASSET)},
    'IncompatibleTimestamps':
        {'Val': gov.ProposalError.PROPOSAL_ERROR_INCOMPATIBLE_TIMESTAMPS,
         'Name': gov.ProposalError.Name(
             gov.PROPOSAL_ERROR_COULD_NOT_INSTANTIATE_MARKET)},
}

# proposalErrDictStr = {
#     'CloseTimeTooSoon':
#         gov.ProposalError.Name(1),
#     'CloseTimeTooLate':
#         gov.ProposalError.Name(2),
#     'EnactTimeTooSoon':
#         gov.ProposalError.Name(3),
#     'EnactTimeTooLate':
#         gov.ProposalError.Name(5),
#     'InsufficientTokens':
#         gov.ProposalError.Name(5),
#     'InvalidInstrumentSecurity':
#         gov.ProposalError.Name(6),
#     'NoProduct': gov.ProposalError.Name(7),
#     'UnsupportedProduct':
#         gov.ProposalError.Name(8),
#     'InvalidFutureTimestamp':
#         gov.ProposalError.Name(9),
#     'MaturityPassed':
#         gov.ProposalError.Name(10),
#     'NoTradingMode': gov.ProposalError.Name(11),
#     'NonSupportedTradingMode': gov.ProposalError.Name(12),
#     'NodeValidationFail': gov.ProposalError.Name(13),
#     'MissingBuiltinAsset': gov.ProposalError.Name(14),
#     'MissingERC20Address': gov.ProposalError.Name(15),
#     'InvalidAsset':
#         gov.ProposalError.Name(16),
#     'IncompatibleTimestamps': gov.ProposalError.Name(17)
# }

busEventTypeDict = {
    'Unspecified': {
        'Val': events.BusEventType.BUS_EVENT_TYPE_UNSPECIFIED,
        'Name': events.BusEventType.Name(
            events.BUS_EVENT_TYPE_UNSPECIFIED
        )},
    'All': {'Val': events.BusEventType.BUS_EVENT_TYPE_ALL,
            'Name': events.BusEventType.Name(
                events.BUS_EVENT_TYPE_ALL
            )},
    'Auction': {'Val': events.BusEventType.BUS_EVENT_TYPE_AUCTION,
                'Name': events.BusEventType.Name(
                    events.BUS_EVENT_TYPE_AUCTION
                )},
    'MarketCreated': {
        'Val': events.BusEventType.BUS_EVENT_TYPE_MARKET_CREATED,
        'Name': events.BusEventType.Name(
            events.BUS_EVENT_TYPE_MARKET_CREATED
        )},
    'MarketUpdated': {
        'Val': events.BusEventType.BUS_EVENT_TYPE_MARKET_UPDATED,
        'Name': events.BusEventType.Name(
            events.BUS_EVENT_TYPE_MARKET_UPDATED
        )},
    'MarketData': {'Val': events.BusEventType.BUS_EVENT_TYPE_MARKET_DATA,
                   'Name': events.BusEventType.Name(
                       events.BUS_EVENT_TYPE_MARKET_DATA
                   )},
    'Trade': {'Val': events.BusEventType.BUS_EVENT_TYPE_TRADE,
              'Name': events.BusEventType.Name(
                  events.BUS_EVENT_TYPE_TRADE
              )},
}


@pytest.fixture(scope="module")
def rp_logger(request):
    logger = logging.getLogger(__name__)
    logger.setLevel(logging.DEBUG)
    # Create handler for Report Portal if the service has been
    # configured and started.
    if hasattr(request.node.config, 'py_test_service'):
        # Import Report Portal logger and handler to the test module.
        logging.setLoggerClass(RPLogger)
        rp_handler = RPLogHandler(request.node.config.py_test_service)
        # Add additional handlers if it is necessary
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.INFO)
        logger.addHandler(console_handler)
    else:
        rp_handler = logging.StreamHandler(sys.stdout)
    # Set INFO level for Report Portal handler.
    rp_handler.setLevel(logging.INFO)
    return logger


@pytest.fixture(scope='module')
def grpc_channel():
    channel = grpc.insecure_channel(ENVS[ENV]["grpc_node"])
    try:
        grpc.channel_ready_future(channel).result(timeout=10)
    except grpc.FutureTimeoutError:
        sys.exit('Error connecting to server')
    yield channel


@pytest.fixture(scope='module')
def grpc_stub_trd_data(grpc_channel):
    return trading_grpc.trading_dataStub(grpc_channel)


@pytest.fixture(scope='module')
def grpc_stub_trd(grpc_channel):
    return trading_grpc.tradingStub(grpc_channel)


@pytest.fixture(scope='module')
def param_req(request):
    return request.param


@pytest.fixture
def order_param(request):
    return request.param


def stringRand(size):
    return ''.join(random.SystemRandom().choice(
        string.ascii_uppercase + string.digits)
                   for _ in range(size))


@pytest.fixture(scope='module')
def AddSecsToVegaTime(grpc_stub_trd_data):
    def _AddSecsToVegaTime(secs):
        return int(
            grpc_stub_trd_data.GetVegaTime(
                vt_req).timestamp) + int(secs) \
               * 1000000000

    return _AddSecsToVegaTime


@pytest.fixture(scope='module')
def AddSubVegaTime(grpc_stub_trd_data):
    def _AddSubNanoSeconds(secs):
        if secs > 0:
            return int(
                grpc_stub_trd_data.GetVegaTime(
                    Empty()).timestamp) + int(secs) \
                   * 1000000000
        elif secs < 0:
            newTime = int(
                grpc_stub_trd_data.GetVegaTime(
                    Empty()).timestamp) - abs(int(secs)) \
                      * 1000000000
            # print(newTime)
            return newTime
        else:
            return None

    return _AddSubNanoSeconds


@pytest.fixture(scope='module')
def Get_Party_OpenVolume(grpc_stub_trd_data):
    def _Get_Party_OpenVolume(trader):
        request = trd.PositionsByPartyRequest(
            partyID=walletsPubKeys[trader])
        response = grpc_stub_trd_data.PositionsByParty(request)
        jsons = json.loads(MessageToJson(response,
                                         including_default_value_fields=True))
        print(jsons)
        return abs(int(jsons['positions'][0]['openVolume']))

    return _Get_Party_OpenVolume


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd.ObservePartyProposalsRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyProposals(
        pprop_sub_req, timeout=300)


def mdata_sub(marketId, grpc_stub_trd_data):
    mdata_sub_req = trd.MarketsDataSubscribeRequest(
        marketID=marketId)
    return grpc_stub_trd_data.MarketsDataSubscribe(
        mdata_sub_req, timeout=300)


def acct_sub(market, pubKey, asset, accttype, grpc_stub_trd_data):
    accounts_sub_req = trd.AccountsSubscribeRequest(
        marketID=market, partyID=pubKey, asset=asset)
    accounts_sub_req.type = accTypeDict.get(accttype)['Val']
    return grpc_stub_trd_data.AccountsSubscribe(
        accounts_sub_req, timeout=20)


def marginlevs_sub(market, pubKey, grpc_stub_trd_data):
    margins_sub_req = trd.MarginLevelsSubscribeRequest(
        marketID=market, partyID=pubKey)

    return grpc_stub_trd_data.MarginLevelsSubscribe(
        margins_sub_req, timeout=15)


def acc_sub(market, pubKey, asset, accttype, grpc_stub_trd_data):
    accounts_sub_req = trd.AccountsSubscribeRequest(
        marketID=market, partyID=pubKey, asset=asset)
    accounts_sub_req.type = accTypeDict.get(accttype)['Val']
    return grpc_stub_trd_data.AccountsSubscribe(
        accounts_sub_req, timeout=40)


def trades_subscribe_req(marketId, pubKey, grpc_stub_trd_data):
    trd_sub_req = trd.TradesSubscribeRequest(
        marketID=marketId, partyID=pubKey)
    return grpc_stub_trd_data.TradesSubscribe(
        trd_sub_req, timeout=40)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyVotes(
        votes_sub_req, timeout=10)


def party_positions_sub(pubKey, grpc_stub_trd_data):
    ppos_req = trd.PositionsSubscribeRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.PositionsSubscribe(
        ppos_req, timeout=10)


def mdepth_sub(marketId, grpc_stub_trd_data):
    mdepth_sub_req = trd.MarketDepthSubscribeRequest(
        marketID=marketId)
    return grpc_stub_trd_data.MarketDepthSubscribe(
        mdepth_sub_req, timeout=5)


@pytest.mark.asyncio
async def events_bus_sub(grpc_stub_trd_data, evts,
                         marketId=None, trader=None,
                         bsize=0, tmout=60):
    send_queue = queue.SimpleQueue()
    try:
        stream = grpc_stub_trd_data.ObserveEventBus(iter(send_queue.get, None),
                                                    timeout=tmout)
    except Exception as e:
        print(str(e))
        assert False, "Unable to start event bus stream"
    if trader is not None and marketId is not None:
        req = trd.ObserveEventsRequest(type=evts,
                                       marketID=marketId,
                                       partyID=walletsPubKeys[trader],
                                       batchSize=bsize)
    elif marketId is not None and trader is None:
        req = trd.ObserveEventsRequest(type=evts,
                                       marketID=marketId,
                                       batchSize=bsize)
    elif trader is not None and marketId is None:
        req = trd.ObserveEventsRequest(type=evts,
                                       partyID=walletsPubKeys[trader],
                                       batchSize=bsize)
    else:
        req = trd.ObserveEventsRequest(type=evts,
                                       batchSize=bsize)
    send_queue.put_nowait(req)
    return stream


def transfers_subscribe_req(grpc_stub_trd_data):
    return grpc_stub_trd_data.TransferResponsesSubscribe(
        Empty(), timeout=90)

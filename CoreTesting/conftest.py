import multiprocessing
import subprocess
from concurrent.futures import ProcessPoolExecutor
import uuid

import grpc
import json
import random
import string
import queue
from google.protobuf.json_format import MessageToJson
from google.protobuf.empty_pb2 import Empty
from concurrent.futures import ThreadPoolExecutor
import sys
import pytest
import time
import asyncio
from web3 import Web3
import os
import logging
import vegaapiclient as vac
from vegaapiclient.generated.vega import (
    governance as gov,
    vega as vega_pb2,
    markets_pb2 as markets,
)
import vegaapiclient.generated.vega.events.v1 as events
import vegaapiclient.generated.vega.oracles.v1 as oracles
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd, trading_data_grpc
from vegaapiclient.generated.vega.api.v1 import core as trd_svc, core_grpc as trading_grpc
from settings import ROOT_DIR
from types import SimpleNamespace
LOGGER = logging.getLogger(__name__)


use_cache_toggle = os.getenv("use_cache", None) == 'True'

env = os.getenv("SYSTEM_TESTS_ENV", "custom")
port_base = int(os.getenv("SYSTEM_TESTS_PORTBASE", 1000))
non_validators = int(os.getenv("NON_VALIDATOR_NODE_COUNT", 1))
validators = int(os.getenv("VALIDATOR_NODE_COUNT", 2))
print('SYSTEM_TESTS_PORTBASE: %s' % port_base)
print('NON_VALIDATOR_NODE_COUNT: %s' % non_validators)
print('VALIDATOR_NODE_COUNT: %s' % validators)

assert port_base > 0 and non_validators > 0 and validators > 0
env = "custom"
envs = {}
envs["custom"] = {
    "data_grpc_node": f"127.0.0.1:{port_base + 100 + validators * 10 + 7}",
    "data_gql_node": f"http://127.0.0.1:{port_base + 100 + validators * 10 + 8}/query",
    "data_rest_url": f"http://127.0.0.1:{port_base + 100 + validators * 10 + 9}",
    "core_grpc_node": f"127.0.0.1:{port_base + 2}",
    "core_rest_url": f"http://127.0.0.1:{port_base + 3}",
    "core_gql_node": f"http://127.0.0.1:{port_base + 4}/query",
    "walletserver": f"http://127.0.0.1:{port_base + 789}",
    "faucetserver": f"http://127.0.0.1:{port_base + 790}",
    "ganache_url": f"http://127.0.0.1:{port_base + 545}",
    "smart_contracts": f"http://127.0.0.1:{port_base + 80}",
    "walletpass": "f4uc3tw4ll3t-v3g4-p4ssphr4e3",
}

pytest_plugins = (
    "CoreTesting.modules.orderMod.ordersMod",
    "CoreTesting.modules.walletMod.walletsMod",
    "CoreTesting.modules.govMod.governMod",
    "CoreTesting.modules.marketTrad.marketsTrading",
    "CoreTesting.modules.acctsMod.accountsMod",
    "CoreTesting.modules.assetsMod.astsMod",
    "CoreTesting.modules.gQLRestMod.gqlRestFixtures",
    "CoreTesting.modules.smartContractsMod.stakingMod",
    "CoreTesting.modules.apiMod.apiMod",
)

_executor = ThreadPoolExecutor(20)
max_wait = 10
max_prop_retry = 3
max_vote_retry = 3
max_ord_retry = 3
max_mint_retry = 20
good_pass = envs[env]["walletpass"]
bad_pass = "Iambad1$"

import pytest


@pytest.fixture(scope='module')
def context():
    return {}


def setup_module(module):
    LOGGER.info("\n%s" % (module.__name__))


@pytest.fixture(scope="module")
def fix_worker_id(request):
    if hasattr(request.config, 'slaveinput'):
        LOGGER.info('thread=%s' % request.config.slaveinput['slaveid'])
        return int(request.config.slaveinput['slaveid'][2:])
    else:
        return 0


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


def stringRand(size):
    return uuid.uuid4().hex.upper()[0:size]


@pytest.mark.asyncio
@pytest.fixture(scope="module", autouse=True)
async def setUp(NewAsset,
                fix_web3_instance,
                wallet_create_auth,
                fix_all_eth_accounts,
                issueToken,
                approveTransaction,
                stakeAssetToStakingBridge,
                stakingBridgeBalance,
                grpc_stub_trd_data,
                DepositAsset,
                NewMarket,
                CheckMarketData,
                fix_worker_id,
                UpdateNetworkParam,
                CheckNetworkParam,
                EndOpenAuction,
                EndAuction,
                request,
                GetMarketData,
                pause_until_new_epoch,
                getEpochData,
                context,
                event_loop,
                GetPartyAccountBal,
                GetNetworkParams):

    sh_cache = request.config.cache.get("stakeholder_data", None)

    if not use_cache_toggle or sh_cache == None:

        walletsPubKeys = {}
        stake_holders = []
        stake_holder_keys = {}
        main_eth_account = fix_all_eth_accounts[0]
        test_eth_account = fix_all_eth_accounts[fix_worker_id]
        no_of_stakeholders = 3
        LOGGER.info("%" * 70)
        LOGGER.info('\n**Setup VEGA Staked Accounts**')
        LOGGER.info("%" * 70)

        params = GetNetworkParams()
        nps = params["networkParameters"]
        spam_protection_proposal_min_tokens = \
            [x["value"] for x in nps if
             x["key"] == "spam.protection.proposal.min.tokens"][0]
        context["spam_protection_proposal_min_tokens"] = spam_protection_proposal_min_tokens

        for tr in range(no_of_stakeholders):
            stake_holder = stringRand(10)
            pubKey = wallet_create_auth(stake_holder, good_pass)
            stake_holders.append(stake_holder)
            stake_holder_keys[stake_holder] = pubKey
            walletsPubKeys[stake_holder] = pubKey

        context["stake_holders"] = stake_holders
        context["stake_holder_keys"] = stake_holder_keys
        context["walletsPubKeys"] = walletsPubKeys
        context["no_of_stakeholders"] = no_of_stakeholders

        # CheckNetworkParam('validators.epoch.length', '5s')

        for tr in range(no_of_stakeholders):

            stake_holder = context["stake_holders"][tr]
            web3_instances = {
                'token': fix_web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
                'bridge': fix_web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
            }

            tokens_to_mint = int(spam_protection_proposal_min_tokens)

            LOGGER.info('%s Issue VEGA to main eth account' % tr)
            await issueToken(tokens_to_mint, web3_instances['token'][0], test_eth_account, main_eth_account)

            LOGGER.info('%s Approve transfer of VEGA to staking bridge' % tr)
            receipt = await approveTransaction(web3_instances['token'][0],
                                               web3_instances['bridge'][1],
                                               tokens_to_mint, test_eth_account)
            assert receipt.status == 1

            bridge_instance = web3_instances['bridge'][0]
            pubKey = walletsPubKeys[stake_holder]

            stake_receipt = stakeAssetToStakingBridge(bridge_instance,
                                                            tokens_to_mint,
                                                            pubKey,
                                                            test_eth_account)
            assert stake_receipt.status == 1

            LOGGER.info('%s Check VEGA balance on staking bridge' % tr)
            new_balance = stakingBridgeBalance(web3_instances['bridge'][0], test_eth_account,
                                                     vega_pub_key=walletsPubKeys[stake_holder])
            assert new_balance == tokens_to_mint, "Staking asset VEGA failure"
            req = trd.PartyStakeRequest(party=walletsPubKeys[stake_holder])

            LOGGER.info('%s Check VEGA staked balance party=%s' % (tr, walletsPubKeys[stake_holder]))
            c = 0
            LOGGER.info("Waiting for linkings STATUS_ACCEPTED")
            while True:
                response = grpc_stub_trd_data.PartyStake(req)
                LOGGER.debug("stake linkings %s" % response.stake_linkings)
                if int(response.current_stake_available) > 0 and len(response.stake_linkings) >= 1 and \
                        response.stake_linkings[0].status == events.events.StakeLinking.STATUS_ACCEPTED:
                    break
                time.sleep(1)
                c += 1
                if c == 40:
                    sys.exit('Unable to confirm party stake for %s' % walletsPubKeys[stake_holder])

            request.config.cache.set("stakeholder_data", [context["stake_holders"], context["stake_holder_keys"]])

    else:

        LOGGER.info("**Loading stakeholder_data from cache**")

        sh_cache = request.config.cache.get("stakeholder_data", None)
        walletsPubKeys = {}
        LOGGER.info("Found cached stakeholders %s" % sh_cache[0])
        stake_holders = sh_cache[0]
        stake_holder_keys = sh_cache[1]

        for sh in range(len(stake_holders)):
            walletsPubKeys[stake_holders[sh]] = stake_holder_keys[stake_holders[sh]]

    context["walletsPubKeys"] = walletsPubKeys
    context["governanceAsset"] = 'VEGA'
    LOGGER.info("Stakeholders now have VEGA token balances")
    context["stake_holders"] = stake_holders
    LOGGER.debug("stakeholders %s keys %s" % (stake_holders, walletsPubKeys))

    pause_until_new_epoch()

    # Setup traders/markets/assets for all tests

    tr_cache = request.config.cache.get("trader_data", None)

    if tr_cache is None or not use_cache_toggle:

        traders = []
        tradersDict = {}
        for n in range(10):
            trader = stringRand(10)
            traders.append(trader)
            pubKey = wallet_create_auth(trader, good_pass)
            tradersDict[trader] = pubKey
            walletsPubKeys[trader] = pubKey

        context["walletsPubKeys"] = walletsPubKeys
        context["traders"] = traders
        context["tradersDict"] = tradersDict

        LOGGER.info('**Enacting Asset using VEGA staked wallets**')
        context["AssetID_Enacted"] = await NewAsset(context["stake_holders"][0], context["stake_holders"][1])
        assert context["AssetID_Enacted"]  is not None

        LOGGER.info('Decline Asset using VEGA staked wallets')
        # time.sleep(5)
        context["AssetID_Declined"] = await NewAsset(context["stake_holders"][0], context["stake_holders"][1],
                                                     voteVal="N",
                                                     state="Declined")
        LOGGER.info('Declined Asset %s' % context["AssetID_Declined"])

        LOGGER.info('Passed Asset using VEGA staked wallets')
        # time.sleep(5)
        context["AssetID_Passed"] = await NewAsset(context["stake_holders"][0], context["stake_holders"][1],
                                                   enactTimeOffset=35000, voteVal="Y", state="Passed")
        assert context["AssetID_Passed"]  is not None

        LOGGER.info('Open Asset using VEGA staked wallets')
        # time.sleep(5)
        context["AssetID_Open"] = await NewAsset(context["stake_holders"][0], context["stake_holders"][1],
                                                 closeTimeOffset=35000, enactTimeOffset=36000, voteVal="Y",
                                                 state="Open")
        assert context["AssetID_Open"]  is not None

        request.config.cache.set("asset_data", {"enacted": context["AssetID_Enacted"],
                                                "declined": context["AssetID_Declined"],
                                                "passed": context["AssetID_Passed"],
                                                "open": context["AssetID_Open"]})
        # request.config.cache.set("asset_data", {"enacted": context["AssetID_Enacted"]})

        LOGGER.info('**Deposit Asset balances for all know traders**')

        for t in walletsPubKeys:
            await DepositAsset(partyId=t, pubKey=walletsPubKeys[t], assetId=context["AssetID_Enacted"], amount=100000000)

        LOGGER.info('Deposited Asset balances %s' % walletsPubKeys)
        # time.sleep(10) # have to wait due to datanode not updated from core / bug raised

        bal0 = GetPartyAccountBal(context["stake_holders"][0], "General", context["AssetID_Enacted"])
        bal1 = GetPartyAccountBal(context["stake_holders"][1], "General", context["AssetID_Enacted"])
        LOGGER.info("Stake_holder asset balances %s %s" % (bal0, bal1))

        liqProvDict = dict()
        liqProvDict["provider"] = context["stake_holders"][0]
        liqProvDict["commitment"] = 390500
        liqProvDict["fee"] = "0.3"
        liqProvDict["bshape"] = [
            [2, "bestBidPrice", -1],
        ]
        liqProvDict["shape"] = [
            [13, "bestOfferPrice", 1],
        ]

        LOGGER.info('**Enact Market using stakeholders**')
        context["MarketID_Enacted"] = await NewMarket(proposer=context["stake_holders"][0],
                                                      voter=context["stake_holders"][1],
                                                      assetId=context["AssetID_Enacted"], liqProv=liqProvDict)
        assert context["MarketID_Enacted"] is not None
        LOGGER.info('Enacted Market %s' % context["MarketID_Enacted"])

        await DepositAsset(partyId=context["traders"][0], pubKey=walletsPubKeys[context["traders"][0]], assetId=context["AssetID_Enacted"], amount=100000000)
        await DepositAsset(partyId=context["traders"][1], pubKey=walletsPubKeys[context["traders"][1]], assetId=context["AssetID_Enacted"], amount=100000000)

        LOGGER.info('EndOpenAuction')
        EndOpenAuction(context["MarketID_Enacted"], traders, openBook=True)
        LOGGER.info('EndAuction')
        EndAuction(context["MarketID_Enacted"], traders, bestBid=50000, bestAsk=100100)

        market_status = ''
        count = 0
        while market_status != 'TRADING_MODE_CONTINUOUS' and count < 50:
            market_status = GetMarketData(marketId=context["MarketID_Enacted"], marketData='marketTradMode')
            LOGGER.info("Market is now %s" % market_status)
            time.sleep(1)
            count += 1
        marketData = GetMarketData(marketId=context["MarketID_Enacted"])
        LOGGER.info(f"Market Data {marketData}")
        assert marketData['marketTradingMode'] == 'TRADING_MODE_CONTINUOUS'

        LOGGER.info('Check Market has been created and is continuous')
        request.config.cache.set("trader_data", {"traders_keys": walletsPubKeys,
                                                 "tradersDict": tradersDict})
        request.config.cache.set("market_data", {"enacted": context["MarketID_Enacted"]})

    else:
        LOGGER.info("**Loading Traders ,Wallet Keys, Asset and Markets from cache**")
        context["walletsPubKeys"] = tr_cache["traders_keys"]
        context["traders"] = list(tr_cache["traders_keys"].keys())
        context["tradersDict"] = list(tr_cache["tradersDict"].keys())

        try:
            context["AssetID_Enacted"] = request.config.cache.get("asset_data", None)["enacted"]
            req = trd.AssetByIDRequest(id=context["AssetID_Enacted"])
            resp = grpc_stub_trd_data.AssetByID(req)
        except grpc.RpcError as err:
            raise Exception(f"Cached Asset Data missing in network {err.args[0].details}- may need to clear cache?")


        # context["AssetID_Passed"] = request.config.cache.get("asset_data", None)["passed"]
        # context["AssetID_Declined"] = request.config.cache.get("asset_data", None)["declined"]
        # context["AssetID_Open"] = request.config.cache.get("asset_data", None)["open"]
        context["MarketID_Enacted"] = request.config.cache.get("market_data", None)["enacted"]

        LOGGER.info('**Topping up Asset balances for all know traders**')
        await DepositAsset(tDict=walletsPubKeys, assetId=context["AssetID_Enacted"], amount=100000000)
        LOGGER.info('Topped up Asset balances %s' % context["AssetID_Enacted"], )


    LOGGER.info('**TEST STARTUP COMPLETE**')
    yield
    LOGGER.info("teardown")


statusDict = {
    "Unspecified": {
        "Val": vega_pb2.Order.Status.STATUS_UNSPECIFIED,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_UNSPECIFIED),
    },
    "Stopped": {
        "Val": vega_pb2.Order.Status.STATUS_STOPPED,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_STOPPED),
    },
    "Active": {
        "Val": vega_pb2.Order.Status.STATUS_ACTIVE,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_ACTIVE),
    },
    "Expired": {
        "Val": vega_pb2.Order.Status.STATUS_EXPIRED,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_EXPIRED),
    },
    "Cancelled": {
        "Val": vega_pb2.Order.Status.STATUS_CANCELLED,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_CANCELLED),
    },
    "Filled": {
        "Val": vega_pb2.Order.Status.STATUS_FILLED,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_FILLED),
    },
    "Rejected": {
        "Val": vega_pb2.Order.Status.STATUS_REJECTED,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_REJECTED),
    },
    "PartiallyFilled": {
        "Val": vega_pb2.Order.Status.STATUS_PARTIALLY_FILLED,
        "Name": vega_pb2.Order.Status.Name(
            vega_pb2.Order.Status.STATUS_PARTIALLY_FILLED
        ),
    },
    "Parked": {
        "Val": vega_pb2.Order.Status.STATUS_PARKED,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_PARKED),
    },
}

orderTypeDict = {
    "Unspecified": {
        "Val": vega_pb2.Order.Type.TYPE_UNSPECIFIED,
        "Name": vega_pb2.Order.Type.Name(vega_pb2.Order.Type.TYPE_UNSPECIFIED),
    },
    "Limit": {
        "Val": vega_pb2.Order.Type.TYPE_LIMIT,
        "Name": vega_pb2.Order.Type.Name(vega_pb2.Order.Type.TYPE_LIMIT),
    },
    "Market": {
        "Val": vega_pb2.Order.Type.TYPE_MARKET,
        "Name": vega_pb2.Order.Type.Name(vega_pb2.Order.Type.TYPE_MARKET),
    },
    "Network": {
        "Val": vega_pb2.Order.Type.TYPE_NETWORK,
        "Name": vega_pb2.Order.Type.Name(vega_pb2.Order.Type.TYPE_NETWORK),
    },
}

peggOrdRef = {
    "Unspecified": {
        "Val": vega_pb2.PEGGED_REFERENCE_UNSPECIFIED,
        "Name": vega_pb2.PeggedReference.Name(vega_pb2.PEGGED_REFERENCE_UNSPECIFIED),
    },
    "midPrice": {
        "Val": vega_pb2.PEGGED_REFERENCE_MID,
        "Name": vega_pb2.PeggedReference.Name(vega_pb2.PEGGED_REFERENCE_MID),
    },
    "bestBidPrice": {
        "Val": vega_pb2.PEGGED_REFERENCE_BEST_BID,
        "Name": vega_pb2.PeggedReference.Name(vega_pb2.PEGGED_REFERENCE_BEST_BID),
    },
    "bestOfferPrice": {
        "Val": vega_pb2.PEGGED_REFERENCE_BEST_ASK,
        "Name": vega_pb2.PeggedReference.Name(vega_pb2.PEGGED_REFERENCE_BEST_ASK),
    },
}

tifDict = {
    "Unspecified": {
        "Val": vega_pb2.Order.TimeInForce.TIME_IN_FORCE_UNSPECIFIED,
        "Name": vega_pb2.Order.TimeInForce.Name(
            vega_pb2.Order.TimeInForce.TIME_IN_FORCE_UNSPECIFIED
        ),
    },
    "GTC": {
        "Val": vega_pb2.Order.TimeInForce.TIME_IN_FORCE_GTC,
        "Name": vega_pb2.Order.TimeInForce.Name(
            vega_pb2.Order.TimeInForce.TIME_IN_FORCE_GTC
        ),
    },
    "GTT": {
        "Val": vega_pb2.Order.TimeInForce.TIME_IN_FORCE_GTT,
        "Name": vega_pb2.Order.TimeInForce.Name(
            vega_pb2.Order.TimeInForce.TIME_IN_FORCE_GTT
        ),
    },
    "IOC": {
        "Val": vega_pb2.Order.TimeInForce.TIME_IN_FORCE_IOC,
        "Name": vega_pb2.Order.TimeInForce.Name(
            vega_pb2.Order.TimeInForce.TIME_IN_FORCE_IOC
        ),
    },
    "FOK": {
        "Val": vega_pb2.Order.TimeInForce.TIME_IN_FORCE_FOK,
        "Name": vega_pb2.Order.TimeInForce.Name(
            vega_pb2.Order.TimeInForce.TIME_IN_FORCE_FOK
        ),
    },
    "GFA": {
        "Val": vega_pb2.Order.TimeInForce.TIME_IN_FORCE_GFA,
        "Name": vega_pb2.Order.TimeInForce.Name(
            vega_pb2.Order.TimeInForce.TIME_IN_FORCE_GFA
        ),
    },
    "GFN": {
        "Val": vega_pb2.Order.TimeInForce.TIME_IN_FORCE_GFN,
        "Name": vega_pb2.Order.TimeInForce.Name(
            vega_pb2.Order.TimeInForce.TIME_IN_FORCE_GFN
        ),
    },
}

sideDict = {
    "Unspecified": {
        "Val": vega_pb2.Side.SIDE_UNSPECIFIED,
        "Name": vega_pb2.Side.Name(vega_pb2.Side.SIDE_UNSPECIFIED),
    },
    "Buy": {
        "Val": vega_pb2.Side.SIDE_BUY,
        "Name": vega_pb2.Side.Name(vega_pb2.Side.SIDE_BUY),
    },
    "Sell": {
        "Val": vega_pb2.Side.SIDE_SELL,
        "Name": vega_pb2.Side.Name(vega_pb2.Side.SIDE_SELL),
    },
}

tradeTypeDict = {
    "Unspecified": {
        "Val": vega_pb2.Trade.Type.TYPE_UNSPECIFIED,
        "Name": vega_pb2.Trade.Type.Name(vega_pb2.Trade.Type.TYPE_UNSPECIFIED),
    },
    "Default": {
        "Val": vega_pb2.Trade.Type.TYPE_DEFAULT,
        "Name": vega_pb2.Trade.Type.Name(vega_pb2.Trade.Type.TYPE_DEFAULT),
    },
    "CloseOutGood": {
        "Val": vega_pb2.Trade.Type.TYPE_NETWORK_CLOSE_OUT_GOOD,
        "Name": vega_pb2.Trade.Type.Name(
            vega_pb2.Trade.Type.TYPE_NETWORK_CLOSE_OUT_GOOD
        ),
    },
    "CloseOutBad": {
        "Val": vega_pb2.Trade.Type.TYPE_NETWORK_CLOSE_OUT_BAD,
        "Name": vega_pb2.Trade.Type.Name(
            vega_pb2.Trade.Type.TYPE_NETWORK_CLOSE_OUT_BAD
        ),
    },
}

tradingModeDict = {
    "Unspecified": {
        "Val": markets.Market.TradingMode.TRADING_MODE_UNSPECIFIED,
        "Name": markets.Market.TradingMode.Name(
            markets.Market.TradingMode.TRADING_MODE_UNSPECIFIED
        ),
    },
    "Continuous": {
        "Val": markets.Market.TradingMode.TRADING_MODE_CONTINUOUS,
        "Name": markets.Market.TradingMode.Name(
            markets.Market.TradingMode.TRADING_MODE_CONTINUOUS
        ),
    },
    "BatchAuction": {
        "Val": markets.Market.TradingMode.TRADING_MODE_BATCH_AUCTION,
        "Name": markets.Market.TradingMode.Name(
            markets.Market.TradingMode.TRADING_MODE_BATCH_AUCTION
        ),
    },
    "OpenAuction": {
        "Val": markets.Market.TradingMode.TRADING_MODE_OPENING_AUCTION,
        "Name": markets.Market.TradingMode.Name(
            markets.Market.TradingMode.TRADING_MODE_OPENING_AUCTION
        ),
    },
    "MonitorAuction": {
        "Val": markets.Market.TradingMode.TRADING_MODE_MONITORING_AUCTION,
        "Name": markets.Market.TradingMode.Name(
            markets.Market.TradingMode.TRADING_MODE_MONITORING_AUCTION
        ),
    },
}

marketStateDict = {
    "Unspecified": {
        "Val": markets.Market.State.STATE_UNSPECIFIED,
        "Name": markets.Market.State.Name(markets.Market.State.STATE_UNSPECIFIED),
    },
    "Proposed": {
        "Val": markets.Market.State.STATE_PROPOSED,
        "Name": markets.Market.State.Name(markets.Market.State.STATE_PROPOSED),
    },
    "Rejected": {
        "Val": markets.Market.State.STATE_REJECTED,
        "Name": markets.Market.State.Name(markets.Market.State.STATE_REJECTED),
    },
    "Pending": {
        "Val": markets.Market.State.STATE_PENDING,
        "Name": markets.Market.State.Name(markets.Market.State.STATE_PENDING),
    },
    "Cancelled": {
        "Val": markets.Market.State.STATE_CANCELLED,
        "Name": markets.Market.State.Name(markets.Market.State.STATE_CANCELLED),
    },
    "Active": {
        "Val": markets.Market.State.STATE_ACTIVE,
        "Name": markets.Market.State.Name(markets.Market.State.STATE_ACTIVE),
    },
    "Suspended": {
        "Val": markets.Market.State.STATE_SUSPENDED,
        "Name": markets.Market.State.Name(markets.Market.State.STATE_SUSPENDED),
    },
    "Closed": {
        "Val": markets.Market.State.STATE_CLOSED,
        "Name": markets.Market.State.Name(markets.Market.State.STATE_CLOSED),
    },
    "Terminated": {
        "Val": markets.Market.State.STATE_TRADING_TERMINATED,
        "Name": markets.Market.State.Name(
            markets.Market.State.STATE_TRADING_TERMINATED
        ),
    },
    "Settled": {
        "Val": markets.Market.State.STATE_SETTLED,
        "Name": markets.Market.State.Name(markets.Market.State.STATE_SETTLED),
    },
}

auctionTriggerDict = {
    "Unspecified": {
        "Val": vega_pb2.AUCTION_TRIGGER_UNSPECIFIED,
        "Name": vega_pb2.AuctionTrigger.Name(vega_pb2.AUCTION_TRIGGER_UNSPECIFIED),
    },
    "Batch": {
        "Val": vega_pb2.AUCTION_TRIGGER_BATCH,
        "Name": vega_pb2.AuctionTrigger.Name(vega_pb2.AUCTION_TRIGGER_BATCH),
    },
    "Opening": {
        "Val": vega_pb2.AUCTION_TRIGGER_OPENING,
        "Name": vega_pb2.AuctionTrigger.Name(vega_pb2.AUCTION_TRIGGER_OPENING),
    },
    "Price": {
        "Val": vega_pb2.AUCTION_TRIGGER_PRICE,
        "Name": vega_pb2.AuctionTrigger.Name(vega_pb2.AUCTION_TRIGGER_PRICE),
    },
    "Liquidity": {
        "Val": vega_pb2.AUCTION_TRIGGER_LIQUIDITY,
        "Name": vega_pb2.AuctionTrigger.Name(vega_pb2.AUCTION_TRIGGER_LIQUIDITY),
    },
}

accTypeDict = {
    "Unspecified": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_UNSPECIFIED,
        "Name": vega_pb2.AccountType.Name(
            vega_pb2.AccountType.ACCOUNT_TYPE_UNSPECIFIED
        ),
    },
    "Insurance": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_INSURANCE,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_INSURANCE),
    },
    "Settlement": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_SETTLEMENT,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_SETTLEMENT),
    },
    "Margin": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_MARGIN,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_MARGIN),
    },
    "General": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_GENERAL,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_GENERAL),
    },
    "Infra": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_FEES_INFRASTRUCTURE,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_FEES_INFRASTRUCTURE),
    },
    "Liquidity": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_FEES_LIQUIDITY,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_FEES_LIQUIDITY),
    },
    "Maker": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_FEES_MAKER,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_FEES_MAKER),
    },
    "Bond": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_BOND,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_BOND),
    },
}

txferTypeDict = {
    "Unspecified": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_UNSPECIFIED,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_UNSPECIFIED),
    },
    "MarginLow": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_MARGIN_LOW,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_MARGIN_LOW),
    },
    "MarginHigh": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_MARGIN_HIGH,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_MARGIN_HIGH),
    },
    "PayMakerFee": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_MAKER_FEE_PAY,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_MAKER_FEE_PAY),
    },
    "RecMakerFee": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_MAKER_FEE_RECEIVE,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_MAKER_FEE_RECEIVE),
    },
    "InfraPayFee": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_INFRASTRUCTURE_FEE_PAY,
        "Name": vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_INFRASTRUCTURE_FEE_PAY
        ),
    },
    "InfraDistFee": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_INFRASTRUCTURE_FEE_DISTRIBUTE,
        "Name": vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_INFRASTRUCTURE_FEE_DISTRIBUTE
        ),
    },
    "LiqDistFee": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_LIQUIDITY_FEE_DISTRIBUTE,
        "Name": vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_LIQUIDITY_FEE_DISTRIBUTE
        ),
    },
    "LiqPayFee": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_LIQUIDITY_FEE_PAY,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_LIQUIDITY_FEE_PAY),
    },
    "MtMLoss": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_MTM_LOSS,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_MTM_LOSS),
    },
    "MtMWin": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_MTM_WIN,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_MTM_WIN),
    },
    "Confiscated": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_MARGIN_CONFISCATED,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_MARGIN_CONFISCATED),
    },
    "Win": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_WIN,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_WIN),
    },
    "Loss": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_LOSS,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_LOSS),
    },
    "BondLow": {
        "Val": vega_pb2.TRANSFER_TYPE_BOND_LOW,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_BOND_LOW),
    },
    "BondHigh": {
        "Val": vega_pb2.TRANSFER_TYPE_BOND_HIGH,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_BOND_HIGH),
    },
    "BondSlashing": {
        "Val": vega_pb2.TRANSFER_TYPE_BOND_SLASHING,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_BOND_SLASHING),
    },
}

proposalStateDict = {
    "Unspecified": {
        "Val": gov.Proposal.STATE_UNSPECIFIED,
        "Name": gov.Proposal.State.Name(gov.Proposal.STATE_UNSPECIFIED),
    },
    "Failed": {
        "Val": gov.Proposal.STATE_FAILED,
        "Name": gov.Proposal.State.Name(gov.Proposal.STATE_FAILED),
    },
    "Open": {
        "Val": gov.Proposal.State.STATE_OPEN,
        "Name": gov.Proposal.State.Name(gov.Proposal.STATE_OPEN),
    },
    "Passed": {
        "Val": gov.Proposal.State.STATE_PASSED,
        "Name": gov.Proposal.State.Name(gov.Proposal.STATE_PASSED),
    },
    "Rejected": {
        "Val": gov.Proposal.State.STATE_REJECTED,
        "Name": gov.Proposal.State.Name(gov.Proposal.STATE_REJECTED),
    },
    "Declined": {
        "Val": gov.Proposal.State.STATE_DECLINED,
        "Name": gov.Proposal.State.Name(gov.Proposal.STATE_DECLINED),
    },
    "Enacted": {
        "Val": gov.Proposal.State.STATE_ENACTED,
        "Name": gov.Proposal.State.Name(gov.Proposal.STATE_ENACTED),
    },
}

proposalVoteDict = {
    "Unspecified": {
        "Val": gov.Vote.Value.VALUE_UNSPECIFIED,
        "Name": gov.Vote.Value.Name(gov.Vote.Value.VALUE_UNSPECIFIED),
    },
    "No": {
        "Val": gov.Vote.Value.VALUE_NO,
        "Name": gov.Vote.Value.Name(gov.Vote.Value.VALUE_NO),
    },
    "Yes": {
        "Val": gov.Vote.Value.VALUE_YES,
        "Name": gov.Vote.Value.Name(gov.Vote.Value.VALUE_YES),
    },
    "NO": {
        "Val": gov.Vote.Value.VALUE_NO,
        "Name": gov.Vote.Value.Name(gov.Vote.Value.VALUE_NO),
    },
    "YES": {
        "Val": gov.Vote.Value.VALUE_YES,
        "Name": gov.Vote.Value.Name(gov.Vote.Value.VALUE_YES),
    },
}

orderErrorDict = {
    "MarginCheckFailed": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_MARGIN_CHECK_FAILED,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_MARGIN_CHECK_FAILED),
    },
    "InvalidMarketId": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_INVALID_MARKET_ID,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_INVALID_MARKET_ID),
    },
    "InvalidExpiryDateTime": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_INVALID_EXPIRATION_DATETIME,
        "Name": vega_pb2.OrderError.Name(
            vega_pb2.ORDER_ERROR_INVALID_EXPIRATION_DATETIME
        ),
    },
    "SelfTrading": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_SELF_TRADING,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_SELF_TRADING),
    },
    "InsufficientFeeFunds": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_INSUFFICIENT_FUNDS_TO_PAY_FEES,
        "Name": vega_pb2.OrderError.Name(
            vega_pb2.ORDER_ERROR_INSUFFICIENT_FUNDS_TO_PAY_FEES
        ),
    },
    "IncorrectMarketType": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_INCORRECT_MARKET_TYPE,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_INCORRECT_MARKET_TYPE),
    },
    "InvalidTimeInForce": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_INVALID_TIME_IN_FORCE,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_INVALID_TIME_IN_FORCE),
    },
    "GFNDuringAuction": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_GFN_ORDER_DURING_AN_AUCTION,
        "Name": vega_pb2.OrderError.Name(
            vega_pb2.ORDER_ERROR_GFN_ORDER_DURING_AN_AUCTION
        ),
    },
    "GFADuringContinuous": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_GFA_ORDER_DURING_CONTINUOUS_TRADING,
        "Name": vega_pb2.OrderError.Name(
            vega_pb2.ORDER_ERROR_GFA_ORDER_DURING_CONTINUOUS_TRADING
        ),
    },
    "NoAmendGFAorGFN": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_CANNOT_AMEND_TO_GFA_OR_GFN,
        "Name": vega_pb2.OrderError.Name(
            vega_pb2.ORDER_ERROR_CANNOT_AMEND_TO_GFA_OR_GFN
        ),
    },
    "IOCDuringAuction": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_CANNOT_SEND_IOC_ORDER_DURING_AUCTION,
        "Name": vega_pb2.OrderError.Name(
            vega_pb2.ORDER_ERROR_CANNOT_SEND_IOC_ORDER_DURING_AUCTION
        ),
    },
    "FOKDuringAuction": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_CANNOT_SEND_FOK_ORDER_DURING_AUCTION,
        "Name": vega_pb2.OrderError.Name(
            vega_pb2.ORDER_ERROR_CANNOT_SEND_FOK_ORDER_DURING_AUCTION
        ),
    },
    "InsufficientAssets": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_INSUFFICIENT_ASSET_BALANCE,
        "Name": vega_pb2.OrderError.Name(
            vega_pb2.ORDER_ERROR_INSUFFICIENT_ASSET_BALANCE
        ),
    },
    "MarketClosed": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_MARKET_CLOSED,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_MARKET_CLOSED),
    },
}

proposalErrDict = {
    "CloseTimeTooSoon": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_CLOSE_TIME_TOO_SOON,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_CLOSE_TIME_TOO_SOON),
    },
    "CloseTimeTooLate": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_CLOSE_TIME_TOO_LATE,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_CLOSE_TIME_TOO_LATE),
    },
    "EnactTimeTooSoon": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_ENACT_TIME_TOO_SOON,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_ENACT_TIME_TOO_SOON),
    },
    "EnactTimeTooLate": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_ENACT_TIME_TOO_LATE,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_CLOSE_TIME_TOO_LATE),
    },
    "InsufficientTokens": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_INSUFFICIENT_TOKENS,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_INSUFFICIENT_TOKENS),
    },
    "InvalidInstrumentSecurity": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_INVALID_INSTRUMENT_SECURITY,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_INVALID_INSTRUMENT_SECURITY),
    },
    "NoProduct": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_NO_PRODUCT,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_NO_PRODUCT),
    },
    "UnsupportedProduct": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_UNSUPPORTED_PRODUCT,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_UNSUPPORTED_PRODUCT),
    },
    "InvalidFutureTimestamp": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_INVALID_FUTURE_PRODUCT_TIMESTAMP,
        "Name": gov.ProposalError.Name(
            gov.PROPOSAL_ERROR_INVALID_FUTURE_PRODUCT_TIMESTAMP
        ),
    },
    "MaturityPassed": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_PRODUCT_MATURITY_IS_PASSED,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_PRODUCT_MATURITY_IS_PASSED),
    },
    "NoTradingMode": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_NO_TRADING_MODE,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_NO_TRADING_MODE),
    },
    "NonSupportedTradingMode": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_UNSUPPORTED_TRADING_MODE,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_UNSUPPORTED_TRADING_MODE),
    },
    "NodeValidationFail": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_NODE_VALIDATION_FAILED,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_NODE_VALIDATION_FAILED),
    },
    "MissingBuiltinAsset": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_MISSING_BUILTIN_ASSET_FIELD,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_MISSING_BUILTIN_ASSET_FIELD),
    },
    "MissingERC20Address": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_MISSING_ERC20_CONTRACT_ADDRESS,
        "Name": gov.ProposalError.Name(
            gov.PROPOSAL_ERROR_MISSING_ERC20_CONTRACT_ADDRESS
        ),
    },
    "InvalidAsset": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_INVALID_ASSET,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_INVALID_ASSET),
    },
    "FailMarketInit": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_COULD_NOT_INSTANTIATE_MARKET,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_COULD_NOT_INSTANTIATE_MARKET),
    },
    "IncompatibleTimestamps": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_INCOMPATIBLE_TIMESTAMPS,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_COULD_NOT_INSTANTIATE_MARKET),
    },
}

busEventTypeDict = {
    "Unspecified": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_UNSPECIFIED,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_UNSPECIFIED
        ),
    },
    "All": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_ALL,
        "Name": events.events.BusEventType.Name(events.events.BUS_EVENT_TYPE_ALL),
    },
    "Auction": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_AUCTION,
        "Name": events.events.BusEventType.Name(events.events.BUS_EVENT_TYPE_AUCTION),
    },
    "Account": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_ACCOUNT,
        "Name": events.events.BusEventType.Name(events.events.BUS_EVENT_TYPE_ACCOUNT),
    },
    "MarketCreated": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_MARKET_CREATED,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_MARKET_CREATED
        ),
    },
    "MarketUpdated": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_MARKET_UPDATED,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_MARKET_UPDATED
        ),
    },
    "MarketData": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_MARKET_DATA,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_MARKET_DATA
        ),
    },
    "MarginLevs": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_MARGIN_LEVELS,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_MARGIN_LEVELS
        ),
    },
    "PositionRes": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_POSITION_RESOLUTION,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_POSITION_RESOLUTION
        ),
    },
    "PositionSettle": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_SETTLE_POSITION,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_SETTLE_POSITION
        ),
    },
    "Proposal": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_PROPOSAL,
        "Name": events.events.BusEventType.Name(events.events.BUS_EVENT_TYPE_PROPOSAL),
    },
    "Vote": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_VOTE,
        "Name": events.events.BusEventType.Name(events.events.BUS_EVENT_TYPE_VOTE),
    },
    "TxErrEvent": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_TX_ERROR,
        "Name": events.events.BusEventType.Name(events.events.BUS_EVENT_TYPE_TX_ERROR),
    },
    "Distressed": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_SETTLE_DISTRESSED,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_SETTLE_DISTRESSED
        ),
    },
    "Trade": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_TRADE,
        "Name": events.events.BusEventType.Name(events.events.BUS_EVENT_TYPE_TRADE),
    },
    "Txfer": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_TRANSFER_RESPONSES,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_TRANSFER_RESPONSES
        ),
    },
    "Order": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_ORDER,
        "Name": events.events.BusEventType.Name(events.events.BUS_EVENT_TYPE_ORDER),
    },
    "LiqProvision": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_LIQUIDITY_PROVISION,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_LIQUIDITY_PROVISION
        ),
    },
    "RiskFactor": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_RISK_FACTOR,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_RISK_FACTOR
        ),
    },
    "Deposit": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_DEPOSIT,
        "Name": events.events.BusEventType.Name(events.events.BUS_EVENT_TYPE_DEPOSIT),
    },
    "Withdrawal": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_WITHDRAWAL,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_WITHDRAWAL
        ),
    },
    "NetworkParam": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_NETWORK_PARAMETER,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_NETWORK_PARAMETER
        ),
    },
    "EpochUpdate": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_EPOCH_UPDATE,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_EPOCH_UPDATE
        ),
    },
    "Staking": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_STAKE_LINKING,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_STAKE_LINKING
        ),
    },
    "Delegation": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_DELEGATION_BALANCE,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_DELEGATION_BALANCE
        ),
    },
    "Rewards": {
        "Val": events.events.BusEventType.BUS_EVENT_TYPE_REWARD_PAYOUT_EVENT,
        "Name": events.events.BusEventType.Name(
            events.events.BUS_EVENT_TYPE_REWARD_PAYOUT_EVENT
        ),
    }
}

liqProvisionDict = {
    "Unspecified": {
        "Val": vega_pb2.LiquidityProvision.Status.STATUS_UNSPECIFIED,
        "Name": vega_pb2.LiquidityProvision.Status.Name(
            vega_pb2.LiquidityProvision.Status.STATUS_UNSPECIFIED
        ),
    },
    "Active": {
        "Val": vega_pb2.LiquidityProvision.Status.STATUS_ACTIVE,
        "Name": vega_pb2.LiquidityProvision.Status.Name(
            vega_pb2.LiquidityProvision.Status.STATUS_ACTIVE
        ),
    },
    "Stopped": {
        "Val": vega_pb2.LiquidityProvision.Status.STATUS_STOPPED,
        "Name": vega_pb2.LiquidityProvision.Status.Name(
            vega_pb2.LiquidityProvision.Status.STATUS_STOPPED
        ),
    },
    "Cancelled": {
        "Val": vega_pb2.LiquidityProvision.Status.STATUS_CANCELLED,
        "Name": vega_pb2.LiquidityProvision.Status.Name(
            vega_pb2.LiquidityProvision.Status.STATUS_CANCELLED
        ),
    },
    "Rejected": {
        "Val": vega_pb2.LiquidityProvision.Status.STATUS_REJECTED,
        "Name": vega_pb2.LiquidityProvision.Status.Name(
            vega_pb2.LiquidityProvision.Status.STATUS_REJECTED
        ),
    },
    "Undeployed": {
        "Val": vega_pb2.LiquidityProvision.Status.STATUS_UNDEPLOYED,
        "Name": vega_pb2.LiquidityProvision.Status.Name(
            vega_pb2.LiquidityProvision.Status.STATUS_UNDEPLOYED
        ),
    },
    "Pending": {
        "Val": vega_pb2.LiquidityProvision.Status.STATUS_PENDING,
        "Name": vega_pb2.LiquidityProvision.Status.Name(
            vega_pb2.LiquidityProvision.Status.STATUS_PENDING
        ),
    },
}

oraclePropKeyType = {
    "Unspecified": {
        "Val": oracles.spec.PropertyKey.Type.TYPE_UNSPECIFIED,
        "Name": oracles.spec.PropertyKey.Type.Name(
            oracles.spec.PropertyKey.Type.TYPE_UNSPECIFIED
        ),
    },
    "Empty": {
        "Val": oracles.spec.PropertyKey.Type.TYPE_EMPTY,
        "Name": oracles.spec.PropertyKey.Type.Name(
            oracles.spec.PropertyKey.Type.TYPE_EMPTY
        ),
    },
    "Integer": {
        "Val": oracles.spec.PropertyKey.Type.TYPE_INTEGER,
        "Name": oracles.spec.PropertyKey.Type.Name(
            oracles.spec.PropertyKey.Type.TYPE_INTEGER
        ),
    },
    "String": {
        "Val": oracles.spec.PropertyKey.Type.TYPE_STRING,
        "Name": oracles.spec.PropertyKey.Type.Name(
            oracles.spec.PropertyKey.Type.TYPE_STRING
        ),
    },
    "Boolean": {
        "Val": oracles.spec.PropertyKey.Type.TYPE_BOOLEAN,
        "Name": oracles.spec.PropertyKey.Type.Name(
            oracles.spec.PropertyKey.Type.TYPE_BOOLEAN
        ),
    },
    "Decimal": {
        "Val": oracles.spec.PropertyKey.Type.TYPE_DECIMAL,
        "Name": oracles.spec.PropertyKey.Type.Name(
            oracles.spec.PropertyKey.Type.TYPE_DECIMAL
        ),
    },
    "Timestamp": {
        "Val": oracles.spec.PropertyKey.Type.TYPE_TIMESTAMP,
        "Name": oracles.spec.PropertyKey.Type.Name(
            oracles.spec.PropertyKey.Type.TYPE_TIMESTAMP
        ),
    },
}
oracleCondOper = {
    "Unspecified": {
        "Val": oracles.spec.Condition.Operator.OPERATOR_UNSPECIFIED,
        "Name": oracles.spec.Condition.Operator.Name(
            oracles.spec.Condition.Operator.OPERATOR_UNSPECIFIED
        ),
    },
    "Equals": {
        "Val": oracles.spec.Condition.Operator.OPERATOR_EQUALS,
        "Name": oracles.spec.Condition.Operator.Name(
            oracles.spec.Condition.Operator.OPERATOR_EQUALS
        ),
    },
    "GtThan": {
        "Val": oracles.spec.Condition.Operator.OPERATOR_GREATER_THAN,
        "Name": oracles.spec.Condition.Operator.Name(
            oracles.spec.Condition.Operator.OPERATOR_GREATER_THAN
        ),
    },
    "GtThanEqual": {
        "Val": oracles.spec.Condition.Operator.OPERATOR_GREATER_THAN_OR_EQUAL,
        "Name": oracles.spec.Condition.Operator.Name(
            oracles.spec.Condition.Operator.OPERATOR_GREATER_THAN_OR_EQUAL
        ),
    },
    "LessThan": {
        "Val": oracles.spec.Condition.Operator.OPERATOR_LESS_THAN,
        "Name": oracles.spec.Condition.Operator.Name(
            oracles.spec.Condition.Operator.OPERATOR_LESS_THAN
        ),
    },
    "LessThanEqual": {
        "Val": oracles.spec.Condition.Operator.OPERATOR_LESS_THAN_OR_EQUAL,
        "Name": oracles.spec.Condition.Operator.Name(
            oracles.spec.Condition.Operator.OPERATOR_LESS_THAN_OR_EQUAL
        ),
    },
}

oracleSpecStatus = {
    "Unspecified": {
        "Val": oracles.spec.OracleSpec.Status.STATUS_UNSPECIFIED,
        "Name": oracles.spec.OracleSpec.Status.Name(
            oracles.spec.OracleSpec.Status.STATUS_UNSPECIFIED
        ),
    },
    "Active": {
        "Val": oracles.spec.OracleSpec.Status.STATUS_ACTIVE,
        "Name": oracles.spec.OracleSpec.Status.Name(
            oracles.spec.OracleSpec.Status.STATUS_ACTIVE
        ),
    },
    "Deactivated": {
        "Val": oracles.spec.OracleSpec.Status.STATUS_DEACTIVATED,
        "Name": oracles.spec.OracleSpec.Status.Name(
            oracles.spec.OracleSpec.Status.STATUS_DEACTIVATED
        ),
    },
}


@pytest.fixture(scope="session")
def core_grpc_channel():
    channel = grpc.insecure_channel(envs[env]["core_grpc_node"])
    try:
        grpc.channel_ready_future(channel).result(timeout=10)
    except grpc.FutureTimeoutError:
        sys.exit("Error connecting to server")
    yield channel


@pytest.fixture(scope="session")
def data_grpc_channel():
    channel = grpc.insecure_channel(envs[env]["data_grpc_node"])
    try:
        grpc.channel_ready_future(channel).result(timeout=10)
    except grpc.FutureTimeoutError:
        LOGGER.info("Error connecting to server")
        sys.exit(1)
    yield channel


@pytest.fixture(scope="session")
def grpc_stub_trd_data(data_grpc_channel):
    return trading_data_grpc.TradingDataServiceStub(data_grpc_channel)


@pytest.fixture(scope="session")
def grpc_stub_trd(data_grpc_channel):
    return trading_grpc.CoreServiceStub(data_grpc_channel)


@pytest.fixture(scope="module")
def param_req(request):
    return request.param


@pytest.fixture
def order_param(request):
    return request.param


@pytest.fixture(scope="module")
def AddSubVegaTime(grpc_stub_trd_data):
    def _AddSubNanoSeconds(secs):
        if secs > 0:
            return (
                    int(grpc_stub_trd_data.GetVegaTime(Empty()).timestamp)
                    + int(secs) * 1000000000
            )
        elif secs < 0:
            newTime = (
                    int(grpc_stub_trd_data.GetVegaTime(Empty()).timestamp)
                    - abs(int(secs)) * 1000000000
            )
            # print(newTime)
            return newTime
        else:
            return None

    return _AddSubNanoSeconds


@pytest.fixture(scope="module")
def Get_Party_OpenVolume(grpc_stub_trd_data, context):
    def _Get_Party_OpenVolume(trader):
        req = trd.PositionsByPartyRequest(party_id=context["walletsPubKeys"][trader])
        response = grpc_stub_trd_data.PositionsByParty(req)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        # print(jsons)
        return abs(int(jsons["positions"][0]["openVolume"]))

    return _Get_Party_OpenVolume


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd.ObservePartyProposalsRequest(party_id=pubKey)
    return grpc_stub_trd_data.ObservePartyProposals(pprop_sub_req, timeout=300)


def mdata_sub(marketId, grpc_stub_trd_data):
    mdata_sub_req = trd.MarketsDataSubscribeRequest(market_id=marketId)
    return grpc_stub_trd_data.MarketsDataSubscribe(mdata_sub_req, timeout=300)


def acct_sub(market, pubKey, asset, accttype, grpc_stub_trd_data):
    accounts_sub_req = trd.AccountsSubscribeRequest(
        market_id=market, party_id=pubKey, asset=asset
    )
    accounts_sub_req.type = accTypeDict.get(accttype)["Val"]
    return grpc_stub_trd_data.AccountsSubscribe(accounts_sub_req, timeout=20)


def marginlevs_sub(market, pubKey, grpc_stub_trd_data):
    margins_sub_req = trd.MarginLevelsSubscribeRequest(
        market_id=market, party_id=pubKey
    )

    return grpc_stub_trd_data.MarginLevelsSubscribe(margins_sub_req, timeout=15)


def acc_sub(market, pubKey, asset, accttype, grpc_stub_trd_data):
    accounts_sub_req = trd.AccountsSubscribeRequest(
        market_id=market, party_id=pubKey, asset=asset
    )
    accounts_sub_req.type = accTypeDict.get(accttype)["Val"]
    return grpc_stub_trd_data.AccountsSubscribe(accounts_sub_req, timeout=40)


def trades_subscribe_req(marketId, pubKey, grpc_stub_trd_data):
    trd_sub_req = trd.TradesSubscribeRequest(market_id=marketId, party_id=pubKey)
    return grpc_stub_trd_data.TradesSubscribe(trd_sub_req, timeout=40)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(party_id=pubKey)
    return grpc_stub_trd_data.ObservePartyVotes(votes_sub_req, timeout=10)


def party_positions_sub(pubKey, grpc_stub_trd_data):
    ppos_req = trd.PositionsSubscribeRequest(party_id=pubKey)
    return grpc_stub_trd_data.PositionsSubscribe(ppos_req, timeout=20)


def mdepth_sub(marketId, grpc_stub_trd_data):
    mdepth_sub_req = trd.MarketDepthSubscribeRequest(market_id=marketId)
    return grpc_stub_trd_data.MarketDepthSubscribe(mdepth_sub_req, timeout=15)


def events_bus_sub(
        evts,
        marketId=None,
        trader=None,
        tmout=time.time()+10,
        pubkey=None,
        ref=None,
        prop=None,
        state=None,
        context=None,
        OnlyFirstOrder=None,
        extra=None
):
    # collect events from txt and filter if provided
    events_selected = []
    eventscanner_path = f"{ROOT_DIR}/eventscanner/"
    evts = [evts] if isinstance(evts, str) else evts
    for event_type in evts:
        LOGGER.info(
            f"Event scanning {event_type} marketId {marketId} trader {trader} pubkey {pubkey} ref {ref} prop {prop} state {state} OnlyFirstOrder {OnlyFirstOrder}")
        if type(event_type) is str:
            while time.time() < tmout:
                try:
                    with open(eventscanner_path + event_type + '.txt') as e:
                        lets_return = False
                        for row in e:
                            LOGGER.debug(f"{row}")
                            # if row not already added to list
                            if row not in events_selected:
                                add_row = False

                                # votes - collect single matching proposal vote event
                                if "VOTE" in event_type and prop in row:
                                    add_row = True
                                    lets_return = True

                                else:

                                    if "PROPOSAL" in event_type:
                                        # proposals with known ID, ref and known State reqd - single record event
                                        if state is not None and state in row and ref in row:
                                            add_row = True
                                            lets_return = True
                                        else:
                                            # proposals with unknown state and known proposal ID - collect all events
                                            if prop is not None and prop in row:
                                                add_row = True
                                            # proposals with unknown state and unknown proposal ID but known reference - collect single event
                                            if prop is None and (ref is not None and ref in row):
                                                add_row = True
                                                lets_return = True
                                    else:
                                        # return specific order events if ref supplied
                                        if "ORDER" in event_type:
                                            if ref is not None and ref in row:
                                                add_row = True
                                                if OnlyFirstOrder is True:
                                                    lets_return = True

                                                # if state is not None and statusDict.get(state)["Name"] in row:
                                                #     lets_return = True
                                                # else:
                                                #     if state is not None and statusDict.get(state)["Name"] not in row:
                                                #         continue
                                                #     if state is None:
                                                #         add_row = True
                                            if marketId is not None and marketId in row:
                                                add_row = True
                                        else:
                                            if "TRADE" in event_type:
                                                if marketId is not None and marketId in row:
                                                    add_row = True
                                            else:
                                                if any(substring in event_type for substring in ["DEPOSIT", "WITHDRAWAL"]):
                                                    if pubkey is not None and pubkey in row:
                                                        if state is not None:
                                                            if state in row:
                                                                add_row = True
                                                                lets_return = True
                                                        else:
                                                            add_row = True
                                                else:
                                                    if "STAKE" in event_type:
                                                        if extra is not None and extra in row:
                                                            if state is not None and state in row:
                                                                add_row = True
                                                                lets_return = True
                                                        else:
                                                            if pubkey is not None and pubkey in row:
                                                                add_row = True

                                    # No filters provided? collect event row
                                    if not add_row and prop is None and pubkey is None and trader is None and marketId is None and ref is None and state is None:
                                        add_row = True

                                if add_row:
                                    events_selected.append(row)
                                    if lets_return:
                                        LOGGER.info(f"Found event - short circuit event scanner")
                                        tmout = 0
                                        break
                except Exception as err:
                    LOGGER.info(f"{err} reading {event_type} event file")
                    sys.exit(1)
            LOGGER.info(f"Event scan is over...events collected {len(events_selected)}")
    if len(events_selected) == 0:
        LOGGER.info(f"No event data found for event types {evts}")
    stream = events_selected

    # send_queue = queue.SimpleQueue()
    # try:
    #     stream = grpc_stub_trd_data.ObserveEventBus(
    #         iter(send_queue.get, None), timeout=tmout
    #     )
    # except Exception as e:
    #     pass
    #     LOGGER.info(str(e))
    #     assert False, "Unable to start event bus stream"
    # if trader is not None and marketId is not None:
    #     req = trd.ObserveEventBusRequest(
    #         type=evts,
    #         market_id=marketId,
    #         party_id=context["walletsPubKeys"][trader],
    #         batch_size=bsize,
    #     )
    # elif marketId is not None and trader is None:
    #     req = trd.ObserveEventBusRequest(
    #         type=evts, market_id=marketId, batch_size=bsize
    #     )
    # elif trader is not None and marketId is None:
    #     req = trd.ObserveEventBusRequest(
    #         type=evts, party_id=context["walletsPubKeys"][trader], batch_size=bsize
    #     )
    # elif pubkey is not None:
    #     req = trd.ObserveEventBusRequest(
    #         type=evts, party_id=pubkey, batch_size=bsize
    #     )
    # else:
    #     req = trd.ObserveEventBusRequest(type=evts, batch_size=bsize)
    # send_queue.put_nowait(req)
    return stream


def transfers_subscribe_req(grpc_stub_trd_data):
    return grpc_stub_trd_data.TransferResponsesSubscribe(Empty(), timeout=90)


@pytest.fixture(scope="module")
def EndOpenAuction(Limit_Order_Submit, Cancel_Order, context):
    def _EndOpenAuctClearBook(marketId, traders, duration=10, openBook=False):
        LOGGER.info("Submitting orders to remain unfilled to avoid auction")
        Limit_Order_Submit(
            market=marketId,
            size=5,
            price=1000,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
        Limit_Order_Submit(
            market=marketId,
            size=5,
            price=1000,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )
        Limit_Order_Submit(
            market=marketId,
            size=1,
            price=900,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
        Limit_Order_Submit(
            market=marketId,
            size=1,
            price=1200,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )
        time.sleep(duration)
        if not openBook:
            Cancel_Order(market=marketId, trader=context["traders"][0])
            Cancel_Order(market=marketId, trader=context["traders"][1])
        time.sleep(2)

    return _EndOpenAuctClearBook


@pytest.fixture(scope="module")
def EndAuction(Limit_Order_Submit, CheckMarketData, EBusCheckAuctionEnd, context):
    """
    Ends Liq. Mon. Auction
    """

    def _EndAuction(marketId, traders, bestBid=1, bestAsk=200000):
        Limit_Order_Submit(
            market=marketId,
            size=10,
            price=bestBid,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
        Limit_Order_Submit(
            market=marketId,
            size=10,
            price=bestAsk,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )

    return _EndAuction


@pytest.fixture(scope="module")
def CancelAllOrders(GetOrdersByParty, Cancel_Order, context):
    def _cancelAllOrders(traders, trader_id=None):
        for t in range(9):
            if trader_id is not None and traders[t] != trader_id:
                continue
            t_orders = GetOrdersByParty(traders[t])
            for i in range(0, len(t_orders["orders"])):
                id = t_orders["orders"][i]["id"]
                Cancel_Order(market=context["MarketID_Enacted"], orderId=id, trader=traders[t])

    return _cancelAllOrders


def pytest_bdd_before_scenario(request, feature, scenario):
    report = request.node.__scenario_report__
    line = 'Scenario: {scenario.name}'.format(scenario=report.scenario)


def pytest_bdd_after_scenario(request, feature, scenario):
    report = request.node.__scenario_report__
    line = 'Scenario: {scenario.name} PASSED'.format(scenario=report.scenario)
    write_line("=" * 120)
    write_line(line)
    write_line("=" * 120)


def pytest_bdd_step_error(request, feature, scenario, step, step_func, step_func_args, exception):
    report = request.node.__scenario_report__.current_step_report
    line = 'Step: {step.name} FAILED'.format(step=report.step)
    write_line("Err/" * 120)
    write_line(line)
    write_line("Err/" * 120)


def pytest_bdd_before_step(request, feature, scenario, step, step_func):
    report = request.node.__scenario_report__.current_step_report
    line = 'Step: {step.name}'.format(step=report.step)
    write_line("-" * 120)
    write_line(line)
    write_line("-" * 120)


def pytest_bdd_after_step(request, feature, scenario, step, step_func, step_func_args):
    report = request.node.__scenario_report__.current_step_report
    line = 'Step: {step.name} PASSED'.format(step=report.step)
    write_line("-" * 120)
    write_line(line)
    write_line("-" * 120)


def write_line(line):
    LOGGER.info(line)


@pytest.fixture(scope='module')
def fix_w3_a():
    return Web3(Web3.AsyncHTTPProvider(envs[env]["ganache_url"]), modules={'eth': (AsyncEth,)}, middlewares=[])


@pytest.fixture(scope='module')
def fix_w3():
    return Web3(Web3.HTTPProvider(envs[env]["ganache_url"]))


@pytest.fixture(scope='module')
def event_listener(grpc_stub_trd_data):
    return


@pytest.fixture(scope="module")
def pause_until_new_epoch(grpc_stub_trd_data):
    def _pause_until_new_epoch():
        c = 1

        cur_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
        LOGGER.info("Current epoch %s" % cur_epoch)
        while c < 100:
            new_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
            if new_epoch > cur_epoch:
                LOGGER.info("New epoch %s" % new_epoch)
                break
            else:
                time.sleep(1)
            c += 1

    return _pause_until_new_epoch


@pytest.fixture(scope='module')
def getEpochData(grpc_stub_trd_data):
    def _getEpochData():
        response = grpc_stub_trd_data.GetEpoch(Empty())
        return response

    return _getEpochData


@pytest.fixture(scope='session')
def propstate():
    def _propstate(in_state):
        if type(in_state) == int:
            return gov._PROPOSAL_STATE.values_by_number[in_state].name
        else:
            return proposalStateDict[in_state].get("Name")

    return _propstate


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def fix_market_check(GetMarketData, EndAuction, context):
    async def _fix_market_check(marketId):
        state = GetMarketData(marketId=marketId, marketData='marketTradMode')
        if state != 'TRADING_MODE_CONTINUOUS':
            EndAuction(marketId, context["traders"], bestBid=50000, bestAsk=100100)
        else:
            return True
        count = 0
        while state != 'TRADING_MODE_CONTINUOUS' and count < 30:
            state = GetMarketData(marketId=marketId, marketData='marketTradMode')
            count += 1
            time.sleep(1)
        if count == 31:
            return False
        else:
            LOGGER.info(f"Market {marketId} is {state}")
    return _fix_market_check
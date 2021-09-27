import threading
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
import time
from pytest_reportportal import RPLogger, RPLogHandler
import asyncio
from web3 import Web3, HTTPProvider
import os
import logging
from proto.vega import (
    governance as gov,
    vega as vega_pb2,
    markets_pb2 as markets,
    oracles,
    events,
)
from proto.data_node.api import trading_data as trd, trading_data_grpc
from proto.vega.api import trading as trd_svc, trading_grpc
from CoreTesting.modules.govMod.governMod import *
from CoreTesting.modules.smartContractsMod.stakingMod import *
from CoreTesting.modules.assetsMod.astsMod import *
from CoreTesting.modules.marketTrad.marketsTrading import *

LOGGER = logging.getLogger(__name__)


@pytest.mark.lnl_create
@pytest.mark.asyncio
async def test_create(
        NewAsset,
        UpdateNetworkParam,
        GetNetworkParams,
        wallet_create_auth,
        set_stake_holder,
        getEpochData,
        pause_until_new_epoch,
get_node_details):
    # users/wallets
    LOGGER.info("Setting up traders/wallets - start")
    start = time.time()
    walletsPubKeys = {}
    users_to_create = 10
    for u in range(users_to_create):
        r_user = conftest.stringRand(10)
        pubKey = wallet_create_auth(r_user, conftest.good_pass)
        walletsPubKeys[r_user] = pubKey
        LOGGER.info("Setup User %s pubkey %s" % (r_user, pubKey))
    pytest.walletsPubKeys = walletsPubKeys
    LOGGER.info("Setting up traders/wallets- end %s secs" % (time.time() - start))

    # set up stakingbalances

    LOGGER.info("Setup stakeholders - start")
    start = time.time()
    users_to_stake = 4
    networkparams = GetNetworkParams()["networkParameters"]
    spam_protection_proposal_min_tokens = \
        [x["value"] for x in networkparams if x["key"] == "spam.protection.proposal.min.tokens"][0]
    less_min_tokens = int(spam_protection_proposal_min_tokens) - int(spam_protection_proposal_min_tokens[:-1])
    min_stake_for_proposals = int(spam_protection_proposal_min_tokens)
    eth_account = [1,2,3,4]
    loop = asyncio.get_event_loop()
    co_routines = [
        asyncio.ensure_future(set_stake_holder(min_stake_for_proposals, eth_account[do_stake])) for do_stake in range(users_to_stake)]
    responses = loop.run_until_complete(asyncio.gather(*co_routines))
    LOGGER.info("Setup stakeholders - end %s secs" % (time.time() - start))
    LOGGER.info("\n" * 10)

    proposers = [r[0] for r in responses]
    proposers_eth = [r[1] for r in responses]
    LOGGER.info("Current EPOCH seq %s" % getEpochData().epoch.seq)
    pause_until_new_epoch()
    LOGGER.info("New EPOCH seq %s" % getEpochData().epoch.seq)
    LOGGER.info("\n" * 10)
    # adjust network params to enacted

    LOGGER.info("Adjust parameters - start")
    start = time.time()
    get_all_params = GetNetworkParams()
    network_params = [{"proposer": proposers[0], "keyChange": "spam.protection.max.votes", "valChange": "5",
                       "enactTimeOffset": 22, "voteVal": "Y"},
                      {"proposer": proposers[1], "keyChange": "reward.staking.delegation.competitionLevel",
                       "valChange": "1.3", "enactTimeOffset": 22, "voteVal": "Y"},
                      {"proposer": proposers[2], "keyChange": "governance.proposal.asset.minVoterBalance",
                       "valChange": "2", "enactTimeOffset": 22, "voteVal": "Y"},
                      {"proposer": proposers[3], "keyChange": "spam.protection.max.votes", "valChange": "5",
                       "enactTimeOffset": 22, "voteVal": "Y"},

                      {"proposer": proposers[0], "keyChange": "reward.staking.delegation.maxPayoutPerParticipant",
                       "valChange": "1", "enactTimeOffset": 9999999, "voteVal": "Y"},
                      {"proposer": proposers[1], "keyChange": "governance.proposal.updateMarket.maxEnact",
                       "valChange": "1760h0m0s", "enactTimeOffset": 9999999, "voteVal": "Y"},
                      {"proposer": proposers[2], "keyChange": "market.auction.maximumDuration",
                       "valChange": "168h0m1s", "enactTimeOffset": 9999999, "voteVal": "Y"},
                      {"proposer": proposers[3], "keyChange": "market.stake.target.timeWindow",
                       "valChange": "15s", "enactTimeOffset": 9999999, "voteVal": "Y"}
                      ]

    loop = asyncio.get_event_loop()
    proposer = proposers[0][0]
    voter = proposers[1][0]
    # co_routines = [
    #     asyncio.ensure_future(UpdateNetworkParam(proposer=np['proposer'],
    #                                              voter=np['proposer'],
    #                                              enactTimeOffset=np["enactTimeOffset"],
    #                                              keyChange=np["keyChange"],
    #                                              valChange=np["valChange"]))
    #     for np in network_params]
    # responses = loop.run_until_complete(asyncio.gather(*co_routines))
    LOGGER.info("Adjust parameters - end %s secs" % (time.time() - start))
    LOGGER.info("\n" * 10)

    # LOGGER.info("Setup Assets - start")
    # start = time.time()
    # assets = [{"proposer": proposers[0], "voter": proposers[1], "voteVal": "Y", "state": "Enacted","enactTimeOffset": 22},
    #           {"proposer": proposers[1], "voter": proposers[2], "voteVal": "N", "state": "Declined", "enactTimeOffset": 22},
    #           {"proposer": proposers[2], "voter": proposers[3], "voteVal": "Y", "state": "Passed",
    #            "enactTimeOffset": 999999},
    #           {"proposer": proposers[3], "voter": proposers[0], "voteVal": "Y", "state": "Open",
    #            "closeTimeOffset": 35000, "enactTimeOffset": 36000}]
    # co_routines = [
    #     asyncio.ensure_future(NewAsset(proposer=ass['proposer'],
    #                                    voter=ass['proposer'],
    #                                    enactTimeOffset=ass["enactTimeOffset"],
    #                                    voteVal=ass["voteVal"],
    #                                    state=ass["state"]))
    #     for ass in assets]
    # responses = loop.run_until_complete(asyncio.gather(*co_routines))
    # LOGGER.info("Setup Assets - end %s secs" % (time.time() - start))
    # LOGGER.info("\n" * 10)


# create market proposals for opening auction
# create market proposals for cancellation

# delegations
# stakedelegate balances to nodes
    LOGGER.info("Delegate stake to nodes - start")
    delegation_profile = [{'node':0, 'trader': 0, 'vega_tokens':min_stake_for_proposals },
                        {'node':1, 'trader': 1, 'vega_tokens':(min_stake_for_proposals/2)}]
    all_nodes = get_node_details()
    for delegate in delegation_profile:
        resp = Delegate_Submission(all_nodes[delegate['node'].get('id'),
                                             delegate['trader'],
                                             delegate['vega_tokens']).encode('utf-8'))
    LOGGER.info("Delegate stake to nodes - end %s secs" % (time.time() - start))
    LOGGER.info("\n" * 10)



return


# erc20 balances
# token deposits erc20 bridge
# deposit (20) withdrawal (10) = 10 on bridge

# account balances for parties


def grpc_stub_trd_data(data_grpc_channel):
    return trading_data_grpc.TradingDataServiceStub(data_grpc_channel)


def grpc_stub_trd(data_grpc_channel):
    return trading_grpc.TradingServiceStub(data_grpc_channel)

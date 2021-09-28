import logging
import os
import pytest
import json
from CoreTesting.modules.govMod.governMod import *
from CoreTesting.modules.smartContractsMod.stakingMod import *
from CoreTesting.modules.assetsMod.astsMod import *
from CoreTesting.modules.marketTrad.marketsTrading import *
from CoreTesting.modules.apiMod.apiMod import *
from CoreTesting.modules.walletMod.walletsMod import *
from CoreTesting.modules.acctsMod.accountsMod import *
from definitions import ROOT_DIR
from proto.data_node.api import trading_data as trd, trading_data_grpc
from CoreTesting.conftest import grpc_stub_trd_data, data_grpc_channel, grpc_stub_trd, fix_worker_id, fix_w3, \
    getEpochData, pause_until_new_epoch
from proto.data_node.api import trading_data as trd, trading_data_grpc
from proto.vega.api import trading as trd_svc, trading_grpc

LOGGER = logging.getLogger(__name__)

output_folder = os.getenv('SYSTEM_TESTS_LNL_STATE', '/LNL/system_state/')
LOGGER.info("Restoring from output folder %s" % output_folder)


@pytest.mark.asyncio
async def test_lnl_check(get_api_parties,
                         GetNetworkParams,
                         get_api_delegations,
                         get_parties_stake_linkings,
                         get_api_rewards,
                         ):
    output_path = ROOT_DIR + output_folder

    LOGGER.info("Loading saved data from pre-checkpoint")

    with open(output_path + 'parties.json') as infile:
        parties_json = json.load(infile)

    with open(output_path + 'networkparams.json') as infile:
        networkparams_json = json.load(infile)

    with open(output_path + 'delegations.json') as infile:
        delegations_json = json.load(infile)

    LOGGER.info("Retrieve and compare data using APIs from new network")

    for filename in os.listdir(output_path):
        if filename.startswith('partiesStakeLinkings'):
            pubKey = filename.partition("_")[-1]
            response = get_parties_stake_linkings(partyId=pubKey)
            with open(output_path + 'partiesStakeLinkings_' + pubKey + '.json') as infile:
                parties_stake_linkings_json = json.load(infile)
                new_parties_stake_linkings_json = get_parties_stake_linkings(partyId=pubKey)
                if ordered(parties_stake_linkings_json) != new_parties_stake_linkings_json:
                    LOGGER.info("parties_stake_linkings mismatch")
                else:
                    LOGGER.info("parties_stake_linkings match!")

    new_parties_json = get_api_parties()
    if ordered(new_parties_json) != ordered(parties_json):
        LOGGER.info("Parties mismatch")
    else:
        LOGGER.info("Parties match!")

    new_delegations_json = get_api_delegations()
    if ordered(new_delegations_json) != ordered(delegations_json):
        LOGGER.info("Delegations mismatch")
    else:
        LOGGER.info("Delegations match!")

    new_networkparams_json = GetNetworkParams()
    if ordered(new_networkparams_json) != ordered(networkparams_json):
        LOGGER.info("Network Params mismatch")
    else:
        LOGGER.info("Network Params match!")

    return


def ordered(obj):
    if isinstance(obj, dict):
        return sorted((k, ordered(v)) for k, v in obj.items())
    if isinstance(obj, list):
        return sorted(ordered(x) for x in obj)
    else:
        return obj

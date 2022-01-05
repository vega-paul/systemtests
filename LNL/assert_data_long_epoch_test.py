import logging
import os
import re
import pytest
import json
from pathlib import Path
from deepdiff import DeepDiff
from CoreTesting.modules.govMod.governMod import *
from CoreTesting.modules.marketTrad.marketsTrading import *
from CoreTesting.modules.apiMod.apiMod import *
from definitions import ROOT_DIR
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from google.protobuf.json_format import MessageToJson
from CoreTesting.conftest import grpc_stub_trd_data, data_grpc_channel, grpc_stub_trd, fix_worker_id, fix_w3, \
    getEpochData, pause_until_new_epoch
from CoreTesting.modules.smartContractsMod.stakingMod import get_node_details, get_normalised_score
from assert_data_test import wait_for_and_check_rewards, check_stake_linkings, check_parties, check_nps, \
    check_account_balances, check_the_rewards


LOGGER = logging.getLogger(__name__)

input_folder = Path(
    os.getenv('SYSTEM_TESTS_LNL_STATE', ROOT_DIR / 'LNL' / 'system_state')
)

@pytest.mark.lnl_assert
@pytest.mark.asyncio
async def test_lnl_check_long_epoch(
                         get_api_parties,
                         GetNetworkParams,
                         get_api_delegations,
                         get_parties_stake_linkings,
                         get_api_rewards,
                         get_api_accounts,
                         getEpochData,
                         get_node_details,
                         get_normalised_score,
                         grpc_stub_trd_data,
                         pause_until_new_epoch,
                         ):

    LOGGER.info("Setting input folder %s" % input_folder)

    LOGGER.info("Loading saved data from pre-checkpoint")

    LOGGER.info("Retrieve and compare data using APIs from new network")
    mismatch = False

    filename = input_folder / 'epoch.txt'
    epoch_info = filename.read_text().split(",")
    reward_epoch_start = int(epoch_info[0])
    reward_epoch_start_time = float(epoch_info[1])
    reward_epoch_expiry_time = float(epoch_info[2])

    # networkparams = GetNetworkParams()
    # networkparams = networkparams["networkParameters"]
    # validators_epoch_length = \
    #     [x["value"] for x in networkparams if x["key"] == "validators.epoch.length"][0]


    reward_result = stake_result = np_result = False

    ##########################
    # check delegations/rewards
    ##########################
    # We use this first check as a way to detect that the network is ready to test.
    # Rewards are the last thing to be loaded by the network, so we check these first, and thus "know" that the rest
    # of the data should be ready to test. This means that in a failure case we'd be a little slower to fail, but is
    # the fastest way to reliably detect the network is ready.
    # Here, we only expect to find rewards from the **last** epoch, since the current epoch won't have any
    # rewards yet, since it hasn't finished. (We'll check that these rewards are still pending later in the test).
    reward_result = wait_for_and_check_rewards(get_api_delegations, get_node_details, grpc_stub_trd_data,
                                                     reward_epoch_start - 1, 20 * 60)
    check_current_epoch_matches(getEpochData, reward_epoch_start, reward_epoch_start_time, reward_epoch_expiry_time)

    ##########################
    # ensure pending delegations for future epochs
    ##########################
    current_epoch = getEpochData().epoch.seq
    pending_delegation_result = len(get_api_delegations(epoch_seq=current_epoch+1)) > 0

    ##########################
    # check partiesStakeLinkings
    ##########################
    stake_result = check_stake_linkings(get_parties_stake_linkings)

    ##########################
    # check parties
    ##########################
    parties_result = check_parties(get_api_parties)

    ##########################
    # check accounts
    ##########################
    accounts_result = check_account_balances(get_api_accounts)

    ##########################
    # check network parameters
    ##########################
    np_result = check_nps(GetNetworkParams)

    assert all([reward_result,
                stake_result,
                parties_result,
                np_result,accounts_result,
                pending_delegation_result]),\
        "AT LEAST ONE API DATASET MISMATCHES AFTER CHECKPOINT LOAD - INVESTIGATE"
    LOGGER.info("NO MISMATCHES BETWEEN API DATASETS AFTER CHECKPOINT LOAD  - WERE GOOD!")

    LOGGER.info(f"Waiting for next epoch to check we still allocate new rewards after checkpoint resume.")
    pause_until_new_epoch()
    check_the_rewards(reward_epoch_start, get_api_delegations, grpc_stub_trd_data,
                      get_node_details)


def check_current_epoch_matches(getEpochData, reward_epoch_start, reward_epoch_start_time, reward_epoch_expiry_time):
    epoch_data = getEpochData()
    LOGGER.info(f"Expecting epoch {reward_epoch_start}, start {reward_epoch_start_time}, expiry {reward_epoch_expiry_time}")
    assert reward_epoch_start == epoch_data.epoch.seq
    assert reward_epoch_start_time == float(epoch_data.epoch.timestamps.start_time) / 1000000000
    assert reward_epoch_expiry_time == float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
    LOGGER.info(f"Network loaded in expected epoch.")

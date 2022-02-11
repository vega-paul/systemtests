from pathlib import Path
from definitions import ROOT_DIR
from modules.apiMod import apiMod
from modules.lnlMod import lnlMod
from modules.utils import utils
from modules import grpc_stub_trd_data
import pytest
import logging
import os

input_folder = Path(
    os.getenv('SYSTEM_TESTS_LNL_STATE', ROOT_DIR / 'tests/LNL' / 'system_state')
)


# Instructions:
# At present, this test case requires manual setup/prodding.
# 1: make start
# 2: export TEST_FUNCTION=create_data_long_epoch_test
# 3: make run-tests
# 4: python ../tests/lnl/before_next_epoch_assert.py
# 5: export TEST_FUNCTION=next_epoch_test
# 6: make run-tests

# Normally one of the fixtures tries to override the epoch length. But this test wants the longer epoch.
# Since that fixture is a higher module session scoped fixture, we can't beat it with fixtures.
# Set an environment variable as the module loads instead.
os.environ["DISABLE_EPOCH_OVERRIDE"] = "True"

@pytest.mark.lnl_long_assert
def test_lnl_check_next_epoch(
    context,
    checkpoint_loaded,
    checkpoint_delegations,
    ):

    logging.info("Setting input folder %s" % input_folder)

    logging.info("Loading saved data from pre-checkpoint")

    logging.info("Retrieve and compare data using APIs from new network")
    mismatch = False

    filename = input_folder / 'epoch.txt'
    epoch_info = filename.read_text().split(",")
    reward_epoch_start = int(epoch_info[0])
    reward_epoch_start_time = float(epoch_info[1])
    reward_epoch_expiry_time = float(epoch_info[2])
    next_epoch = reward_epoch_start + 1

    check_in_next_epoch(reward_epoch_expiry_time, next_epoch)

    # networkparams = GetNetworkParams()
    # networkparams = networkparams["networkParameters"]
    # validators_epoch_length = \
    #     [x["value"] for x in networkparams if x["key"] == "validators.epoch.length"][0]


    reward_result = stake_result = np_result = False

    ##########################
    # check delegations/rewards
    ##########################
    # Checking that there were rewards accrued for last epoch, and that the reward account is now empty.
    reward_result = lnlMod.check_the_rewards(
        0,
        checkpoint_delegations,
        reward_epoch_start,
        )

    ##########################
    # ensure pending delegations for future epochs
    ##########################
    current_epoch = apiMod.getEpochData().epoch.seq
    pending_delegation_result = len(apiMod.get_api_delegations(epoch_seq=current_epoch+1)) > 0

    ##########################
    # check partiesStakeLinkings
    ##########################
    stake_result = lnlMod.check_stake_linkings()

    ##########################
    # check parties
    ##########################
    parties_result = lnlMod.check_parties()

    ##########################
    # check accounts
    ##########################
    accounts_result = lnlMod.check_account_balances()

    ##########################
    # check network parameters
    ##########################

    np_result = lnlMod.check_nps()

    assert all([reward_result,
                stake_result,
                parties_result,
                np_result,accounts_result,
                pending_delegation_result]),\
        "AT LEAST ONE API DATASET MISMATCHES AFTER CHECKPOINT LOAD - INVESTIGATE"
    logging.info("NO MISMATCHES BETWEEN API DATASETS AFTER CHECKPOINT LOAD  - WERE GOOD!")

    logging.info(f"Check we still allocate new rewards after checkpoint resume.")
    assert(lnlMod.check_can_accrue_new_rewards(context, checkpoint_delegations))


def check_in_next_epoch(reward_epoch_expiry_time, next_epoch):
    epoch_data = apiMod.getEpochData()
    logging.info(f"Expecting epoch {next_epoch}. Found epoch: {epoch_data.epoch.seq}")
    new_epoch_start = float(epoch_data.epoch.timestamps.start_time) / 1000000000
    new_epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
    logging.info(f"Old end: {reward_epoch_expiry_time}")
    logging.info(f"New start: {new_epoch_start}")
    logging.info(f"New expiry: {new_epoch_expiry}")
    logging.info(f"New start minus old expiry {new_epoch_start - reward_epoch_expiry_time}")
    assert next_epoch == epoch_data.epoch.seq
    assert new_epoch_start == reward_epoch_expiry_time + 1
    assert new_epoch_expiry - new_epoch_start == 10 * 60

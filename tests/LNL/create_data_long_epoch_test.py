from timeit import default_timer as get_time
from modules.smartContractsMod import stakingMod
from modules.apiMod import apiMod
from definitions import ROOT_DIR
from pathlib import Path
import pytest
import time
from modules.utils import utils
from settings import *
import logging
from managers.layer import Prep_data

prep_data = Prep_data()




from tests.LNL.create_data_test import clean_output_folder, setup_reward_pool, setup_users_and_wallets,\
    get_minimum_stake_for_proposals,update_network_parameters, \
    make_erc20_deposits, make_erc20_withdrawals, save_restart_data


@pytest.mark.lnl_long_create
def test_lnl_create_long_epoch(context):
    output_folder =Path(
        os.getenv('SYSTEM_TESTS_LNL_STATE', ROOT_DIR + 'tests/LNL/system_state')
    )

    stats = apiMod.get_api_statistics()
    logging.info(f"Current block {stats.statistics.block_height}")

    clean_output_folder(output_folder)

    logging.info("LNL Generate data step - start")


    test_start = get_time()

    setup_reward_pool(context)

    setup_users_and_wallets(context, users_to_create=10)
    # set up staking balances
    min_stake_for_proposals = get_minimum_stake_for_proposals()
    staking_profile = [{"stake": min_stake_for_proposals, "eth_account": 1},
                       {"stake": min_stake_for_proposals * 2, "eth_account": 2},
                       {"stake": min_stake_for_proposals * 3, "eth_account": 3},
                       {"stake": min_stake_for_proposals * 4, "eth_account": 4}]
    responses = stakingMod.setup_stakeholders(context, staking_profile)
    utils.pause_until_new_epoch()  # ensures future proposals find stakeholders balances

    #
    # adjust network params to enacted and passed
    #
    proposers = [r[0] for r in responses]
    proposers_eth = [r[2] for r in responses]
    network_params_proposals = [
        {"proposer": proposers[0], "keyChange": "reward.staking.delegation.payoutDelay", "valChange": "1h",
         "enactTimeOffset": 16, "voteVal": "Y", "state": "Enacted"},
        {"proposer": proposers[1], "keyChange": "validators.epoch.length",
         "valChange": "1m", "enactTimeOffset": 16, "voteVal": "Y", "state": "Enacted"},
        {"proposer": proposers[2], "keyChange": "governance.proposal.asset.minVoterBalance",
         "valChange": "2", "enactTimeOffset": 16, "voteVal": "Y", "state": "Enacted"},
        {"proposer": proposers[0],
         "keyChange": "reward.staking.delegation.maxPayoutPerParticipant",
         "valChange": "1", "enactTimeOffset": 36000, "voteVal": "Y", "state": "Passed"},
        {"proposer": proposers[1], "keyChange": "governance.proposal.updateMarket.maxEnact",
         "valChange": "1760h0m0s", "enactTimeOffset": 36000, "voteVal": "Y", "state": "Passed"},
        {"proposer": proposers[2], "keyChange": "market.auction.maximumDuration",
         "valChange": "168h0m1s", "enactTimeOffset": 36000, "voteVal": "Y", "state": "Passed"}
    ]
    update_network_parameters(context, network_params_proposals)

    # await setup_assets()

    # delegations
    min_stake_for_proposals = get_minimum_stake_for_proposals()
    delegation_profile = [{'node': 0, 'trader': 0, 'vega_tokens': min_stake_for_proposals},
                          {'node': 1, 'trader': 1, 'vega_tokens': min_stake_for_proposals}]
    stakingMod.delegate_stake_to_nodes(context, delegation_profile, proposers)

    # # erc20 balances
    # # token deposits erc20 bridge
    deposit_profiles = [{"proposer": 2, "tokens": 4},
                        {"proposer": 3, "tokens": 20}]
    token_instance = stakingMod.contract_info()["token"][0]
    ERC20_asset_id = make_erc20_deposits(context, token_instance, deposit_profiles, proposers, proposers_eth)

    # partial withdrawals to leave tokens on erc20 bridge
    withdrawal_profiles = [{"proposer": 2, "tokens": 2},
                           {"proposer": 3, "tokens": 10}]
    make_erc20_withdrawals(context, ERC20_asset_id, proposers, token_instance, proposers_eth, withdrawal_profiles)

    logging.info("LNL Generate data step - end %s secs" % (get_time() - test_start))

    logging.info("Need to wait for next two epoch to ensure pending rewards")
    utils.pause_until_new_epoch()
    utils.pause_until_new_epoch()
    logging.info("\n" * 3)

    # For this test, we want to make sure that we come back up in the middle of the epoch that we last saw. Let's
    # update to a longer epoch time to make sure this can happen.
    # We do this at the end so as not to slow down all of the other stuff previously arranged in the test..

    network_params_proposals = [
        {"proposer": proposers[1], "keyChange": "validators.epoch.length",
         "valChange": "10m", "enactTimeOffset": 16, "voteVal": "Y", "state": "Enacted"},
    ]
    update_network_parameters(context, network_params_proposals)
    wait_until_epoch_length_updated(apiMod.getEpochData, 10 * 60)

    save_restart_data(context, output_folder, network_params_proposals, deposit_profiles, delegation_profile, proposers)


def wait_until_epoch_length_updated(getEpochData, epoch_length):
    timeout = 5 * 60
    now = time.time()
    epoch_data = getEpochData()
    epoch_start = float(epoch_data.epoch.timestamps.start_time) / 1000000000
    epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
    cur_epoch = epoch_data.epoch.seq
    last_epoch = 0

    while (epoch_expiry - epoch_start) != epoch_length and time.time() - now < timeout:
        if cur_epoch > last_epoch:
            logging.info(f"Waiting for updated epoch length {epoch_length}. Epoch: {cur_epoch} Length: {epoch_expiry - epoch_start}")
            logging.info(f"Time until current epoch expiry: {epoch_expiry-now}")
        time.sleep(1)
        last_epoch = cur_epoch
        epoch_data = getEpochData()
        cur_epoch = epoch_data.epoch.seq
        epoch_start = float(epoch_data.epoch.timestamps.start_time) / 1000000000
        epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
    assert time.time() - now < timeout, f"Timed out waiting for epoch length to update. Expected: {epoch_length} Current length: {epoch_expiry - epoch_start}"
    logging.info(f"Epoch length updated. Epoch: {cur_epoch} Length: {epoch_expiry - epoch_start}")

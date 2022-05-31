from timeit import default_timer as get_time
from modules.apiMod import apiMod
from definitions import ROOT_DIR
from pathlib import Path
import pytest
import time
from modules.lnlMod import lnlMod
from modules.smartContractsMod import contractMod
from modules.govMod import governMod
from modules.utils import utils
from settings import *
import logging
from managers.layer import Prep_data
from modules.genMod import genesis

np = genesis.Genesis()
prep_data = Prep_data()


@pytest.mark.lnl_long_create
def test_lnl_create_long_epoch(context):

    output_folder = Path(
        os.getenv('SYSTEM_TESTS_LNL_STATE', ROOT_DIR + 'tests/LNL/system_state')
    )

    lnlMod.clean_output_folder(output_folder)
    traders = prep_data.traders(context, count=2, deposit=False)
    logging.info("LNL Generate data step - start")
    test_start = get_time()

    contractMod.setup_reward_pool(context)

    stakeholder_type = ("valid_proposer", 2, int(np.governance.proposal.updateMarket.minProposerBalance))
    responses = prep_data.stakeholders(context, stakeholder_type, force_new=True)
    utils.pause_until_new_epoch()  # ensures future proposals find stakeholders balances

    #
    # adjust network params to enacted and passed
    #
    proposers = [r[0] for r in responses]

    # profile matches gov update np func signature
    network_params_proposals = [
        (proposers[0], proposers[1], 10, 12, 0, "Y", "Enacted", "reward.staking.delegation.payoutDelay", "1h"),
        (proposers[0], proposers[1], 10, 12, 0, "Y", "Enacted", "validators.epoch.length", "1m"),
        (proposers[1], proposers[0], 10, 36000, 0, "Y", "Passed", "reward.staking.delegation.maxPayoutPerParticipant",
         "1"),
        (proposers[1], proposers[0], 10, 36000, 0, "Y", "Passed", "governance.proposal.updateMarket.maxEnact",
         "1760h0m0s")
    ]
    prop_ids = prep_data.pool_np_proposals(context, network_params_proposals, a_sync=True)
    # setup_assets()

    # delegations to nodes
    min_stake_for_proposals = np.spam_protection_delegation_min_tokens
    delegation_profile = [(0, 0, min_stake_for_proposals), (1, 1, min_stake_for_proposals)]
    delegation_hashs = prep_data.pool_delegations(context, delegation_profile, proposers, a_sync=True)
    logging.info(f'Delegation hashs returned from core {delegation_hashs}')

    traders_eth = [contractMod.get_eth_accounts()[x] for x in range(5, 7)]
    # token deposits from eth to vega wallets via erc20 bridge
    deposit_profiles = [('VEGA', 0, 4), ('VEGA', 1, 20)]
    now = time.time()
    deposit_logs = prep_data.pool_erc20_deposit_workflows(context, deposit_profiles, traders, traders_eth)
    logging.info(f'Deposit elapsed {time.time() - now} logs {deposit_logs}')

    # partial withdrawals to leave tokens on erc20 bridge
    withdrawal_profiles = [('VEGA', 0, 2), ('VEGA', 1, 10)]
    now = time.time()
    withdrawal_logs = prep_data.pool_erc20Withdrawals(context, withdrawal_profiles, traders, traders_eth)
    logging.info(f'Withdrawal elapsed {time.time() - now} logs {withdrawal_logs}')

    logging.info("LNL Generate data step - end %s secs" % (get_time() - test_start))

    utils.pause_until_new_epoch()

    logging.info("\n" * 3)
    # For this test, we want to make sure that we come back up in the middle of the epoch that we last saw. Let's
    # update to a longer epoch time to make sure this can happen.
    # We do this at the end so as not to slow down all of the other stuff previously arranged in the test..

    network_params_proposals = [
        {"proposer": proposers[1], "keyChange": "validators.epoch.length",
         "valChange": "10m", "enactTimeOffset": 16, "voteVal": "Y", "state": "Enacted"},
    ]
    governMod.param_change(context, 'validators.epoch.length', '10m', proposers[1], voter=None,  enactTimeOffset=16)
    utils.wait_until_epoch_length_updated(10 * 60)
    # Make sure we have some money in the pool, so that we can expect rewards at the end of the loaded epoch.
    contractMod.setup_reward_pool(context, wait_for_balance=True)

    lnlMod.save_restart_data(context, output_folder, network_params_proposals, deposit_profiles, delegation_profile, proposers)



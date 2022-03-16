import time
from timeit import default_timer as get_time
import pytest
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.utils import utils
from modules.lnlMod import lnlMod
from modules.genMod import genesis
from definitions import ROOT_DIR
from modules.smartContractsMod import contractMod
from pathlib import Path
from settings import *
import logging

from managers import layer

np = genesis.Genesis()
prep_data = layer.Prep_data()


@pytest.mark.lnl_create
def test_lnl_create(context):

    output_folder = Path(
        os.getenv('SYSTEM_TESTS_LNL_STATE', ROOT_DIR + 'tests/LNL/system_state')
    )

    lnlMod.clean_output_folder(output_folder)
    traders = prep_data.traders(context, count=2, deposit=False)
    logging.info("LNL Generate data step - start")
    test_start = get_time()

    threshold = governMod.token_threshold(type='np')
    stakeholder_type = ("valid_proposer", 2, threshold)
    responses = prep_data.stakeholders(context, stakeholder_type, force_new=True)
    utils.pause_until_new_epoch()  # ensures future proposals find stakeholders balances

    #
    # adjust network params to enacted and passed
    #

    proposers = [r[0] for r in responses]
    proposers_eth = [r[2] for r in responses]

    # profile matches gov update np func signature
    network_params_proposals = [
        (proposers[0], proposers[1], 10, 12, 0, "Y", "Enacted", "reward.staking.delegation.payoutDelay", "1h"),
        (proposers[1], proposers[0], 10, 36000, 0, "Y", "Passed", "reward.staking.delegation.maxPayoutPerParticipant",
         "1"),
        (proposers[1], proposers[0], 10, 36000, 0, "Y", "Passed", "governance.proposal.updateMarket.maxEnact",
         "1760h0m0s"),
        # And set a reward limit so that we don't exhaust the reward pool, which means we can check that vega gives
        # rewards for all the intervening epochs
        (proposers[1], proposers[0], 10, 12, 0, "Y", "Enacted",
         "reward.staking.delegation.maxPayoutPerParticipant", "1000"),
    ]
    # Also make sure we set/reset the epoch length to what the test expects, if needed.
    if not governMod.CheckNetworkParam('validators.epoch.length', '5s'):
        network_params_proposals.append((proposers[0], proposers[1], 10, 12, 0, "Y", "Enacted", "validators.epoch.length", "5s"))
    prop_ids = prep_data.pool_np_proposals(context, network_params_proposals, a_sync=True)
    np_proposal_ids = prop_ids.get()
    logging.info(f"NP proposals completed - {np_proposal_ids}")
    utils.pause_until_new_epoch()

    # setup_assets()

    # Now make sure there are actually some rewards available to hand out.

    contractMod.setup_reward_pool(context)

    # delegations to nodes
    min_stake_for_proposals = np.spam_protection_delegation_min_tokens
    delegation_profile = [(0, 0, min_stake_for_proposals), (1, 1, min_stake_for_proposals)]
    delegation_response = prep_data.pool_delegations(context, delegation_profile, proposers, a_sync=True)
    logging.info(f'Delegation response {delegation_response}')

    traders_eth = [contractMod.get_eth_accounts()[x] for x in range(5, 7)]
    # token deposits from eth to vega wallets via erc20 bridge
    deposit_profiles = [(0, 4), (1, 20)]
    now = time.time()
    deposit_logs = prep_data.pool_erc20Deposits(context, deposit_profiles, traders, traders_eth)
    logging.info(f'Deposit elapsed {time.time() - now} logs {deposit_logs}')

    # partial withdrawals to leave tokens on erc20 bridge
    withdrawal_profiles = [(0, 2), (1, 10)]
    now = time.time()
    withdrawal_logs = prep_data.pool_erc20Withdrawals(context, withdrawal_profiles, traders, traders_eth)
    logging.info(f'Withdrawal elapsed {time.time() - now} logs {withdrawal_logs}')

    logging.info("LNL Generate data step - end %s secs" % (get_time() - test_start))

    # Just before we end, we need to make sure that the epoch length is slightly saner.
    # We want to check all intervening epochs for delegations and rewards, and the resume/restart process may take a
    # couple of minutes. Let's set to 15 seconds, which should ensure we have *some* epochs between, but not too many.
    extra_network_params = [
        {"proposer": proposers[1], "keyChange": "validators.epoch.length",
         "valChange": "15s", "enactTimeOffset": 16, "voteVal": "Y", "state": "Enacted"},
    ]
    lnlMod.update_network_parameters(context, extra_network_params)
    utils.wait_until_epoch_length_updated(apiMod.getEpochData, 15)
    pre_checkpoint_rewards_check()
    logging.info("\n" * 3)

    lnlMod.save_restart_data(context, output_folder, network_params_proposals, deposit_profiles, delegation_profile,
                             proposers)


def pre_checkpoint_rewards_check():
    """
    Check that rewards are being paid. We'll check that they're being paid the correct rate post checkpoint.
    """
    r_balance = apiMod.get_api_asset_reward_pool()
    assert r_balance < 100000000000000000000, "Rewards not being paid out pre-checkpoint."
    assert r_balance > 99999999999999000000, "Expected more tokens to be available in the pool at this point."


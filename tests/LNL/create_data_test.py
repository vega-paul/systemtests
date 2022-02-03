import time
from timeit import default_timer as get_time
import pytest
from modules.utils import utils
from modules.lnlMod import lnlMod
from definitions import ROOT_DIR
from modules.smartContractsMod import stakingMod
from pathlib import Path
from settings import *
import logging

from managers import layer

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

    lnlMod.setup_reward_pool(context)

    stakeholder_type = ("valid_proposer", 2, context["spam_protection_proposal_min_tokens"])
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
        (proposers[0], proposers[1], 10, 12, 0, "Y", "Enacted", "validators.epoch.length", "1m"),
        (proposers[1], proposers[0], 10, 36000, 0, "Y", "Passed", "reward.staking.delegation.maxPayoutPerParticipant",
         "1"),
        (proposers[1], proposers[0], 10, 36000, 0, "Y", "Passed", "governance.proposal.updateMarket.maxEnact",
         "1760h0m0s")
    ]
    prop_ids = prep_data.pool_np_proposals(context, network_params_proposals, a_sync=True)
    # setup_assets()

    # delegations to nodes
    min_stake_for_proposals = lnlMod.get_minimum_stake_for_proposals()
    delegation_profile = [(0, 0, min_stake_for_proposals), (1, 1, min_stake_for_proposals)]
    delegation_hashs = prep_data.pool_delegations(context, delegation_profile, proposers, a_sync=True)
    logging.info(f'Delegation hashs returned from core {delegation_hashs}')

    traders_eth = [stakingMod.get_eth_accounts()[x] for x in range(5,7)]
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

    logging.info(f"Reset validators.epoch.length")
    network_params_proposals = [
        {"proposer": proposers[1], "keyChange": "validators.epoch.length",
         "valChange": "5s", "enactTimeOffset": 12, "voteVal": "Y", "state": "Enacted"},
    ]
    lnlMod.update_network_parameters(context, network_params_proposals)

    logging.info("LNL Generate data step - end %s secs" % (get_time() - test_start))

    np_proposal_ids = prop_ids.get()
    logging.info(f"NP proposals completed - {np_proposal_ids}")
    utils.pause_until_new_epoch()

    logging.info("\n" * 3)

    lnlMod.save_restart_data(context, output_folder, network_params_proposals, deposit_profiles, delegation_profile,
                             proposers)


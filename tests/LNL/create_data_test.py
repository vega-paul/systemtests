from timeit import default_timer as get_time
import pytest
from modules.walletMod import walletsMod
from modules.utils import utils
from modules.smartContractsMod import stakingMod
from modules.apiMod import apiMod
from modules.lnlMod import lnlMod
from definitions import ROOT_DIR
from pathlib import Path
from settings import *
import logging


@pytest.mark.lnl_create
def test_lnl_create(
        context):

    # # users/wallets
    logging.info("Setting up traders/wallets - start")

    start = get_time()
    traders = []
    users_to_create = 10
    walletsPubKeys = {}
    for u in range(users_to_create):
        r_user = utils.stringRand(10)
        pubKey = walletsMod.wallet_create_auth(r_user, good_pass)
        walletsPubKeys[r_user] = pubKey
        logging.info("Setup User %s pubkey %s" % (r_user, pubKey))
    context["walletsPubKeys"] = walletsPubKeys
    logging.info("Setting up traders/wallets - end %s secs" % (get_time() - start))

    output_folder =Path(
        os.getenv('SYSTEM_TESTS_LNL_STATE', ROOT_DIR + 'tests/LNL/system_state')
    )

    stats = apiMod.get_api_statistics()
    logging.info(f"Current block {stats.statistics.block_height}")
    
    lnlMod.clean_output_folder(output_folder)

    logging.info("LNL Generate data step - start")
    test_start = get_time()

    lnlMod.setup_reward_pool(context)

    lnlMod.setup_users_and_wallets(context, users_to_create=10)

    # set up staking balances
    min_stake_for_proposals = lnlMod.get_minimum_stake_for_proposals()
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
    lnlMod.update_network_parameters(context, network_params_proposals)

    # await setup_assets()

    # delegations
    min_stake_for_proposals = lnlMod.get_minimum_stake_for_proposals()
    delegation_profile = [{'node': 0, 'trader': 0, 'vega_tokens': min_stake_for_proposals},
                          {'node': 1, 'trader': 1, 'vega_tokens': min_stake_for_proposals}]
    stakingMod.delegate_stake_to_nodes(context, delegation_profile, proposers)

    # # erc20 balances
    # # token deposits erc20 bridge
    deposit_profiles = [{"proposer": 2, "tokens": 4},
                        {"proposer": 3, "tokens": 20}]
    token_instance = stakingMod.contract_info()["token"][0]
    ERC20_asset_id = lnlMod.make_erc20_deposits(context, token_instance, deposit_profiles, proposers, proposers_eth)

    # partial withdrawals to leave tokens on erc20 bridge
    withdrawal_profiles = [{"proposer": 2, "tokens": 2},
                           {"proposer": 3, "tokens": 10}]
    lnlMod.make_erc20_withdrawals(context, ERC20_asset_id, proposers, token_instance, proposers_eth, withdrawal_profiles)

    logging.info("LNL Generate data step - end %s secs" % (get_time() - test_start))

    logging.info("Need to wait for next two epoch to ensure pending rewards")
    utils.pause_until_new_epoch()
    utils.pause_until_new_epoch()
    logging.info("\n" * 3)

    lnlMod.save_restart_data(context, output_folder, network_params_proposals, deposit_profiles, delegation_profile, proposers)

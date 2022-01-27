import logging
import time
from pathlib import Path
import pytest
from definitions import ROOT_DIR
from modules.apiMod import apiMod
from modules.lnlMod import lnlMod
from modules.utils import utils


@pytest.mark.lnl_assert
def test_lnl_check(
    context,
    checkpoint_loaded,
    checkpoint_delegations,
    ):
    logging.info("Setting input folder %s" % lnlMod.input_folder)
    logging.info("Retrieve and compare data using APIs from new network")

    filename = lnlMod.input_folder / 'epoch.txt'
    epoch_info = filename.read_text().split(",")
    reward_epoch_start = int(epoch_info[0])

    ##########################
    # check delegations/rewards
    ##########################
    # Expect global reward balance to be zero immediately after chekpoint reload. This is because we pay out once per epoch
    # And will have passed the end of an epoch during the restart (these tests use a short epoch).
    # We'll check again later, after topping up the account, to be sure rewards still work post-checkpoint load.
    reward_result = lnlMod.check_the_rewards(0, checkpoint_delegations, reward_epoch_start, expect_rewards=False)

    ##########################
    # ensure we can retrieve pending delegations for future epochs
    ##########################
    logging.info("")
    current_epoch = apiMod.getEpochData().epoch.seq
    pending_delegation_result = len(apiMod.get_api_delegations(epoch_seq=current_epoch + 1)) > 0
    if pending_delegation_result:
        logging.info(
            f"{pending_delegation_result} Pending Delegations are found next epoch {current_epoch+1}")
    else:
        logging.info(f"!!!!!!!!!!!!!!!!Pending Delegations are not found for next epoch {current_epoch+1}")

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

    ##########################
    # check that current and next epoch delegations are same for one party/delegation combo
    # no forced undelegation was made because of not having sufficient stake to cover the delegation
    ##########################
    logging.info("Confirm no forced undelegation was made because of not having sufficient stake to cover the delegation")
    current_epoch = apiMod.getEpochData().epoch.seq
    curr_delegation = apiMod.get_api_delegations(epoch_seq=current_epoch)["delegations"][0]
    party = curr_delegation["party"]
    nodeId = curr_delegation["nodeId"]
    delegation_amount = curr_delegation["amount"]
    utils.pause_until_new_epoch()
    new_epoch = apiMod.getEpochData().epoch.seq
    curr_delegation = apiMod.get_api_delegations(epoch_seq=new_epoch,
                                          party=party,
                                          node_id=nodeId)["delegations"][0]
    rolled_delegation_amount = curr_delegation["amount"]
    if rolled_delegation_amount != delegation_amount:
        matching_delegation_result = False
        logging.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Delegations across epochs are not matching {delegation_amount} and {rolled_delegation_amount}")
    else:
        matching_delegation_result = True
        logging.info(f"Delegations across epochs are matching {delegation_amount} and {rolled_delegation_amount}")

    new_reward_result = check_can_accrue_new_rewards(context, checkpoint_delegations)

    assert all([reward_result,
                stake_result,
                parties_result,
                np_result, accounts_result,
                pending_delegation_result,
                matching_delegation_result,
                new_reward_result,
                ]), \
        "AT LEAST ONE API DATASET MISMATCHES AFTER CHECKPOINT LOAD - INVESTIGATE"
    logging.info("NO MISMATCHES BETWEEN API DATASETS AFTER CHECKPOINT LOAD  - WE'RE GOOD!")

def check_can_accrue_new_rewards(context, checkpoint_delegations):
    # Check rewards again now that we're in a new epoch. This enables us to check that the network is capable of handing
    # out new rewards after it restarts.
    new_epoch = apiMod.getEpochData().epoch.seq
    lnlMod.setup_reward_pool(context)
    # It takes some time for the rewards to go in. Not easy to reliably detects when this happens right now, so
    # just confirm we see some rewards in an epoch fairly soon.
    timeout=30
    now = time.time()
    new_reward_result = False
    while time.time() < now + timeout and not new_reward_result:
        new_reward_result = lnlMod.check_the_rewards(
            0,
            lnlMod._convert_chk_deles_to_unique_current_set(checkpoint_delegations, new_epoch),
            new_epoch,
            skip_global=True, # Skip this check because we don't quite know when the balance will go in
            )
        if new_reward_result:
            break
        else:
            logging.info(f"Didn't find rewards yet. Waiting up to {int((now+timeout)-time.time())} seconds.")
            time.sleep(1)
    return new_reward_result

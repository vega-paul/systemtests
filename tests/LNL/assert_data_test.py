import json
import logging
import pytest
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
    # Need to know when the checkpoint was taken, since we can't query back in time past then.
    # The number stored in reward_epoch_start
    reward_epoch_start = get_checkpoint_epoch()
    check_epoch_data(reward_epoch_start, epoch_info)

    ##########################
    # check delegations/rewards
    ##########################
    # Expect global reward balance to be zero immediately after checkpoint reload. This is because we pay out once per epoch
    # And will have passed the end of an epoch during the restart (these tests use a short epoch).
    # We'll check again later, after topping up the account, to be sure rewards still work post-checkpoint load.
    reward_result = lnlMod.check_the_rewards(99999999999990000000,  # A rough number we should be definitely larger than
                                             checkpoint_delegations,
                                             reward_epoch_start,
                                             skip_global=True,
                                             expect_rewards=True,
                                             global_greater_than=True,  # Dealing with lots of epochs. Being course.
                                             )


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
    accounts_result = lnlMod.check_account_balances(epoch_info[0])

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

    new_reward_result = lnlMod.check_can_accrue_new_rewards(context, checkpoint_delegations)

    assert all([reward_result,
                stake_result,
                parties_result,
                np_result,
                accounts_result,
                pending_delegation_result,
                matching_delegation_result,
                new_reward_result,
                ]), \
        "AT LEAST ONE API DATASET MISMATCHES AFTER CHECKPOINT LOAD - INVESTIGATE"
    logging.info("NO MISMATCHES BETWEEN API DATASETS AFTER CHECKPOINT LOAD  - WE'RE GOOD!")

def check_epoch_data(checkpoint_epoch, epoch_info):
    # Expect to be several epochs down the line, since several 5s epochs passed during the checkpoint downtime.
    last_epoch_data = apiMod.getEpochData(id=checkpoint_epoch)

    last_epoch_num = last_epoch_data.epoch.seq
    last_epoch_start = float(last_epoch_data.epoch.timestamps.start_time) / 1000000000
    last_epoch_expiry = float(last_epoch_data.epoch.timestamps.expiry_time) / 1000000000
    last_epoch_end = float(last_epoch_data.epoch.timestamps.end_time) / 1000000000

    # Check that the info saved by the create step at least vaguely matches the checkpoint data. (It won't be precise,
    # since the create step doens't control when the checkpoint is taken).
    # This is effectively a sanity check that the epoch save didn't save a completely silly epoch start/expiry.
    assert last_epoch_start - float(epoch_info[1]) < 120
    assert last_epoch_expiry - float(epoch_info[2]) < 120

    new_epoch_data = apiMod.getEpochData()
    new_epoch = new_epoch_data.epoch.seq
    logging.info(f"Checking now interruption to epochs since {last_epoch_num}. Currently at {new_epoch}")
    logging.info(f"Old End: {last_epoch_end}, Expiry: {last_epoch_expiry}")
    for i in range(last_epoch_num + 1, new_epoch + 1):
        new_epoch_data = apiMod.getEpochData(id=i)
        new_epoch = new_epoch_data.epoch.seq
        new_epoch_start = float(new_epoch_data.epoch.timestamps.start_time) / 1000000000
        new_epoch_expiry = float(new_epoch_data.epoch.timestamps.expiry_time) / 1000000000
        logging.info(f"Next epoch num: {new_epoch}")
        logging.info(f"New start: {new_epoch_start}")
        logging.info(f"New expiry: {new_epoch_expiry}")
        logging.info(f"New start minus old expiry {new_epoch_start - last_epoch_expiry}")
        assert new_epoch == last_epoch_num + 1
        assert new_epoch_start - last_epoch_expiry < 10  # All epochs start 1s after end of last one.
        assert last_epoch_end == new_epoch_start
        assert new_epoch_expiry - new_epoch_start == 15  # These tests use a 15s epoch
        last_epoch_num = new_epoch
        last_epoch_expiry = new_epoch_expiry
        last_epoch_end = float(new_epoch_data.epoch.timestamps.end_time) / 1000000000

def get_checkpoint_epoch():
    """Return the epoch number saved in the checkpoint"""
    # Go find the checkpoint we actually used to restart the network
    latest_checkpoint = lnlMod.get_latest_checkpoint(resume_cp_dir=True)
    # Turn that into json.
    lnlMod.convert_to_json(latest_checkpoint)
    with open(lnlMod.INTERMEDIATE_JSON, 'r') as json_file:
        cp_json = json.load(json_file)
    return int(cp_json["epoch"]["seq"])

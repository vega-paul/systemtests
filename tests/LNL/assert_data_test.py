import time
from pathlib import Path
from deepdiff import DeepDiff
from definitions import ROOT_DIR
from modules.utils import utils
from modules.apiMod import apiMod
from modules import grpc_stub_trd_data
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
import os
import logging
import pytest
import json

from .create_data_test import setup_reward_pool

input_folder = Path(
    os.getenv('SYSTEM_TESTS_LNL_STATE', ROOT_DIR / 'tests/LNL' / 'system_state')
)


@pytest.mark.lnl_assert
def test_lnl_check(
    context,
    checkpoint_loaded,
    checkpoint_delegations,
    ):
    logging.info("Setting input folder %s" % input_folder)
    logging.info("Retrieve and compare data using APIs from new network")

    filename = input_folder / 'epoch.txt'
    epoch_info = filename.read_text().split(",")
    reward_epoch_start = int(epoch_info[0])

    ##########################
    # check delegations/rewards
    ##########################
    # Expect global reward balance to be zero immediately after chekpoint reload. This is because we pay out once per epoch
    # And will have passed the end of an epoch during the restart (these tests use a short epoch).
    # We'll check again later, after topping up the account, to be sure rewards still work post-checkpoint load.
    reward_result = check_the_rewards(0, checkpoint_delegations, reward_epoch_start)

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
    stake_result = check_stake_linkings()

    ##########################
    # check parties
    ##########################
    parties_result = check_parties()

    ##########################
    # check accounts
    ##########################
    accounts_result = check_account_balances()

    ##########################
    # check network parameters
    ##########################
    np_result = check_nps()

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

    # Check rewards again now that we're in a new epoch. This enables us to check that the network is capable of handing
    # out new rewards after it restarts.
    setup_reward_pool(context)
    # Grab the epoch number again. The last steps may have taken some time, and we expect rewards in the current epoch.
    new_epoch = apiMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch() # Wait for the next epoch, then check they were there.
    # As such, we already expect the global reward balance to be zero because it was paid out.
    new_reward_result = check_the_rewards(0, _convert_chk_deles_to_unique_current_set(checkpoint_delegations, new_epoch), new_epoch)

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


def get_LNL_load_checkpoint_timeout():
    # Annoyingly have to do this in two steps, since an explicitly set empty string would override a default passed
    # to os.getenv(). Test for empty string, return default if not. (Explicitly setting to '0' is still respected)
    timeout = os.getenv("SYSTEM_TESTS_LNL_LOAD_TIMEOUT", '')
    if not timeout:
        timeout = 15*60
    return int(timeout)

@pytest.fixture(scope="session")
def checkpoint_loaded(
    checkpoint_delegations,
    ):
    # We currently use the delegations check as a proxy to check that the checkpoint is loaded.
    # Delegations are (currently) the last thing to be loaded by the network, out of the things we currently create in
    # the create portion of the test, so we check these first, and thus "know" that the rest
    # of the data should be ready to test. This means that in a failure case we'd be a little slower to fail, but is
    # the fastest way to reliably detect the network is ready. Later, when available, we should query a Vega API for 
    # this information.
    timeout = get_LNL_load_checkpoint_timeout()
    current_epoch = apiMod.getEpochData().epoch.seq

    # The current format of saved delegations is a list of delegations repeated over several epochs.
    # The speed of epochs means we may not actually see those specific delegations when we request from the API,
    # We only need to check the correct set is available for one epoch to be happy we've loaded them.
    chosen_epoch = checkpoint_delegations[0]['epochSeq']
    expected_delegations = _convert_chk_deles_to_unique_current_set(checkpoint_delegations, chosen_epoch)

    now = time.time()
    delegations_result = False
    while (time.time() < timeout + now) and delegations_result is False:
        try:
            # No expected rewards, since global reward pool will be empty,
            delegations_result = check_delegations(expected_delegations, current_epoch, do_reward_check=False)
            if not delegations_result:
                logging.info("Found a mismatch in delegations. Hoping this is because the test network is not live yet.")
            else:
                logging.info("Delegations check successful. Network is up. Test can proceed.")
                break
        except AssertionError as e:
            # Sometimes the underlying function asserts, sometimes it just returns a bool.
            logging.info(f"Ignoring assertion error while waiting for network start: \n{e}")

        logging.info("Max wait before marking as fail: {0} seconds".format(int(timeout - (time.time() - now))))
        time.sleep(1)

    assert time.time() < timeout + now, "Timed out waiting for checkpoint load."

def _convert_chk_deles_to_unique_current_set(delegations, chosen_epoch):
    # Get a unique set. Say they apply to the chosen epoch.
    selection_epoch = delegations[0]['epochSeq']
    delegations = [dele for dele in delegations if dele['epochSeq'] == selection_epoch]
    for dele in delegations:
        dele['epochSeq'] = chosen_epoch
    return delegations

@pytest.fixture(scope="session")
def checkpoint_delegations():
    filename = input_folder / 'delegations.json'
    delegations_json = json.loads(filename.read_bytes())
    checkpoint_delegations = delegations_json["delegations"]
    return checkpoint_delegations


def check_stake_linkings():
    check_stake_linkings_success = True
    with open(input_folder / 'partiesStakeLinkings.json') as psl_file:
        psl_data = json.load(psl_file)
        with open(input_folder / "restored_partiesStakeLinkings.json", mode='w', encoding='utf-8') as json_output:
            json.dump([], json_output)

        if psl_data is []:
            return False

        for psl in psl_data:
            stake_record = psl["stakeLinkings"]
            pubkey = stake_record[0]["party"]
            logging.info(f"Comparing stake linkings for {pubkey}")

            new_parties_stake_linkings_json = apiMod.get_parties_stake_linkings(partyId=pubkey)
            with open(input_folder / 'restored_partiesStakeLinkings.json') as feedsjson:
                data = json.load(feedsjson)

            data.append(new_parties_stake_linkings_json)
            with open(input_folder / f"restored_partiesStakeLinkings.json", mode='w+', encoding='utf-8') as json_output:
                json_output.write(json.dumps(data, indent=2))

            mismatch = json_compare(new_parties_stake_linkings_json["stakeLinkings"], stake_record,
                                    exclude=["id", "finalizedAt"])

            if mismatch:
                check_stake_linkings_success = False
                logging.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!stake_linkings for {pubkey} mismatch")
            else:
                logging.info(f"stake_linkings for {pubkey} match")

    return check_stake_linkings_success


def check_account_balances():
    check_account_balances_success = True
    with open(input_folder / 'accounts.json') as acc_file:
        acc_data = json.load(acc_file)
        with open(input_folder / "restored_accounts.json", mode='w', encoding='utf-8') as json_output:
            json.dump([], json_output)

        if acc_data is []:
            return False

        for acc in acc_data:
            accounts = acc["accounts"][0]
            pubkey = accounts["owner"]
            logging.info(f"Comparing account balances for {pubkey}")
            with open(input_folder / 'restored_accounts.json') as feedsjson:
                data = json.load(feedsjson)

            new_accounts_json = apiMod.get_api_accounts(partyId=pubkey)
            data.append(new_accounts_json)
            with open(input_folder / f"restored_accounts.json", mode='w+', encoding='utf-8') as json_output:
                json_output.write(json.dumps(data, indent=2))

            if new_accounts_json["accounts"][0]["balance"] != accounts["balance"]:
                check_account_balances_success = False
                logging.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Account balances for key {pubkey} mismatch")
            else:
                logging.info(f"Account balances for key {pubkey} match")
    return check_account_balances_success


def check_parties():
    check_parties_success = True
    filename = input_folder / 'parties.json'
    parties_json = json.loads(filename.read_bytes())
    new_parties_json = apiMod.get_api_parties()

    (input_folder / "restored_parties.json").write_text(
        json.dumps(new_parties_json)
    )
    party_list = parties_json["parties"]
    if party_list is [] or len(new_parties_json) is []:
        check_parties_success = False
        return

    for party in party_list:
        if party in new_parties_json["parties"]:
            logging.info(f"Party {party} match")
        else:
            logging.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Party {party} mismatch")
            check_parties_success = False
    return check_parties_success

  
def check_the_rewards(global_reward_balance, checkpoint_delegations, reward_epoch_start, skip_global=False):
    check_the_rewards_success = True
    if not skip_global:
        reward_balance = apiMod.get_api_asset_reward_pool()
        assert int(reward_balance) == global_reward_balance, f"Reward balance has not been restored {reward_balance}"
        logging.info(f"Reward balance has been restored {reward_balance}")

    # Check all the delegations in the checkpoint file are there
    assert check_delegations(checkpoint_delegations)

    # Now check that any additional epochs are also present, if we missed those.
    # No need to check rewards, since the balance will have been 0.
    current_epoch = apiMod.getEpochData().epoch.seq
    for i in range(reward_epoch_start, current_epoch+1):
        logging.info(f"Checking deles for {i} until {current_epoch}")
        assert check_delegations(_convert_chk_deles_to_unique_current_set(checkpoint_delegations, i), do_reward_check=False)

    # Collect node ids so that we know which nodes have pending rewards.
    nodes_to_check = set()
    for nodeid in [dele["nodeId"] for dele in checkpoint_delegations]:
        nodes_to_check.add(nodeid)
    for node in nodes_to_check:
        # check node party for validator rewards
        node_pubkey = apiMod.get_node_details(node=node)["pubKey"]
        found_rewards = check_rewards(reward_epoch_start, node_pubkey)
        if not found_rewards:
            check_the_rewards_success = False
            logging.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Cant find rewards for node pk {node_pubkey}")
    return check_the_rewards_success

def check_delegations(expected_delegations, epoch=None, do_reward_check=False):
    # Will return success if we find no failures
    check_the_delegations_success = True

    new_delegations_json = apiMod.get_api_delegations(epoch_seq=epoch)
    new_delegations_json = new_delegations_json["delegations"]
    (input_folder / "restored_delegations.json").write_text(
        json.dumps(new_delegations_json)
    )
    for dele in expected_delegations:
        party = dele["party"]
        nodeId = dele['nodeId']
        amt = dele["amount"]

        found_dele = False
        for r_dele in new_delegations_json:
            r_party = r_dele["party"]
            r_nodeId = r_dele['nodeId']
            r_amt = r_dele["amount"]
            if party == r_party and nodeId == r_nodeId and amt == r_amt:
                found_dele = True
                found_rewards = check_rewards(dele['epochSeq'], party)
                if do_reward_check:
                    if not found_rewards:
                        logging.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Didn't find expected rewards for {party}.")
                        return False
                    else:
                        break
        if not found_dele:
            logging.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Cant find delegation {dele}")
            check_the_delegations_success = False
            break
    return check_the_delegations_success

def check_nps():
    check_nps_success = True
    # Get list of network params to override from the original genesis file
    with open(ROOT_DIR / 'docker/zero-genesis.json') as f:
        genesis = json.load(f)
        np = genesis["app_state"]["network_parameters"]
        network_params_to_override = genesis["app_state"]["network_parameters_checkpoint_overwrite"]
        logging.info(f"List of Network Params to override from genesis {network_params_to_override} !")

    filename = input_folder / 'networkparams.json'
    networkparams_json = json.loads(filename.read_bytes())
    new_networkparams_json = apiMod.GetNetworkParams()

    if new_networkparams_json is []:
        return False

    (input_folder / "restored_networkparams.json").write_text(
        json.dumps(new_networkparams_json)
    )

    if ordered(new_networkparams_json["networkParameters"]) != ordered(networkparams_json["networkParameters"]):
        # If mismatches are found, check if they are the ones that are to be overridden
        ddiff = DeepDiff(networkparams_json, new_networkparams_json, view="tree", ignore_order=True,
                         report_repetition=True)
        network_params_with_difference = ddiff["values_changed"]
        # For the list of network params which are different, get the network param key and check if its in the override list
        for i in range(len(network_params_with_difference)):
            changes = list(network_params_with_difference)[i]
            logging.info(f"Network Param mismatching values {changes}")
            network_param_changed = changes.up.t1["key"]
            logging.info(f"Network Param key that mismatches  {network_param_changed}")
            # If the network param key is NOT in the list of network params to override - then fail the test
            if network_param_changed not in network_params_to_override:
                logging.info(
                    f"Network param {network_param_changed} not restored correctly after checkpoint load - network param value mismatch !!!")
                check_nps_success = False
            else:
                if str(np[network_param_changed]) == str(changes.t2):
                    logging.info(
                        f"Network param {network_param_changed} value has been overridden from genesis file as per genesis config.")
                else:
                    check_nps_success = False
                    logging.info(
                        f"Network param {network_param_changed} value has NOT been overridden from genesis file as per genesis config.")
        if check_nps_success == False:
            logging.info(ddiff)
            logging.info("!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Network Params mismatch")
    else:
        logging.info("Network Params match!")

    return check_nps_success


def ordered(obj):
    if isinstance(obj, dict):
        return sorted((k, ordered(v)) for k, v in obj.items())
    if isinstance(obj, list):
        return sorted(ordered(x) for x in obj)
    else:
        return obj


def json_compare(json1, json2, exclude=None, mismatch=False):
    mismatch = False
    # If we've been given a list, return the iterated result.
    if type(json1) == list:
        for j1, j2 in zip(json1, json2):
            mismatch = mismatch or json_compare(j1, j2, exclude=exclude)
        return mismatch

    # Otherwise...
    # Compare all keys
    for key in json1.keys():
        # if key exist in json2:
        if exclude is not None:
            if key in exclude:
                continue
        if key in json2.keys():
            # If subjson
            if type(json1[key]) == list or type(json1[key]) == dict:
                mismatch = mismatch or json_compare(json1[key], json2[key], exclude=exclude)
            else:
                if json1[key] != json2[key]:
                    logging.info('FAIL Compare--->%s key values ***MISMATCH*** %s %s' % (key, json1[key], json2[key]))
                    mismatch = True
                else:
                    logging.info("OK Compare--->%s key values %s %s match" % (key, json1[key], json2[key]))
        else:
            logging.info("***MISMATCH*** Comparing json found a missing key %s in json2" % (key))
            mismatch = True

        if 'mismatch' in locals():
            if mismatch:
                logging.info(json1)
                logging.info(json2)
    return mismatch


def check_rewards(reward_epoch_start, party):
    rd = apiMod.get_rewards(party)
    if not rd:
        return 0

    logging.info(f"Searching for accrued rewards for delegator {party} after epoch {reward_epoch_start}")

    number_of_rewards = 0
    for epoch_reward in rd:
        if int(epoch_reward.get('epoch')) < int(reward_epoch_start):
            continue
        else:
            number_of_rewards += 1

    logging.info(f"Delegator {party} has {number_of_rewards} rewards after restore epoch {reward_epoch_start}")
    return number_of_rewards

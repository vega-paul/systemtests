import os
from datetime import datetime
import json

from deepdiff import DeepDiff
from timeit import default_timer as get_time
from pathlib import Path
import subprocess
import time
from modules.acctsMod import accountsMod
from modules.rewardMod import rewardMod
from modules.rewardMod.rewardMod import get_api_rewards, setup_reward_pool
from settings import *
from modules.govMod import governMod
from modules.networkMod import networkMod
from modules.walletMod import walletsMod
from modules.utils import utils
from modules.vegacapsule import network, commands

input_folder = Path(os.getenv("SYSTEM_TESTS_LNL_STATE", pathlib.Path(f"{ROOT_DIR}/tests/LNL/system_state")))
INTERMEDIATE_JSON = "checkpoint-resume.json"


##############################################################
# Helper functions for create_test


def clean_output_folder(output_folder):
    logging.info("Clearing output folder %s" % output_folder)
    output_folder.mkdir(parents=True, exist_ok=True)
    [f.unlink() for f in output_folder.glob("*") if f.is_file()]


def setup_assets():
    pass


def save_restart_data(
    context, output_folder, network_params_proposals, deposit_profiles, delegation_profile, proposers
):
    #
    # # run APIS to extract data for checking
    logging.info("Output json data - start")
    json_start = get_time()
    # write epoch data - this the first new epoch after delegations
    epoch_data = networkMod.getEpochData()
    epoch_start = float(epoch_data.epoch.timestamps.start_time) / 1000000000
    epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
    cur_epoch = epoch_data.epoch.seq

    (output_folder / "epoch.txt").write_text(str(cur_epoch) + "," + str(epoch_start) + "," + str(epoch_expiry))
    parties_json = networkMod.get_api_parties()
    (output_folder / "parties.json").write_text(json.dumps(parties_json))
    networkparams_json = networkMod.GetNetworkParams()
    (output_folder / "networkparams.json").write_text(json.dumps(networkparams_json))
    with open(output_folder / "network_params_proposals.txt", "w") as f:
        f.write(" ".join(str(tp) for tp in network_params_proposals) + "\n")
    delegations_json = networkMod.get_api_delegations()
    (output_folder / "delegations.json").write_text(json.dumps(delegations_json))
    with open(output_folder / f"accounts.json", mode="w", encoding="utf-8") as json_output:
        json.dump([], json_output)
    for dep in deposit_profiles:
        with open(output_folder / f"accounts.json") as feedsjson:
            data = json.load(feedsjson)

        trader = proposers[dep[1]]
        pubKey = context["pubkeys"][trader]
        accounts_json = accountsMod.get_api_accounts(party_id=pubKey, epoch_safe=True)

        data.append(accounts_json)
        with open(output_folder / f"accounts.json", mode="w+", encoding="utf-8") as json_output:
            json_output.write(json.dumps(data, indent=2))
    with open(output_folder / f"partiesStakeLinkings.json", mode="w", encoding="utf-8") as json_output:
        json.dump([], json_output)
    for delegate in delegation_profile:
        with open(output_folder / f"partiesStakeLinkings.json") as feedsjson:
            data = json.load(feedsjson)
        trader = proposers[delegate[1]]
        pubKey = context["pubkeys"][trader]
        response = networkMod.get_parties_stake_linkings(partyId=pubKey)
        data.append(response)
        with open(output_folder / f"partiesStakeLinkings.json", mode="w+", encoding="utf-8") as json_output:
            json_output.write(json.dumps(data, indent=2))
    reward_bal = rewardMod.get_api_asset_reward_pool()
    logging.info(f"Final reward balance before shutdown {reward_bal}")
    logging.info("Output json data - end %s secs" % (get_time() - json_start))


def update_network_parameters(context, network_params_proposals):
    logging.info("Adjust parameters - start")
    start = get_time()

    responses = []
    for np in network_params_proposals:
        result = governMod.param_change(
            context,
            proposer=np["proposer"],
            voter=np["proposer"],
            enactTimeOffset=np["enactTimeOffset"],
            keyChange=np["keyChange"],
            valChange=np["valChange"],
            state=np["state"],
        )

        responses.append(result)
    for prop_id in responses:
        assert prop_id is not None and not "", f"No proposal ID found"
    logging.info("Adjust parameters - end %s secs" % (get_time() - start))
    logging.info("\n" * 3)


def setup_users_and_wallets(context, users_to_create=1):
    # # users/wallets
    logging.info("Setting up traders/wallets - start")
    start = get_time()
    traders = []

    pubkeys = {}
    for u in range(users_to_create):
        r_user = utils.stringRand(10)
        pubKey = walletsMod.wallet_create_auth(r_user, good_wallet_pass())
        pubkeys[r_user] = pubKey
        logging.info("Setup User %s pubkey %s" % (r_user, pubKey))
    context["pubkeys"] = pubkeys
    logging.info("Setting up traders/wallets - end %s secs" % (get_time() - start))


##############################################################
# Helper functions for assert_test


def get_LNL_load_checkpoint_timeout():
    # Annoyingly have to do this in two steps, since an explicitly set empty string would override a default passed
    # to os.getenv(). Test for empty string, return default if not. (Explicitly setting to '0' is still respected)
    timeout = os.getenv("SYSTEM_TESTS_LNL_LOAD_TIMEOUT", "")
    if not timeout:
        timeout = 15 * 60
    return int(timeout)


def check_stake_linkings():
    check_stake_linkings_success = True
    with open(input_folder / "partiesStakeLinkings.json") as psl_file:
        psl_data = json.load(psl_file)
        with open(input_folder / "restored_partiesStakeLinkings.json", mode="w", encoding="utf-8") as json_output:
            json.dump([], json_output)

        if psl_data is []:
            return False

        for psl in psl_data:
            stake_record = psl["stakeLinkings"]
            pubkey = stake_record[0]["party"]
            logging.info(f"Comparing stake linkings for {pubkey}")

            new_parties_stake_linkings_json = networkMod.get_parties_stake_linkings(partyId=pubkey)
            with open(input_folder / "restored_partiesStakeLinkings.json") as feedsjson:
                data = json.load(feedsjson)

            data.append(new_parties_stake_linkings_json)
            with open(input_folder / f"restored_partiesStakeLinkings.json", mode="w+", encoding="utf-8") as json_output:
                json_output.write(json.dumps(data, indent=2))

            mismatch = json_compare(
                new_parties_stake_linkings_json["stakeLinkings"], stake_record, exclude=["id", "finalizedAt"]
            )

            if mismatch:
                check_stake_linkings_success = False
                logging.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!stake_linkings for {pubkey} mismatch")
            else:
                logging.info(f"stake_linkings for {pubkey} match")

    return check_stake_linkings_success


def check_account_balances(data_save_epoch):
    check_account_balances_success = True
    with open(input_folder / "accounts.json") as acc_file:
        acc_data = json.load(acc_file)

    if acc_data is []:
        return False

    # We're going to save the new account data later, to make it easier to find out what happened
    newaccounts = []
    for party in acc_data:
        # Each party can have multiple accounts saved.
        pre_check_accounts = party["accounts"]
        # Grab the current accounts from the networkMod.
        pubkey = pre_check_accounts[0]["owner"]
        new_accounts_json = accountsMod.get_api_accounts(party_id=pubkey, epoch_safe=True)["accounts"]
        newaccounts.append(new_accounts_json)

        for pre_check_account in pre_check_accounts:
            # Grab the corresponding account from the accounts returned by the API.
            new_account = [a for a in new_accounts_json if a["asset"] == pre_check_account["asset"]]
            assert len(new_account) == 1, "Test not coded to cope with more than one account for an asset"
            new_account = new_account[0]
            # Now check that it all matches.
            logging.info(f"Comparing account balances for {pubkey}")
            # Notably the new balance will be different to the value stored in the file for the VEGA token,
            # due to rewards being distributed. We know which epoch we took the balance, we know what epoch
            # it is now, so we know how many rewards it should have been given.
            if pre_check_account["asset"] == networkMod.return_VEGA_asset_details()[1]:
                # We need extra 1000 tokens per epoch.
                extra_rewards = ((networkMod.getEpochData().epoch.seq - int(data_save_epoch))) * 1000
                logging.info(f"Compensating for extra rewards in VEGA token account. Adding {extra_rewards} tokens.")
                pre_check_account["balance"] = str(int(pre_check_account["balance"]) + extra_rewards)

            if new_account["balance"] != pre_check_account["balance"]:
                check_account_balances_success = False
                logging.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Account balances for key {pubkey} mismatch")
                logging.info(f"New account: {new_account}, Old account: {pre_check_account}")
            else:
                logging.info(f"Account balances for party: {pubkey} asset: {pre_check_account['asset']} match")

    # Save the data before we return the result
    with open(input_folder / f"restored_accounts.json", mode="w+", encoding="utf-8") as json_output:
        json_output.write(json.dumps(newaccounts, indent=2))

    return check_account_balances_success


def check_parties():
    check_parties_success = True
    filename = input_folder / "parties.json"
    parties_json = json.loads(filename.read_bytes())
    new_parties_json = networkMod.get_api_parties()

    (input_folder / "restored_parties.json").write_text(json.dumps(new_parties_json))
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


def check_the_rewards(
    global_reward_balance,
    checkpoint_delegations,
    reward_epoch_start,
    skip_global=False,
    expect_rewards=True,
    global_greater_than=False,
):
    check_the_rewards_success = True
    if not skip_global:
        reward_balance = rewardMod.get_api_asset_reward_pool()
        logging.info(reward_balance)
        err_msg = f"Reward balance has not been restored {reward_balance}"
        if global_greater_than:
            assert int(reward_balance) > global_reward_balance, err_msg
        else:
            assert int(reward_balance) == global_reward_balance, err_msg
        logging.info(f"Reward balance has been restored {reward_balance}")
    current_epoch = networkMod.getEpochData().epoch.seq
    # Check all the delegations in the checkpoint file are there
    # Check that any additional epochs are also present, if we missed those.
    # Check for rewards if we think there should be rewards present (assumes all should have if specified, or None)
    # If you want more fine-grained control, call check_delegations() manually.
    for i in range(reward_epoch_start, current_epoch):
        logging.info(f"Checking deles for {i} until {current_epoch}")
        assert check_delegations(
            _convert_chk_deles_to_unique_current_set(checkpoint_delegations, i), do_reward_check=expect_rewards
        )

    if expect_rewards:
        # Collect node ids so that we know which nodes have pending rewards.
        nodes_to_check = set()
        for nodeid in [dele["nodeId"] for dele in checkpoint_delegations]:
            nodes_to_check.add(nodeid)
        for node in nodes_to_check:
            # check node party for validator rewards
            node_pubkey = networkMod.get_node_details(node=node)["pubKey"]
            found_rewards = check_rewards(reward_epoch_start, node_pubkey)
            if not found_rewards:
                check_the_rewards_success = False
                logging.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Cant find rewards for node pk {node_pubkey}")
    return check_the_rewards_success


def check_rewards_new_lnl(checkpoint_json, traders, wait=10):
    """Checks that the supplied traders appear somewhere in the delegations of the checkpoint, that those delegations
    still exist, and that rewards have been paid in every epoch since the checkpoint."""
    active_delegations = checkpoint_json["delegation"]["active"]
    restart_epoch = int(checkpoint_json["epoch"]["seq"])
    current_epoch = networkMod.getEpochData().epoch.seq
    logging.info(f"Expecting to find rewards from epoch {restart_epoch} to {current_epoch - 1}")
    now = time.time()
    while True:
        try:
            for trader in traders:
                party_id = get_context()["pubkeys"][trader]
                t_dels = [d for d in active_delegations if d["party"] == party_id]
                assert (
                    len(t_dels) > 0
                ), f"Trader {party_id} delegations were not found in checkpoint delegations: {active_delegations}"
                rewards = get_api_rewards(partyId=party_id)["rewards"]
                # For each epoch, check we have a reward of each type.
                for e_num in range(restart_epoch, current_epoch):
                    logging.info(f"Checking rewards for epoch: {e_num}")
                    rewards_in_epoch = [r for r in rewards if int(r.get("epoch")) == e_num]
                    assert (
                        len(rewards_in_epoch) == 2
                    ), f"Didn't find expected rewards in {rewards_in_epoch} for {get_context()['pubkeys'][trader]}. Checkpoint epoch was: {restart_epoch}, current epoch: {current_epoch}, looking at epoch: {e_num}"
                    for d in rewards_in_epoch:
                        assert int(d.get("amount")) > 0
            logging.info("Found all expected rewards")
            return
        except AssertionError:
            if time.time() > now + wait:
                raise
            else:
                time.sleep(0.2)
                logging.info(
                    f"Giving data node some time to catch up. Will try again for a maximum of: f{(now + wait) - time.time()}"
                )


def check_delegations(expected_delegations, epoch=None, do_reward_check=False, expect_rewards=True):
    # Will return success if we find no failures
    check_the_delegations_success = True

    new_delegations_json = networkMod.get_api_delegations(epoch_seq=epoch)
    new_delegations_json = new_delegations_json["delegations"]
    (input_folder / "restored_delegations.json").write_text(json.dumps(new_delegations_json))
    for dele in expected_delegations:
        party = dele["party"]
        nodeId = dele["nodeId"]
        amt = dele["amount"]

        found_dele = False
        for r_dele in new_delegations_json:
            r_party = r_dele["party"]
            r_nodeId = r_dele["nodeId"]
            r_amt = r_dele["amount"]
            if party == r_party and nodeId == r_nodeId and amt == r_amt:
                found_dele = True
                if do_reward_check:
                    found_rewards = check_rewards(dele["epochSeq"], party, this_epoch=True)
                    if found_rewards != expect_rewards:
                        logging.info(
                            f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Didn't find expected reward state for {party}. Expected {expect_rewards}, Found: {found_rewards}"
                        )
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
    # Get list of networkMod params to override from the original genesis file
    with open(pathlib.Path(f"{ROOT_DIR}/docker/zero-genesis.json")) as f:
        genesis = json.load(f)
        np = genesis["app_state"]["network_parameters"]
        network_params_to_override = genesis["app_state"]["network_parameters_checkpoint_overwrite"]
        logging.info(f"List of Network Params to override from genesis {network_params_to_override} !")

    filename = input_folder / "networkparams.json"
    networkparams_json = json.loads(filename.read_bytes())
    new_networkparams_json = networkMod.GetNetworkParams()

    if new_networkparams_json is []:
        return False

    (input_folder / "restored_networkparams.json").write_text(json.dumps(new_networkparams_json))

    if ordered(new_networkparams_json["networkParameters"]) != ordered(networkparams_json["networkParameters"]):
        # If mismatches are found, check if they are the ones that are to be overridden
        ddiff = DeepDiff(
            networkparams_json, new_networkparams_json, view="tree", ignore_order=True, report_repetition=True
        )
        network_params_with_difference = ddiff["values_changed"]
        # For the list of networkMod params which are different, get the networkMod param key and check if its in the override list
        for i in range(len(network_params_with_difference)):
            changes = list(network_params_with_difference)[i]
            logging.info(f"Network Param mismatching values {changes}")
            network_param_changed = changes.up.t1["key"]
            logging.info(f"Network Param key that mismatches  {network_param_changed}")
            # If the networkMod param key is NOT in the list of networkMod params to override - then fail the test
            if network_param_changed not in network_params_to_override:
                logging.info(
                    f"Network param {network_param_changed} not restored correctly after checkpoint load - networkMod param value mismatch !!!"
                )
                check_nps_success = False
            else:
                if str(np[network_param_changed]) == str(changes.t2):
                    logging.info(
                        f"Network param {network_param_changed} value has been overridden from genesis file as per genesis config."
                    )
                else:
                    check_nps_success = False
                    logging.info(
                        f"Network param {network_param_changed} value has NOT been overridden from genesis file as per genesis config."
                    )
        if not check_nps_success:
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


def json_compare(json1, json2, exclude=None, mismatch=False, moved_keys=None):
    mismatch = False

    # check primitive types; below branch is triggered for this example:
    # json_compare(
    #   ["val1", "val2"], ["val1", "val2"]
    # )
    if type(json1) in (int, float, bool, str):
        if json1 != json2:
            logging.info("FAIL Compare---> primitive values ***MISMATCH*** %s %s" % (json1[key], json2[key]))
            mismatch = True
        return mismatch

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
                    logging.info("FAIL Compare--->%s key values ***MISMATCH*** %s %s" % (key, json1[key], json2[key]))
                    mismatch = True
                else:
                    logging.info("OK Compare--->%s key values %s %s match" % (key, json1[key], json2[key]))
        elif isinstance(moved_keys, dict) and key in moved_keys.keys():
            sub_json2 = json2
            for subkey in moved_keys[key]:
                if type(sub_json2) != list or type(sub_json2) != dict:
                    mismatch = True
                    break
                if subkey in sub_json2.keys():
                    sub_json2 = sub_json2[subkey]
                else:
                    mismatch = True
                    break
            mismatch = mismatch or sub_json2 != json1[key]
            logging.info("***MISMATCH*** Comparing json found a missing key %s in json2 (moved keys path used)" % (key))
        else:
            logging.info("***MISMATCH*** Comparing json found a missing key %s in json2" % (key))
            mismatch = True

        if "mismatch" in locals():
            if mismatch:
                logging.info(json1)
                logging.info(json2)
    return mismatch


def check_rewards(reward_epoch_start, party, this_epoch=False):
    rd = rewardMod.get_rewards(party)
    if not rd:
        return 0

    logging.info(f"Searching for accrued rewards for delegator {party} after epoch {reward_epoch_start}")

    number_of_rewards = 0
    for epoch_reward in rd:
        if int(epoch_reward.get("epoch")) < int(reward_epoch_start):
            continue
        # Don't include results for more recent epochs if we only want exact matches.
        if this_epoch and int(epoch_reward.get("epoch")) > int(reward_epoch_start):
            continue
        else:
            number_of_rewards += 1

    logging.info(f"Delegator {party} has {number_of_rewards} rewards after restore epoch {reward_epoch_start}")
    return number_of_rewards


def _convert_chk_deles_to_unique_current_set(delegations, chosen_epoch):
    # Get a unique set. Say they apply to the chosen epoch.
    selection_epoch = delegations[0]["epochSeq"]
    delegations = [dele for dele in delegations if dele["epochSeq"] == selection_epoch]
    for dele in delegations:
        dele["epochSeq"] = chosen_epoch
    return delegations


def check_can_accrue_new_rewards(context, checkpoint_delegations):
    # Check rewards again now that we're in a new epoch. This enables us to check that the networkMod is capable of handing
    # out new rewards after it restarts.
    new_epoch = networkMod.getEpochData().epoch.seq
    setup_reward_pool(context)
    # It takes some time for the rewards to go in. Not easy to reliably detects when this happens right now, so
    # just confirm we see some rewards in an epoch fairly soon.
    if new_epoch == networkMod.getEpochData().epoch.seq:
        utils.pause_until_new_epoch()
    timeout = 30
    now = time.time()
    new_reward_result = False
    while time.time() <= now + timeout and not new_reward_result:
        new_reward_result = check_the_rewards(
            0,
            _convert_chk_deles_to_unique_current_set(checkpoint_delegations, new_epoch),
            new_epoch,
            skip_global=True,  # Skip this check because we don't quite know when the balance will go in
        )
        if new_reward_result:
            break
        else:
            logging.info(f"Didn't find rewards yet. Waiting up to {int((now+timeout)-time.time())} seconds.")
            time.sleep(1)
    return new_reward_result


def convert_json_to_checkpoint(checkpoint_filename):
    logging.info("Generating new checkpoint binary")
    output_filename = pathlib.Path(RESUME_CP_DIR, checkpoint_filename.name)
    output = vegatools(
        [
            "checkpoint",
            "-o",
            output_filename,
            "-f",
            INTERMEDIATE_JSON,
            "-g",
        ]
    )
    logging.info(output)
    newhash = output.split("Hash for checkpoint is ")[-1].strip("\\n'")
    filename = pathlib.Path(checkpoint_filename).name
    logging.info(filename)
    # Replace the front of the filename with 2099, to make sure we're the most recent checkpoint DV sees.
    # TODO: When dockerisedvega.sh dies, soon, we can specify a file explicitly.
    filename = "2099" + filename[4:]
    logging.warning(
        "Ugly dockerisedvega.sh workaround. Are you not getting the checkpoint you expect? This could be why."
    )
    filename = "-".join(filename.split("-")[:2] + [newhash]) + ".cp"
    filename = pathlib.Path(RESUME_CP_DIR, filename)
    logging.info(f"Renaming checkpoint to make sure DV.sh picks it. Now called: {filename}")
    os.rename(output_filename, filename)
    return filename


def convert_to_json(checkpoint_file):
    logging.info("Creating JSON from checkpoint file")
    output = vegatools(
        [
            "checkpoint",
            "-f",
            checkpoint_file,
            "-o",
            INTERMEDIATE_JSON,
        ]
    )
    with open(INTERMEDIATE_JSON, "r") as cpjsonfile:
        return json.load(cpjsonfile)


def vegatools(args):
    vegatools_args = [VEGA_BIN, "tools"]
    vegatools_args.extend(args)
    logging.info(vegatools_args)
    popen = subprocess.Popen(
        vegatools_args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    output, err = popen.communicate()
    errno = popen.poll()
    logging.info(errno)
    assert not errno, f"Error calling vegatools: Output:\n{output}\nErr:\n{err}"
    logging.info(f"Vegatools error output: {err}")
    return str(output)


def get_latest_checkpoint(resume_cp_dir=False, disable_log=False, can_be_none=False):
    node0_cp_dir = network.Network.list_nodes(mode="validator")[0].get_checkpoint_dir()
    logging.info(f"Looking for checkpoints at: {node0_cp_dir}")
    files = pathlib.Path(node0_cp_dir).glob("*")
    # Makes it easier to rerun a test without taking later checkpoints made by vega.
    # Once you've created the checkpoint once, edit the caller to send "True" here and
    # we'll update the checkpoint originally selected instead.
    if resume_cp_dir:
        files = RESUME_CP_DIR.glob("*")
    files = sorted(files)
    if can_be_none and len(files) == 0:
        return None
    assert len(files) > 0, f"Did not find any checkpoint files."
    if not disable_log:
        logging.info(f"Found files {files}")
    return files[-1]


def wait_for_new_checkpoint(timeout=65, last_seen=None):
    """Waits for the next new checkpoint after the function is called, thereby ensuring all changes up until this point
    can be expected to be present."""
    if not last_seen:
        checkpoint = get_latest_checkpoint(can_be_none=True)
    else:
        checkpoint = last_seen

    logging.info(f"Waiting up to {timeout} seconds for new checkpoint")
    new_checkpoint = checkpoint
    now = time.time()
    while new_checkpoint == checkpoint and now + timeout > time.time():
        time.sleep(0.2)
        new_checkpoint = get_latest_checkpoint(disable_log=True, can_be_none=True)
    assert checkpoint != new_checkpoint, "Didn't find a new checkpoint"
    logging.info(f"Found new checkpoint at: {new_checkpoint}")
    return new_checkpoint


def store_checkpoint(checkpoint_file):
    """
    Store the given checkpoint file somewhere safe so that it does not get lost during unsafe-reset-all's
    and return the path to the stored file
    """
    if not CHECKPOINT_SAVE_DIR.exists():
        os.mkdir(CHECKPOINT_SAVE_DIR)
    new_cp_file = f"{CHECKPOINT_SAVE_DIR}/{checkpoint_file.name}"
    shutil.copy(checkpoint_file, new_cp_file)
    return new_cp_file


def store_genesis(genesis_json):
    """
    Store the given genesis json somewhere safe so that it does not get lost during unsafe-reset-all's
    and return the path to the stored file
    """
    if not GENESIS_SAVE_DIR.exists():
        os.mkdir(GENESIS_SAVE_DIR)
    genesis_filename = "genesis_" + datetime.now().strftime("%m-%d-%Y %H:%M:%S.json")
    new_gen_file = f"{GENESIS_SAVE_DIR}/{genesis_filename}"
    with open(new_gen_file, "w+") as json_file:
        json.dump(genesis_json, json_file, indent=4)
    return new_gen_file


def sync_genesis_with_network():
    """
    Update the validators section of the genesis-file so that they match the current tendermint
    validator set as seen by the datanode
    """

    genesis = network.Network.current_network_genesis_as_json()

    validators = dict()
    for n in networkMod.get_node_details():
        if n["rankingScore"]["status"] != "VALIDATOR_NODE_STATUS_TENDERMINT":
            logging.info(f"node {n['id']} is has status {n['rankingScore']['status']}, skipping")
            continue

        details = dict()
        details["ethereum_address"] = get_w3().to_checksum_address(n["ethereumAddress"])
        details["vega_pub_key"] = n["pubKey"]
        details["tm_pub_key"] = n["tmPubKey"]
        details["vega_pub_key_index"] = 1
        details["id"] = n["id"]

        logging.info(f"adding validator entry: {details}")
        validators[n["tmPubKey"]] = details

    genesis["app_state"]["validators"] = validators

    genesis_file = store_genesis(genesis)
    commands.update_network_with_genesis(genesis_file)
    logging.info("genesis file is now in sync with validator keys")


def convert_json_to_checkpoint_new(checkpoint_binary_file, json_dict):
    # create a temporary json file used to overwrite the checkpoint
    os.makedirs(RESUME_CP_DIR, exist_ok=True)
    json_file = pathlib.Path(f"{RESUME_CP_DIR}/checkpoint-update.json")
    with open(json_file, "w") as new_file:
        new_file.write(json.dumps(json_dict))
    # overwrite checkpoint file with above dictionary
    checkpoint_filename = checkpoint_binary_file.split("/")[-1]
    output_filename = pathlib.Path(f"{RESUME_CP_DIR}", checkpoint_filename)
    output = vegatools(
        [
            "checkpoint",
            "-o",
            output_filename,
            "-f",
            json_file,
            "-g",
        ]
    )

    newhash = output.split("checkpoint is ")[-1].strip("\\n'")
    filename = pathlib.Path(checkpoint_filename).name
    filename = "2099" + filename[4:]
    filename = "-".join(filename.split("-")[:2] + [newhash]) + ".cp"
    filename = pathlib.Path(RESUME_CP_DIR, filename)
    os.rename(output_filename, filename)
    return filename


# When asset listing is enabled we can have multiple accounts per party.
# However it is important to check if accounts are not duplicated
def check_duplicated_accounts(all_party_accounts):
    accounts_dict = dict()
    for account in all_party_accounts:
        key = "{}_{}_{}".format(account["type"], account["asset"], account["marketId"])
        assert key not in accounts_dict, "Multiple accounts found for (owner: {}, type: {}, asset: {}, market)".format(
            account["owner"], account["type"], account["asset"], account["marketId"]
        )

        accounts_dict[key] = True

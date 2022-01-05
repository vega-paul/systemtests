import logging
import os
import re
import pytest
import json
from pathlib import Path
from deepdiff import DeepDiff
from CoreTesting.modules.govMod.governMod import *
from CoreTesting.modules.marketTrad.marketsTrading import *
from CoreTesting.modules.apiMod.apiMod import *
from definitions import ROOT_DIR
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from google.protobuf.json_format import MessageToJson
from CoreTesting.conftest import grpc_stub_trd_data, data_grpc_channel, grpc_stub_trd, fix_worker_id, fix_w3, \
    getEpochData, pause_until_new_epoch
from CoreTesting.modules.smartContractsMod.stakingMod import get_node_details, get_normalised_score

LOGGER = logging.getLogger(__name__)

input_folder = Path(
    os.getenv('SYSTEM_TESTS_LNL_STATE', ROOT_DIR / 'LNL' / 'system_state')
)


@pytest.mark.lnl_assert
@pytest.mark.asyncio
async def test_lnl_check(get_api_parties,
                         GetNetworkParams,
                         get_api_delegations,
                         get_parties_stake_linkings,
                         get_api_rewards,
                         get_api_accounts,
                         getEpochData,
                         get_node_details,
                         get_normalised_score,
                         grpc_stub_trd_data,
                         pause_until_new_epoch
                         ):
    LOGGER.info("Setting input folder %s" % input_folder)
    LOGGER.info("Retrieve and compare data using APIs from new network")

    filename = input_folder / 'epoch.txt'
    epoch_info = filename.read_text().split(",")
    reward_epoch_start = int(epoch_info[0])

    ##########################
    # check delegations/rewards
    ##########################
    # We use this first check as a way to detect that the network is ready to test.
    # Rewards are the last thing to be loaded by the network, so we check these first, and thus "know" that the rest
    # of the data should be ready to test. This means that in a failure case we'd be a little slower to fail, but is
    # the fastest way to reliably detect the network is ready.
    timeout = get_LNL_load_checkpoint_timeout()
    reward_result = wait_for_and_check_rewards(get_api_delegations, get_node_details, grpc_stub_trd_data,
                                 reward_epoch_start, timeout)

    ##########################
    # ensure we can retrieve pending delegations for future epochs
    ##########################
    LOGGER.info("")
    current_epoch = getEpochData().epoch.seq
    pending_delegation_result = len(get_api_delegations(epoch_seq=current_epoch + 1)) > 0
    if pending_delegation_result:
        LOGGER.info(
            f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Pending Delegations are missing for next epoch {current_epoch+1}")
    else:
        LOGGER.info(f"Pending Delegations are found for next epoch {current_epoch+1}")

    ##########################
    # check partiesStakeLinkings
    ##########################
    stake_result = check_stake_linkings(get_parties_stake_linkings)

    ##########################
    # check parties
    ##########################
    parties_result = check_parties(get_api_parties)

    ##########################
    # check accounts
    ##########################
    accounts_result = check_account_balances(get_api_accounts)

    ##########################
    # check network parameters
    ##########################
    np_result = check_nps(GetNetworkParams)

    ##########################
    # check that current and next epoch delegations are same for one party/delegation combo
    # no forced undelegation was made because of not having sufficient stake to cover the delegation
    ##########################
    LOGGER.info("Confirm no forced undelegation was made because of not having sufficient stake to cover the delegation")
    current_epoch = getEpochData().epoch.seq
    curr_delegation = get_api_delegations(epoch_seq=current_epoch)["delegations"][0]
    party = curr_delegation["party"]
    nodeId = curr_delegation["nodeId"]
    delegation_amount = curr_delegation["amount"]
    pause_until_new_epoch()
    new_epoch = getEpochData().epoch.seq
    curr_delegation = get_api_delegations(epoch_seq=new_epoch,
                                          party=party,
                                          node_id=nodeId)["delegations"][0]
    rolled_delegation_amount = curr_delegation["amount"]
    if rolled_delegation_amount != delegation_amount:
        matching_delegation_result = False
        LOGGER.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Delegations across epochs are not matching {delegation_amount} and {rolled_delegation_amount}")
    else:
        matching_delegation_result = True
        LOGGER.info(f"Delegations across epochs are matching {delegation_amount} and {rolled_delegation_amount}")

    # Check rewards again now that we're in a new epoch. This enables us to check that the network is capable of handing
    # out new rewards after it restarts.
    new_reward_result = check_the_rewards(reward_epoch_start, get_api_delegations, grpc_stub_trd_data, get_node_details,
                                          skip_global=True)

    assert all([reward_result,
                stake_result,
                parties_result,
                np_result, accounts_result,
                pending_delegation_result,
                matching_delegation_result,
                new_reward_result,
                ]), \
        "AT LEAST ONE API DATASET MISMATCHES AFTER CHECKPOINT LOAD - INVESTIGATE"
    LOGGER.info("NO MISMATCHES BETWEEN API DATASETS AFTER CHECKPOINT LOAD  - WE'RE GOOD!")


def get_LNL_load_checkpoint_timeout():
    return os.getenv("SYSTEM_TESTS_LNL_LOAD_TIMEOUT", 15*60)


def wait_for_and_check_rewards(get_api_delegations, get_node_details, grpc_stub_trd_data, reward_epoch_start, timeout):
    now = time.time()
    reward_result = False
    while (time.time() < timeout + now) and reward_result is False:
        try:
            reward_result = check_the_rewards(reward_epoch_start, get_api_delegations, grpc_stub_trd_data,
                                              get_node_details)
            if not reward_result:
                LOGGER.info("Found a mismatch in rewards. Hoping this is because the test network is not live yet.")
            else:
                LOGGER.info("Rewards check successful. Network is up. Test can proceed.")
                break
        except AssertionError as e:
            # Sometimes the underlying function asserts, sometimes it just returns a bool.
            LOGGER.info(f"Ignoring assertion error while waiting for network start: \n{e}")

        LOGGER.info("Max wait before marking as fail: {0} seconds".format(int(timeout - (time.time() - now))))
        time.sleep(1)

    assert time.time() < timeout + now, "Timed out waiting for checkpoint load."
    return reward_result


def check_stake_linkings(get_parties_stake_linkings):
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
            LOGGER.info(f"Comparing stake linkings for {pubkey}")

            new_parties_stake_linkings_json = get_parties_stake_linkings(partyId=pubkey)
            with open(input_folder / 'restored_partiesStakeLinkings.json') as feedsjson:
                data = json.load(feedsjson)

            data.append(new_parties_stake_linkings_json)
            with open(input_folder / f"restored_partiesStakeLinkings.json", mode='w+', encoding='utf-8') as json_output:
                json_output.write(json.dumps(data, indent=2))

            mismatch = json_compare(new_parties_stake_linkings_json["stakeLinkings"], stake_record,
                                    exclude=["id", "finalizedAt"])

            if mismatch:
                check_stake_linkings_success = False
                LOGGER.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!stake_linkings for {pubkey} mismatch")
            else:
                LOGGER.info(f"stake_linkings for {pubkey} match")

    return check_stake_linkings_success


def check_account_balances(get_api_accounts):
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
            LOGGER.info(f"Comparing account balances for {pubkey}")
            with open(input_folder / 'restored_accounts.json') as feedsjson:
                data = json.load(feedsjson)

            new_accounts_json = get_api_accounts(partyId=pubkey)
            data.append(new_accounts_json)
            with open(input_folder / f"restored_accounts.json", mode='w+', encoding='utf-8') as json_output:
                json_output.write(json.dumps(data, indent=2))

            if new_accounts_json["accounts"][0]["balance"] != accounts["balance"]:
                check_account_balances_success = False
                LOGGER.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Account balances for key {pubkey} mismatch")
            else:
                LOGGER.info(f"Account balances for key {pubkey} match")
    return check_account_balances_success


def check_parties(get_api_parties):
    check_parties_success = True
    filename = input_folder / 'parties.json'
    parties_json = json.loads(filename.read_bytes())
    new_parties_json = get_api_parties()

    (input_folder / "restored_parties.json").write_text(
        json.dumps(new_parties_json)
    )
    party_list = parties_json["parties"]
    if party_list is [] or len(new_parties_json) is []:
        check_parties_success = False
        return

    for party in party_list:
        if party in new_parties_json["parties"]:
            LOGGER.info(f"Party {party} match")
        else:
            LOGGER.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Party {party} mismatch")
            check_parties_success = False
    return check_parties_success


def check_the_rewards(reward_epoch_start, get_api_delegations, grpc_stub_trd_data, get_node_details, skip_global=False):
    check_the_rewards_success = True
    if not skip_global:
        # Check global reward pool.
        assetPoolReq = trd.GlobalRewardPoolAccountsRequest()
        assetPoolResp = grpc_stub_trd_data.GlobalRewardPoolAccounts(assetPoolReq)
        reward_balance = assetPoolResp.accounts[0].balance
        assert int(reward_balance) > 0, f"Reward balance has not been restored {reward_balance}"
        LOGGER.info(f"Reward balance has been restored {reward_balance}")

    # delegations
    filename = input_folder / 'delegations.json'
    delegations_json = json.loads(filename.read_bytes())
    # filter latest epoch
    latest_epoch = sorted(delegations_json["delegations"], key=lambda k: k['epochSeq'], reverse=True)[0]["epochSeq"]

    new_delegations_json = get_api_delegations()
    new_delegations_json = new_delegations_json["delegations"]
    (input_folder / "restored_delegations.json").write_text(
        json.dumps(new_delegations_json)
    )
    nodes_to_check = set()
    created_delegations = delegations_json["delegations"]
    for dele in created_delegations:
        party = dele["party"]
        nodeId = dele['nodeId']
        nodes_to_check.add(nodeId)
        amt = dele["amount"]

        found_dele = False
        for r_dele in new_delegations_json:
            r_party = r_dele["party"]
            r_nodeId = r_dele['nodeId']
            r_amt = r_dele["amount"]
            if party == r_party and nodeId == r_nodeId and amt == r_amt:
                found_dele = True
                found_rewards = check_rewards(grpc_stub_trd_data, reward_epoch_start, party)
                if not found_rewards:
                    LOGGER.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Cant find rewards for delegation pk {party}")
                    return False
                else:
                    break
        if not found_dele:
            LOGGER.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Cant find delegation {dele}")
            check_the_rewards_success = False
            break
    for node in nodes_to_check:
        # check node party for validator rewards
        node_pubkey = get_node_details(node=node)["pubKey"]
        found_rewards = check_rewards(grpc_stub_trd_data, reward_epoch_start, node_pubkey)
        if not found_rewards:
            check_the_rewards_success = False, found_rewards
            LOGGER.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Cant find rewards for node pk {node_pubkey}")
    return check_the_rewards_success


def check_nps(GetNetworkParams):
    check_nps_success = True
    # Get list of network params to override from the original genesis file
    with open(ROOT_DIR / 'docker/zero-genesis.json') as f:
        genesis = json.load(f)
        np = genesis["app_state"]["network_parameters"]
        network_params_to_override = genesis["app_state"]["network_parameters_checkpoint_overwrite"]
        LOGGER.info(f"List of Network Params to override from genesis {network_params_to_override} !")

    filename = input_folder / 'networkparams.json'
    networkparams_json = json.loads(filename.read_bytes())
    new_networkparams_json = GetNetworkParams()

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
            LOGGER.info(f"Network Param mismatching values {changes}")
            network_param_changed = changes.up.t1["key"]
            LOGGER.info(f"Network Param key that mismatches  {network_param_changed}")
            # If the network param key is NOT in the list of network params to override - then fail the test
            if network_param_changed not in network_params_to_override:
                LOGGER.info(
                    f"Network param {network_param_changed} not restored correctly after checkpoint load - network param value mismatch !!!")
                check_nps_success = False
            else:
                if str(np[network_param_changed]) == str(changes.t2):
                    LOGGER.info(
                        f"Network param {network_param_changed} value has been overridden from genesis file as per genesis config.")
                else:
                    check_nps_success = False
                    LOGGER.info(
                        f"Network param {network_param_changed} value has NOT been overridden from genesis file as per genesis config.")
        if check_nps_success == False:
            LOGGER.info(ddiff)
            LOGGER.info("!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Network Params mismatch")
    else:
        LOGGER.info("Network Params match!")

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
                    LOGGER.info('FAIL Compare--->%s key values ***MISMATCH*** %s %s' % (key, json1[key], json2[key]))
                    mismatch = True
                else:
                    LOGGER.info("OK Compare--->%s key values %s %s match" % (key, json1[key], json2[key]))
        else:
            LOGGER.info("***MISMATCH*** Comparing json found a missing key %s in json2" % (key))
            mismatch = True

        if 'mismatch' in locals():
            if mismatch:
                LOGGER.info(json1)
                LOGGER.info(json2)
    return mismatch


def check_rewards(grpc_stub_trd_data, reward_epoch_start, party):
    try:
        LOGGER.debug(f"API request GetRewardDetails {party}")
        reward_req = trd.GetRewardsRequest(
            party_id=party)
        response = grpc_stub_trd_data.GetRewards(reward_req)
    except grpc.RpcError as rpc_error:
        if rpc_error.code() == grpc.StatusCode.UNKNOWN:
            LOGGER.info(rpc_error.args[0].details)
            time.sleep(1)
            return 0
        else:
            LOGGER.info(f"grpc error reading GetRewardDetails {party}")
            sys.exit(1)
    rd = json.loads(MessageToJson(response, including_default_value_fields=True))["rewards"]

    LOGGER.info(f"Searching for accrued rewards for delegator {party} from epoch {reward_epoch_start} onwards")
    number_of_rewards = 0
    for epoch_reward in rd:
        if int(epoch_reward.get('epoch')) < reward_epoch_start:
            continue
        else:
            number_of_rewards += 1
    LOGGER.info(f"Delegator {party} has {number_of_rewards} rewards from epoch {reward_epoch_start} onwards")
    return number_of_rewards

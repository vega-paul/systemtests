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
                         grpc_stub_trd_data
                         ):
    input_folder = Path(
        os.getenv('SYSTEM_TESTS_LNL_STATE', ROOT_DIR / 'LNL' / 'system_state')
    )
    LOGGER.info("Setting input folder %s" % input_folder)

    LOGGER.info("Loading saved data from pre-checkpoint")

    LOGGER.info("Retrieve and compare data using APIs from new network")
    mismatch = False

    filename = input_folder / 'epoch.txt'
    reward_epoch_start = int(filename.read_text())

    # networkparams = GetNetworkParams()
    # networkparams = networkparams["networkParameters"]
    # validators_epoch_length = \
    #     [x["value"] for x in networkparams if x["key"] == "validators.epoch.length"][0]

    every_file_in_input_folder = (f for f in input_folder.glob('*') if f.is_file())

    for input_file in every_file_in_input_folder:
        if input_file.name.startswith('epoch.txt'):
            continue
        if input_file.stat().st_size > 2:
            LOGGER.info(f"\n{input_file}")
            # stake linkings
            if input_file.name.startswith('partiesStakeLinkings'):
                pubKey = re.search('_(.*).json', input_file.name).group(1)
                parties_stake_linkings_json = json.loads(input_file.read_bytes())
                new_parties_stake_linkings_json = get_parties_stake_linkings(partyId=pubKey)
                (input_folder / f"restored_partiesStakeLinkings_{pubKey}.json").write_text(
                    json.dumps(new_parties_stake_linkings_json)
                )
                if len(json.dumps(new_parties_stake_linkings_json)) > 2:
                    mismatch = json_compare(parties_stake_linkings_json, parties_stake_linkings_json, exclude="id")
                    if mismatch:
                        LOGGER.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!stake_linkings for {pubKey} mismatch")
                    else:
                        LOGGER.info(f"stake_linkings for {pubKey} mmatch")
                else:
                    LOGGER.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Cant compare empty file {input_file}")
                    mismatch = True
        else:
            LOGGER.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Cant compare empty file {input_file}")
            mismatch = True
            break

        # account balances
        if input_file.name.startswith('accounts'):
            pubKey = re.search('_(.*).json', input_file.name).group(1)
            LOGGER.info(f"Comparing account balances for {pubKey}")
            pre_accounts_json = json.loads(input_file.read_bytes())
            pre_accs = pre_accounts_json["accounts"][0]
            pre_bal = pre_accs["balance"]
            new_accounts_json = get_api_accounts(partyId=pubKey)
            (input_folder / f"restored_accounts_{pubKey}.json").write_text(
                json.dumps(new_accounts_json)
            )
            if len(json.dumps(new_accounts_json)) > 2:
                LOGGER.info(f"\n{input_file}")
                restored_accs = new_accounts_json["accounts"][0]
                restored_bal = restored_accs["balance"]
                if restored_bal != pre_bal:
                    mismatch = True
                    LOGGER.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Account balances for key {pubKey} mismatch")
                else:
                    LOGGER.info(f"Account balances for key {pubKey} match")
            else:
                LOGGER.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Cant compare empty file {input_file}")
                mismatch = True

    # parties
    filename = input_folder / 'parties.json'
    parties_json = json.loads(filename.read_bytes())
    new_parties_json = get_api_parties()

    (input_folder / "restored_parties.json").write_text(
        json.dumps(new_parties_json)
    )
    # _parties = parties_json["parties"]
    # temp = []
    # for id in _parties:
    #     if id == {'id':'network'}:
    #         continue
    #     temp.append(id)
    # parties_json = {"parties": temp}

    if len(json.dumps(new_parties_json)) <= 2:
        LOGGER.info("!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!File %s is empty cannot compare" % filename)
        mismatch = True
    if len(json.dumps(parties_json)) <= 2:
        LOGGER.info("!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!File %s is empty cannot compare" % (input_folder + 'restored_parties.json'))
        mismatch = True

    # validate parties saved before CP exist in current dataset
    party_list = parties_json["parties"]
    for party in party_list:
        if party in new_parties_json["parties"]:
            continue
        LOGGER.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Missing party {party} in new party list after CP restore")
        mismatch = True

    # check rewards
    assetPoolReq = trd.GlobalRewardPoolAccountsRequest()
    assetPoolResp = grpc_stub_trd_data.GlobalRewardPoolAccounts(assetPoolReq)
    assetPoolResp_json = json.loads(MessageToJson(assetPoolResp, including_default_value_fields=True))
    reward_balance = assetPoolResp.accounts[0].balance
    assert int(reward_balance) > 0, f"Reward balance has not been restored {reward_balance}"
    LOGGER.info(f"Reward balance has been restored {reward_balance}")
    # delegations
    filename = input_folder / 'delegations.json'
    delegations_json = json.loads(filename.read_bytes())
    # filter latest epoch
    latest_epoch = sorted(delegations_json["delegations"], key=lambda k: k['epochSeq'], reverse=True)[0]["epochSeq"]
    delegations_json_sorted = [x for x in delegations_json["delegations"] if x["epochSeq"] == latest_epoch]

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
                    mismatch = True
                    LOGGER.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Cant find rewards for dele pk {party}")
                break
        if not found_dele:
            LOGGER.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Cant find delegation {dele}")
            mismatch = True
            break
    for node in nodes_to_check:
        # check node party for validator rewards
        node_pubkey = get_node_details(node=node)["pubKey"]
        found_rewards = check_rewards(grpc_stub_trd_data, reward_epoch_start, node_pubkey)
        if not found_rewards:
            mismatch = True
            LOGGER.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Cant find rewards for node pk {node_pubkey}")

    # network params
    filename = input_folder / 'networkparams.json'
    networkparams_json = json.loads(filename.read_bytes())
    new_networkparams_json = GetNetworkParams()
    (input_folder / "restored_networkparams.json").write_text(
        json.dumps(new_networkparams_json)
    )
    if len(json.dumps(delegations_json_sorted)) <= 2:
        LOGGER.info("!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!File %s is empty cannot compare" % filename)
        mismatch = True
    if len(json.dumps(new_networkparams_json)) <= 2:
        LOGGER.info("!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!File %s is empty cannot compare" % (input_folder + 'restored_networkparams.json'))
        mismatch = True
    if ordered(new_networkparams_json) != ordered(networkparams_json):
        ddiff = DeepDiff(networkparams_json, new_networkparams_json, ignore_order=True, report_repetition=True)
        LOGGER.info(ddiff)
        LOGGER.info("!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Network Params mismatch")
        mismatch = True
    else:
        LOGGER.info("Network Params match!")

    if mismatch:
        assert False, "AT LEAST ONE API DATASET MISMATCHES AFTER CHECKPOINT LOAD - INVESTIGATE"
    else:
        LOGGER.info("NO MISMATCHES BETWEEN API DATASETS AFTER CHECKPOINT LOAD  - WERE GOOD!")
    return


def ordered(obj):
    if isinstance(obj, dict):
        return sorted((k, ordered(v)) for k, v in obj.items())
    if isinstance(obj, list):
        return sorted(ordered(x) for x in obj)
    else:
        return obj


def json_compare(json1, json2, exclude=None, mismatch=False):
    # Compare all keys

    for key in json1.keys():
        # if key exist in json2:
        if exclude is not None:
            if key in exclude:
                continue
        if key in json2.keys():
            # If subjson
            if type(json1[key]) == list:
                l = 0
                for obj in json1[key]:
                    try:
                        json_compare(obj, json2[key][l], exclude=exclude)
                    except IndexError:
                        LOGGER.info("Cannot find key %s" % key in json2)
                        mismatch = True
                        return
                    l += 1

            if type(json1[key]) == dict:
                json_compare(json1[key], json2[key], exclude=exclude)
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

    LOGGER.info(f"Searching for accrued rewards for delegator {party} after epoch {reward_epoch_start}")
    number_of_rewards = 0
    for epoch_reward in rd:
        if int(epoch_reward.get('epoch')) <= reward_epoch_start:
            continue
        else:
            number_of_rewards += 1
    LOGGER.info(f"Delegator {party} has {number_of_rewards} rewards after restore epoch {reward_epoch_start}")
    return number_of_rewards

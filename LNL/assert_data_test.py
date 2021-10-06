import logging
import os
import re
import pytest
import json
from deepdiff import DeepDiff
from CoreTesting.modules.govMod.governMod import *
from CoreTesting.modules.marketTrad.marketsTrading import *
from CoreTesting.modules.apiMod.apiMod import *
from definitions import ROOT_DIR
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from CoreTesting.conftest import grpc_stub_trd_data, data_grpc_channel, grpc_stub_trd, fix_worker_id, fix_w3, \
    getEpochData, pause_until_new_epoch

LOGGER = logging.getLogger(__name__)

output_folder = os.getenv('SYSTEM_TESTS_LNL_STATE', '/LNL/system_state/')
LOGGER.info("Restoring from output folder %s" % output_folder)


@pytest.mark.lnl_assert
@pytest.mark.asyncio
async def test_lnl_check(get_api_parties,
                         GetNetworkParams,
                         get_api_delegations,
                         get_parties_stake_linkings,
                         get_api_rewards,
                         get_api_accounts,
                         getEpochData
                         ):
    output_path = ROOT_DIR + output_folder

    LOGGER.info("Loading saved data from pre-checkpoint")


    LOGGER.info("Retrieve and compare data using APIs from new network")
    mismatch = False


    for filename in os.listdir(output_path):
        if os.path.getsize(output_path + filename) > 2:

            # stake linkings
            if filename.startswith('partiesStakeLinkings'):
                pubKey = re.search('_(.*).json', filename).group(1)
                with open(output_path + filename) as infile:
                    parties_stake_linkings_json = json.load(infile)
                    new_parties_stake_linkings_json = get_parties_stake_linkings(partyId=pubKey)
                    if len(json.dumps(new_parties_stake_linkings_json)) > 2:
                        LOGGER.info("\n"+filename)
                        mismatch = json_compare(parties_stake_linkings_json, parties_stake_linkings_json, exclude="id")
                        if mismatch:
                            LOGGER.info("parties_stake_linkings for %s mismatch" % pubKey)
                        with open(output_path + 'restored_partiesStakeLinkings_' + pubKey + '.json', 'w+') as outfile:
                            json.dump(new_parties_stake_linkings_json, outfile)
                    else:
                        LOGGER.info("Cant compare empty file %s" % output_path + filename)
                        mismatch = True
        else:
            LOGGER.info("Cant compare empty file %s" % output_path + filename)
            mismatch = True
            break

        # account balances
        if filename.startswith('accounts'):
            pubKey = re.search('_(.*).json', filename).group(1)
            with open(output_path + filename) as infile:
                accounts_json = json.load(infile)
                new_accounts_json = get_api_accounts(partyId=pubKey)
                if len(json.dumps(new_accounts_json)) > 2:
                    LOGGER.info("\n"+filename)
                    mismatch = json_compare(accounts_json, new_accounts_json, exclude="id")
                    if mismatch:
                        LOGGER.info("accounts for key %s mismatch" % pubKey)
                    with open(output_path + 'restored_accounts_' + pubKey + '.json', 'w+') as outfile:
                        json.dump(new_accounts_json, outfile)
                else:
                    LOGGER.info("Cant compare empty file %s" % output_path + filename)
                    mismatch = True

    # parties
    filename = output_path + 'parties.json'
    with open(filename) as infile:
        parties_json = json.load(infile)
    new_parties_json = get_api_parties()
    with open(output_path + 'restored_parties.json', 'w+') as outfile:
        json.dump(new_parties_json, outfile)
    if len(json.dumps(new_parties_json)) <= 2:
        LOGGER.info("File %s is empty cannot compare" % filename)
        mismatch = True
    if len(json.dumps(parties_json)) <= 2:
        LOGGER.info("File %s is empty cannot compare" % (output_path + 'restored_parties.json'))
        mismatch = True
    if ordered(new_parties_json) != ordered(parties_json):
        LOGGER.info("Parties mismatch")
        mismatch = True
    else:
        LOGGER.info("Parties match!")

    # delegations
    filename = output_path + 'delegations.json'
    with open(filename) as infile:
        delegations_json = json.load(infile)
    # filter latest epoch
    latest_epoch = sorted(delegations_json["delegations"], key=lambda k: k['epochSeq'], reverse=True)[0]["epochSeq"]
    delegations_json_sorted = [x for x in delegations_json["delegations"] if x["epochSeq"] == latest_epoch]




    new_delegations_json = get_api_delegations()
    new_delegations_json_sorted = [x for x in new_delegations_json["delegations"] if x["epochSeq"] == latest_epoch]
    with open(output_path + 'restored_delegations.json', 'w+') as outfile:
        json.dump(new_delegations_json_sorted, outfile)

    LOGGER.info("restored_delegations_json %s" % new_delegations_json_sorted)
    LOGGER.info("delegations_json %s" % delegations_json_sorted)

    if len(json.dumps(delegations_json_sorted)) <= 2:
        LOGGER.info("File %s is empty cannot compare" % filename)
        mismatch = True
    if len(json.dumps(new_delegations_json_sorted)) <= 2:
        LOGGER.info("File %s is empty cannot compare" % (output_path + 'restored_delegations.json'))
        mismatch = True
    if ordered(new_delegations_json_sorted) != ordered(delegations_json_sorted):
        LOGGER.info("Delegations mismatch")
        mismatch = True
    else:
        LOGGER.info("Delegations match!")

    # network params
    filename = output_path + 'networkparams.json'
    with open(filename) as infile:
        networkparams_json = json.load(infile)
    new_networkparams_json = GetNetworkParams()
    with open(output_path + 'restored_networkparams.json', 'w+') as outfile:
        json.dump(new_networkparams_json, outfile)
    if len(json.dumps(delegations_json_sorted)) <= 2:
        LOGGER.info("File %s is empty cannot compare" % filename)
        mismatch = True
    if len(json.dumps(new_networkparams_json)) <= 2:
        LOGGER.info("File %s is empty cannot compare" % (output_path + 'restored_networkparams.json'))
        mismatch = True
    if ordered(new_networkparams_json) != ordered(networkparams_json):
        ddiff = DeepDiff(networkparams_json, new_networkparams_json, ignore_order=True, report_repetition=True)
        LOGGER.info(ddiff)
        LOGGER.info("Network Params mismatch")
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
                    json_compare(obj, json2[key][l], exclude=exclude)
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

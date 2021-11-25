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
from CoreTesting.conftest import grpc_stub_trd_data, data_grpc_channel, grpc_stub_trd, fix_worker_id, fix_w3, \
    getEpochData, pause_until_new_epoch

LOGGER = logging.getLogger(__name__)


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
    input_folder = Path(
        os.getenv('SYSTEM_TESTS_LNL_STATE', ROOT_DIR / 'LNL' / 'system_state')
    )
    LOGGER.info("Setting input folder %s" % input_folder)

    LOGGER.info("Loading saved data from pre-checkpoint")

    LOGGER.info("Retrieve and compare data using APIs from new network")
    mismatch = False

    filename = input_folder / 'epoch.txt'
    reward_epoch_start = filename.read_text()

    networkparams = GetNetworkParams()
    networkparams = networkparams["networkParameters"]
    validators_epoch_length = \
        [x["value"] for x in networkparams if x["key"] == "validators.epoch.length"][0]


    every_file_in_input_folder = (f for f in input_folder.glob('*') if f.is_file())

    for input_file in every_file_in_input_folder:
        if input_file.name.startswith('epoch.txt'):
            continue
        if input_file.stat().st_size > 2:

            # stake linkings
            if input_file.name.startswith('partiesStakeLinkings'):
                pubKey = re.search('_(.*).json', input_file.name).group(1)
                parties_stake_linkings_json = json.loads(input_file.read_bytes())
                new_parties_stake_linkings_json = get_parties_stake_linkings(partyId=pubKey)
                (input_folder / f"restored_partiesStakeLinkings_{pubKey}.json").write_text(
                    json.dumps(new_parties_stake_linkings_json)
                )
                if len(json.dumps(new_parties_stake_linkings_json)) > 2:
                    LOGGER.info(f"\n{input_file}")
                    mismatch = json_compare(parties_stake_linkings_json, parties_stake_linkings_json, exclude="id")
                    if mismatch:
                        LOGGER.info("parties_stake_linkings for %s mismatch" % pubKey)
                else:
                    LOGGER.info("Cant compare empty file %s" % input_file)
                    mismatch = True
        else:
            LOGGER.info("Cant compare empty file %s" % input_file)
            mismatch = True
            break

        # account balances
        if input_file.name.startswith('accounts'):
            pubKey = re.search('_(.*).json', input_file.name).group(1)
            accounts_json = json.loads(input_file.read_bytes())
            new_accounts_json = get_api_accounts(partyId=pubKey)
            (input_folder / f"restored_accounts_{pubKey}.json").write_text(
                json.dumps(new_accounts_json)
            )
            if len(json.dumps(new_accounts_json)) > 2:
                LOGGER.info(f"\n{input_file}")
                mismatch = json_compare(accounts_json, new_accounts_json, exclude="id")
                if mismatch:
                    LOGGER.info("accounts for key %s mismatch" % pubKey)
            else:
                LOGGER.info("Cant compare empty file %s" % input_file)
                mismatch = True

    # parties
    filename = input_folder / 'parties.json'
    parties_json = json.loads(filename.read_bytes())
    new_parties_json = get_api_parties()
    (input_folder / "restored_parties.json").write_text(
        json.dumps(new_parties_json)
    )
    if len(json.dumps(new_parties_json)) <= 2:
        LOGGER.info("File %s is empty cannot compare" % filename)
        mismatch = True
    if len(json.dumps(parties_json)) <= 2:
        LOGGER.info("File %s is empty cannot compare" % (input_folder + 'restored_parties.json'))
        mismatch = True
    if ordered(new_parties_json) != ordered(parties_json):
        LOGGER.info("Parties mismatch")
        mismatch = True
    else:
        LOGGER.info("Parties match!")

    # delegations
    filename = input_folder / 'delegations.json'
    delegations_json = json.loads(filename.read_bytes())
    # filter latest epoch
    latest_epoch = sorted(delegations_json["delegations"], key=lambda k: k['epochSeq'], reverse=True)[0]["epochSeq"]
    delegations_json_sorted = [x for x in delegations_json["delegations"] if x["epochSeq"] == latest_epoch]

    new_delegations_json = get_api_delegations()
    new_delegations_json_sorted = [x for x in new_delegations_json["delegations"] if x["epochSeq"] == latest_epoch]
    (input_folder / "restored_delegations.json").write_text(
        json.dumps(new_delegations_json_sorted)
    )

    LOGGER.info("restored_delegations_json %s" % new_delegations_json_sorted)
    LOGGER.info("delegations_json %s" % delegations_json_sorted)

    if len(json.dumps(delegations_json_sorted)) <= 2:
        LOGGER.info("File %s is empty cannot compare" % filename)
        mismatch = True
    if len(json.dumps(new_delegations_json_sorted)) <= 2:
        LOGGER.info("File %s is empty cannot compare" % (input_folder + 'restored_delegations.json'))
        mismatch = True
    if ordered(new_delegations_json_sorted) != ordered(delegations_json_sorted):
        LOGGER.info("Delegations mismatch")
        mismatch = True
    else:
        LOGGER.info("Delegations match!")

    # network params
    filename = input_folder / 'networkparams.json'
    networkparams_json = json.loads(filename.read_bytes())
    new_networkparams_json = GetNetworkParams()
    (input_folder / "restored_networkparams.json").write_text(
        json.dumps(new_networkparams_json)
    )
    if len(json.dumps(delegations_json_sorted)) <= 2:
        LOGGER.info("File %s is empty cannot compare" % filename)
        mismatch = True
    if len(json.dumps(new_networkparams_json)) <= 2:
        LOGGER.info("File %s is empty cannot compare" % (input_folder + 'restored_networkparams.json'))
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
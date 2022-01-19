'''
Test set for a core node's snapshotting functionality
'''


import os
import re
import json
import glob
import shutil
import logging
import subprocess

import pytest

from definitions import ROOT_DIR
from settings import VEGATOOLS

from CoreTesting.modules.apiMod import apiMod
from CoreTesting.modules.govMod import governMod
from CoreTesting.modules.smartContractsMod import stakingMod
from CoreTesting.modules.utils import utils


N_SNAPSHOTS_CAP = 10
SNAPSHOTDB_DIR = os.path.join(ROOT_DIR, "snapshots", "snapshotdbs")


@pytest.fixture
def set_snapshot_interval(request, context):

    net_param = "snapshot.interval.length"
    new_value = "1"
    old_value = "10000"
    logging.info("Changing netparam %s to %s" % (net_param, new_value))

    networkparams = apiMod.GetNetworkParams()["networkParameters"]
    spam_protection_proposal_min_tokens = \
        [x["value"] for x in networkparams if x["key"] == "spam.protection.proposal.min.tokens"][0]
    less_min_tokens = int(spam_protection_proposal_min_tokens) - int(spam_protection_proposal_min_tokens[:-1])

    stake = int(spam_protection_proposal_min_tokens)
    lt_stake = less_min_tokens

    stake_profiles = [stake, stake, stake, lt_stake, lt_stake, lt_stake]


    responses = []
    for sp in stake_profiles:
        result = stakingMod.set_stake_holder(context, sp)
        responses.append(result)

    request.config.cache.set("spam_stakeholder_data", {"proposers":
                                                           [r[0] for r in responses],
                                                       "proposer_eth":
                                                           [r[1] for r in responses],
                                                       "min_stake_for_proposals":
                                                           int(spam_protection_proposal_min_tokens) })

    utils.pause_until_new_epoch()
    governMod.UpdateNetworkParam(context,
        proposer=responses[0][0],
        voter=responses[1][0],
        keyChange=net_param,
        valChange=new_value,
    )
    logging.info("Change proposed...")
    governMod.CheckNetworkParam(net_param, new_value)
    logging.info("Change complete")
    yield

    logging.info("Changing netparam %s back to %s" % (net_param, old_value))
    governMod.UpdateNetworkParam(context,
        proposer=responses[0][0],
        voter=responses[1][0],
        keyChange=net_param,
        valChange=old_value,
    )
    logging.info("Change proposed...")
    governMod.CheckNetworkParam(net_param, old_value)
    logging.info("Change complete")
    utils.pause_until_new_epoch()


@pytest.mark.snapshots
def test_snapshot_creation(set_snapshot_interval):

    # get the block height
    start_block_height = apiMod.get_api_statistics().statistics.block_height

    # calculating exactly how many snapshots have been created since changing the network parameter is
    # too unstable since we might create a new block and thus a snapshot between working it out how many
    # blocks have passed, and actually pulling across the snapshots. So we just wait a few epochs
    # so that we *know* at least the max of 10 should have been created 
    # snapshot-per-block
    while apiMod.get_api_statistics().statistics.block_height - start_block_height < N_SNAPSHOTS_CAP:
        utils.pause_until_new_epoch()


    nodes = transfer_snapshots(SNAPSHOTDB_DIR)
    try:
        # probe the snapshot data and check 1) we have enough and 2) they are non-empty 3) the versions stored are sequential
        for node in nodes:
            assert_n_snapshots(node[0], node[1], N_SNAPSHOTS_CAP)
    finally:
        # clean up copied snapshotdb
        shutil.rmtree(SNAPSHOTDB_DIR, ignore_errors=True)



def transfer_snapshots(snapshot_store):
    '''
    For each node state found in the DV mount directory, copy the snapshot data
    into the path given by 'snapshot_store'
    '''

    dv_name = os.getenv("DOCKERISED_VEGA_NAME", None)
    dv_home = os.getenv("DOCKERISED_VEGA_HOME", None)
    assert dv_home, "DOCKERISED_VEGA_HOME is not set"
    assert dv_name, "DOCKERISED_VEGA_NAME is not set"

    snapshot_data = []
    shutil.rmtree(snapshot_store, ignore_errors=True)
    logging.info("Transferring snapshot data")
    for p in glob.glob(os.path.join(dv_home, "vega", "node*")):
        match = re.search(r'\d+$', os.path.basename(p))
        if not match:
            continue # filter out folders that aren't nodes, node-eth-keys, for example

        node_name = "node"+ match.group()
        pull_from = os.path.join(dv_home, "vega", node_name, ".local", "state", "vega", "node", "snapshots")
        push_to = os.path.join(snapshot_store, node_name)

        # do the dance
        logging.info("Copying %s to %s", pull_from, push_to)
        shutil.copytree(pull_from, push_to)

        # add to our list
        snapshot_data.append((node_name, push_to))
    
    return snapshot_data


def assert_n_snapshots(node_name, snapshotdb, n_expected):
    '''
    Asserts whether the number of snapshots stored by a vega node is equal 
    to 'n_expcted'
    '''

    # run vegatools to probe the snapshot DB
    logging.info("calling vegatools")
    out = subprocess.check_output([VEGATOOLS,"snapshotdb",f"--db-path={snapshotdb}"])

    # parse the json output
    snapshot_data = json.loads(out)
    snapshot_data = snapshot_data.get("snapshots", None)

    assert snapshot_data, f"{node_name}: snapshot_data does not exist"
    assert len(snapshot_data) == n_expected, f"{node_name}: expected {len(n_expected)} snapshots, got {len(snapshot_data)}"

    versions = []
    for data in snapshot_data:
        assert data.get("size", 0) > 0, "{node_name}: snapshot size is 0"
        assert data.get("height", 0) > 0, "{node_name}: snapshot height is 0"
        assert data.get("version", 0) > 0, "{node_name}: snapshot version is 0"
        versions.append(data["version"])

    # check that the versions are sequential
    max_version = max(versions)
    for i in range(n_expected):
        assert max_version - i in versions, "{node_name}: snapshot version is not sequential {snapshot_data}"








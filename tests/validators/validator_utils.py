
import logging
import time
import pytest

from modules.genMod import genesis
from modules.apiMod import apiMod
from modules.govMod import governMod


from google.protobuf.json_format import MessageToJson
from modules.vegacapsule import vega_commands

from modules.vegacapsule.network import Network
from modules.vegacapsule.vega_commands import announce_node
from modules.smartContractsMod import contractMod
from modules.utils import utils
from managers.layer import Prep_data
from settings import *


def wait_for_node_removal(node_id, max_epoch_wait=15):
    """
    Wait until the node is no longer registered with the network
    """
    now = get_epoch()["seq"]
    while True:
        epoch = get_epoch()

        found = False
        for validator in epoch["validators"]:
            if validator["id"] == node_id:
                found = True
                break
            
        if not found:
            return # its gone, good

        assert int(epoch["seq"]) < int(now) + max_epoch_wait, f"expected {node_id} to be removed from network due to inactivity, but it was not"
        utils.pause_until_new_epoch()


def wait_for_validator_update(node_wallet_pk):
    """
    Find any validator updates that happen
    """
    update_events = utils.scan_events(busEventTypeDict.get("ValidatorUpdate")["Name"])
    update_events = [json.loads(e) for e in update_events]
    evts = [e for e in update_events if e['validatorUpdate']['vegaPubKey'] == node_wallet_pk]
    assert len(evts) == 1
    return evts[0]


def wait_for_node_types(n_tendermint, n_ersatz, n_pending):
    """
    Wait until the data-node reports the given number of each validator type
    """
    logging.info(f"waiting for node types (tm, ez, pending) {n_tendermint} {n_ersatz} {n_pending}...")
    
    now = time.time()
    while time.time() < now + 30:
        found_tendermint = []
        found_ersatz = []
        found_pending = []
        nodes = apiMod.get_node_details()

        for n in nodes:
            if n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_PENDING":
                found_pending.append(n)
            elif n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_ERSATZ":
                found_ersatz.append(n)
            elif n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_TENDERMINT":
                found_tendermint.append(n)

        if n_tendermint == len(found_tendermint) and n_ersatz == len(found_ersatz) and n_pending == len(found_pending):
            logging.info("node types as expected")
            return found_tendermint, found_ersatz, found_pending
        time.sleep(1)

    assert False, f"expected (tm, ez, pending) {n_tendermint} {n_ersatz} {n_pending} found {len(found_tendermint)} {len(found_ersatz)} {len(found_pending)}"


def assert_node_status(pubkey, current, previous, voting_power=None):
    """
    Assert that the rankingScore node status for the node with the given pubkey are as expected
    """

    now = time.time()
    while time.time() < now + 30:
        all_nodes = apiMod.get_node_details()
        node_details = next((item for item in all_nodes if item["pubKey"] == pubkey), None)

        if node_details is not None and node_details["rankingScore"]["status"] == current and node_details["rankingScore"]["previousStatus"] == previous:
            return

        time.sleep(1)

    assert node_details, f"failed to find new node with pubkey {pubkey} in the datanode"
    assert node_details["rankingScore"]["status"] == current, f"expected status of {current} got {node_details['rankingScore']['status']}"
    assert node_details["rankingScore"]["previousStatus"] == f"expected previous status of {previous} got {node_details['rankingScore']['status']}"
    if voting_power is not None:
        node_details["rankingScore"]["votingPower"] == str(voting_power)


def all_nodes_undelegate(context, pubkey_to_index):
    """
    Undelegate all self delegations from all nodes
    """

    # TODO work out how to pool this because it takes *so long*
    node_details = apiMod.get_node_details()
    for node_detail in node_details:
        n_staked_total = int(node_detail["stakedTotal"])
        if n_staked_total > 0:
            node_idx = pubkey_to_index[node_detail['pubKey']]
            contractMod.self_undelegate(context, node_idx, n_staked_total, format_tokens=False)


def get_epoch(seq = 0):
    response = apiMod.getEpochData(id=seq)
    return json.loads(MessageToJson(response, including_default_value_fields=True))['epoch']
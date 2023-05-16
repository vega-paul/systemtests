import json
import time
from google.protobuf.json_format import MessageToJson
from modules.networkMod import networkMod
from modules.utils import utils
from settings import *


def get_set_change_epoch(node_id, n_epochs=10):
    """
    Find the epoch where the given node changed ranking status i.e when it went
    from ERSATZ to TENDERMINT

    `n_epochs` defines how many epochs into the past we look in
    """
    epoch_seq = int(get_epoch()["seq"])
    logging.info(f"looking for when {node_id} change status from within epoch {epoch_seq} to {epoch_seq-n_epochs}")
    for i in range(0, n_epochs):
        epoch_data = get_epoch(epoch_seq - i)
        vdata = [v for v in epoch_data["validators"] if v["id"] == node_id]

        if len(vdata) == 0:
            # validator didn't even exist in this epoch
            continue

        ranking_score = vdata[0]["rankingScore"]
        logging.info(
            f"epoch {epoch_data['seq']}: status {ranking_score['status']} previous: {ranking_score['previousStatus']}"
        )

        if ranking_score["status"] != ranking_score["previousStatus"]:
            found = str(int(epoch_data["seq"]) - 1)
            logging.info(f"node demoted at the end of epoch {found}")
            return found

    assert False, f"unable to find where {node_id} changed status within {n_epochs} epochs starting from {epoch_seq}"


def assert_node_status(pubkey, current, previous, voting_power=None):
    """
    Assert that the rankingScore node status for the node with the given pubkey are as expected
    """

    now = time.time()
    while time.time() <= now + 30:
        all_nodes = networkMod.get_node_details()
        node_details = next((item for item in all_nodes if item["pubKey"] == pubkey), None)

        if (
            node_details is not None
            and node_details["rankingScore"]["status"] == current
            and node_details["rankingScore"]["previousStatus"] == previous
        ):
            return

        time.sleep(1)

    assert node_details, f"failed to find new node with pubkey {pubkey} in the datanode"
    assert (
        node_details["rankingScore"]["status"] == current
    ), f"expected status of {current} got {node_details['rankingScore']['status']}"
    assert (
        node_details["rankingScore"]["previousStatus"]
        == f"expected previous status of {previous} got {node_details['rankingScore']['status']}"
    )
    if voting_power is not None:
        node_details["rankingScore"]["votingPower"] == str(voting_power)


def get_epoch(seq=0):
    response = networkMod.getEpochData(id=seq)
    return json.loads(MessageToJson(response, including_default_value_fields=True))["epoch"]


def get_previous_epoch():
    current_seq = int(get_epoch()["seq"]) - 1
    return get_epoch(seq=current_seq)


def log_node_changes(from_epoch):
    """
    Given a start epoch logs all the validator sets of each type for each epoch until the latest
    to help see over the course of a test which nodes went were. Its stritly a debug helper.
    """

    latest_epoch = get_epoch()

    all_nodes_ever = []
    this_epoch = from_epoch

    logging.info(f"node changes from {this_epoch['seq']} to {latest_epoch['seq']}")
    while True:
        tendermint = []
        ersatz = []
        pending = []

        node_id_to_score = dict()
        for n in this_epoch["validators"]:
            node_id = n["id"]

            if node_id not in all_nodes_ever:
                all_nodes_ever.append(node_id)

            node_id_to_score[node_id] = n

            i = all_nodes_ever.index(node_id)
            if n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_TENDERMINT":
                tendermint.append(i)
            if n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_ERSATZ":
                ersatz.append(i)
            if n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_PENDING":
                pending.append(i)

        tendermint.sort()
        ersatz.sort()
        pending.sort()

        logging.info(f"epoch {this_epoch['seq']}")
        logging.info(f"nodeset  {tendermint} {ersatz} {pending}")

        next_seq = int(this_epoch["seq"]) + 1
        if next_seq > int(latest_epoch["seq"]):
            break
        this_epoch = get_epoch(seq=next_seq)

    logging.info("NodeIDs to enumeration")
    for i, node_id in enumerate(all_nodes_ever):
        logging.info(f"nodeID {node_id} -> {i}")

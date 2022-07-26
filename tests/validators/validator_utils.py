import json
import time
from google.protobuf.json_format import MessageToJson
from modules.networkMod import networkMod
from modules.utils import utils
from modules.vegacapsule.vega_commands import announce_node
from settings import *



def wait_for_validator_update(node_wallet_pk, from_epoch):
    """
    Find any validator updates that happen
    """
    logging.info(f"looking for validator update for {node_wallet_pk} in epoch {from_epoch}")
    update_events = utils.scan_events(busEventTypeDict.get("ValidatorUpdate")["Name"])
    update_events = [json.loads(e) for e in update_events]
    evts = [e for e in update_events if e['validatorUpdate']['vegaPubKey'] == node_wallet_pk and e['validatorUpdate']['fromEpoch'] == str(from_epoch)]
    assert len(evts) == 1, f"should only have one validator update for epoch, got {len(evts)}"
    return evts[-1]


def wait_for_signer_event(eth_address, event_type, expected_events=1):
    """
    Find any validator updates that happen
    """
    logging.info(f"looking for event type {event_type} for address {eth_address}")
    update_events = utils.scan_events(busEventTypeDict.get("ERC20SignerEvent")["Name"], tmout=time.time()+90)
    update_events = [json.loads(e) for e in update_events]
    for e in update_events:
        logging.info(e)
    evts = [e for e in update_events if e['erc20MultisigSignerEvent']['type'] == event_type and e['erc20MultisigSignerEvent']['signer'] == eth_address]
    assert len(evts) > 0
    return None



def assert_node_status(pubkey, current, previous, voting_power=None):
    """
    Assert that the rankingScore node status for the node with the given pubkey are as expected
    """

    now = time.time()
    while time.time() <= now + 30:
        all_nodes = networkMod.get_node_details()
        node_details = next((item for item in all_nodes if item["pubKey"] == pubkey), None)

        if node_details is not None and node_details["rankingScore"]["status"] == current and node_details["rankingScore"]["previousStatus"] == previous:
            return

        time.sleep(1)

    assert node_details, f"failed to find new node with pubkey {pubkey} in the datanode"
    assert node_details["rankingScore"]["status"] == current, f"expected status of {current} got {node_details['rankingScore']['status']}"
    assert node_details["rankingScore"]["previousStatus"] == f"expected previous status of {previous} got {node_details['rankingScore']['status']}"
    if voting_power is not None:
        node_details["rankingScore"]["votingPower"] == str(voting_power)


def get_epoch(seq = 0):
    response = networkMod.getEpochData(id=seq)
    return json.loads(MessageToJson(response, including_default_value_fields=True))['epoch']


def get_previous_epoch():
    current_seq = int(get_epoch()["seq"]) - 1
    return get_epoch(seq = current_seq)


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

        next_seq = int(this_epoch["seq"]) +1
        if next_seq > int(latest_epoch["seq"]):
            break
        this_epoch = get_epoch(seq=next_seq)


    logging.info("NodeIDs to enumeration")
    for i, node_id in enumerate(all_nodes_ever):
        logging.info(f"nodeID {node_id} -> {i}")


def announce_node_to_pending(network_node, pubkey, index):
    logging.info(f"announcing node with pubkey {pubkey} into the validator set")

    tokens = networkMod.return_network_param('reward.staking.delegation.minimumValidatorStake')
    networkMod.set_stake_holder(get_context(), int(tokens), eth_account=index, pub_wallet=pubkey, already_scaled=True)
    network_node.wait_until_ready()

    from_epoch = int(networkMod.getEpochData().epoch.seq) + 3
    announce_node(network_node, from_epoch)
    validator_update = wait_for_validator_update(pubkey, from_epoch)
    logging.info(f"found update event: {validator_update}")
    node_id = validator_update['validatorUpdate']['nodeId']

    while int(networkMod.get_api_epoch_data()['seq']) < int(from_epoch):
        utils.pause_until_new_epoch()

    networkMod.get_node_details(node=node_id)
    return node_id
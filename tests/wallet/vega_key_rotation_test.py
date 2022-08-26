import time
import pytest
from modules.apiMod import apiMod
from modules.networkMod import networkMod
from modules.vegacapsule import vega_commands
from modules.vegacapsule import network
from modules.utils import utils
from settings import *


@pytest.mark.key_rotation
def test_hot_key_rotation(context):
    """
    0067-KEYS-002
    Vega hot key rotation
    """
    # This test will only work on vega capsule , else skip the test
    if not USE_VEGACAPSULE:
        pytest.skip("skipping test, requires vegacapsule")

    # First retrieve the node details of the validator for the key rotation
    node = network.Network.list_nodes(mode="validator")[1]

    # Next retrieve the master key for the node which will be the same as the node ID
    node_master_key = vega_commands.get_node_wallet_master_key(node)
    node_master_key = node_master_key["id"]

    # For the retrieved node ID identify and store the validator's current public key
    # This will be the public key that will be rotated
    api_node_details = networkMod.get_node_details()
    for n in api_node_details:
        if n["id"] == node_master_key:
            wallet_current_key = n["pubKey"]

    # For the current validator public key , retrieve and store the stake
    original_party_stake = apiMod.get_parties_stake(partyId=wallet_current_key)
    original_party_stake = original_party_stake["currentStakeAvailable"]
    assert int(original_party_stake) > 0, f"No stake available for the validator public key {wallet_current_key}"

    # For the current validator public key , retrieve and store the delegations
    epoch_seq = networkMod.getEpochData().epoch.seq
    original_party_delegation = apiMod.get_api_delegations(party=wallet_current_key, epoch_seq=epoch_seq,
                                                           node_id=node_master_key)
    original_party_delegation = original_party_delegation["delegations"][0]["amount"]
    assert int(original_party_delegation) > 0, f"No delegations available for the validator public key {wallet_current_key}"

    # Next generate a new public key to replace i.e. a new key to rotate with the old key
    wallet_keys = vega_commands.generate_node_wallet_key(node)
    wallet_new_key = wallet_keys["publicKey"]

    # Next isolate the key to a separate wallet - standard security practice
    isolated_wallet = vega_commands.isolate_node_wallet_key(node, wallet_new_key)
    isolated_wallet = isolated_wallet["filePath"]

    # Then import the isolated wallet into the node
    vega_commands.import_node_wallet(node, isolated_wallet)

    # Reload the imported wallet i.e. the new public key into validator memory
    vega_commands.reload_node_wallet(node)

    # Get the block height to set the key rotation transaction target block height
    stats = apiMod.get_api_statistics()
    curr_block_height = int(stats.statistics.block_height)
    target_block = curr_block_height + 5

    # All set - now generate the key rotation transaction and submit
    vega_commands.rotate_node_wallet_key(node, old_pubkey=wallet_current_key, new_pubkey=wallet_new_key,
                                         target_height=target_block, tx_height=curr_block_height)

    # Wait for an epoch for the key rotation transaction to be processed
    utils.pause_until_new_epoch()

    # Check events for the key rotation transaction
    check_key_rotation_from_events(event_type="KeyRotation", node_id=node_master_key, old_pubkey=wallet_current_key,
                                   new_pubkey=wallet_new_key, block_height=target_block)

    # Check the Key rotation transactions from the data node
    check_key_rotation_from_datanode(node_id=node_master_key, old_pubkey=wallet_current_key, new_pubkey=wallet_new_key,
                                     block_height=target_block)

    # Check the node details and ensure that the pubkey of the node has been changed to the new key
    api_node_details = networkMod.get_node_details(node=node_master_key)
    assert api_node_details["id"] == node_master_key
    assert api_node_details["pubKey"] == wallet_new_key

    # Check that the stake and delegations of the old key have been moved over to the new key
    # Checking the old key first
    # Wait for an epoch for the stake and delegations of the rotated key to be processed
    utils.pause_until_new_epoch()
    epoch_seq = networkMod.getEpochData().epoch.seq

    old_party_stake = apiMod.get_parties_stake(partyId=wallet_current_key)
    assert old_party_stake[
               "currentStakeAvailable"] == "0", f"Expected the stake to be 0 but found {old_party_stake['currentStakeAvailable']}"

    old_party_delegation = apiMod.get_api_delegations(party=wallet_current_key, epoch_seq=epoch_seq,
                                                      node_id=node_master_key)
    assert old_party_delegation[
               "delegations"] == [], f"Expected the delegation to be empty but found {old_party_delegation}"

    # Checking the stake and delegations for the new key
    new_party_stake = apiMod.get_parties_stake(partyId=wallet_new_key)
    assert new_party_stake[
               "currentStakeAvailable"] == original_party_stake, f"Expected the stake to be {original_party_stake} but found {new_party_stake['currentStakeAvailable']}"

    new_party_delegation = apiMod.get_api_delegations(party=wallet_new_key, epoch_seq=epoch_seq,
                                                      node_id=node_master_key)
    assert new_party_delegation["delegations"][0][
               "amount"] == original_party_delegation, f"Expected the delegation {original_party_delegation} but found {new_party_delegation['delegations'][0]['amount']}"


def check_key_rotation_from_events(event_type=None, max_wait=10, node_id=None, old_pubkey=None, new_pubkey=None,
                                   block_height=None):
    key_rotation_events = utils.scan_events(busEventTypeDict.get(event_type)["Name"],
                                            tmout=time.time() + max_wait,
                                            search_list=[
                                                node_id,
                                                old_pubkey,
                                                new_pubkey,
                                                str(block_height)]
                                            )

    # Assert the data
    for key_rotation in key_rotation_events:
        key_rotation = json.loads(key_rotation)
        assert key_rotation["keyRotation"]["nodeId"] == node_id
        assert key_rotation["keyRotation"]["oldPubKey"] == old_pubkey
        assert key_rotation["keyRotation"]["newPubKey"] == new_pubkey
        assert key_rotation["keyRotation"]["blockHeight"] == str(block_height)


def check_key_rotation_from_datanode(node_id=None, old_pubkey=None, new_pubkey=None, block_height=None):
    key_rotations = apiMod.get_api_key_rotations_for_node(node_id=node_id)
    if key_rotations:
        for i in range(len(key_rotations["rotations"])):
            if key_rotations["rotations"][i]["oldPubKey"] == old_pubkey and \
                    key_rotations["rotations"][i]["newPubKey"] == new_pubkey and \
                    key_rotations["rotations"][i]["blockHeight"] == str(block_height):
                logging.info(
                    f"Key Rotation match found Old pubkey {old_pubkey} New pubkey {new_pubkey} Block Height {block_height}")
                return
    assert False

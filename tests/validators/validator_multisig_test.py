
import logging
import pytest


from modules.utils import utils
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.smartContractsMod import contractMod

from modules.vegacapsule import vega_commands
from modules.vegacapsule.network import Network
from managers.layer import Prep_data
from settings import *

from .validator_utils import wait_for_signer_event, wait_for_validator_update, get_previous_epoch

prep_data = Prep_data()


def drop_node(context):

    node_detail = apiMod.get_node_details()[-1]
    dropped_node = Network.get_node(node_detail['pubKey'])

    n_staked_total = int(node_detail["stakedTotal"])
    if n_staked_total > 0:
        node_idx = contractMod.get_node_idx_for_node(node_detail['pubKey'])
        contractMod.self_undelegate(context, node_idx, n_staked_total, already_scaled=True)

    utils.wait_for_node_removal(node_detail['id'])
    return dropped_node, node_detail['pubKey']


@pytest.fixture
def with_dropped_node(context, require_five_nodes):
    """
    Take a node from the assumed 5 node network and drop a node so that it becomes
    a 4 node network
    """

    # change tendermint.number to 4, and forcibly drop a node, then restore to 5 so a slot is available for it to come back
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="4")
    dropped_node, dropped_node_pk = drop_node(context)
    contractMod.remove_node_from_multisig_contract(dropped_node)
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="5")

    yield dropped_node, dropped_node_pk

    # restore network to how it was by adding it to the contract again
    contractMod.add_node_to_multisig_contract(dropped_node)

    # delegate again so we've back to before
    contractMod.self_delegate(context, contractMod.get_node_idx_for_node(dropped_node_pk), 2)



@pytest.mark.validators
@pytest.mark.big_network
@pytest.mark.network_infra
def test_multisig_scores(context, with_dropped_node):
    """
    0069-VCBS-012 Tendermint validators missing signature test 1

    0069-VCBS-013 not on contract and is a top signer score of 0

    0069-VCBS-050 not on contract not a top signer score of 1
    """
    # the dropped node will be reannounce and then known as the new node
    new_node, node_wallet_pk = with_dropped_node

    # stake vega to get past spam protection
    validator_index = new_node.get_index() # how do we normally do this
    contractMod.set_stake_holder(context, None, eth_account=validator_index, pub_wallet=node_wallet_pk)


    logging.info(f"announcing new node {node_wallet_pk}...")
    from_epoch = int(apiMod.getEpochData().epoch.seq) + 3
    vega_commands.announce_node(new_node, from_epoch)


    validator_update = wait_for_validator_update(node_wallet_pk, expected_events=2)
    logging.info(f"found update event: {validator_update}")
    assert validator_update['validatorUpdate']['vegaPubKey'] == node_wallet_pk
    new_node_id = validator_update['validatorUpdate']['nodeId']

    # self delegate 
    logging.info(f"waiting for the first first heartbeat...")
    n_wait = from_epoch + 1 - int(apiMod.getEpochData().epoch.seq) 
    if n_wait > 0:
        utils.pause_until_new_epoch(no_epochs=n_wait)
    utils.wait_for_node_types(4, 0, 1)
    
    contractMod.self_delegate(context, validator_index, 100000)

    utils.wait_for_node_types(5, 0, 0)
    utils.pause_until_new_epoch() # we need to pause for another epoch because we look at the previous and the promoted node may still be pending in that epoch



    # check multisig score is 0 because its not on the contract but everyone elses is 1 because they are
    logging.info("0069-VCBS-012 Tendermint validators missing signature test 1")
    epoch_data = get_previous_epoch()
    for validator in epoch_data["validators"]:
        expected_score = "1"
        if validator['pubKey'] == node_wallet_pk:
            expected_score = "0"
        logging.info(validator)
        assert validator["rewardScore"]["multisigScore"] == expected_score, f"multisig score for {validator['id']} {validator['rewardScore']['multisigScore']}, expected {expected_score}"



    logging.info("0069-VCBS-013 not on contract and is a top signer score of 0")
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="4")
    utils.pause_until_new_epoch()
    epoch_data = get_previous_epoch()
    sorted_by_scores = [v for v in epoch_data['validators']]
    sorted_by_scores.sort(key=lambda v:float(v["rewardScore"]["validatorScore"]))
    for i in range(1,5):
        validator = sorted_by_scores[i]
        expected_score = "1"
        if validator["pubKey"] == node_wallet_pk:
            expected_score = "0"
        assert validator["rewardScore"]["multisigScore"] == expected_score, f"multisig score for {validator['id']} {validator['rewardScore']['multisigScore']}, expected {expected_score}"

    

    # undelegate all so that it'll be the worst performer
    logging.info("0069-VCBS-050 not on contract not a top signer score of 1")
    node_detail = apiMod.get_node_details(node=new_node_id)
    n_staked_total = int(node_detail["stakedTotal"])
    if n_staked_total > 0:
        node_idx = contractMod.get_node_idx_for_node(node_detail['pubKey'])
        contractMod.self_undelegate(context, node_idx, n_staked_total, already_scaled=True)
    
    utils.pause_until_new_epoch()
    epoch_data = get_previous_epoch()
    sorted_by_scores = [ v for v in epoch_data['validators']]
    sorted_by_scores.sort(key=lambda v:float(v["rewardScore"]["validatorScore"]))

    for n in sorted_by_scores:
        logging.info(f"node id {n['id']} score {n['rewardScore']}")
    lowest_score = sorted_by_scores[0]
    assert lowest_score["id"] == new_node_id, f"expected node {new_node_id} to have the lowest reward score but it did not"
    assert lowest_score["rewardScore"]["multisigScore"] == "1"

    
@pytest.mark.validators
@pytest.mark.big_network
@pytest.mark.network_infra
def test_multisig_forced_remove(context, require_five_nodes):
    """
    0069-VCBS-051 Test that if we remove a node's eth key from the multisig contract that it'll get a score of zero
    """
    # pick any node it doesn't matter
    node_detail = apiMod.get_node_details()[-1]
    node = Network.get_node(node_detail["pubKey"])
    try:
        logging.info(f"removing nodeID {node_detail['id']} from smart contract")
        contractMod.remove_node_from_multisig_contract(node)

        # wait for event from core
        wait_for_signer_event(node.get_ethereum_address(), "TYPE_REMOVED")

        # wait for it to be process and appear in the previous epoch
        utils.pause_until_new_epoch()
        epoch_data = get_previous_epoch()

        for v in epoch_data["validators"]:
            logging.info(f"{v['id']} has scores {v['rewardScore']}")
        for v in epoch_data["validators"]:
            logging.info("")
            if v["pubKey"] == node_detail["pubKey"]:
                assert v["rewardScore"]["multisigScore"] == "0"
    finally:
        contractMod.add_node_to_multisig_contract(node)


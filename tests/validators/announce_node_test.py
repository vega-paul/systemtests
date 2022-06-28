'''
Test set for announcing nodes
'''


import logging
import pytest
import math

from modules.apiMod import apiMod
from modules.govMod import governMod

from modules.vegacapsule.network import Network
from modules.vegacapsule.vega_commands import announce_node
from modules.smartContractsMod import contractMod
from modules.utils import utils
from managers.layer import Prep_data

from .validator_utils import get_epoch, wait_for_validator_update, assert_node_status
from settings import *

prep_data = Prep_data()

@pytest.mark.full
@pytest.mark.validators
def test_non_validator_announces():
    """
    0069-VCBS-044
    Sending an announce node command from a non validator node should fail
    """

    if not USE_VEGACAPSULE:
        pytest.skip("skipping test, requires vegacapsule")

    # find a non-validator node
    nodes = Network.list_nodes(mode="full")
    if len(nodes) == 0:
        pytest.skip("skipping test, requires at least one non-validator node")

    epoch_seq = apiMod.getEpochData().epoch.seq
    ret, _, stderr = announce_node(nodes[0], int(epoch_seq+100))
    assert ret != 0, f"expected annouce node to fail"

    # I'm not the biggest fan of comparing string output like this, but there is no other 
    # way to be sure that *this* was the error and not some other unrelated issue
    assert "node is not a validator" in stderr, f"unexpected stderr {stderr}"



@pytest.mark.big_network
@pytest.mark.validators
def test_validator_promotion_demotion(context, with_new_node_cleanup):
    """
    0069-VCBS-001
    Sending an announce node command from a validator node allows it to become part of the set

    0069-VCBS-034
    Verify that a node node, once added successfully to the topology, is shown on data-node API with the status pending

    0069-VCBS-045
    Send a valid announce node from a validator node should result in a validator update event with the details of the validator and a validator ranking event.

    0069-VCBS-035
    Promote a node to become an ersatz validator

    0069-VCBS-036
    Demote a Tendermint validator due to lack of slots

    0069-VCBS-037
    Demote an ersatz validator due to lack of slots

    0069-VCBS-010
    Verify that for all ersatz validators their multisig score is 1

    0069-VCBS-014
    Verify that the validator score is always equal to the stakeScore x perfScore x multisigScore when the validator is a Tendermint validator

    0069-VCBS-015
    Verify that the validator score is always equal to the stakeScore x perfScore when the validator is an ersatz validator
    """

    new_node, node_wallet_pk = with_new_node_cleanup


    # stake vega to get past spam protection
    validator_index = new_node.get_index() - 1 
    contractMod.set_stake_holder(context, None, eth_account=validator_index, pub_wallet=node_wallet_pk)


    logging.info(f"announcing new node {node_wallet_pk}...")
    new_node.wait_until_ready()
    from_epoch = int(apiMod.getEpochData().epoch.seq) + 3
    announce_node(new_node, from_epoch)


    # 0069-VCBS-045
    validator_update = wait_for_validator_update(node_wallet_pk)
    logging.info(f"found update event: {validator_update}")
    assert validator_update['validatorUpdate']['vegaPubKey'] == node_wallet_pk


    # 0069-VCBS-034
    utils.wait_for_node_types(5, 0, 1)
    assert_node_status(node_wallet_pk, 'VALIDATOR_NODE_STATUS_PENDING', 'VALIDATOR_NODE_STATUS_PENDING')

    # self delegate to get the positive performance score and wait for some heartbeats to be sent
    contractMod.self_delegate(context, validator_index, 1)

    # wait an epoch after the first heartbeat should have been sent (it might get sent at the end of one epoch and received in the next)
    logging.info(f"waiting for the first first heartbeat...")
    n_wait = from_epoch + 1 - int(apiMod.getEpochData().epoch.seq) 
    if n_wait > 0:
        utils.pause_until_new_epoch(no_epochs=n_wait)
    utils.wait_for_node_types(5, 1, 0)


    # 0069-VCBS-036
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="4")
    utils.wait_for_node_types(4, 2, 0)

    # 0069-VCBS-010 0069-VCBS-015 0069-VCBS-014  Verify scores as as expected
    epoch_data = get_epoch(seq=int(get_epoch()["seq"]) - 1)
    for validator in epoch_data["validators"]:
        stake_score = validator['rewardScore']['rawValidatorScore']
        perf_score = validator['rewardScore']['performanceScore']
        multisig_score = validator['rewardScore']['multisigScore']
        validator_score = validator['rewardScore']['validatorScore']
        expected_score = float(stake_score) * float(perf_score) * float(multisig_score)
        assert math.isclose(float(validator_score), expected_score), f"expected a {expected_score} stake but got {validator_score} node_id: {validator['id']}"

        if validator['rewardScore']['validatorStatus'] == 'VALIDATOR_NODE_STATUS_ERSATZ':
            assert multisig_score == '1', f"expected multisig score of 1 for ersatz validator, got { validator['rewardScore']['multisigScore']}"


    # 0069-VCBS-037 
    governMod.param_change(context=context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="0.25")
    _, ersatz, pending = utils.wait_for_node_types(4, 1, 1)
    assert ersatz[0]["rankingScore"]["rankingScore"] > pending[0]["rankingScore"]["rankingScore"]



@pytest.mark.big_network
@pytest.mark.validators
@pytest.mark.network_infra
def test_validator_announce_and_kicked(context, with_new_node):
    """
    0069-VCBS-028
    Verify that if a node has a 0 rankingScore for 1e6 blocks gets removed from the network and will have to be re-announced.
    """

    new_node, node_wallet_pk = with_new_node

    # stake vega to get past spam protection
    validator_index = new_node.get_index() - 1 
    contractMod.set_stake_holder(context, None, eth_account=validator_index, pub_wallet=node_wallet_pk)


    logging.info(f"announcing new node {node_wallet_pk}...")
    new_node.wait_until_ready()
    from_epoch = int(apiMod.getEpochData().epoch.seq) + 3
    announce_node(new_node, from_epoch)


    # 0069-VCBS-045
    validator_update = wait_for_validator_update(node_wallet_pk)
    logging.info(f"found update event: {validator_update}")
    assert validator_update['validatorUpdate']['vegaPubKey'] == node_wallet_pk
    node_id = validator_update['validatorUpdate']['nodeId']
    while int(apiMod.get_api_epoch_data()['seq']) < int(from_epoch):
        utils.pause_until_new_epoch()
    utils.wait_for_node_types(5, 0, 1)

    # now wait for it to be kicked out
    utils.wait_for_node_removal(node_id)

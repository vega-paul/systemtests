import json
import logging
import time
import pytest
from google.protobuf.empty_pb2 import Empty
from modules import grpc_stub_trd_data
from modules.apiMod import apiMod
from modules.smartContractsMod import contractMod
from modules.utils import utils
from settings import busEventTypeDict
from managers import layer
from modules.genMod import genesis
from modules.govMod import governMod

prep_data = layer.Prep_data()
np = genesis.Genesis()


@pytest.mark.votingpower
@pytest.mark.full
@pytest.mark.skip(reason='https://github.com/vegaprotocol/system-tests/issues/884')
def test_validator_voting_power_equal_delegation(context):
    """
    Test to satisfy Acceptance Criteria - 0066-VALW-001
    Basic sanity check - all validators have equal delegations
    and hence the voting power is the same for all nodes given
    all other parameters are the same
    """
    # First get Node details
    node_details = apiMod.get_node_details()
    logging.info(f"Node details are - {node_details}")

    # Iterate through the node details and ensure same number of tokens are delegated to all nodes
    tokens_to_delegate = 2000.345
    number_of_validators = 0

    for n in node_details:
        contractMod.undelegate_all_existing_parties(context,node_id=n['id'])
        node_idx = contractMod.get_node_idx_for_node(node_pubkey=n["pubKey"])
        number_of_validators += 1
        # if only self delegation exists - self undelegate them
        if int(n['stakedByOperator']) > 0:
            contractMod.self_undelegate(context, node_idx, n['stakedByOperator'], already_scaled=True)

        # Delegate pre-determined nuber of tokens to each node
        contractMod.self_delegate(context, node_idx, tokens_to_delegate)
    # Check and assert the voting power
    check_validator_tendermint_voting_power(number_of_validators)


@pytest.mark.votingpower
@pytest.mark.full
@pytest.mark.skip(reason='https://github.com/vegaprotocol/system-tests/issues/884')
def test_validator_voting_power_unequal_delegation(context):
    """
    Test to satisfy Acceptance Criteria - 0066-VALW-002
    Non-uniform stake check - one validator have a different amount of token delegations
    and hence the voting power for that node is different to the other nodes
    all other parameters are the same
    """
    # First get Node details
    node_details = apiMod.get_node_details()
    logging.info(f"Node details are - {node_details}")

    # Iterate through the node details and perform delegations to nodes
    tokens_to_delegate = 4868.48
    number_of_validators = 0
    for n in node_details:
        number_of_validators += 1
        contractMod.undelegate_all_existing_parties(context,node_id=n['id'])
        node_idx = contractMod.get_node_idx_for_node(node_pubkey=n["pubKey"])
        # if only self delegation exists - self undelegate them
        if int(n['stakedByOperator']) > 0:
            contractMod.self_undelegate(context, node_idx, n['stakedByOperator'], already_scaled=True)
        if node_idx == 0:
            tokens_to_delegate = float(tokens_to_delegate / 2)
        else:
            tokens_to_delegate = tokens_to_delegate * 2

        contractMod.self_delegate(context, node_idx, tokens_to_delegate)
    # Check and assert the voting power
    check_validator_tendermint_voting_power(number_of_validators)
    

@pytest.mark.votingpower
@pytest.mark.full
@pytest.mark.skip(reason='https://github.com/vegaprotocol/system-tests/issues/884')
def test_validator_voting_power_zero_delegation_for_one_node(context):
    """
    Test to satisfy Acceptance Criteria - 0066-VALW-003
    Zero stake check  - one validator has zero delegations
    and hence the voting power for that node is 10
    all other parameters are the same
    """
    # First get Node details
    node_details = apiMod.get_node_details()
    logging.info(f"Node details are - {node_details}")

    # Iterate through the node details and perform delegations to nodes
    tokens_to_delegate = 3482.78
    for n in node_details:
        contractMod.undelegate_all_existing_parties(context, node_id=n['id'])
        node_idx = contractMod.get_node_idx_for_node(node_pubkey=n["pubKey"])
        # if only self delegation exists - self undelegate them
        if int(n['stakedByOperator']) > 0:
            contractMod.self_undelegate(context, node_idx, n['stakedByOperator'], already_scaled=True)
        if node_idx != 0:
            contractMod.self_delegate(context, node_idx, tokens_to_delegate)
    # check for the voting power of the nodes
    node_details = apiMod.get_node_details()
    for n in node_details:
        n_id = n["id"]
        n_staked_total = int(n["stakedTotal"])
        n_voting_power = int(n["rankingScore"]["votingPower"])
        n_tm_pub_key = n["tmPubKey"]
        if n_staked_total == 0:
            # For the same node , retrieve the voting power from Tendermint and confirm if the value is correct
            tm_voting_power = apiMod.get_api_voting_power(tm_pub_key=n_tm_pub_key, expected_value=1)
            assert n_voting_power == 1, f"Expected voting power = 1 for node but received {n_voting_power}"
            assert tm_voting_power[
                       n_tm_pub_key] == str(
                1), f"Expected voting power = 1 for node from Tendermint but received {tm_voting_power}"
            break


@pytest.mark.votingpower
@pytest.mark.full
@pytest.mark.skip(reason='https://github.com/vegaprotocol/system-tests/issues/884')
def test_validator_voting_power_zero_delegations_all_nodes(context):
    """
    Test to satisfy Acceptance Criteria - 0066-VALW-005
    Sanity check if everyone unstakes and undelegates   - All validator have zero delegations
    and hence the voting power for all nodes is 10
    all other parameters are the same
    """
    # First get Node details
    node_details = apiMod.get_node_details()
    logging.info(f"Node details are - {node_details}")

    # Iterate through the node details and un delegate all tokens from all nodes
    for n in node_details:
        contractMod.undelegate_all_existing_parties(context,node_id=n['id'])
        node_idx = contractMod.get_node_idx_for_node(node_pubkey=n["pubKey"])
        # if only self delegation exists - self undelegate them
        if int(n['stakedByOperator']) > 0:
            contractMod.self_undelegate(context, node_idx, n['stakedByOperator'], already_scaled=True)

    # Once again retrieve the delegations and ensure total stake is 0 for all nodes
    # And assert if the voting power have been updated to 10
    node_details = apiMod.get_node_details()
    for n in node_details:
        n_staked_total = int(n["stakedTotal"])
        n_voting_power = int(n["rankingScore"]["votingPower"])
        n_tm_pub_key = n["tmPubKey"]
        assert n_staked_total == 0, f"Expected 0 stake for node but received {n_staked_total} for {n['id']}"
        assert n_voting_power == 10, f"Expected voting power = 10 for node but received {n_voting_power} for {n['id']}"
        # For the same node , retrieve the voting power from Tendermint and confirm if the value is correct
        tm_voting_power = apiMod.get_api_voting_power(tm_pub_key=n_tm_pub_key, expected_value=10)
        assert tm_voting_power[
                   n_tm_pub_key] == str(
            10), f"Expected voting power = 10 for node from Tendermint but received {tm_voting_power}"


def check_validator_tendermint_voting_power(number_of_validators):
    now = time.time()
    voting_validator_power_match = False
    voting_tm_voting_power_match = False
    node_details = apiMod.get_node_details()
    no_of_nodes = len(node_details)
    while time.time() <= now + 10:
        nodes_match = 0
        for n in node_details:
            n_tm_pub_key = n["tmPubKey"]
            n_performance_score = float(n["rankingScore"]["performanceScore"])
            n_voting_power = int(n["rankingScore"]["votingPower"])
            tm_voting_power = apiMod.get_api_voting_power(tm_pub_key=n_tm_pub_key)
            logging.info(
                f"Voting power of Tendermint Key {n_tm_pub_key} in Tendermint - {tm_voting_power} API - {n_voting_power}")
            if int(tm_voting_power[n_tm_pub_key]) == n_voting_power:
                # Calculate abd assert the validator voting power
                calculated_validator_voting_power = calculate_validator_voting_power(node_details, number_of_validators,
                                                                                     n_performance_score)
                voting_validator_power_match = (calculated_validator_voting_power == n_voting_power)
                assert voting_validator_power_match,f"Expected validator voting power is {calculated_validator_voting_power} received {n_voting_power}"
                voting_tm_voting_power_match = (int(tm_voting_power[
                               n_tm_pub_key]) == n_voting_power)
                assert voting_tm_voting_power_match, f"Validator voting power don't match {tm_voting_power[n_tm_pub_key]} vs {n_voting_power}"
                logging.info(f"Voting power MATCH - TM {tm_voting_power} == API {n_voting_power}")
                nodes_match += 1
        if nodes_match == no_of_nodes:
            break
        else:
            time.sleep(0.2)


def calculate_validator_voting_power(node_details, total_no_of_validators, validator_performance_score):
    total_validator_score = 0
    stake_score = 1 / total_no_of_validators
    for n in node_details:
        n_performance_score = float(n["rankingScore"]["performanceScore"])
        total_validator_score = total_validator_score + (n_performance_score * stake_score)

    # Normalise the score and multiply by 10000 to derive the validator voting power
    validator_voting_power = int(((stake_score * validator_performance_score) / total_validator_score) * 10000)
    return validator_voting_power

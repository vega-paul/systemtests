import logging
import time
import pytest
from modules.apiMod import apiMod
from modules.smartContractsMod import contractMod
from modules.utils import utils
from managers import layer
from modules.genMod import genesis
from modules.govMod import governMod

prep_data = layer.Prep_data()
np = genesis.Genesis()


@pytest.fixture(autouse=True, scope='module')
def validator_performance_score_setup(context):
    # Reset network param to something reasonable - reward.staking.delegation.minimumValidatorStake
    old_value_min_validator_stake = apiMod.return_network_param("reward.staking.delegation.minimumValidatorStake")

    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake",
                           valChange="3000000000000000000")
    context["param_changes"] = []
    yield
    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake",
                           valChange=old_value_min_validator_stake)


@pytest.mark.validator_performance
@pytest.mark.full
def test_validator_performance_score(context):
    """
    Test to satisfy Acceptance Criteria - 0064-VALP-001
    """
    # Retrieve and store the network param - reward.staking.delegation.minimumValidatorStake
    min_validator_stake = int(apiMod.return_network_param("reward.staking.delegation.minimumValidatorStake"))

    # Set tokens to above and below the reward.staking.delegation.minimumValidatorStake param
    tokens_above_min_validator_stake = 4.34
    scaled_token = contractMod.erc20_token_formatter(contractMod.contract_info()['token'][0],
                                                     tokens_above_min_validator_stake)
    assert scaled_token > min_validator_stake

    tokens_below_min_validator_stake = 2.67
    scaled_token = contractMod.erc20_token_formatter(contractMod.contract_info()['token'][0],
                                                     tokens_below_min_validator_stake)
    assert scaled_token < min_validator_stake

    # First get Node details
    node_details = apiMod.get_node_details()

    # Iterate through the node details and ensure tokens are delegated to all nodes
    number_of_validators = 0
    for n in node_details:
        number_of_validators += 1
        n_staked_total = int(n["stakedTotal"])
        node_idx = get_node_idx_for_node(node_pubkey=n["pubKey"])
        if n_staked_total > 0:
            # Un delegate all the tokens from the node
            contractMod.self_undelegate(context, node_idx, n_staked_total, format_tokens=False)
        # Delegate pre-determined nuber of tokens to each node with tokens more than minimumValidatorStake
        # For the last node , delegate tokens less than minimumValidatorStake
        if number_of_validators == len(node_details):
            contractMod.self_delegate(context, node_idx, tokens_below_min_validator_stake)
        else:
            contractMod.self_delegate(context, node_idx, tokens_above_min_validator_stake)

    # Now that the delegations are done , wait for a fresh epoch and then
    # check for the voting power and performance scores of the nodes
    utils.pause_until_new_epoch()

    # Check and assert the voting power and performance scores
    node_details = apiMod.get_node_details()
    for n in node_details:
        n_staked_total = int(n["stakedTotal"])
        if n_staked_total < min_validator_stake:
            check_validator_performance_score(node=n, zero_perf_score=True)
        elif n_staked_total > min_validator_stake:
            check_validator_performance_score(node=n, zero_perf_score=False)
        else:
            assert False, "Delegations to nodes is NOT as expected !!!"


@pytest.mark.validator_performance
@pytest.mark.full
def test_validator_performance_score_with_sufficient_self_delegation(context):
    """
    Test to satisfy Acceptance Criteria - 0064-VALP-002
    """
    # Retrieve and store the network param - reward.staking.delegation.minimumValidatorStake
    min_validator_stake = int(apiMod.return_network_param("reward.staking.delegation.minimumValidatorStake"))

    # Set tokens to greater than the reward.staking.delegation.minimumValidatorStake param
    tokens_above_min_validator_stake = 3.45
    scaled_token = contractMod.erc20_token_formatter(contractMod.contract_info()['token'][0],
                                                     tokens_above_min_validator_stake)
    assert scaled_token > min_validator_stake

    # First get Node details
    node_details = apiMod.get_node_details()
    logging.info(f"Node details are - {node_details}")

    # Iterate through the node details and ensure same number of tokens are delegated to all nodes
    for n in node_details:
        n_staked_total = int(n["stakedTotal"])
        node_idx = get_node_idx_for_node(node_pubkey=n["pubKey"])
        if n_staked_total > 0:
            # Un delegate all the tokens from the node
            contractMod.self_undelegate(context, node_idx, n_staked_total, format_tokens=False)
        # Delegate pre-determined nuber of tokens to each node
        contractMod.self_delegate(context, node_idx, tokens_above_min_validator_stake)

    # Now that the delegations are done , wait for a fresh epoch and then
    # check for the voting power of the nodes
    utils.pause_until_new_epoch()

    # Wait for the validator performance scores to be updated across all validators
    node_details = apiMod.get_node_details()
    for n in node_details:
        wait_for_validator_performance_score_update(node=n, expected_value=0.9)


@pytest.mark.validator_performance
@pytest.mark.full
def test_validator_performance_score_with_insufficient_self_delegation(context):
    """
    Test to satisfy Acceptance Criteria - 0064-VALP-005
    """
    # Retrieve and store the network param - reward.staking.delegation.minimumValidatorStake
    min_validator_stake = int(apiMod.return_network_param("reward.staking.delegation.minimumValidatorStake"))

    # Set tokens to above and below the reward.staking.delegation.minimumValidatorStake param
    tokens_above_min_validator_stake = 3.76
    scaled_token = contractMod.erc20_token_formatter(contractMod.contract_info()['token'][0],
                                                     tokens_above_min_validator_stake)
    assert scaled_token > min_validator_stake

    # First get Node details
    node_details = apiMod.get_node_details()
    logging.info(f"Node details are - {node_details}")

    # Iterate through the node details and ensure same number of tokens are delegated to all nodes
    for n in node_details:
        n_staked_total = int(n["stakedTotal"])
        node_idx = get_node_idx_for_node(node_pubkey=n["pubKey"])
        if n_staked_total > 0:
            # Un delegate all the tokens from the node
            contractMod.self_undelegate(context, node_idx, n_staked_total, format_tokens=False)
        # Delegate pre-determined nuber of tokens to each node
        contractMod.self_delegate(context, node_idx, tokens_above_min_validator_stake)

    # Now that the delegations are done , wait for a fresh epoch and then
    # check for the voting power of the nodes
    utils.pause_until_new_epoch()

    # Wait for the validator performance scores to be updated across all validators
    node_details = apiMod.get_node_details()
    for n in node_details:
        check_validator_performance_score(node=n, zero_perf_score=False)

    # Now update the network param - reward.staking.delegation.minimumValidatorStake
    # so that the minimum self-stake to be more than is self-delegated.
    min_validator_stake = min_validator_stake * 10
    governMod.param_change(context, keyChange='reward.staking.delegation.minimumValidatorStake',
                           valChange=str(min_validator_stake))

    # Now wait for an epoch to pass and then check the performance score of the validators
    utils.pause_until_new_epoch(no_epochs=2)
    node_details = apiMod.get_node_details()
    for n in node_details:
        check_validator_performance_score(node=n, zero_perf_score=True, min_voting_power=10)


def get_node_idx_for_node(node_pubkey=None):
    # Determine the correct Node ID
    for node_idx in range(0, 2):
        wallet_user, node_pub_key = contractMod.wallet_return_token(node_idx=node_idx)
        if node_pub_key == node_pubkey:
            return node_idx


def check_validator_performance_score(node=None, zero_perf_score=True, min_voting_power=None):
    n_voting_power = int(node["rankingScore"]["votingPower"])
    n_performance_score = float(node["rankingScore"]["performanceScore"])
    min_voting_power = 1 if min_voting_power is None else min_voting_power

    if zero_perf_score:
        assert n_performance_score == 0, f"Expected 0 perf score for node but received {n_performance_score}"
        assert n_voting_power == min_voting_power, f"Expected voting power = 10 for node but received {n_voting_power}"
    else:
        assert n_performance_score > 0, f"Expected perf score for node > 0 but received {n_performance_score}"
        assert n_voting_power > min_voting_power, f"Expected voting power > 10 for node but received {n_voting_power}"


def wait_for_validator_performance_score_update(node=None, expected_value=None):
    now = time.time()
    while time.time() < now + 60:
        node_details = apiMod.get_node_details(node=node["id"])
        n_performance_score = float(node_details["rankingScore"]["performanceScore"])
        if n_performance_score > float(expected_value):
            logging.info(f"Validator perf score is {n_performance_score} for node {node['id']}")
            assert True
            return
        time.sleep(0.2)
        continue
    assert False, f"Expected value not found, value found is {n_performance_score}"


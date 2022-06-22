import logging
import time
import pytest
from modules.apiMod import apiMod
from modules.smartContractsMod import contractMod
from modules.utils import utils
from managers import layer
from modules.genMod import genesis
from modules.govMod import governMod
from modules.vegacapsule.network import Network

prep_data = layer.Prep_data()
np = genesis.Genesis()


@pytest.fixture(autouse=True, scope='module')
def validator_performance_score_setup(context):
    # Reset network param to something reasonable - reward.staking.delegation.minimumValidatorStake
    old_value_min_validator_stake = apiMod.return_network_param("reward.staking.delegation.minimumValidatorStake")
    old_value_epoch_length = apiMod.return_network_param("validators.epoch.length")

    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake",
                           valChange="3000000000000000000")
    governMod.param_change(context=context, keyChange="validators.epoch.length",
                           valChange="30s")
    context["param_changes"] = []
    utils.pause_until_new_epoch()
    yield
    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake",
                           valChange=old_value_min_validator_stake)
    governMod.param_change(context=context, keyChange="validators.epoch.length",
                           valChange=old_value_epoch_length)


@pytest.mark.validator_performance
@pytest.mark.full
def test_validator_performance_score(context):
    """
    Test to satisfy Acceptance Criteria - 0064-VALP-001
    """
    # Retrieve and store the network param - reward.staking.delegation.minimumValidatorStake
    min_validator_stake = int(apiMod.return_network_param("reward.staking.delegation.minimumValidatorStake"))

    # Set tokens to above and below the reward.staking.delegation.minimumValidatorStake param
    token = contractMod.Token()
    tokens_above_min_validator_stake = 4.34
    scaled_token = token.erc20_token_formatter(tokens_above_min_validator_stake)
    assert scaled_token > min_validator_stake

    tokens_below_min_validator_stake = 2.67
    scaled_token = token.erc20_token_formatter(tokens_below_min_validator_stake)
    assert scaled_token < min_validator_stake

    # First get Node details
    node_details = apiMod.get_node_details()

    # Iterate through the node details and ensure tokens are delegated to all nodes
    number_of_validators = 0
    for n in node_details:
        number_of_validators += 1
        n_staked_total = int(n["stakedTotal"])
        node_idx = contractMod.get_node_idx_for_node(node_pubkey=n["pubKey"])
        if n_staked_total > 0:
            # Un delegate all the tokens from the node
            contractMod.self_undelegate(context, node_idx, n_staked_total, alread_scaled=True)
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
    token = contractMod.Token()
    scaled_token = token.erc20_token_formatter(fixed=tokens_above_min_validator_stake)
    assert scaled_token > min_validator_stake

    # First get Node details
    node_details = apiMod.get_node_details()
    logging.info(f"Node details are - {node_details}")

    # Iterate through the node details and ensure same number of tokens are delegated to all nodes
    for n in node_details:
        n_staked_total = int(n["stakedTotal"])
        node_idx = contractMod.get_node_idx_for_node(node_pubkey=n["pubKey"])
        if n_staked_total > 0:
            # Un delegate all the tokens from the node
            contractMod.self_undelegate(context, node_idx, n_staked_total, already_scaled=True)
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
@pytest.mark.big_network
def test_validator_performance_score_with_removed_validator(context):
    """
    Test to satisfy Acceptance Criteria - 0064-VALP-003
    """
    # Retrieve and store the network param - reward.staking.delegation.minimumValidatorStake
    min_validator_stake = int(apiMod.return_network_param("reward.staking.delegation.minimumValidatorStake"))

    # Change network param
    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake",
                           valChange="0")

    # Now that the delegations are done , wait for a fresh epoch and then
    # check for the voting power of the nodes
    utils.pause_until_new_epoch()

    # Wait for the validator performance scores to be updated across all validators
    node_details = apiMod.get_node_details()
    for n in node_details:
        wait_for_validator_performance_score_update(node=n, expected_value=0.9)

    # Now that all the validators are up and running with the correct perf scores
    # Change network param
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number",
                           valChange="4")

    node_details = apiMod.get_node_details()
    # Identify a validator and remove it from the network
    node_pk_to_remove = node_details[0]["pubKey"]
    node_id_to_remove = node_details[0]["id"]
    logging.info(f"PK of Node to remove {node_pk_to_remove} node id {node_id_to_remove}")

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()
    epoch_seq = apiMod.getEpochData().epoch.seq

    # Get the scores for the prev epoch - should be more than 0.9
    epoch_details = apiMod.getEpochData(id=epoch_seq-1, return_json=True)
    logging.info(f"Epoch details with perf score more than 0.9 {epoch_details}")
    for validator in epoch_details["epoch"]["validators"]:
        if validator["id"] == node_id_to_remove:
            node_ranking_perf_score = float(validator["rankingScore"]["performanceScore"])
            # assert node_ranking_perf_score > 0.9
            node_rewards_perf_score = float(validator["rewardScore"]["performanceScore"])
            assert node_rewards_perf_score > 0.9

    # Then remove Node
    node_detail = Network.get_node(node_pk_to_remove)
    Network.remove_node(node_detail)

    # Wait for an epoch to finish
    utils.pause_until_new_epoch()
    epoch_seq = apiMod.getEpochData().epoch.seq
    # Now get the epoch data for the prev epoch and check the scores
    epoch_details = apiMod.getEpochData(id=epoch_seq-1, return_json=True)
    logging.info(f"Epoch details with perf score less than prev {epoch_details}")
    for validator in epoch_details["epoch"]["validators"]:
        if validator["id"] == node_id_to_remove:
            # assert node_ranking_perf_score > float(validator["rankingScore"]["performanceScore"])
            assert node_rewards_perf_score > float(validator["rewardScore"]["performanceScore"])

    # Now wait for another epoch , the perf score should be 0 as per spec
    # BUT the perf score goes down only until 0.05 - Check with DEV
    utils.pause_until_new_epoch(no_epochs=12)
    epoch_seq = apiMod.getEpochData().epoch.seq

    epoch_details = apiMod.getEpochData(id=epoch_seq-1, return_json=True)
    logging.info(f"Epoch details with perf score 0.05 {epoch_details}")
    for validator in epoch_details["epoch"]["validators"]:
        if validator["id"] == node_id_to_remove:
            assert float(validator["rankingScore"]["performanceScore"]) == 0
            assert float(validator["rewardScore"]["performanceScore"]) == 0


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
    token = contractMod.Token()
    scaled_token = token.erc20_token_formatter(tokens_above_min_validator_stake)
    assert scaled_token > min_validator_stake

    # First get Node details
    node_details = apiMod.get_node_details()
    logging.info(f"Node details are - {node_details}")

    # Iterate through the node details and ensure same number of tokens are delegated to all nodes
    for n in node_details:
        n_staked_total = int(n["stakedTotal"])
        node_idx = contractMod.get_node_idx_for_node(node_pubkey=n["pubKey"])
        if n_staked_total > 0:
            # Un delegate all the tokens from the node
            contractMod.self_undelegate(context, node_idx, n_staked_total,  already_scaled=True)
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


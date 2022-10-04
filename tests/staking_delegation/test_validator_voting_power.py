import logging
import pytest
import settings
from modules.networkMod import networkMod
from modules.networkMod.networkMod import get_node_idx_for_node, get_network_param
from modules.utils import utils

epoch_len = '20s'

@pytest.mark.votingpower
@pytest.mark.network_infra
def test_validators_delegating_to_other_validators(context):
    """

    Validators delegating to other validators (0066-VALW-008)
    set up a network with 5 validators
    give each of the validators the following number of self-staked tokens: 1000
    delegate for the first 4 validators 1000 and from the 5th validator delegate 1000 to the 1st validator
    wait for the delegations to become active in the next epoch
    check the Tendermint weights across all validators
    """
    # refresh the delegations
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()

    utils.reset_epoch(context, epoch_len)

    # First get Node details
    node_details = networkMod.get_node_details()
    last_node_pubkey = node_details[4]['pubKey']
    node_count = len(node_details)
    pool = utils.return_pool(workers=node_count)

    for idx, node_detail in enumerate(node_details):
        node_idx = get_node_idx_for_node(node_detail['pubKey'])
        if idx == 4:
            pool.apply_async(networkMod.self_delegate, (context, idx, 1000, False, None, 0))
        else:
            pool.apply_async(networkMod.self_delegate,
                                            (context, idx, 1000, False))

    pool.close()
    pool.join()

    utils.pause_until_new_epoch()
    # Check and assert the voting power
    check_validator_tendermint_voting_power()


@pytest.mark.votingpower
@pytest.mark.network_infra
def test_validators_delegating_same_epoch(context):
    """
    0066-VALW-009
    1. set up a network with 5 validators
    2. give each of the validators the following number of self-staked tokens: `1000`
    3. delegate in the same epoch
    4. un-delegate all in the same epoch
    5. wait for the next epoch
    6. check that Tendermint weights
    """
    utils.reset_epoch(context=context, epoch_len=epoch_len)

    # refresh the delegations
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    utils.pause_until_new_epoch()

    #self delegate and undelegate to all nodes same epoch
    networkMod.all_nodes_self_delegate(context, tokens=1000)
    networkMod.all_nodes_undelegate()

    #wait for the next epoch
    utils.pause_until_new_epoch()

    #Check that Tendermint weights whereby validators would have equal voting power of 10
    node_details = networkMod.get_node_details()
    for n in node_details:
        n_tm_pub_key = n["tmPubKey"]
        n_performance_score = float(n["rankingScore"]["performanceScore"])
        n_voting_power = float(n["rankingScore"]["votingPower"])
        n_stake_score = float(n["rankingScore"]["stakeScore"])
        tm_voting_power = networkMod.get_api_voting_power(tm_pub_key=n_tm_pub_key)

        logging.info(
            f"Voting power of Tendermint Key {n_tm_pub_key=} in Tendermint - {tm_voting_power=} API - {n_performance_score=} * {n_stake_score=} = {n_voting_power=} - ")

        assert n_voting_power == 10


@pytest.mark.votingpower
@pytest.mark.network_infra
def test_last_validator_late_self_stake(context):
    """
    0066-VALW-004
    1. set up a network with 5 validators
    2. give the first `4` validators `1000` of self-stake each. Give the last validator `0`.
    3. wait for the delegation to become active in the next epoch
    4. check that Tendermint weights for the first `4` validators are `2500` and the last validator `1`.
    5. just before the epoch ends the last validator self-stakes `500`.
    6. next epoch starts
    7. we see that Tendermint weights for the first `4` validators are `2222` and the last validator `1111`.
    """
    utils.reset_epoch(context=context, epoch_len=epoch_len)
    # refresh the delegations
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()

    #wait for the next epoch
    utils.pause_until_new_epoch()
    node_details = networkMod.get_node_details()
    node_count = len(node_details)
    pool = utils.return_pool(workers=node_count)

    #give the first `4` validators `1000` of self-stake each. Give the last validator `0`.
    node_details = networkMod.get_node_details()
    for idx, node_detail in enumerate(node_details):
        if idx == len(node_details) - 1:
            continue
        else:
            pool.apply_async(networkMod.self_delegate,
                                            (context, idx, 1000, False))
    last_idx = len(node_details) - 1
    pool.close()
    pool.join()

    #wait for the delegation to become active in the next epoch
    utils.pause_until_new_epoch()
    # Check and assert the voting power
    check_validator_tendermint_voting_power()
    networkMod.self_delegate(context=context, node_idx=last_idx, tokens_to_stake=500)
    utils.pause_until_new_epoch()
    check_validator_tendermint_voting_power()


@pytest.mark.votingpower
@pytest.mark.network_infra
def test_validator_with_stake_but_not_all_delegated(context):
    """
    Validator has 1000 stake but 500 delegated (0066-VALW-006)
    set up a network with 5 validators
    give each of the validators the following number of self-staked tokens: 1000
    delegate to all validators 500 tokens`
    wait for the delegation to become active in the next epoch
    check that Tendermint weights
    """
    utils.reset_epoch(context=context, epoch_len=epoch_len)

    # refresh the delegations
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()

    utils.pause_until_new_epoch()
    node_details = networkMod.get_node_details()
    node_count = len(node_details)
    pool = utils.return_pool(workers=node_count)


    #self delegate the first n nodes

    for idx, node_detail in enumerate(node_details):
        pool.apply_async(networkMod.self_delegate,(context, idx, 1000, False, 500))

    pool.close()
    pool.join()

    utils.pause_until_new_epoch()
    # Check and assert the voting power
    check_validator_tendermint_voting_power()


@pytest.mark.votingpower
@pytest.mark.network_infra
def test_validator_delegated_without_self_stake_or_self_delegate(context):
    """
    Validators without self-delegated, check (0066-VALW-007)
    set up a network with 5 validators
    give each of the validators the following number of self-staked tokens: 0
    For several parties create stake and delegate to validators
    wait for the delegation to become active in the next epoch
    check the Tendermint weights
    """
    utils.reset_epoch(context=context, epoch_len=epoch_len)

    # refresh the delegations
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()

    node_details = networkMod.get_node_details()
    # parties delegations to nodes
    min_stake_for_delegations = int(context[settings.network_params]['spam.protection.delegation.min.tokens'])
    stake_holder_profiles = [
        ('delegator', 1, min_stake_for_delegations * i) for i in range(1,5)]
    stakeholders = networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)

    node_count = len(node_details)
    pool = utils.return_pool(workers=node_count)
    for idx, d in enumerate(stakeholders):
        stake_holder, pub_wallet, eth_account, tokens = d
        pool.apply_async(networkMod.Delegate_Submission, (context, node_details[idx]['id'], stake_holder, tokens))

    pool.close()
    pool.join()

    utils.pause_until_new_epoch()

    # Check and assert the voting power
    check_validator_tendermint_voting_power()


@pytest.mark.votingpower
@pytest.mark.network_infra
def test_validator_voting_power_equal_delegation(context):
    """
    Basic sanity check (0066-VALW-001)
    set up a network with 5 validators
    give each of the validators the following number of self-staked tokens: 2000
    wait for the delegation to become active in the next epoch
    when the epoch begins verify that the delegation went through
    check that Tendermint weights for the validators are 2000
    """
    # First get Node details
    node_details = networkMod.get_node_details()
    logging.info(f"Node details are - {node_details}")

    # refresh the delegations
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    networkMod.all_nodes_self_delegate(context, tokens=2000)

    utils.pause_until_new_epoch()

    # Check and assert the voting power
    check_validator_tendermint_voting_power()


@pytest.mark.votingpower
@pytest.mark.network_infra
def test_validator_non_uniform_delegation(context):
    """
    Non-uniform stake check (0066-VALW-002)
    set up a network with 5 validators
    give the first 4 validators 1000 of self-stake each. Give the last validator 500.
    wait for the delegation to become active in the next epoch
    check that Tendermint weights for the first 4 validators are 2222 and the last validator 1111.
    """
    # refresh the delegations
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()

    utils.reset_epoch(context, epoch_len)

    # First get Node details
    node_details = networkMod.get_node_details()
    logging.info(f"Node details are - {node_details}")

    pool = utils.return_pool(workers=len(node_details))

    for n in node_details:
        node_idx = networkMod.get_node_idx_for_node(node_pubkey=n["pubKey"])
        if node_idx == 0:
            async_result = pool.apply_async(networkMod.self_delegate,
                                            (context, node_idx, 500, False))
        else:
            async_result = pool.apply_async(networkMod.self_delegate,
                                            (context, node_idx, 1000, False))

    pool.close()
    pool.join()

    utils.pause_until_new_epoch()
    # Check and assert the voting power
    check_validator_tendermint_voting_power()


@pytest.mark.votingpower
@pytest.mark.network_infra
def test_validator_voting_power_zero_delegation_for_one_node(context):
    """
    Zero stake check (0066-VALW-003)
    set up a network with 5 validators
    give the first 4 validators 1000 of self-stake each. Give the last validator 0.
    wait for the delegation to become active in the next epoch
    check that Tendermint weights for the first 4 validators are 2500 and the last validator 1.
    """
    # refresh the delegations
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()

    utils.reset_epoch(context, epoch_len)

    # First get Node details
    node_details = networkMod.get_node_details()

    pool = utils.return_pool(workers=len(node_details))

    # Iterate through the node details and perform delegations to nodes
    tokens_to_delegate = 1000
    for n in node_details:
        networkMod.undelegate_all_existing_parties(context, node_id=n['id'])
        node_idx = networkMod.get_node_idx_for_node(node_pubkey=n["pubKey"])
        if node_idx != 0:
            pool.apply_async(networkMod.self_delegate, (context, node_idx, int(tokens_to_delegate), False))

    pool.close()
    pool.join()
    # Check and assert the voting power
    check_validator_tendermint_voting_power()

@pytest.fixture
def redelegate(context):
    """
    The test leaves the network in a state where all the nodes have nothing delegated so we need to
    give everyone some again so we return to the orignal state
    """
    yield
    logging.info("restoring networks delegations")
    networkMod.all_nodes_self_delegate(context)

@pytest.mark.votingpower
@pytest.mark.network_infra
def test_validator_voting_power_zero_delegations_all_nodes(context, redelegate):
    """
    Sanity check if everyone unstakes and undelegates (0066-VALW-005)
    set up a network with 5 validators
    give each of the validators the following number of self-staked tokens: 2000
    wait for the delegation to become active in the next epoch
    check that Tendermint weights for the validators are 2000
    now every validator removes (via undelegate now) their stake and there are no delegations from other parties
    wait for 1000 blocks to pass
    the Tendermint weights for each validator are 10 each as there is no stake in the network.
    """

    # refresh the delegations
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()

    utils.reset_epoch(context, epoch_len='60s')

    # First get Node details
    node_details = networkMod.get_node_details()
    pool = utils.return_pool(workers=len(node_details))

    # Iterate through the node details and un delegate all tokens from all nodes
    for n in node_details:
        networkMod.undelegate_all_existing_parties(context, node_id=n['id'])
        node_idx = networkMod.get_node_idx_for_node(node_pubkey=n["pubKey"])
        pool.apply_async(networkMod.self_delegate, (context, node_idx, 2000, False))
    pool.close()
    pool.join()

    # Check and assert the voting power
    check_validator_tendermint_voting_power()

    utils.pause_until_new_epoch()

    networkMod.undelegate_all_existing_parties(context, node_id=n['id'])
    networkMod.all_nodes_remove_self_stake()

    pool = utils.return_pool(workers=len(node_details))
    for n in node_details:
        node_idx = networkMod.get_node_idx_for_node(node_pubkey=n["pubKey"])
        pool.apply_async(networkMod.self_undelegate, (context, node_idx, 2000, False))
    pool.close()
    pool.join()

    utils.pause_until_new_epoch()
    #Check that Tendermint weights whereby validators would have equal voting power of 10
    node_details = networkMod.get_node_details()
    for n in node_details:
        n_tm_pub_key = n["tmPubKey"]
        n_performance_score = float(n["rankingScore"]["performanceScore"])
        n_voting_power = float(n["rankingScore"]["votingPower"])
        n_stake_score = float(n["rankingScore"]["stakeScore"])
        tm_voting_power = networkMod.get_api_voting_power(tm_pub_key=n_tm_pub_key)

        logging.info(
            f"Voting power of Tendermint Key {n_tm_pub_key=} in Tendermint - {tm_voting_power=} API - {n_performance_score=} * {n_stake_score=} = {n_voting_power=} - ")
        assert n_voting_power == 10




def check_validator_tendermint_voting_power():
    voting_validator_power_match = False
    voting_tm_voting_power_match = False
    node_details = networkMod.get_node_details()
    number_of_validators = len(node_details)

    # Calculate abd assert the validator voting power
    calculated_validator_voting_power = calculate_validator_voting_power(node_details)

    # iterate over nodes and compare tmendermint voting power with pre calculated voting power based on node stake scope and performance score
    for idx, n in enumerate(node_details):
        n_tm_pub_key = n["tmPubKey"]
        n_performance_score = float(n["rankingScore"]["performanceScore"])
        n_voting_power = int(n["rankingScore"]["votingPower"])
        n_stake_score = float(n["rankingScore"]["stakeScore"])

        networkMod.wait_for_voting_power_eq(n_tm_pub_key, expected_voting_power=n_voting_power, timeout=30)

        calc_node_voting_power = calculated_validator_voting_power[idx]

        # calculate relative % difference
        if calc_node_voting_power > 0:
            relative_percent_diff = int(((n_voting_power - calc_node_voting_power) * 100) / calc_node_voting_power)
        else:
            relative_percent_diff = 0

        assert relative_percent_diff < 1, f"Relative voting power difference is {relative_percent_diff=}"
        logging.info(f"Relative voting power pecent diff {relative_percent_diff} Node Voting Power {n_voting_power} calculated Voting Power {calc_node_voting_power}")



def calculate_validator_voting_power(node_details):
    node_voting_powers = []
    for node_detail in node_details:
        stake_score = float(node_detail["rankingScore"]["stakeScore"])
        performance_score = float(node_detail["rankingScore"]["performanceScore"])

        total_stake = sum(map(int,[node["stakedTotal"] for node in node_details]))
        # Retrieve and store the networkMod params for validator score calculation for rewards
        # Minimum number of Validators
        min_val = float(get_network_param("reward.staking.delegation.minValidators").network_parameter.value)
        # Competition Level
        comp_level = float(get_network_param("reward.staking.delegation.competitionLevel").network_parameter.value)
        # Optimal stake multiplier
        optimal_stake_multiplier = float(get_network_param("reward.staking.delegation.optimalStakeMultiplier").network_parameter.value)
        validator_score, total_validator_score = get_validator_score(node_details=node_details, node_id=node_detail.get("id"), totalStake=total_stake, minVal=min_val,
                                                                     numVall=len(node_details), compLevel=comp_level, optimal_stake_multiplier=optimal_stake_multiplier)
        node_voting_power = int((validator_score * performance_score) * 10000)
        node_voting_powers.append(node_voting_power)

    # normalise by sum of scores
    if sum(node_voting_powers) > 0:
        normalised_voting_power = [(float(i) / sum(node_voting_powers))*10000 for i in node_voting_powers]
    else:
        normalised_voting_power = [10] * len(node_details)
    return normalised_voting_power


def get_validator_score(node_details, node_id, totalStake, minVal, numVall, compLevel, optimal_stake_multiplier):
    """
    New Logic for calculate validator score
    Refer Specs for more details - https://github.com/vegaprotocol/specs-internal/blob/master/protocol/0061-simple-POS-rewards-SweetWater.md
    """
    valScore = {}
    totalValScore = 0
    linearScore = 0
    for n in node_details:
        n_id = n["id"]
        if int(n["stakedTotal"]) == 0:
            valScore[n_id] = 0
        else:
            a = max(minVal, (numVall / compLevel))
            logging.debug(f"Value of a is {a}")
            optStake = totalStake / a
            penaltyFlatAmt = max(0.0, int(n["stakedTotal"]) - optStake)
            penaltyDownAmt = max(0.0, int(n["stakedTotal"]) - optimal_stake_multiplier * optStake)
            valScore[n_id] = (int(n["stakedTotal"]) - penaltyFlatAmt - penaltyDownAmt) / totalStake
            valScore[n_id] = min(1.0, max(0.0, valScore[n_id]))
            if n_id == node_id:
                linearScore = valScore[n_id]
        totalValScore += valScore[n_id]

    logging.info(f"Linear Score is {linearScore}")
    logging.info(f"Total validator Score is {totalValScore}")
    return linearScore, totalValScore
'''
Test set for validator reward stake scores
'''
import math
import pytest
from modules.smartContractsMod.contractMod import get_node_idx_for_node, get_eth_accounts
from modules.utils import utils
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.smartContractsMod import contractMod
from modules.vegacapsule.network import Network
from managers.layer import Prep_data
from settings import *

prep_data = Prep_data()

from .validator_utils import get_previous_epoch, announce_node_to_pending, log_node_changes


@pytest.mark.network_infra
@pytest.mark.validators
@pytest.mark.validators_ranking_scores_stake
def test_validators_ranking_scores_stake(context, require_five_nodes, new_node_generator):

    """
    0069-VCBS-005
    All tendermint nodes have stake score of 0.2

    0069-VCBS-008
    tendermint anti-whaling

    0069-VCBS-009 
    tendermint FULL anti-whaling
    """
    # refresh the delegations
    contractMod.undelegate_all_existing_parties(context)
    contractMod.all_nodes_undelegate()
    contractMod.all_nodes_remove_self_stake()
    contractMod.all_nodes_self_delegate(context, tokens=10)

    governMod.param_change(context, "reward.staking.delegation.competitionLevel", "1.0")
    utils.reset_epoch(context, epoch_len="60s")


    # we add an ersatz to make sure that its existence doesn't affect the stake score of the tendermint
    # they should be treated as two distinct sets in terms of stake-reward scores
    node_generator = new_node_generator
    new_node = node_generator()

    # announce the node
    new_node['id'] = announce_node_to_pending(new_node["network_node"], new_node['pubKey'], new_node['index'])
    utils.wait_for_node_types(5, 0, 1)

    contractMod.self_delegate(context, new_node['index'], 5, already_scaled=False)
    utils.wait_for_node_types(5, 1, 0)
    utils.pause_until_new_epoch() 

    logging.info("0069-VCBS-005 all tendermint stake scores are 0.2")
    epoch_data = get_previous_epoch()
    assert_stake_score(epoch_data["validators"], "VALIDATOR_NODE_STATUS_TENDERMINT", 0.2, {})




    logging.info("0069-VCBS-008 tendermint anti-whaling")
    tm_nodes, _, _ = utils.wait_for_node_types(5, 1, 0)
    chosen_node = tm_nodes[0]

    logging.info(f"making the whale {chosen_node['id']}")
    contractMod.self_delegate(context, contractMod.get_node_idx_for_node(chosen_node["pubKey"]), 5)
    utils.pause_until_new_epoch()
    epoch_data = get_previous_epoch()
    assert_stake_score(epoch_data["validators"], "VALIDATOR_NODE_STATUS_TENDERMINT", 0.1818181818181818, {chosen_node["id"]: 0.2})




    logging.info("0069-VCBS-009 tendermint FULL anti-whaling")
    contractMod.self_delegate(context, contractMod.get_node_idx_for_node(chosen_node["pubKey"]), 95)
    utils.pause_until_new_epoch()
    epoch_data = get_previous_epoch()
    assert_stake_score(epoch_data["validators"], "VALIDATOR_NODE_STATUS_TENDERMINT", 0.0666666666666666, {})


@pytest.mark.network_infra
@pytest.mark.validators
@pytest.mark.validators_ersatz_no_whaling
def test_validators_ersatz_no_whaling(context, require_five_nodes, new_node_generator):
    """
    0069-VCBS-006 All ersatz validators have stake score of 0.5

    0069-VCBS-007 No antiwhaling for ersatz stake score
    """
    utils.reset_epoch(context, epoch_len="30s")
    contractMod.undelegate_all_existing_parties(context)
    contractMod.all_nodes_undelegate()
    contractMod.all_nodes_remove_self_stake()
    contractMod.all_nodes_self_delegate(context, tokens=45)

    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    governMod.param_change(context=context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="0.75")
    utils.wait_for_node_types(3, 2, 0)


    logging.info("0069-VCBS-006 All ersatz validators have stake score of 0.5")
    utils.pause_until_new_epoch() # ensure a fresh epoch worth of scores

    epoch_data = get_previous_epoch()
    logging.info(f"checking reward scores for epoch {epoch_data['seq']}")
    assert_stake_score(epoch_data["validators"], "VALIDATOR_NODE_STATUS_ERSATZ", 0.5, {})




    logging.info("0069-VCBS-007 No antiwhaling for ersatz stake score")
    _, ez_nodes, _ = utils.wait_for_node_types(3, 2, 0)
    the_chosen_node = ez_nodes[0]
    contractMod.self_undelegate(context, contractMod.get_node_idx_for_node(the_chosen_node['pubKey']), 40, already_scaled=False)
    utils.pause_until_new_epoch()
    
    epoch_data = get_previous_epoch()
    logging.info(f"checking reward scores for epoch {epoch_data['seq']}")
    assert_stake_score(epoch_data["validators"], "VALIDATOR_NODE_STATUS_ERSATZ", 0.9, {the_chosen_node['id']: 0.1})

def get_balance_in_test(method_name, node_detail_pub_key):
    staking_bridge = contractMod.StakingBridge()
    node_wallet_pk = node_detail_pub_key
    node_idx = get_node_idx_for_node(node_detail_pub_key)
    account = get_eth_accounts()[node_idx]

    current_balance = staking_bridge.stakingBridgeBalance(account, node_wallet_pk)
    logging.info(f'at {method_name=} balance for {node_wallet_pk=} is {current_balance=}')

@pytest.mark.network_infra
@pytest.mark.validators
@pytest.mark.validators_node_joining
def test_validators_node_joining(context,  require_five_nodes, new_node_generator, with_dropped_node):
    """
    0069-VCBS-0033 Node joining
    Set up a network with 4 validators, each with 1000 tokens delegated.
    Announce a new node and delegate it 1000 tokens.
    Assert that the stakeScore of all nodes is 0.2 at the beginning of the next epoch.
    Note: for the first 4 validators this is changing from 0.25 in the previous epoch to 0.2 in the next.
    """

    # the dropped node will be re-announce and then known as the new node
    dropped_node, dropped_node_wallet_pk = with_dropped_node

    utils.wait_for_node_types(4, 0, 0)
    utils.pause_until_new_epoch()

    # refresh the delegations
    get_balance_in_test(method_name="before undelegate_all_existing_parties", node_detail_pub_key=dropped_node_wallet_pk)
    contractMod.undelegate_all_existing_parties(context)
    get_balance_in_test(method_name="after undelegate_all_existing_parties", node_detail_pub_key=dropped_node_wallet_pk)

    contractMod.all_nodes_undelegate()
    get_balance_in_test(method_name="after all_nodes_undelegate", node_detail_pub_key=dropped_node_wallet_pk)

    contractMod.all_nodes_remove_self_stake()
    get_balance_in_test(method_name="after all_nodes_remove_self_stake", node_detail_pub_key=dropped_node_wallet_pk)

    contractMod.all_nodes_self_delegate(context, tokens=10)
    get_balance_in_test(method_name="after all_nodes_self_delegate", node_detail_pub_key=dropped_node_wallet_pk)

    utils.wait_for_node_types(4, 0, 0)

    initial_node_details = apiMod.get_node_details()
    for node in initial_node_details:
        assert node["rankingScore"][
                   "stakeScore"] == "0.25", f"expected a 0.25 stake but got {node['rankingScore']['stakeScore']} node_id: {node['id']}"

    # announce the node
    announce_node_to_pending(dropped_node, dropped_node_wallet_pk, dropped_node.get_index(), expected_events=2)
    get_balance_in_test(method_name="after announce_node_to_pending", node_detail_pub_key=dropped_node_wallet_pk)
    utils.wait_for_node_types(4, 0, 1)

    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="5")
    contractMod.self_delegate(context, dropped_node.get_index(), 10, already_scaled=False)
    get_balance_in_test(method_name="after self_delegate", node_detail_pub_key=dropped_node_wallet_pk)
    utils.pause_until_new_epoch()
    utils.wait_for_node_types(5, 0, 0)

    after_node_details = apiMod.get_node_details()
    for node in after_node_details:
        logging.info(f'{node=}')
        logging.info(f'{node["rankingScore"]=}')
        assert node["rankingScore"][
                   "stakeScore"] == "0.2", f"expected a 0.2 stake but got {node['rankingScore']['stakeScore']} node_id: {node['id']}"


def assert_stake_score(node_details, node_type, expected_score, exception_ids):
    """
    Assert the stake scores for the nodes of type `node_type` have the stake score of `expected_score`
    UNLESS they appear in the exception's id dict where we different score can be given e.g {node_id: different_score}
    """
    for node_detail in node_details:

        if node_detail["rewardScore"]["validatorStatus"] != node_type:
            continue
        
        logging.info(f"reward score for {node_detail['id']}: {node_detail['rewardScore']}")
        stake_score = node_detail["rewardScore"]["rawValidatorScore"]

        expected_stake_score = expected_score

        if node_detail['id'] in exception_ids.keys():
            expected_stake_score = exception_ids[node_detail['id']]

        assert math.isclose(float(expected_stake_score), float(stake_score)), f"expected stake score of {node_detail['id']} to be {expected_stake_score}, got {stake_score}"
    
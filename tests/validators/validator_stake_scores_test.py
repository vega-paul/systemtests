'''
Test set for validator reward stake scores
'''


import logging
import math

import pytest

from modules.utils import utils
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.smartContractsMod import contractMod

from modules.vegacapsule.network import Network
from managers.layer import Prep_data
from settings import *

prep_data = Prep_data()

from .validator_utils import get_previous_epoch, announce_node_to_pending, log_node_changes


@pytest.fixture
def new_node_generator():
    """
    Fixture which returns a function that a test can use to spin up a new node in the network where, regardless
    of the number of nodes create, the fixture will cleanup and remove all nodes at the end of the test
    """

    context = prep_data.context
    new_nodes = []
    def _add_new_node():
        new_node = Network.add_node(start_node=True)
        logging.info(f"new node {new_node.get_name()} started from snapshot")

        validator_index = new_node.get_index() - 1 
        ruser, node_wallet_pk = contractMod.wallet_return_token(validator_index)
        context['pubkeys'][ruser] = node_wallet_pk

        new_node_details = {
            "network_node": new_node,
            "pubKey": node_wallet_pk,
            "index": validator_index,
        }
        new_nodes.append(new_node_details)

        return {"network_node": new_node, "pubKey": node_wallet_pk, "index": validator_index}


    from_epoch = apiMod.get_api_epoch_data()
    yield _add_new_node

    log_node_changes(from_epoch)

    for node in new_nodes:
        node["network_node"].stop()

    all_nodes = apiMod.get_node_details()    
    for node in new_nodes:
        node_detail = next((item for item in all_nodes if item["pubKey"] == node["pubKey"]), None)
        node["details"] = node_detail

    # shorten the epoch length to speed up cleanup
    utils.reset_epoch(context, epoch_len="5s")
    for node in new_nodes:
        node_details = node["details"]

        if node_details is None:
            continue

        n_staked_total = int(node_details["stakedTotal"])
        if n_staked_total > 0:
            logging.info(f"undelegating stake from {node['network_node'].get_name()}")
            contractMod.self_undelegate(context, node["index"], n_staked_total, already_scaled=True)

    for node in new_nodes:
        if node_details is None:
            continue

        utils.wait_for_node_removal(node_detail["id"])

    for node in new_nodes:
        Network.remove_node(node['network_node'])



@pytest.mark.network_infra
@pytest.mark.validators
def test_validators_rewards_scores_stake(context,require_five_nodes, new_node_generator):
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



def assert_stake_score(node_details, node_type, expected_score, exception_ids):
    """
    Assert the the stake scores for the nodes of type `node_type` have the stake score of `expected_score`
    UNLESS they appear in the exceptions id dict where we different score can be given e.g {node_id: different_score}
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
    
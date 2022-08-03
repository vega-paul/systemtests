'''
Test set for complex validator promotions/demotions
'''



import pytest

from modules.networkMod import networkMod
from modules.networkMod.networkMod import return_network_param
from modules.utils import utils
from modules.govMod import governMod
from settings import *


@pytest.mark.network_infra
@pytest.mark.validators
def test_validators_random_demotion(context, require_five_nodes, new_node_generator):
    """
    0069-VCBS-038
    All tendermint nodes have zero ranking scores and one is demoted at random
    """

    self_stakes = [int(n['stakedByOperator']) for n in networkMod.get_node_details()]
    biggest_stake = max(self_stakes)
    new_node_stake = biggest_stake + (biggest_stake//10) 
    logging.info(f"setting minValStake to {new_node_stake} when all node stakes are {self_stakes}")

    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake",
                           valChange=str(new_node_stake))

    utils.pause_until_new_epoch()
    logging.info(f"checking that all ranking scores are zero due to having too little self-stake")
    for n in networkMod.get_node_details():
        ranking_score = n['rankingScore']['rankingScore']
        assert "0" == ranking_score, f"expected a 0 ranking score for node_id {n['id']}, got {ranking_score}"


    # add a new node which will get promoted
    node_generator = new_node_generator
    new_node = node_generator()

    # announce the node
    new_node['id'] = utils.announce_node_to_pending(new_node["network_node"], new_node['pubKey'], new_node['index'])
    utils.wait_for_node_types(5, 0, 1)

    # now delegate that stake
    ruser = utils.inverse_trader_lookup(context, pubkey=new_node['pubKey'])
    networkMod.Delegate_Submission(context, new_node['id'], ruser, str(new_node_stake))
    utils.pause_until_new_epoch() 

    logging.info(f"checking that the new node is promoted straight to TM status")
    tm_nodes, _, _ = utils.wait_for_node_types(5, 1, 0)
    assert new_node['id'] in [n['id'] for n in tm_nodes], f"{new_node['id']} was not promoted to tendermint"

    # demote the node again
    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake", valChange="0")
    networkMod.self_undelegate(context, new_node['index'], tokens=new_node_stake, already_scaled=True)
    utils.pause_until_new_epoch()
    _, ez_nodes, _ = utils.wait_for_node_types(5, 1, 0)
    assert new_node['id'] in [n['id'] for n in ez_nodes], f"{new_node['id']} was not demoted to ersatz"




@pytest.mark.network_infra
@pytest.mark.validators
@pytest.mark.increased_slots
def test_validators_increased_slots(context, require_five_nodes, new_node_generator):
    """
    0069-VCBS-041 - newly announced node getting promoted straight to the tendermint-set but only once its self-delegated

    1.Set up a network with 5 Tendermint validators, self-delegate to them
      - set the parameter network.validators.tendermint.number to 5,
      - set the network.validators.ersatz.multipleOfTendermintValidators parameter to 0 so there are no ersatz validators allowed.
    2.Announce a new node, DO NOT self-delegate to it.
    3.Run for an epoch and assert the validator is shown as pending.
    4.Increase the number of tendermint validators to 6.
    5.Verify that at the beginning of the next epoch the pending validator is still pending as their performance score is 0 (no self-stake).
    6.Self-delegate to the pending validator
    7.Verify that at the end of the epoch they are promoted to Tendermint validator.
    """

    tendermint_validators_count = "network.validators.tendermint.number"
    ersatz_validators_count = "network.validators.ersatz.multipleOfTendermintValidators"


    if return_network_param(tendermint_validators_count) != '5':
        governMod.param_change(context=context, keyChange=tendermint_validators_count,
                               valChange="5")

    governMod.param_change(context=context, keyChange=ersatz_validators_count,
                           valChange="0")

    # add a new node which will get promoted
    node_generator = new_node_generator
    new_node = node_generator()

    # announce the node and check it is in pending state
    new_node['id'] = utils.announce_node_to_pending(new_node["network_node"], new_node['pubKey'], new_node['index'])
    logging.info(f"checking that the new node is pending")
    _, _, pd_nodes = utils.wait_for_node_types(5, 0, 1)
    assert new_node['id'] in [n['id'] for n in pd_nodes], f"{new_node['id']} is not in pending state"

    # increase the number of tendermint validators to 6
    governMod.param_change(context=context, keyChange=tendermint_validators_count,
                           valChange="6")

    utils.pause_until_new_epoch()

    # verify that at the beginning of the next epoch the pending validator is still pending as their performance score is 0 (no self-stake)
    logging.info(f"checking that the new node is still pending")
    _, _, pd_nodes = utils.wait_for_node_types(5, 0, 1)
    assert new_node['id'] in [n['id'] for n in pd_nodes], f"{new_node['id']} is not in pending state"

    # self-delegate to the pending validator
    networkMod.self_delegate(context, new_node['index'], 10)
    utils.pause_until_new_epoch()

    # verify that at the end of the epoch they are promoted to tendermint validator
    logging.info(f"checking that the new node is promoted to tendermint")
    td_nodes, _, _ = utils.wait_for_node_types(6, 0, 0)
    assert new_node['id'] in [n['id'] for n in td_nodes], f"{new_node['id']} is not in tendermint state"

    governMod.param_change(context=context, keyChange=tendermint_validators_count,
                           valChange="5")
    governMod.param_change(context=context, keyChange=ersatz_validators_count,
                           valChange="0")





@pytest.mark.validators
@pytest.mark.network_infra
def test_pending_not_promoted(context, require_five_nodes, new_node_generator):
    """
    0069-VCBS-024
    Pending validators do not get promoted when score is equal to all ersatz
    """
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    networkMod.all_nodes_self_delegate(context, initial_only=False, tokens=1000, already_scaled=False)


    # change network parameter so we have 3 TM and 2 Erstaz
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    governMod.param_change(context=context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="0.8")
    utils.wait_for_node_types(3, 2, 0)

    # announce two nodes and delegate the same amount of tokens as everyone else
    new_nodes = []
    node_generator = new_node_generator
    for i in range(1,3):
        new_node_details = node_generator()
        new_node_details['id'] = utils.announce_node_to_pending(new_node_details["network_node"], new_node_details['pubKey'], new_node_details['index'])
        networkMod.self_delegate(context, new_node_details["index"], 1000)
        _, _, pnodes = utils.wait_for_node_types(3, 2, i)

        assert new_node_details['id'] in {n['id'] for n in pnodes}, f"expected {new_node_details['id']} to be a pending node but it is not"
        new_nodes.append(new_node_details)


    utils.pause_until_new_epoch()
    logging.info("checking that the pending nodes have still not been promoted")
    _, _, pnodes = utils.wait_for_node_types(3, 2, 2)
    assert {n['id'] for n in pnodes} == {n['id'] for n in new_nodes}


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

    # utils.pause_until_new_epoch()

    # add a new node which will get promoted
    node_generator = new_node_generator
    new_node = node_generator()

    # announce the node and check it is in pending state
    new_node['id'] = utils.announce_node_to_pending(new_node["network_node"], new_node['pubKey'], new_node['index'])
    logging.info(f"checking that the new node is pending")
    _, _, pd_nodes = utils.wait_for_node_types(5, 0, 1)
    assert new_node['id'] in [n['id'] for n in pd_nodes], f"{new_node['id']} is not in pending state"

    # utils.pause_until_new_epoch()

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

    # governMod.param_change(context=context, keyChange=tendermint_validators_count, valChange="5")
    # governMod.param_change(context=context, keyChange=ersatz_validators_count,
    #                        valChange="0")
    # utils.pause_until_new_epoch()




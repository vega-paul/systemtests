'''
Test set for complex validator promotions/demotions
'''


import logging

import pytest

from modules.utils import utils
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.smartContractsMod import contractMod

from managers.layer import Prep_data
from settings import *

prep_data = Prep_data()

from .validator_utils import announce_node_to_pending


@pytest.mark.network_infra
@pytest.mark.validators
def test_validators_random_demotion(context, require_five_nodes, new_node_generator):
    """
    0069-VCBS-038
    All tendermint nodes have zero ranking scores and one is demoted at random
    """

    self_stakes = [int(n['stakedByOperator']) for n in apiMod.get_node_details()]
    biggest_stake = max(self_stakes)
    new_node_stake = biggest_stake + (biggest_stake//10) 
    logging.info(f"setting minValStake to {new_node_stake} when all node stakes are {self_stakes}")

    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake",
                           valChange=str(new_node_stake))

    utils.pause_until_new_epoch()
    logging.info(f"checking that all ranking scores are zero due to having too little self-stake")
    for n in apiMod.get_node_details():
        ranking_score = n['rankingScore']['rankingScore']
        assert "0" == ranking_score, f"expected a 0 ranking score for node_id {n['id']}, got {ranking_score}"


    # add a new node which will get promoted
    node_generator = new_node_generator
    new_node = node_generator()

    # announce the node
    new_node['id'] = announce_node_to_pending(new_node["network_node"], new_node['pubKey'], new_node['index'])
    utils.wait_for_node_types(5, 0, 1)

    # now delegate that stake
    ruser = utils.inverse_trader_lookup(context, pubkey=new_node['pubKey'])
    contractMod.Delegate_Submission(context, new_node['id'], ruser, str(new_node_stake))
    utils.pause_until_new_epoch() 

    logging.info(f"checking that the new node is promoted straight to TM status")
    tm_nodes, _, _ = utils.wait_for_node_types(5, 1, 0)
    assert new_node['id'] in [n['id'] for n in tm_nodes], f"{new_node['id']} was not promoted to tendermint"

    # demote the node again
    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake", valChange="0")
    contractMod.self_undelegate(context, new_node['index'], tokens=new_node_stake, already_scaled=True)
    utils.pause_until_new_epoch()
    _, ez_nodes, _ = utils.wait_for_node_types(5, 1, 0)
    assert new_node['id'] in [n['id'] for n in ez_nodes], f"{new_node['id']} was not demoted to ersatz"




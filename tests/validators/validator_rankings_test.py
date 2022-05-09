'''
Test set for validator ranking scores
'''


import logging
import time
import math

import pytest

from settings import VEGATOOLS
from modules.utils import tendermint, utils
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.smartContractsMod import contractMod

from modules.vegacapsule.network import Network
from managers.layer import Prep_data
from settings import *

prep_data = Prep_data()

@pytest.fixture
def with_delegation_restore(context):
    """
    Start a test with all node with 0 delegations, and afterwards restore the delegations to the
    default amount
    """

    if not USE_VEGACAPSULE:
        pytest.skip("skipping test, requires vegacapsule")

    pubkey_to_index = dict()
    for i, node in  enumerate(Network.list_nodes(mode="validator")):
        pubkey_to_index[node.get_vega_pub_key()] = i

    all_nodes_undelegate(context, pubkey_to_index)
    yield pubkey_to_index
    all_nodes_undelegate(context, pubkey_to_index)
    contractMod.all_nodes_self_delegate(context)



@pytest.mark.full
@pytest.mark.validators
def test_validators_ranking_scores_general(context):
    """
    0069-VCBS-025
    Verify that at the beginning of epoch an event is emitted for every validator known to Vega with their respective ranking scores.

    TODO 0069-VCBS-026
    Verify the ranking score is available through the epoch/validator/rankingScore API in the data-node.

    0069-VCBS-027
    Verify that the rankingScore is always equal to performanceScore x stakeScore x incumbentBonus
    """

    utils.pause_until_scanner_ready(busEventTypeDict.get("ValidatorRanking")["Name"])
    
    # get all nodes
    node_ids = [n["id"] for n in apiMod.get_node_details()]

    # wait an epoch incase the scanner started mid epoch
    utils.pause_until_new_epoch()
    epoch_seq = apiMod.getEpochData().epoch.seq

    # look for the rankingEvent for this epoch for each node
    evt_rankings = dict()
    for node_id in node_ids:
        logging.info(f"looking for ranking event for {node_id}")
        evt = get_ranking_event(node_id, epoch_seq)
        evt_rankings[node_id] = evt["rankingEvent"]

    # TODO now ask the data-node the same thing
    # we can't do this until the data-node V2 nodes has been migrated, as without it the validators list
    # is not populated
    # epoch_data = apiMod.getEpochData(epoch_seq)
    # logging.info(f"epoch data {epoch_data}")
    # assert epoch_data

    # check the scores make sense (see spec for details)
    incumbent_bonus = float(apiMod.return_network_param("network.validators.incumbentBonus"))
    for ranking in evt_rankings.values():
        perf_score = float(ranking["performanceScore"])
        stake_score = float(ranking["stakeScore"])
        ranking_score = float(ranking["rankingScore"])
        expected_ranking_score = perf_score * stake_score * (1 + incumbent_bonus)
        assert math.isclose(ranking_score, expected_ranking_score), f"ranking-score: {ranking_score} incorrect given perf-score: {perf_score} expected: {expected_ranking_score} stake_score: {stake_score}, incumbent_bonus: {incumbent_bonus}"


@pytest.mark.full
@pytest.mark.validators
def test_validators_ranking_scores_stake(context, with_delegation_restore):
    """
    0069-VCBS-029
    No stake, zero score

    0069-VCBS-030
    Equal stake, equal score

    0069-VCBS-032
    Equal stake, one node with 0 stake, stake scores proportional over nodes with stake

    0069-VCBS-031
    With different staked amounts across all the nodes the maths still checks out
    """
    pubkey_to_index = with_delegation_restore

    logging.info("(0069-VCBS-029) No stake, zero score")
    utils.pause_until_new_epoch()
    node_details = apiMod.get_node_details()
    for node in node_details:
        assert node["rankingScore"]["stakeScore"] == "0", f"expected a zero stake but got {node['rankingScore']['stakeScore']} node_id: {node['id']}"



    logging.info("(0069-VCBS-030) delegate an equal stake to all nodes")
    for node_detail in node_details:
        node_idx = pubkey_to_index[node_detail["pubKey"]]
        contractMod.self_delegate(context, node_idx, 1000)

    utils.pause_until_new_epoch()

    node_details = apiMod.get_node_details()
    for node in node_details:
        expected_stake = 1/len(node_details)
        stake_score = float(node["rankingScore"]["stakeScore"])
        assert math.isclose(stake_score, expected_stake), f"expected a {expected_stake} stake but got {stake_score} node_id: {node['id']}"



    logging.info("(0069-VCBS-030) undelegate from a node and check scores are proportional to the nodes with delegation")
    undelegated = node_details[0]["pubKey"]
    contractMod.self_undelegate(context, pubkey_to_index[undelegated], 1000, format_tokens=True)

    utils.pause_until_new_epoch()

    node_details = apiMod.get_node_details()
    for node in node_details:

        if node["pubKey"] == undelegated:
            assert node["rankingScore"]["stakeScore"] == "0"
            continue

        expected_stake = 1/(len(node_details)-1)
        stake_score = float(node["rankingScore"]["stakeScore"])
        assert math.isclose(stake_score, expected_stake), f"expected a {expected_stake} stake but got {stake_score} node_id: {node['id']}"



    logging.info("(0069-VCBS-031) delegate different amounts to all nodes")
    all_nodes_undelegate(context, pubkey_to_index)
    total_delegated = 0
    node_id_to_delegated = dict()
    for i, node_detail in enumerate(node_details):
        amount = 1000 + (100 * (i+1)) # each node has 100 more than the previous
        node_idx = pubkey_to_index[node_detail["pubKey"]]
        node_id_to_delegated[node_detail["id"]] = amount
        contractMod.self_delegate(context, node_idx, amount)
        total_delegated += amount

    utils.pause_until_new_epoch()

    node_details = apiMod.get_node_details()
    for node_detail in node_details:
        delegated = node_id_to_delegated[node_detail["id"]]
        expected_stake = delegated/total_delegated
        stake_score = float(node_detail["rankingScore"]["stakeScore"])
        assert math.isclose(stake_score, expected_stake), f"expected a {expected_stake} stake but got {stake_score} node_id: {node['id']}"



def get_ranking_event(node_id, epoch_seq, max_wait=10):
    """
    Find a ranking event for the given node_id for the given epoch_seq
    """
    ranking_events = utils.scan_events(busEventTypeDict.get("ValidatorRanking")["Name"],
                                            tmout=time.time() + max_wait,
                                            node_id=node_id,
                                            epoch_seq=str(epoch_seq),
                                            )
    assert len(ranking_events) == 1 # should only be one event per node per epoch
    return json.loads(ranking_events[0])
    

    

def all_nodes_undelegate(context, pubkey_to_index):
    """
    Undelegate all self delegations from all nodes
    """

    node_details = apiMod.get_node_details()
    for node_detail in node_details:
        n_staked_total = int(node_detail["stakedTotal"])
        if n_staked_total > 0:
            node_idx = pubkey_to_index[node_detail['pubKey']]
            contractMod.self_undelegate(context, node_idx, n_staked_total, format_tokens=False)

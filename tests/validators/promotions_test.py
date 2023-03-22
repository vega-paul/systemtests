"""
Test set for complex validator promotions/demotions
"""
import logging
import time
from decimal import Decimal

import pytest
import math

from modules import networkMod, utils
from modules.rewardMod import rewardMod
from modules.rewardMod.rewardMod import get_reward_amount_party_epoch, get_api_rewards, get_rewards
from modules.vegacapsule.network import Network
from modules.networkMod import networkMod
from modules.networkMod.networkMod import return_network_param
from modules.utils import utils
from modules.govMod import governMod
from settings import *
from modules.vegacapsule import network
from tests.conftest import context
from tests.validators.validator_utils import get_epoch
from modules.apiMod.apiMod import get_api

api = get_api()


@pytest.mark.network_infra
@pytest.mark.validators
def test_swap_due_to_shutdown_nodes(context, require_five_nodes, new_node_generator):
    """
    0069-VCBS-040
    Swap last due to performance: we announce a node with a lower ranking score, then shutdown two higher scoring Tendermint nodes
    so that one is demoted and the new node is promoted.
    """

    node_generator = new_node_generator
    chosen_nodes, nodes_to_shutdown = pick_nodes_to_shutdown(n_nodes=2)

    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    networkMod.all_nodes_self_delegate(context, tokens=500)
    governMod.param_change(context, "reward.staking.delegation.competitionLevel", "5.0")

    # given we are stopping 2 nodes out of 5 we need the remaining 3 to have >70% of the delegations otherwise the network stops
    # so we undelegate some from the shutdown ones
    for n in chosen_nodes:
        networkMod.self_undelegate(context, n["id"], 400, already_scaled=False)

    # announce a new node that will be promoted
    new_node = node_generator()
    new_node["id"] = utils.announce_node_to_pending(new_node["network_node"], new_node["pubKey"], new_node["index"])
    networkMod.self_delegate(context, new_node["id"], 200, already_scaled=False)
    _, ez_nodes, _ = utils.wait_for_node_types(5, 1, 0)

    # now shutdown the nodes
    for n in nodes_to_shutdown:
        logging.info(f"shutting down nodeID: {n.get_node_id()}")
        n.stop()

    # big epoch so we can avoid the tolerance on the block proposals so that the shutdown nodes will have
    # a lower score
    utils.reset_epoch(context, epoch_len="120s")

    # wait an epoch so that we have a full one with the nodes shutdown
    utils.pause_until_new_epoch()
    tm_nodes, ez_nodes, _ = utils.wait_for_node_types(5, 1, 0)

    # start these fellas up again, we do it automatically in the fixture teardowns but the sooner the better
    for n in nodes_to_shutdown:
        n.start()

    # check that the node we expected to be promoted was, and that one of the shutdown ones was demoted
    assert new_node["id"] in {
        n["id"] for n in tm_nodes
    }, f"expected {new_node['id']} to be promoted to tendermint, it was not"
    assert ez_nodes[0]["id"] in {
        n["id"] for n in chosen_nodes
    }, f"{ez_nodes[0]['id']} was demoted and not a node that was shutdown"

    # check voting power of nodes
    logging.info("checking votingPower calculations check out...")
    ranking_score_sum = sum(
        [float(d["rankingScore"]["stakeScore"]) * float(d["rankingScore"]["performanceScore"]) for d in tm_nodes]
    )
    for node_detail in tm_nodes:
        ranking = node_detail["rankingScore"]
        logging.info(
            f"{node_detail['id']}: perf-score {ranking['performanceScore']}, stake-score: {ranking['stakeScore']}, stake-sum {ranking_score_sum}"
        )
        tm_voting_power = 10000 * float(ranking["stakeScore"]) * float(ranking["performanceScore"]) / ranking_score_sum
        assert int(ranking["votingPower"]) == int(
            tm_voting_power
        ), f"expected votingPower of {node_detail['id']} to be {ranking['votingPower']}, got {tm_voting_power}"


def pick_nodes_to_shutdown(n_nodes):
    """
    Pick two nodes from the set to shutdown.
    Awkwardly we need to *not* pick node0 since the test-framework always talks to that node for a core-RPC connection
    so if we stop that one, we're in trouble because all our util functions will fail
    """

    # this is the port of the node we *don't* want to pick
    core_rpc_port = int(get_base_url()["core_grpc_node"].split(":")[-1])
    logging.info(f"looking for nodes without RPC port of {core_rpc_port}")

    def _get_port(n):
        cfg = n.read_vega_config()
        return cfg["API"]["Port"]

    # we go from node_details -> network_nodes -> list of node ports -> index of the port we don't want
    node_details = networkMod.get_node_details()
    all_network_nodes = [Network.get_node(n["id"]) for n in node_details]
    all_network_node_ports = [_get_port(n) for n in all_network_nodes]
    logging.info(f"all ports {all_network_node_ports}")

    bad_index = all_network_node_ports.index(core_rpc_port)
    logging.info(f"ports found {all_network_node_ports}, bad node at index {bad_index}")

    all_network_nodes.pop(bad_index)
    node_details.pop(bad_index)

    return node_details[-n_nodes:], all_network_nodes[-n_nodes:]


@pytest.mark.network_infra
@pytest.mark.validators
def test_validators_random_demotion(context, require_five_nodes, new_node_generator):
    """
    0069-VCBS-038
    All tendermint nodes have zero ranking scores and one is demoted at random
    """

    self_stakes = [int(n["stakedByOperator"]) for n in networkMod.get_node_details()]
    biggest_stake = max(self_stakes)
    new_node_stake = biggest_stake + (biggest_stake // 10)
    logging.info(f"setting minValStake to {new_node_stake} when all node stakes are {self_stakes}")

    governMod.param_change(
        context=context, keyChange="reward.staking.delegation.minimumValidatorStake", valChange=str(new_node_stake)
    )

    utils.pause_until_new_epoch()
    logging.info(f"checking that all ranking scores are zero due to having too little self-stake")
    for n in networkMod.get_node_details():
        ranking_score = n["rankingScore"]["rankingScore"]
        assert "0" == ranking_score, f"expected a 0 ranking score for node_id {n['id']}, got {ranking_score}"

    # add a new node which will get promoted
    node_generator = new_node_generator
    new_node = node_generator()

    # announce the node
    new_node["id"] = utils.announce_node_to_pending(new_node["network_node"], new_node["pubKey"], new_node["index"])
    utils.wait_for_node_types(5, 0, 1)

    # now delegate that stake
    ruser = utils.inverse_trader_lookup(context, pubkey=new_node["pubKey"])
    networkMod.submit_delegation_trx(context, new_node["id"], ruser, str(new_node_stake))
    utils.pause_until_new_epoch()

    logging.info(f"checking that the new node is promoted straight to TM status")
    tm_nodes, _, _ = utils.wait_for_node_types(5, 1, 0)
    assert new_node["id"] in [n["id"] for n in tm_nodes], f"{new_node['id']} was not promoted to tendermint"

    # demote the node again
    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake", valChange="0")
    networkMod.self_undelegate(context, new_node["id"], tokens=new_node_stake, already_scaled=True)
    utils.pause_until_new_epoch()
    _, ez_nodes, _ = utils.wait_for_node_types(5, 1, 0)
    assert new_node["id"] in [n["id"] for n in ez_nodes], f"{new_node['id']} was not demoted to ersatz"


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

    if return_network_param(tendermint_validators_count) != "5":
        governMod.param_change(context=context, keyChange=tendermint_validators_count, valChange="5")

    governMod.param_change(context=context, keyChange=ersatz_validators_count, valChange="0")

    # add a new node which will get promoted
    node_generator = new_node_generator
    new_node = node_generator()

    # announce the node and check it is in pending state
    new_node["id"] = utils.announce_node_to_pending(new_node["network_node"], new_node["pubKey"], new_node["index"])
    logging.info(f"checking that the new node is pending")
    _, _, pd_nodes = utils.wait_for_node_types(5, 0, 1)
    assert new_node["id"] in [n["id"] for n in pd_nodes], f"{new_node['id']} is not in pending state"

    # increase the number of tendermint validators to 6
    governMod.param_change(context=context, keyChange=tendermint_validators_count, valChange="6")

    utils.pause_until_new_epoch()

    # verify that at the beginning of the next epoch the pending validator is still pending as their performance score is 0 (no self-stake)
    logging.info(f"checking that the new node is still pending")
    _, _, pd_nodes = utils.wait_for_node_types(5, 0, 1)
    assert new_node["id"] in [n["id"] for n in pd_nodes], f"{new_node['id']} is not in pending state"

    # self-delegate to the pending validator
    networkMod.self_delegate(context, new_node["id"], 10)
    utils.pause_until_new_epoch()

    # verify that at the end of the epoch they are promoted to tendermint validator
    logging.info(f"checking that the new node is promoted to tendermint")
    td_nodes, _, _ = utils.wait_for_node_types(6, 0, 0)
    assert new_node["id"] in [n["id"] for n in td_nodes], f"{new_node['id']} is not in tendermint state"

    governMod.param_change(context=context, keyChange=tendermint_validators_count, valChange="5")
    governMod.param_change(context=context, keyChange=ersatz_validators_count, valChange="0")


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
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="3")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    governMod.param_change(
        context=context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="0.8"
    )
    # only one validator can be removed without updating the contract
    _, ez, _ = utils.wait_for_node_types(4, 1, 0)
    networkMod.remove_node_from_multisig_contract(Network.get_node(ez[0]["id"]))
    utils.wait_for_node_types(3, 2, 0)

    # announce two nodes and delegate the same amount of tokens as everyone else
    new_nodes = []
    node_generator = new_node_generator
    for i in range(1, 3):
        new_node_details = node_generator()
        new_node_details["id"] = utils.announce_node_to_pending(
            new_node_details["network_node"], new_node_details["pubKey"], new_node_details["index"]
        )
        networkMod.self_delegate(context, new_node_details["id"], 1000)
        _, _, pnodes = utils.wait_for_node_types(3, 2, i)

        assert new_node_details["id"] in {
            n["id"] for n in pnodes
        }, f"expected {new_node_details['id']} to be a pending node but it is not"
        new_nodes.append(new_node_details)

    utils.pause_until_new_epoch()
    logging.info("checking that the pending nodes have still not been promoted")
    _, _, pnodes = utils.wait_for_node_types(3, 2, 2)
    assert {n["id"] for n in pnodes} == {n["id"] for n in new_nodes}


@pytest.mark.network_infra
def test_validators_promotion_swap(context, require_five_nodes, new_node_generator):
    """
    0069-VCBS-039
    Promote and swap in the same epoch
    """
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    networkMod.all_nodes_self_delegate(context, initial_only=False, tokens=150, already_scaled=False)

    governMod.param_change(
        context=context,
        keyChange="reward.staking.delegation.minimumValidatorStake",
        valChange=str(network.Token().erc20_token_formatter(10)),
    )
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="6")
    governMod.param_change(context, "reward.staking.delegation.competitionLevel", "5.0")
    node_generator = new_node_generator

    # two new nodes please
    new_nodes = [node_generator(), node_generator()]

    # first get some stake for out new nodes and wait for them to be alive
    from_epoch = announce_nodes_in_preparation(new_nodes, "100", 2)

    # we've not hit from_epoch yet but the new nodes should still be shown
    logging.info(f"checking new nodes are visible on the data-node")
    tm_nodes, _, _ = utils.wait_for_node_types(5, 0, 2)

    # now undelegate from one of the 4 tendermint nodes
    chosen_node = tm_nodes[-1]
    logging.info(f"chosen node: {chosen_node}")
    networkMod.self_undelegate(context, chosen_node["id"], 145, already_scaled=False)

    # wait until the announced nodes will appear
    while int(networkMod.get_api_epoch_data()["seq"]) < int(from_epoch):
        utils.pause_until_new_epoch()
    tm_nodes, _, _ = utils.wait_for_node_types(5, 0, 2)

    # wait until next epoch where they'll have their first heartbeat logged
    utils.pause_until_new_epoch()
    tm_nodes, _, _ = utils.wait_for_node_types(6, 1, 0)
    for n in new_nodes:
        assert n["pubKey"] in {n["pubKey"] for n in tm_nodes}

    # check the ranking scores of all tendermint nodes check out
    ranking_score_sum = sum(
        [float(d["rankingScore"]["stakeScore"]) * float(d["rankingScore"]["performanceScore"]) for d in tm_nodes]
    )
    logging.info(f"checking votingPower calculations check out... {ranking_score_sum} ")
    for node_detail in tm_nodes:
        ranking = node_detail["rankingScore"]
        logging.info(
            f"{node_detail['id']}: perf-score {ranking['performanceScore']}, stake-score: {ranking['stakeScore']}, stake-sum {ranking_score_sum}"
        )
        tm_voting_power = 10000 * float(ranking["stakeScore"]) * float(ranking["performanceScore"]) / ranking_score_sum
        assert int(ranking["votingPower"]) == int(
            tm_voting_power
        ), f"expected votingPower of {node_detail['id']} to be {ranking['votingPower']}, got {tm_voting_power}"
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="5")


def announce_nodes_in_preparation(nodes_to_announce, to_stake, epoch_delay):
    """
    Announce the given nodes and delegate to them `to_stake` but do not wait until we reach `from_epoch`
    """

    context = get_context()
    token = network.Token()
    scaled_stake = token.erc20_token_formatter(to_stake)

    # the staking and waiting until the nodes are ready take time so we do those first before announcing so that we do
    # not get to `from_epoch` too quickly
    for node in nodes_to_announce:
        networkMod.set_stake_holder(
            context, int(scaled_stake), eth_account=node["index"], pub_wallet=node["pubKey"], already_scaled=True
        )
        node["network_node"].wait_until_ready()

    # +2 epochs to get us by the delegation submissions and then +epoch-delay for the caller chosen delay
    # to announing nodes
    from_epoch = int(networkMod.getEpochData().epoch.seq) + 2 + epoch_delay
    for node in nodes_to_announce:
        utils.announce_node(node["network_node"], from_epoch)
        validator_update = utils.wait_for_validator_update(node["pubKey"], from_epoch)
        logging.info(f"found update event: {validator_update}")
        node["id"] = validator_update["validatorUpdate"]["nodeId"]

        # now delegate what was staked earlier
        ruser = utils.inverse_trader_lookup(context, pubkey=node["pubKey"])
        networkMod.submit_delegation_trx(context, node["id"], ruser, str(scaled_stake), confirm_delegation=False)

    return from_epoch


@pytest.mark.validators
@pytest.mark.validators_empty_spots
@pytest.mark.network_infra
def test_two_empty_spots_only_one_available_replace(
    context, require_five_nodes, new_node_generator, with_dropped_nodes
):
    """
    0069-VCBS-043
    1. Set up a network with 7 slots for Tendermint validators and 5 actual Tendermint validators.
    2. Self-delegate to all of them.
    3. Announce 2 new nodes but self-delegate only to one of them.
    4. Verify that, after 1000 blocks and on the following epoch, only the validator to which we self-delegated
       got promoted, and we now have 4 Tendermint validators and 1 pending validator.
    """
    key_change_tendermint_number = "network.validators.tendermint.number"

    # add two extra nodes on top of the default 5 nodes
    node_generator = new_node_generator
    new_node1 = node_generator()
    new_node2 = node_generator()

    # delegate to all the nodes to get it to 7
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_self_delegate(context, tokens=10)

    governMod.param_change(context=context, keyChange=key_change_tendermint_number, valChange=7)

    # announce the nodes to get to 7 nodes
    utils.announce_nodes_to_pending([new_node1, new_node2])

    # self-delegate to only one of the nodes
    networkMod.self_delegate(context, new_node1["network_node"].get_node_id(), 10, already_scaled=False)

    utils.pause_until_new_epoch(no_epochs=1)

    # assert that only one node was promoted to tendermint and the other one is still pending
    utils.wait_for_node_types(6, 0, 1)


@pytest.mark.network_infra
@pytest.mark.validators
@pytest.mark.validators_stop_swap
def test_stop_and_swap(context, require_five_nodes, new_node_generator):
    """
    Swap due to better score (0069-VCBS-042):

    Setup a network with 5 Tendermint validators and self-delegate 1000 tokens to each of them.
    Announce a new node at the beginning of the epoch, self-delegate to them a total that is 10000 tokens.
    At the beginning of the next epoch the new validator should have ranking score equal
        or lower to all of the Tendermint validators so it doesn't get promoted.
    The parameter <incubent_factor> is set sufficiently high to assure this (e.g., 1.1).
    In the middle of the epoch, shut node 1 down.
    Verify that at the beginning of the next epoch the announced node replaced node 1 as a Tendermint validator.
    Restart node 1 again from a snapshot
    Verify that node 1 is in a pending state and its ranking score is ~ 0.006666666667.

    """

    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    networkMod.all_nodes_self_delegate(context, tokens=10)

    # Set incumbent bonus to something high e.g. 1.1
    governMod.param_change(context=context, keyChange="network.validators.incumbentBonus", valChange="2.0")
    governMod.param_change(
        context=context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="0"
    )
    utils.reset_epoch(context, epoch_len="60s")

    networkMod.log_nodes_scores("nodes at the beginning of the test")

    # choose a node that we will shut down for a bit
    chosen_node, node_to_shutdown = pick_nodes_to_shutdown(1)
    chosen_node = chosen_node[0]
    node_to_shutdown = node_to_shutdown[0]

    # Announce a new node at the beginning of the epoch, self-delegate to them a total that is 10000 tokens.
    node_generator = new_node_generator
    new_node = node_generator()
    new_node["id"] = utils.announce_node_to_pending(new_node["network_node"], new_node["pubKey"], new_node["index"])
    logging.info(f'added new node with id:{new_node["id"]}')

    networkMod.self_delegate(context, new_node["id"], 100, already_scaled=False)

    # At the beginning of the next epoch the new validator should have ranking score equal or lower
    # to all of the Tendermint validators so it doesn’t get promoted.
    # The parameter <incubent_factor> is set sufficiently high to assure this (e.g., 1.1).
    node_detail = networkMod.get_node_details(node=new_node["id"])
    logging.info(f"ranking {node_detail['rankingScore']}")

    utils.pause_until_new_epoch()
    _, _, pnodes = utils.wait_for_node_types(5, 0, 1)
    networkMod.wait_for_node_status(node_id=new_node["id"], status="VALIDATOR_NODE_STATUS_PENDING")

    assert pnodes[0]["id"] == new_node["id"]

    networkMod.log_nodes_scores("rankingScore before node shutdown")

    # In the middle of the epoch, shut node 1 down.
    logging.info(f"shutting down {node_to_shutdown.get_name()} nodeID: {chosen_node['id']}")

    networkMod.wait_for_node_status(node_id=chosen_node["id"], status="VALIDATOR_NODE_STATUS_TENDERMINT")
    assert chosen_node["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_TENDERMINT"
    networkMod.wait_for_node_status(node_id=new_node["id"], status="VALIDATOR_NODE_STATUS_PENDING")
    node_to_shutdown.stop()

    # networkMod.self_delegate(context, new_node["id"], 1000, already_scaled=False)
    networkMod.log_nodes_scores("rankingScore after node shutdown same epoch")
    utils.pause_until_new_epoch()

    node_to_shutdown.start()
    networkMod.log_nodes_scores("rankingScore after node restart next epoch")

    # check that the stopped node got demoted
    _, _, pnodes = utils.wait_for_node_types(5, 0, 1)

    networkMod.log_nodes_scores("rankingScore pre-assertion")

    logging.info(
        f'demoted_node == chosen_node: {pnodes[0]["id"]} == {chosen_node["id"]} {pnodes[0]["id"] == chosen_node["id"]}'
    )

    utils.pause_until_new_epoch()
    networkMod.wait_for_node_status(node_id=chosen_node["id"], status="VALIDATOR_NODE_STATUS_PENDING")
    networkMod.wait_for_node_status(node_id=new_node["id"], status="VALIDATOR_NODE_STATUS_TENDERMINT")
    assert pnodes[0]["id"] == chosen_node["id"]

    node_detail = networkMod.get_node_details(node=chosen_node["id"])
    if node_detail["rankingScore"]["performanceScore"] == "0":
        logging.info("performance score was 0, wait another epoch for a positive one")
        utils.pause_until_new_epoch()

    networkMod.log_nodes_scores("rankingScore pre-wait_until_performance_score_non_zero")

    networkMod.wait_until_performance_score_non_zero(chosen_node=chosen_node, custom_value=0.00666666666666667)


@pytest.mark.network_infra
@pytest.mark.validators
def test_validators_slots_decreased(context, require_five_nodes, new_node_generator):
    """
    Number of slots decreased (0069-VCBS-052):
    Set up a network with 7 Tendermint validators, self-delegate to them
    (set the parameter network.validators.tendermint.number to 5,
    set the network.validators.ersatz.multipleOfTendermintValidators parameter to 0 so there are no ersatz validators allowed).

    Decrease the number of tendermint validators to 5.

    Verify that in each of the following two epochs, the validator with the lowest score is demoted to Ersatz validator and an Ersatz validator is demoted to pending
    """

    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="5")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="5")
    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="0",
    )

    node_details = networkMod.get_node_details()

    # log the nodes ranking score, stake score and status
    [
        logging.info(
            f"rankingScore test beginning: node={idx} - stakeScore={node['rankingScore'].get('stakeScore')}, rankingScore={node['rankingScore'].get('rankingScore')}, status={node['rankingScore'].get('status')}\n"
        )
        for idx, node in enumerate(node_details)
    ]

    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    for idx, node in enumerate(node_details):
        networkMod.self_delegate(context, node["id"], (idx + 1) * 100)

    utils.wait_for_node_types(5, 0, 0)

    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="3")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")

    utils.pause_until_new_epoch()

    tm, ez, pnodes = utils.wait_for_node_types(4, 0, 1)

    node_details_4_0_1 = networkMod.get_node_details()

    # log the nodes ranking score, stake score and status
    [
        logging.info(
            f"rankingScore 4,0,1: node={idx} - stakeScore={node['rankingScore'].get('stakeScore')}, rankingScore={node['rankingScore'].get('rankingScore')}, status={node['rankingScore'].get('status')}\n"
        )
        for idx, node in enumerate(node_details_4_0_1)
    ]

    # sort the list by ranking score float value
    nodes_4_0_1_by_ranking_score = sorted(node_details_4_0_1, key=lambda x: float(x["rankingScore"]["rankingScore"]))

    # get the ids of the two nodes with smallest ranking score values
    min_ids_of_nodes_4_0_1_by_ranking_score = [node.get("id") for node in nodes_4_0_1_by_ranking_score][:2]

    node_id_1st_smallest_ranking_score = min_ids_of_nodes_4_0_1_by_ranking_score[0]
    node_id_2nd_smallest_ranking_score = min_ids_of_nodes_4_0_1_by_ranking_score[1]

    # verify that the node with the min ranking score is a pending node and the one with second smallest score is still tendermint
    assert [
        node.get("rankingScore").get("status")
        for node in node_details_4_0_1
        if node.get("id") == node_id_1st_smallest_ranking_score
    ][0] == "VALIDATOR_NODE_STATUS_PENDING"
    assert [
        node.get("rankingScore").get("status")
        for node in node_details_4_0_1
        if node.get("id") == node_id_2nd_smallest_ranking_score
    ][0] == "VALIDATOR_NODE_STATUS_TENDERMINT"

    networkMod.remove_node_from_multisig_contract(Network.get_node(tm[0]["id"]))

    utils.pause_until_new_epoch()

    utils.wait_for_node_types(3, 0, 2)

    node_details_3_0_2 = networkMod.get_node_details()

    # log the nodes ranking score, stake score and status
    [
        logging.info(
            f"rankingScore 3,0,2: node={idx} - stakeScore={node['rankingScore'].get('stakeScore')}, rankingScore={node['rankingScore'].get('rankingScore')}, status={node['rankingScore'].get('status')}\n"
        )
        for idx, node in enumerate(node_details_3_0_2)
    ]

    # verify that now the nodes with the smallest 2 ranking scores are pending
    assert [
        node.get("rankingScore").get("status")
        for node in node_details_3_0_2
        if node.get("id") == node_id_1st_smallest_ranking_score
    ][0] == "VALIDATOR_NODE_STATUS_PENDING"
    assert [
        node.get("rankingScore").get("status")
        for node in node_details_3_0_2
        if node.get("id") == node_id_2nd_smallest_ranking_score
    ][0] == "VALIDATOR_NODE_STATUS_PENDING"


@pytest.mark.network_infra
@pytest.mark.validators
def test_ersatz_validators_increase(context, require_five_nodes, new_node_generator):
    """
    Number of Ersatz validators increased (0069-VCBS-058):
    Set up a network with 4 Tendermint validators, 2 Ersatz Validators
    (network.validators.ersatz.multipleOfTendermintValidators = 0.5), and 2 pending validators
    Change the parameter network.validators.ersatz.multipleOfTendermintValidators to 0.9
    Verify that in the following epoch, the Ersatz Validator with the highest score is promoted to Validator
    """

    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="4")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="4")
    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="0.5",
    )

    tm, ez, _ = utils.wait_for_node_types(4, 1, 0)

    # announce two nodes and delegate the same amount of tokens as everyone else
    node_generator = new_node_generator
    for i in range(1, 4):
        new_node_details = node_generator()
        new_node_details["id"] = utils.announce_node_to_pending(
            new_node_details["network_node"], new_node_details["pubKey"], new_node_details["index"]
        )
        networkMod.self_delegate(context, new_node_details["id"], 100 * i)

    utils.wait_for_node_types(4, 2, 2)

    node_details = networkMod.get_node_details()

    # log the nodes ranking score, stake score and status
    [
        logging.info(
            f"rankingScore at 4 tendermints with multipleOfTendermintValidators 0.5: node={idx} - stakeScore={node['rankingScore'].get('stakeScore')}, rankingScore={node['rankingScore'].get('rankingScore')}, status={node['rankingScore'].get('status')}"
        )
        for idx, node in enumerate(node_details)
    ]

    # sort the list by ranking score float value
    sorted_ranking_scores = sorted(node_details, key=lambda x: float(x["rankingScore"]["rankingScore"]))

    # get the node id in the sorted list that corresponds to the max ranking score if the validator status is ersatz
    max_ranking_score_node_id = [
        node.get("id")
        for node in sorted_ranking_scores
        if node.get("rankingScore").get("status") == "VALIDATOR_NODE_STATUS_ERSATZ"
    ][-1]

    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="5")
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="5")
    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="0.9",
    )

    utils.pause_until_new_epoch()

    node_details = networkMod.get_node_details()
    # log the nodes ranking score, stake score and status
    [
        logging.info(
            f"rankingScore at 5 tendermints with multipleOfTendermintValidators 0.9: node={idx} - stakeScore={node['rankingScore'].get('stakeScore')}, rankingScore={node['rankingScore'].get('rankingScore')}, status={node['rankingScore'].get('status')}"
        )
        for idx, node in enumerate(node_details)
    ]

    utils.wait_for_node_types(5, 3, 0)

    # Verify that in the following epoch, the Ersatz Validator with the highest score is promoted to Validator
    assert [
        node.get("rankingScore").get("status") for node in node_details if node.get("id") == max_ranking_score_node_id
    ][0] == "VALIDATOR_NODE_STATUS_TENDERMINT"


@pytest.mark.network_infra
@pytest.mark.validators
def test_ersatz_validators_decrease(context, require_five_nodes, new_node_generator):
    """
    Number of Ersatz validators decreased (0069-VCBS-054)
    Setup a network with 5 Tendermint validators, 3 Ersatz Validators (network.validators.ersatz.multipleOfTendermintValidators = 0.5)
    Change the parameter network.validators.ersatz.multipleOfTendermintValidators to 0.1
    Verify that in the following to epoch, all the Ersatz Validators are demoted to pending

    """

    node_generator = new_node_generator

    # spin up and announce three new nodes and make them ersatz
    for _ in range(0, 3):
        new_node_details = node_generator()
        new_node_details["id"] = utils.announce_node_to_pending(
            new_node_details["network_node"], new_node_details["pubKey"], new_node_details["index"]
        )
        networkMod.self_delegate(context, new_node_details["id"], 1)

    # wait until we have the configuration we expect
    utils.pause_until_new_epoch()
    utils.wait_for_node_types(5, 3, 0)

    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="0.1",
    )
    utils.pause_until_new_epoch()
    _, _, pnodes = utils.wait_for_node_types(5, 0, 3)


@pytest.mark.network_infra
@pytest.mark.validators
def test_ersatz_validators_erratic(context, require_five_nodes, new_node_generator):
    """
    Number of Ersatz validators Erratic (0069-VCBS-055):
    Setup a network with 5 Tendermint validators, 2 Ersatz Validators (network.validators.ersatz.multipleOfTendermintValidators = 0.5), and 2 pending validators
    Change the parameter network.validators.ersatz.multipleOfTendermintValidators to 0.9
    Verify that in the next epoch the 2 pending validators are promoted to ersatz
    Change network.validators.ersatz.multipleOfTendermintValidators to 0.1
    Verify that in the next epoch the 4 ersatz validators are demoted to pending
    Two epochs later, change network.validators.ersatz.multipleOfTendermintValidators to 0.5
    Verify that in the next epoch the 2 pending validators are promoted to ersatz
    Verify that in the last epoch, no demotions/promotions happen and the number of Ersatz validators stays at 2
    """

    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="0.5",
    )

    node_generator = new_node_generator

    for i in range(1, 5):
        new_node_details = node_generator()
        new_node_details["id"] = utils.announce_node_to_pending(
            new_node_details["network_node"],
            new_node_details["pubKey"],
            new_node_details["index"],
        )
        networkMod.self_delegate(context, new_node_details["id"], 500)

    _, _, pnodes = utils.wait_for_node_types(5, 2, 2)

    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="0.9",
    )
    utils.pause_until_new_epoch()

    logging.info("Verify that in the next epoch the 2 pending validators are promoted to ersatz")
    _, _, pnodes = utils.wait_for_node_types(5, 4, 0)

    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="0.1",
    )
    utils.pause_until_new_epoch()

    logging.info("Verify that in the next epoch the 4 ersatz validators are demoted to pending")
    _, _, pnodes = utils.wait_for_node_types(5, 0, 4)

    utils.pause_until_new_epoch()

    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="0.5",
    )

    utils.pause_until_new_epoch()

    logging.info("Verify that in the next epoch the 2 pending validators are promoted to ersatz")
    utils.wait_for_node_types(5, 2, 2)

    utils.pause_until_new_epoch()

    logging.info(
        "Verify that in the last epoch, no demotions/promotions happen and the number of Ersatz validators stays at 2"
    )
    utils.wait_for_node_types(5, 2, 2)


@pytest.mark.network_infra
@pytest.mark.validators
def test_number_of_ersatz_oddly_defined(context, new_node_generator, reset_network):
    """
    Number of Ersatz Validators oddly defined (0069-VCBS-056)

    Set the factor to 0.00000000000000000000000000000000000000001
    Verify that all Validators round it the same way, and that there are no Ersatz validators
    Set the factor to 3.00000000000000000000000000000000000000001 and run the network with just one tendermint (consensus) validator.
    Verify that all Validators round it the same way, and that there are three Ersatz validators
    """

    # ensure clean slate, no total delegations and nothing on the staking bridge
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()

    # get the nodes into a state where the tendermint ones have 100 delegated

    tm_target_delegation = 100
    networkMod.all_nodes_self_delegate(context, initial_only=False, tokens=tm_target_delegation, already_scaled=False)

    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="1")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="0.5",
    )

    node_generator = new_node_generator
    new_nodes = [node_generator()]
    from_epoch = announce_nodes_in_preparation(new_nodes, "1", 1)

    epoch_data = networkMod.get_api_epoch_data()
    tendermint = [
        x for x in epoch_data["validators"] if x["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_TENDERMINT"
    ]
    tendermint_node_id = tendermint[0]["id"]
    networkMod.self_undelegate(context, tendermint_node_id, 1)
    networkMod.remove_node_from_multisig_contract(Network.get_node(tendermint_node_id))

    new_node_details = node_generator()
    new_node_details["id"] = utils.announce_node_to_pending(
        new_node_details["network_node"],
        new_node_details["pubKey"],
        new_node_details["index"],
    )

    utils.wait_for_node_types(3, 1, 2)

    # Set the factor to 0.00000000000000000000000000000000000000001
    # Verify that all Validators round it the same way, and that there are no Ersatz validators
    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="0.00000000000000000000000000000000000000001",
    )

    # Verify that all Validators round it the same way, and that there are no Ersatz validators
    _, _, _ = utils.wait_for_node_types(3, 0, 3)
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="1")

    epoch_data = networkMod.get_api_epoch_data()
    tendermint = [
        x for x in epoch_data["validators"] if x["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_TENDERMINT"
    ]

    tendermint_node_id1 = tendermint[0]["id"]
    tendermint_node_id2 = tendermint[1]["id"]
    logging.info(f"TM nodes to demote to pending {tendermint_node_id1} {tendermint_node_id2}")
    networkMod.self_undelegate(context, tendermint_node_id1, 1)
    networkMod.self_undelegate(context, tendermint_node_id2, 1)
    networkMod.remove_node_from_multisig_contract(Network.get_node(tendermint_node_id1))
    networkMod.remove_node_from_multisig_contract(Network.get_node(tendermint_node_id2))
    _, _, _ = utils.wait_for_node_types(1, 0, 5)

    # Set the factor to 3.00000000000000000000000000000000000000001 and run the network with just one tendermint (consensus) validator.
    # Verify that all Validators round it the same way, and that there are three Ersatz validators
    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="3.00000000000000000000000000000000000000001",
    )
    _, _, _ = utils.wait_for_node_types(1, 3, 2)


@pytest.mark.network_infra
@pytest.mark.validators
def test_increase_ersatz_validators(context, require_five_nodes, new_node_generator):
    """
    Number of Ersatzvalidators increased (0069-VCBS-058)
    """

    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    networkMod.all_nodes_self_delegate(context, initial_only=False, tokens=1000, already_scaled=False)

    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="4")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="4")
    # governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="4")
    governMod.param_change(context=context, keyChange="network.validators.incumbentBonus", valChange="1.1")
    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="0.5",
    )

    utils.reset_epoch(context, epoch_len="10s")
    node_generator = new_node_generator

    new_nodes = []
    for i in range(1, 4):
        new_node_details = node_generator()
        new_node_details["id"] = utils.announce_node_to_pending(
            new_node_details["network_node"],
            new_node_details["pubKey"],
            new_node_details["index"],
        )
        networkMod.self_delegate(context, new_node_details["id"], 1000)
        _, _, pnodes = utils.wait_for_node_types(4, 2, i - 1)

        new_nodes.append(new_node_details)

    utils.pause_until_new_epoch()
    logging.info("checking that the pending nodes have still not been promoted")
    _, _, pnodes = utils.wait_for_node_types(4, 2, 2)

    # get node details for the state in the test before changing multipleOfTendermintValidators and tendermint.number params
    node_details_before = networkMod.get_node_details()
    for node_detail in node_details_before:
        logging.info(
            f"1 - node id: {node_detail['id']}, pubkey: {node_detail['pubKey']} details {node_detail['rankingScore']}"
        )

    # get the id and performance score from the ersatz validators list
    performance_score_ersatz_validators = [
        (x.get("id"), x.get("rankingScore").get("performanceScore"))
        for x in node_details_before
        if x.get("rankingScore").get("status") == "VALIDATOR_NODE_STATUS_ERSATZ"
    ]

    # get the max performance score
    max_score = max([Decimal(str(tupl[1])) for tupl in performance_score_ersatz_validators])
    # get the id of the validator with the max score
    max_score_validator_id = [v[0] for v in performance_score_ersatz_validators if float(v[1]) == max_score][0]

    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="0.9",
    )
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="5")
    utils.pause_until_new_epoch()
    logging.info("checking that the pending nodes have still not been promoted")
    _, _, pnodes = utils.wait_for_node_types(5, 3, 0)

    node_details_after = networkMod.get_node_details()
    for node_detail in node_details_after:
        logging.info(
            f"2 - node id: {node_detail['id']}, pubkey: {node_detail['pubKey']} details {node_detail['rankingScore']}"
        )

    # assert that the ersatz validator with the max performance score is now a tendermint
    assert [x.get("rankingScore").get("status") for x in node_details_after if x.get("id") == max_score_validator_id][
        0
    ] == "VALIDATOR_NODE_STATUS_TENDERMINT"


@pytest.mark.network_infra
@pytest.mark.validators
def test_ersatz_validators_ownstake(context, require_five_nodes, new_node_generator):
    """0069-VCBS-073
    Setup a network with 6 nodes (3 validators, 2 ersatz validators, 1 pending validator).
    In one epoch, one ersatz validator gets the highest delegated stake, but insufficient ownstake (delegates: 10000)
    2 validators drop below ownstake, but have relative high delegated stake (7000)
    1 validator drops to the lowest delegated stake (1000)
    1 ersatz validator has 6000 stake and sufficient ownstake
    the pending validator has sufficient ownstake
    Verify that the first ersatz validator is removed
    (marked as pending in the epoch change and then removed due to continuous insufficient ownstake),
    and one validator with insufficient ownstake is replaced by the other ersatz validator.
    """
    logging.info(f' epoch at the beginning of the test: {get_epoch()["seq"]}')
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="3")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="0.8",
    )
    governMod.param_change(
        context=context,
        keyChange="reward.staking.delegation.minimumValidatorStake",
        valChange=str(2000 * 10**18),
    )
    governMod.param_change(context, keyChange="validators.epoch.length", valChange="20s")
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()

    # only one can be removed without updating the contract
    tm, ez, pnodes = utils.wait_for_node_types(4, 1, 0)
    networkMod.log_nodes_scores("node details after new node and wait for 4, 1, 0")
    networkMod.remove_node_from_multisig_contract(Network.get_node(tm[2]["id"]))
    utils.wait_for_node_types(3, 2, 0)

    networkMod.log_nodes_scores("node details beginning of test")

    new_nodes = []
    node_generator = new_node_generator
    new_node_details = node_generator()
    new_node_details["id"] = utils.announce_node_to_pending(
        new_node_details["network_node"],
        new_node_details["pubKey"],
        new_node_details["index"],
    )
    new_nodes.append(new_node_details)

    networkMod.log_nodes_scores("after adding the pending node")

    tendermint, ersatz, pending = utils.wait_for_node_types(3, 2, 1)

    # get initial node ids to be able to check the status of each node afterwards
    tendermint_1 = tendermint[0].get("id")
    logging.info(f"id: {tendermint_1=}")
    tendermint_2 = tendermint[1].get("id")
    logging.info(f"id: {tendermint_2=}")
    tendermint_3 = tendermint[2].get("id")
    logging.info(f"id: {tendermint_3=}")
    ersatz_1 = ersatz[0].get("id")
    logging.info(f"id: {ersatz_1=}")
    ersatz_2 = ersatz[1].get("id")
    logging.info(f"id: {ersatz_2=}")
    pending_1 = pending[0].get("id")
    logging.info(f"id: {pending_1=}")

    networkMod.all_nodes_self_delegate(context, initial_only=False, tokens=2000, already_scaled=False)
    utils.pause_until_new_epoch()
    networkMod.log_nodes_scores("node details after delegating 2000 each")

    traders = [
        r[0]
        for r in networkMod.stakeholders(
            context, force_new=True, stakeholder_type=("promotions_trader", 5, 70000 * 10**18)
        )
    ]

    networkMod.submit_delegation_trx(
        context, ersatz_1, trader=context["promotions_trader"][0][0], amount=10000 * 10**18
    )
    networkMod.self_undelegate(context, ersatz_1, 1000)
    networkMod.submit_delegation_trx(
        context, tendermint_1, trader=context["promotions_trader"][1][0], amount=7000 * 10**18
    )
    networkMod.self_undelegate(context, tendermint_1, 500)
    networkMod.submit_delegation_trx(
        context, tendermint_2, trader=context["promotions_trader"][2][0], amount=7000 * 10**18
    )
    networkMod.self_undelegate(context, tendermint_2, 500)
    networkMod.submit_delegation_trx(
        context, tendermint_3, trader=context["promotions_trader"][3][0], amount=1000 * 10**18
    )
    networkMod.submit_delegation_trx(
        context, ersatz_2, trader=context["promotions_trader"][0][0], amount=6000 * 10**18
    )

    networkMod.log_nodes_scores("node details after bulk delegations")

    utils.pause_until_new_epoch()

    networkMod.wait_for_node_status(node_id=ersatz_1, status="VALIDATOR_NODE_STATUS_PENDING")

    # get the status of the ersatz_1 validator
    node_details_second_epoch = networkMod.get_node_details()
    ersatz_1_status = [
        x.get("rankingScore").get("status") for x in node_details_second_epoch if x.get("id") == ersatz_1
    ][0]
    assert (
        ersatz_1_status == "VALIDATOR_NODE_STATUS_PENDING"
    ), f"ersatz_1 node with id: {ersatz_1} status is not VALIDATOR_NODE_STATUS_PENDING"

    ersatz_2_status = [
        x.get("rankingScore").get("status") for x in node_details_second_epoch if x.get("id") == ersatz_2
    ][0]
    assert (
        ersatz_2_status == "VALIDATOR_NODE_STATUS_TENDERMINT"
    ), f"ersatz_1 node with id: {ersatz_2} status is not VALIDATOR_NODE_STATUS_TENDERMINT"

    networkMod.log_nodes_scores("node details second epoch")


@pytest.mark.network_infra
@pytest.mark.validators
def test_change_reward_factor(context, require_five_nodes, new_node_generator):
    """
    Change network.validators.ersatz.rewardFactor (0069-VCBS-057)
    Setup a network with 5 Tendermint validators, 3 Ersatz Validators, network.validators.ersatz.rewardfactor = 0
    Verify that at the end of the Epoch, the Ersatz Validators get no reward
    Increase the rewardFactor to 0.5
    Verify that at the end of the Epoch, the Ersatz validators get half the reward that the validators get (in total)
    Decrease the rewardFactor to 0.4
    Verify that at the end of the Epoch, the Ersatz validators get 40% of the reward that the validators get (in total)
    Set the rewardFactor to 0.32832979375934745648654893643856748734895749785943759843759437549837534987593483498
    Verify that all validators round the value of reward for the Ersatz validators to the same value.
    """
    networkMod.stakeholders(
        context, force_new=True, stakeholder_type=("rewards_trader", 2, governMod.token_threshold(type="NetworkParam"))
    )
    # Deposit Vega tokens for the trader to be used for the rewards transfer
    deposit_vega_tokens = 1000
    token = network.Token()
    network.ERC20Bridge().erc20_deposits(
        context,
        token,
        context["rewards_trader"][0][0],
        networkMod.get_eth_accounts()[8],
        deposit_vega_tokens,
        True,
        True,
    )
    utils.pause_until_new_epoch()
    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.rewardFactor",
        valChange="0",
    )

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    current_balance = rewardMod.get_api_asset_reward_pool(asset=vega_asset_id)
    logging.info(f"Starting reward balance {current_balance=}")

    # Setup a network with 5 Tendermint validators, 3 Ersatz Validators, network.validators.ersatz.rewardfactor = 0
    new_nodes = []
    node_generator = new_node_generator
    for i in range(1, 4):
        new_node_details = node_generator()
        new_node_details["id"] = utils.announce_node_to_pending(
            new_node_details["network_node"],
            new_node_details["pubKey"],
            new_node_details["index"],
        )
        networkMod.self_delegate(context, new_node_details["id"], 1000)
        new_nodes.append(new_node_details)

    tm_nodes, ez_nodes, p_nodes = utils.wait_for_node_types(5, 3, 0)
    networkMod.all_nodes_self_delegate(context, initial_only=False, tokens=2000, already_scaled=False)

    # wait for new epoch for delegations to take place
    utils.pause_until_new_epoch()

    fund_global_epoch_seq = networkMod.getEpochData().epoch.seq
    reward_bal = rewardMod.fund_global_reward_account(context=context, token_amount=100)
    logging.info(f"Global reward account funded: {reward_bal=}.")

    # Wait for another epoch for the rewards payouts to happen
    utils.pause_until_new_epoch()

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    # Verify that at the end of the Epoch, the Ersatz Validators get no reward
    for n in ez_nodes:
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=n["pubKey"],
            epoch_seq=fund_global_epoch_seq,
            reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
            asset_id=vega_asset_id,
            expected_events=0,
        )

    utils.pause_until_new_epoch()

    # Increase the rewardFactor to 0.5
    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.rewardFactor",
        valChange="0.5",
    )
    fund_global_epoch_seq = networkMod.getEpochData().epoch.seq
    reward_bal = rewardMod.fund_global_reward_account(context=context, token_amount=100)
    logging.info(f"Global reward account funded: {reward_bal=}.")

    utils.pause_until_new_epoch()

    # Verify that at the end of the Epoch, the Ersatz validators get half the reward that the validators get (in total)
    rewardMod.verify_validator_staking_pos_rewards(
        epoch=fund_global_epoch_seq,
        transfer_asset=vega_asset_id,
        global_reward_bal=reward_bal,
    )

    # Decrease the rewardFactor to 0.4
    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.rewardFactor",
        valChange="0.4",
    )
    fund_global_epoch_seq = networkMod.getEpochData().epoch.seq
    reward_bal = rewardMod.fund_global_reward_account(context=context, token_amount=100)
    logging.info(f"Global reward account funded: {reward_bal=}.")

    utils.pause_until_new_epoch()

    # Verify that at the end of the Epoch, the Ersatz validators get 40% of the reward that the validators get (in total)
    rewardMod.verify_validator_staking_pos_rewards(
        epoch=fund_global_epoch_seq,
        transfer_asset=vega_asset_id,
        global_reward_bal=reward_bal,
    )

    # Set the rewardFactor to 0.32832979375934745648654893643856748734895749785943759843759437549837534987593483498
    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.rewardFactor",
        valChange="0.32832979375934745648654893643856748734895749785943759843759437549837534987593483498",
    )
    fund_global_epoch_seq = networkMod.getEpochData().epoch.seq
    reward_bal = rewardMod.fund_global_reward_account(context=context, token_amount=100)
    logging.info(f"Global reward account funded: {reward_bal=}.")

    utils.pause_until_new_epoch()

    # Verify that all validators round the value of reward for the Ersatz validators to the same value.
    rewardMod.verify_validator_staking_pos_rewards(
        epoch=fund_global_epoch_seq,
        transfer_asset=vega_asset_id,
        global_reward_bal=reward_bal,
    )

    # reset the network param to the initial value
    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.rewardFactor",
        valChange="0.5",
    )
    utils.pause_until_new_epoch()


@pytest.mark.network_infra
@pytest.mark.validators
def test_ownstake_scenario_three(context, require_five_nodes, new_node_generator):
    """Ownstake scenario3 (0069-VCBS-074)

    Setup a network with 6 nodes (3 validators, 2 ersatz validators, 1 pending validator).
    In one epoch,
    1 validator drops below ownstake, but has relative high delegated stake (7000)
    2 validators drop to the lowest delegated stake (1000 and 1500, respectively)
    2 ersatz validators have 6000 stake and sufficient ownstake
    the pending validator has sufficient ownstake
    Verify that at the epoch change, the validator with insufficient ownstake is replaced;
    in the next epoch, the second validator with the lowest score is replaced,
    and the validator that was demoted to ersatz validator due to insufficient ownstake is removed
    (stops being listed as an ersatz validator).
    Verify that the validator that dropped below ownstake is not demoted and removed at the same epoch change.
    """
    logging.info(f' epoch at the beginning of the test: {get_epoch()["seq"]}')
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="3")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="0.8",
    )
    governMod.param_change(
        context=context,
        keyChange="reward.staking.delegation.minimumValidatorStake",
        valChange=str(2000 * 10**18),
    )

    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()

    networkMod.all_nodes_self_delegate(context, initial_only=False, tokens=2000, already_scaled=False)

    # only one can be removed without updating the contract
    tm, ez, pnodes = utils.wait_for_node_types(4, 1, 0)
    networkMod.log_nodes_scores("scale down to 4,1,0")
    networkMod.remove_node_from_multisig_contract(Network.get_node(ez[0]["id"]))
    utils.wait_for_node_types(3, 2, 0)

    networkMod.log_nodes_scores("before new node")

    node_generator = new_node_generator
    new_node_details = node_generator()
    new_node_details["id"] = utils.announce_node_to_pending(
        new_node_details["network_node"],
        new_node_details["pubKey"],
        new_node_details["index"],
    )

    # Setup a network with 6 nodes (3 validators, 2 ersatz validators, 1 pending validator).
    logging.info(f'epoch at utils.wait_for_node_types(3, 2, 1): {get_epoch()["seq"]}')

    tendermint, ersatz, pending = utils.wait_for_node_types(3, 2, 1)

    tendermint_1 = tendermint[0].get("id")
    logging.info(f"id: {tendermint_1=}")
    tendermint_2 = tendermint[1].get("id")
    logging.info(f"id: {tendermint_2=}")
    tendermint_3 = tendermint[2].get("id")
    logging.info(f"id: {tendermint_3=}")
    ersatz_1 = ersatz[0].get("id")
    logging.info(f"id: {ersatz_1=}")
    ersatz_2 = ersatz[1].get("id")
    logging.info(f"id: {ersatz_2=}")
    pending_1 = pending[0].get("id")
    logging.info(f"id: {pending_1=}")

    networkMod.log_nodes_scores("after delegating - all_nodes_self_delegate - w/o new epoch")

    traders = [
        r[0]
        for r in networkMod.stakeholders(
            context, force_new=True, stakeholder_type=("promotions_trader", 5, 70000 * 10**18)
        )
    ]

    # the pending validator has sufficient ownstake
    networkMod.self_delegate(context, pending_1, 2000)

    # 1 validator drops below ownstake, but has relative high delegated stake (7000)
    tendermint_1_delegation_amount = str(7000 * 10**18)
    tendermint_1_self_undelegate_amount = 1500

    logging.info(f"Delegating for node {tendermint_1=} amount {tendermint_1_delegation_amount}")
    networkMod.submit_delegation_trx(
        context, tendermint_1, trader=context["promotions_trader"][0][0], amount=tendermint_1_delegation_amount
    )
    logging.info(f"Self undelegate for node: {tendermint_1=} amount: {tendermint_1_self_undelegate_amount}")
    networkMod.self_undelegate(context=context, node_id=tendermint_1, tokens=tendermint_1_self_undelegate_amount)

    # 2 validators drop to the lowest delegated stake (1000 and 1500, respectively)
    tendermint_2_delegation_amount = str(1000 * 10**18)
    tendermint_3_delegation_amount = str(500 * 10**18)
    networkMod.submit_delegation_trx(
        context, tendermint_2, trader=context["promotions_trader"][1][0], amount=tendermint_2_delegation_amount
    )
    networkMod.submit_delegation_trx(
        context, tendermint_3, trader=context["promotions_trader"][2][0], amount=tendermint_3_delegation_amount
    )
    logging.info(f"Delegating for node {tendermint_2=} amount {tendermint_2_delegation_amount}")
    logging.info(f"Delegating for node {tendermint_3=} amount {tendermint_3_delegation_amount}")

    # 2 ersatz validators have 6000 stake and sufficient ownstake
    ersatz_1_delegation_amount = str(6000 * 10**18)
    ersatz_2_delegation_amount = str(6000 * 10**18)
    networkMod.submit_delegation_trx(
        context, ersatz_1, trader=context["promotions_trader"][3][0], amount=ersatz_1_delegation_amount
    )
    networkMod.submit_delegation_trx(
        context, ersatz_2, trader=context["promotions_trader"][4][0], amount=ersatz_2_delegation_amount
    )
    logging.info(f"Delegating for node {ersatz_1=} amount {ersatz_1_delegation_amount}")
    logging.info(f"Delegating for node {ersatz_2=} amount {ersatz_2_delegation_amount}")

    networkMod.log_nodes_scores("after delegating")

    node_details = networkMod.get_node_details()
    ranking_score_ersatz_validators = [
        (x.get("id"), x.get("rankingScore").get("rankingScore"))
        for x in node_details
        if x.get("rankingScore").get("status") == "VALIDATOR_NODE_STATUS_ERSATZ"
    ]

    # get the max ranking score
    max_ranking_score_ersatz = max([Decimal(str(tupl[1])) for tupl in ranking_score_ersatz_validators])

    # get the id of the validator with the max ranking score
    max_ranking_score_ersatz_node_id = [
        v[0] for v in ranking_score_ersatz_validators if Decimal(v[1]) == Decimal(max_ranking_score_ersatz)
    ][0]

    logging.info(f"{max_ranking_score_ersatz=}")

    # Verify that at the epoch change, the validator with insufficient ownstake is replaced
    networkMod.wait_for_node_status(node_id=tendermint_1, status="VALIDATOR_NODE_STATUS_PENDING", timeout=40)
    networkMod.log_nodes_scores("epoch change after delegating - before waiting for node status")

    # # the validator that was demoted to ersatz validator due to insufficient ownstake is removed
    # # (stops being listed as an ersatz validator)
    networkMod.wait_for_node_status(node_id=tendermint_1, status="VALIDATOR_NODE_STATUS_PENDING", timeout=40)
    networkMod.wait_for_node_status(
        node_id=max_ranking_score_ersatz_node_id, status="VALIDATOR_NODE_STATUS_TENDERMINT", timeout=40
    )


@pytest.mark.network_infra
@pytest.mark.validators
def test_ownstake_scenario_six(context, require_five_nodes):
    """Ownstake scenario6 (0069-VCBS-077)
    Setup a network with 5 nodes (3 validators, 2 ersatz validators). In one epoch,
    All validators drop below ownstake
    All ersatz validators have sufficient ownstake, but lower stake than the validators
    Verify that one validator is replaced the following epoch, one in the epoch after
    """

    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="3")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="0.8",
    )
    governMod.param_change(
        context=context,
        keyChange="reward.staking.delegation.minimumValidatorStake",
        valChange=str(2000 * 10**18),
    )

    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()

    # only one can be removed without updating the contract
    tm, ez, pnodes = utils.wait_for_node_types(4, 1, 0)

    networkMod.all_nodes_self_delegate(context, initial_only=False, tokens=2000, already_scaled=False)

    networkMod.log_nodes_scores("scale down to 4,1,0")
    networkMod.remove_node_from_multisig_contract(Network.get_node(ez[0]["id"]))
    utils.wait_for_node_types(3, 2, 0)

    tendermint, ersatz, pending = utils.wait_for_node_types(3, 2, 0)

    networkMod.log_nodes_scores("3, 2, 0")

    tendermint_1 = tendermint[0].get("id")
    logging.info(f"id: {tendermint_1=}")
    tendermint_2 = tendermint[1].get("id")
    logging.info(f"id: {tendermint_2=}")
    tendermint_3 = tendermint[2].get("id")
    logging.info(f"id: {tendermint_3=}")
    ersatz_1 = ersatz[0].get("id")
    logging.info(f"id: {ersatz_1=}")
    ersatz_2 = ersatz[1].get("id")
    logging.info(f"id: {ersatz_2=}")

    traders = [
        r[0]
        for r in networkMod.stakeholders(
            context, force_new=True, stakeholder_type=("promotions_trader", 1, 70000 * 10**18)
        )
    ]

    tendermint_1_delegation_amount = str(7000 * 10**18)
    tendermint_2_delegation_amount = str(7000 * 10**18)
    tendermint_3_delegation_amount = str(7000 * 10**18)

    networkMod.submit_delegation_trx(
        context, tendermint_1, trader=context["promotions_trader"][0][0], amount=tendermint_1_delegation_amount
    )
    networkMod.submit_delegation_trx(
        context, tendermint_2, trader=context["promotions_trader"][0][0], amount=tendermint_2_delegation_amount
    )
    networkMod.submit_delegation_trx(
        context, tendermint_3, trader=context["promotions_trader"][0][0], amount=tendermint_3_delegation_amount
    )

    networkMod.self_undelegate(context=context, node_id=tendermint_1, tokens=1900)
    networkMod.self_undelegate(context=context, node_id=tendermint_2, tokens=1900)
    networkMod.self_undelegate(context=context, node_id=tendermint_3, tokens=1900)

    networkMod.wait_for_node_status(node_id=ersatz_1, status="VALIDATOR_NODE_STATUS_TENDERMINT", timeout=40)
    networkMod.wait_for_node_status(node_id=ersatz_2, status="VALIDATOR_NODE_STATUS_TENDERMINT", timeout=40)


@pytest.mark.network_infra
@pytest.mark.validators
def test_ownstake_scenario_seven(context, require_five_nodes):
    """Ownstake scenario7 (0069-VCBS-078)
    Setup a network with 5 nodes (3 validators, 2 ersatz validators). In one epoch,
    All validators drop below ownstake
    All ersatz validators have sufficient ownstake, and higher stake than the validators
    Verify that one validator is replaced the following epoch, one in the epoch after
    """

    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="3")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    governMod.param_change(
        context=context,
        keyChange="network.validators.ersatz.multipleOfTendermintValidators",
        valChange="0.8",
    )
    governMod.param_change(
        context=context,
        keyChange="reward.staking.delegation.minimumValidatorStake",
        valChange=str(2000 * 10**18),
    )

    utils.pause_until_new_epoch()

    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()

    # only one can be removed without updating the contract
    tm, ez, pnodes = utils.wait_for_node_types(4, 1, 0)

    networkMod.all_nodes_self_delegate(context, initial_only=False, tokens=2000, already_scaled=False)

    networkMod.log_nodes_scores("scale down to 4,1,0")
    networkMod.remove_node_from_multisig_contract(Network.get_node(ez[0]["id"]))
    utils.wait_for_node_types(3, 2, 0)

    tendermint, ersatz, pending = utils.wait_for_node_types(3, 2, 0)

    networkMod.log_nodes_scores("3, 2, 0")

    tendermint_1 = tendermint[0].get("id")
    logging.info(f"id: {tendermint_1=}")
    tendermint_2 = tendermint[1].get("id")
    logging.info(f"id: {tendermint_2=}")
    tendermint_3 = tendermint[2].get("id")
    logging.info(f"id: {tendermint_3=}")
    ersatz_1 = ersatz[0].get("id")
    logging.info(f"id: {ersatz_1=}")
    ersatz_2 = ersatz[1].get("id")
    logging.info(f"id: {ersatz_2=}")

    traders = [
        r[0]
        for r in networkMod.stakeholders(
            context, force_new=True, stakeholder_type=("promotions_trader", 1, 70000 * 10**18)
        )
    ]

    tendermint_1_delegation_amount = str(7000 * 10**18)
    tendermint_2_delegation_amount = str(7000 * 10**18)
    tendermint_3_delegation_amount = str(7000 * 10**18)
    tendermint_1_self_undelegation_amount = 1900
    tendermint_2_self_undelegation_amount = 1900
    tendermint_3_self_undelegation_amount = 1900
    ersatz_1_delegation_amount = str(1000 * 10**18)
    ersatz_2_delegation_amount = str(1000 * 10**18)

    networkMod.submit_delegation_trx(
        context, tendermint_1, trader=context["promotions_trader"][0][0], amount=tendermint_1_delegation_amount
    )
    networkMod.submit_delegation_trx(
        context, tendermint_2, trader=context["promotions_trader"][0][0], amount=tendermint_2_delegation_amount
    )
    networkMod.submit_delegation_trx(
        context, tendermint_3, trader=context["promotions_trader"][0][0], amount=tendermint_3_delegation_amount
    )

    networkMod.self_undelegate(context=context, node_id=tendermint_1, tokens=tendermint_1_self_undelegation_amount)
    networkMod.self_undelegate(context=context, node_id=tendermint_2, tokens=tendermint_2_self_undelegation_amount)
    networkMod.self_undelegate(context=context, node_id=tendermint_3, tokens=tendermint_3_self_undelegation_amount)
    networkMod.submit_delegation_trx(
        context, ersatz_1, trader=context["promotions_trader"][0][0], amount=ersatz_1_delegation_amount
    )
    networkMod.submit_delegation_trx(
        context, ersatz_2, trader=context["promotions_trader"][0][0], amount=ersatz_2_delegation_amount
    )

    networkMod.wait_for_node_status(node_id=ersatz_1, status="VALIDATOR_NODE_STATUS_TENDERMINT", timeout=40)
    networkMod.wait_for_node_status(node_id=ersatz_2, status="VALIDATOR_NODE_STATUS_TENDERMINT", timeout=40)

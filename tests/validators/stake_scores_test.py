"""
Test set for validator reward stake scores
"""
import time

from modules.networkMod import networkMod
import math
import pytest
from modules.utils import utils
from modules.govMod import governMod
from settings import *
from modules.vegacapsule.network import Network


from .validator_utils import get_epoch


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

    0061-REWP-010
    changes to reward.staking.delegation.optstakemultipolier
    """
    # refresh the delegations
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    networkMod.all_nodes_self_delegate(context, tokens=10)

    governMod.param_change(context, "reward.staking.delegation.competitionLevel", "1.0")

    # we add an ersatz to make sure that its existence doesn't affect the stake score of the tendermint
    # they should be treated as two distinct sets in terms of stake-reward scores
    node_generator = new_node_generator
    new_node = node_generator()

    # announce the node
    new_node["id"] = utils.announce_node_to_pending(new_node["network_node"], new_node["pubKey"], new_node["index"])
    utils.wait_for_node_types(5, 0, 1)

    networkMod.self_delegate(context, new_node["id"], 5, already_scaled=False)
    utils.wait_for_node_types(5, 1, 0)
    epoch_seq = networkMod.get_api_epoch_data()["seq"]
    utils.pause_until_new_epoch()

    logging.info("0069-VCBS-005 all tendermint stake scores are 0.2")

    assert_stake_score(epoch_seq, "VALIDATOR_NODE_STATUS_TENDERMINT", 0.2, {})

    logging.info("0069-VCBS-008 tendermint anti-whaling")
    tm_nodes, _, _ = utils.wait_for_node_types(5, 1, 0)
    chosen_node = tm_nodes[0]

    logging.info(f"making the whale {chosen_node['id']}")
    networkMod.self_delegate(context, chosen_node["id"], 5)
    utils.pause_until_new_epoch()
    epoch_seq = networkMod.get_api_epoch_data()["seq"]
    assert_stake_score(epoch_seq, "VALIDATOR_NODE_STATUS_TENDERMINT", 0.1818181818181818, {chosen_node["id"]: 0.2})

    logging.info("0069-VCBS-009 tendermint FULL anti-whaling")
    networkMod.self_delegate(context, chosen_node["id"], 95)
    utils.pause_until_new_epoch()
    epoch_seq = networkMod.get_api_epoch_data()["seq"]
    assert_stake_score(epoch_seq, "VALIDATOR_NODE_STATUS_TENDERMINT", 0.0666666666666666, {})

    # change optimalStakeMultiplier from 3 to 1 meaning that large penalty kicks in when stake is the optimal stake
    governMod.param_change(context, "reward.staking.delegation.optimalStakeMultiplier", "1.0")
    utils.pause_until_new_epoch()
    epoch_seq = networkMod.get_api_epoch_data()["seq"]
    assert_stake_score(epoch_seq, "VALIDATOR_NODE_STATUS_TENDERMINT", 0.0666666666666666, {chosen_node["id"]: 0})

    # change optimalStakeMultiplier from 1 to 3.5 meaning that the large penalty doesn't kick in more than 3.5 times the optimal stake
    governMod.param_change(context, "reward.staking.delegation.optimalStakeMultiplier", "3.5")
    utils.pause_until_new_epoch()
    epoch_seq = networkMod.get_api_epoch_data()["seq"]
    assert_stake_score(
        epoch_seq,
        "VALIDATOR_NODE_STATUS_TENDERMINT",
        0.0666666666666666,
        {chosen_node["id"]: 0.1666666667},
    )


@pytest.mark.network_infra
@pytest.mark.validators
@pytest.mark.validators_ersatz_no_whaling
def test_validators_ersatz_no_whaling(context, require_five_nodes, new_node_generator):
    """
    0069-VCBS-006 All ersatz validators have stake score of 0.5

    0069-VCBS-007 No antiwhaling for ersatz stake score
    """
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    networkMod.all_nodes_self_delegate(context, tokens=45)

    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="3")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    governMod.param_change(
        context=context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="0.75"
    )
    _, ez, _ = utils.wait_for_node_types(4, 1, 0)
    networkMod.remove_node_from_multisig_contract(Network.get_node(ez[0]["id"]))
    utils.wait_for_node_types(3, 2, 0)

    logging.info("0069-VCBS-006 All ersatz validators have stake score of 0.5")
    epoch_seq = networkMod.get_api_epoch_data()["seq"]
    utils.pause_until_new_epoch()  # ensure a fresh epoch worth of scores

    logging.info(f"checking reward scores for epoch {epoch_seq}")
    assert_stake_score(epoch_seq, "VALIDATOR_NODE_STATUS_ERSATZ", 0.5, {})

    logging.info("0069-VCBS-007 No antiwhaling for ersatz stake score")
    _, ez_nodes, _ = utils.wait_for_node_types(3, 2, 0)
    the_chosen_node = ez_nodes[0]
    networkMod.self_undelegate(context, the_chosen_node["id"], 40, already_scaled=False)
    epoch_seq = networkMod.get_api_epoch_data()["seq"]
    utils.pause_until_new_epoch()

    logging.info(f"checking reward scores for epoch {epoch_seq}")
    assert_stake_score(epoch_seq, "VALIDATOR_NODE_STATUS_ERSATZ", 0.9, {the_chosen_node["id"]: 0.1})


@pytest.mark.network_infra
@pytest.mark.validators
@pytest.mark.validators_node_joining
def test_validators_node_joining(context, require_five_nodes, new_node_generator, with_dropped_node):
    """
    0069-VCBS-033 Node joining
    Set up a network with 4 validators, each with 1000 tokens delegated.
    Announce a new node and delegate it 1000 tokens.
    Assert that the stakeScore of all nodes is 0.2 at the beginning of the next epoch.
    Note: for the first 4 validators this is changing from 0.25 in the previous epoch to 0.2 in the next.
    """

    # the dropped node will be re-announce and then known as the new node
    dropped_node, dropped_node_wallet_pk = with_dropped_node

    utils.wait_for_node_types(4, 0, 0)

    # refresh the delegations
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    networkMod.all_nodes_self_delegate(context, tokens=10)

    initial_node_details = networkMod.get_node_details()
    for node in initial_node_details:
        assert (
            node["rankingScore"]["stakeScore"] == "0.25"
        ), f"expected a 0.25 stake but got {node['rankingScore']['stakeScore']} node_id: {node['id']}"

    # announce the node
    utils.announce_node_to_pending(dropped_node, dropped_node_wallet_pk, dropped_node.get_index())
    utils.wait_for_node_types(4, 0, 1)

    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="5")
    networkMod.self_delegate(context, dropped_node.get_node_id(), 10, already_scaled=False)
    utils.pause_until_new_epoch()
    utils.wait_for_node_types(5, 0, 0)

    after_node_details = networkMod.get_node_details()
    for node in after_node_details:
        logging.info(f"{node=}")
        logging.info(f'{node["rankingScore"]=}')
        assert (
            node["rankingScore"]["stakeScore"] == "0.2"
        ), f"expected a 0.2 stake but got {node['rankingScore']['stakeScore']} node_id: {node['id']}"


def assert_stake_score(seq, node_type, expected_score, exception_ids):
    """
    Assert the stake scores for the nodes of type `node_type` have the stake score of `expected_score`
    UNLESS they appear in the exception's id dict where we different score can be given e.g {node_id: different_score}
    """
    matched_stakescore = False
    stake_score = None
    timeout = 10
    now = time.time()
    while now + timeout > time.time() and not matched_stakescore:
        node_details = get_epoch(seq=int(seq))["validators"]
        for node_detail in node_details:
            try:
                if node_detail["rewardScore"]["validatorStatus"] != node_type:
                    continue

                logging.info(f"reward score for {node_detail['id']}: {node_detail['rewardScore']}")
                stake_score = node_detail["rewardScore"]["rawValidatorScore"]

                if node_detail["id"] in exception_ids:
                    expected_score = exception_ids[node_detail["id"]]

                if math.isclose(float(expected_score), float(stake_score)):
                    matched_stakescore = True
            except KeyError:
                logging.info(f"rewardScore still missing - get_epoch API not ready {node_detail=}")
                break

        time.sleep(1)
        logging.info(
            f"Stake scores still not matching epoch={seq} {expected_score=} {stake_score=} - slept 1s - will retry"
        )
    assert (
        matched_stakescore
    ), f"expected stake score of {node_detail['id']} to be {expected_score}  after {timeout}secs epoch={seq}"

import time

import pytest
import math
from modules.networkMod import networkMod
from modules.rewardMod import rewardMod
from modules.utils import utils
from modules.govMod import governMod
from modules.vegacapsule import network
from modules.vegacapsule.network import Network
from settings import *


VEGA_ASSET_ID = networkMod.return_VEGA_asset_details()[1]


@pytest.mark.validators
@pytest.mark.big_network
@pytest.mark.network_infra
def test_ersatz_reward_split(context, require_five_nodes):
    """
    0069-VCBS-018 All tendermint everything as normal
    0069-VCBS-019 Ersatz validators where ersatz reward factor equals 0
    0069-VCBS-020 Ersatz validators where reward factor equals 1
    0069-VCBS-021 Ersatz validators where reward factor equals 0.5
    0069-VCBS-022 Multiple ersatz validators, reward factor equals 0.5
    0069-VCBS-016 The sum of normalised scores must always equal 1
    0069-VCBS-017 The normalised score for validator i must equal validatorScore_{i} / total_validator_score
    """

    # ensure clean slate, no total delegations and nothing on the staking bridge
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()

    # get the nodes into a state where the tendermint ones have 1000 delegated and the ersatz ones have 500
    ez_target_delegation = 500
    tm_target_delegation = 1000
    starting_nodes = networkMod.get_node_details()
    set_delegation(context, starting_nodes[3:], ez_target_delegation)
    set_delegation(context, starting_nodes[:3], tm_target_delegation)

    # setup a trader with some dollah
    networkMod.stakeholders(context, force_new=True, stakeholder_type=("rewards_trader", 2, 2000000000000000000000))
    network.ERC20Bridge().erc20_deposits(
        context, network.Token(), context["rewards_trader"][0][0], networkMod.get_eth_accounts()[8], 1000, True, True
    )

    governMod.param_change(context=context, keyChange="network.validators.ersatz.rewardFactor", valChange="0")
    utils.pause_until_new_epoch()

    # now start the party
    logging.info("0069-VCBS-018 check tendermint rewards paid when ersatzRewardFactor is 0")
    rewardMod.fund_global_reward_account(context=context, token_amount=1)

    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # check everyone gets a reward, even though rewardFactor is 0 because they are all TM
    for nodes in starting_nodes:
        assert_reward_received(nodes["pubKey"], epoch_seq)

    logging.info("0069-VCBS-019 with two ersatz they get no rewards when when ersatzRewardFactor is 0")
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="3")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    governMod.param_change(
        context=context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="0.75"
    )
    utils.pause_until_new_epoch()
    tendermint, ersatz, _ = utils.wait_for_node_types(4, 1, 0)
    networkMod.remove_node_from_multisig_contract(Network.get_node(ersatz[0]["id"]))
    tendermint, ersatz, _ = utils.wait_for_node_types(3, 2, 0)

    for node in ersatz:
        capsule_node = Network.get_node(node["id"])
        networkMod.remove_node_from_multisig_contract(capsule_node)

    old_epoch = networkMod.getEpochData().epoch.seq
    epoch = old_epoch
    utils.pause_until_new_epoch()

    # iterate over epochs until we exceed an epoch with expected scores
    # to allow rewards to be calculated cleanly by first principles

    # We assume that after startup and change node states, the network should always been stabilised within ~50 blocks
    # (plus a little flex for "staggering" apparently, so 12 epochs ought to basically always be enough, since it
    # should be > 5 blocks per 5s epoch, and 10 epochs should already mostly be > 50 blocks. 12 should be allowing >10
    # blocks of safety - and this is why that magic number is there.
    now = time.time()
    while old_epoch + 12 > epoch:
        epoch = networkMod.getEpochData().epoch.seq
        utils.pause_until_new_epoch()
        logging.info(f"Checking for expected normalisedScore for {epoch=}")
        scores = rewardMod.get_scores(epoch)
        networkMod.check_norm_score_perf_score(scores)
        assert scores
        if (
            len(
                [
                    val_score
                    for val_score in scores.items()
                    if val_score[1]["validatorStatus"] == "VALIDATOR_NODE_STATUS_ERSATZ"
                    and val_score[1]["normalisedScore"] == "0.5"
                ]
            )
            == 2
        ):
            ersatz_ready = True
        else:
            ersatz_ready = False
        if (
            len(
                [
                    val_score
                    for val_score in scores.items()
                    if val_score[1]["validatorStatus"] == "VALIDATOR_NODE_STATUS_TENDERMINT"
                    and val_score[1]["normalisedScore"] == "0.3333333333333333"
                ]
            )
            == 3
        ):
            tm_ready = True
        else:
            tm_ready = False

        if ersatz_ready and tm_ready:
            break
    assert tm_ready and ersatz_ready, f"Fail to see exepcted scores from nodes {scores=}"

    logging.info(f"Node scores reach expected values in {time.time()-now}s")
    rewardMod.fund_global_reward_account(context=context, token_amount=1)

    epoch_seq = networkMod.get_api_epoch_data()["seq"]
    utils.pause_until_new_epoch()

    # check none of the ersatz get a reward
    for n in ersatz:
        logging.info(f"checking no payout is found for {n['id']}")
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=n["pubKey"],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
            asset_id=VEGA_ASSET_ID,
            expected_events=0,
        )

    logging.info("0069-VCBS-020 Ersatz validators where reward factor equals 1")
    governMod.param_change(context=context, keyChange="network.validators.ersatz.rewardFactor", valChange="1")
    utils.pause_until_new_epoch()
    rewardMod.fund_global_reward_account(context=context, token_amount=1)
    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # check that ersatz get their proportion of the rewards, we have 3 TM with twice as much stake as 2 EZ so

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    rewardMod.verify_validator_staking_pos_rewards(
        epoch=epoch_seq,
        global_reward_bal=1,
        already_scaled=False,
        transfer_asset=vega_asset_id,
    )

    logging.info("0069-VCBS-021 Ersatz validators where reward factor equals 0.5")
    governMod.param_change(context=context, keyChange="network.validators.ersatz.rewardFactor", valChange="0.5")
    utils.pause_until_new_epoch()

    rewardMod.fund_global_reward_account(context=context, token_amount=1)
    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # check that ersatz get their proportion of the rewards, we have 3 TM with twice as much stake as 2 EZ so
    # quick maths:
    # ez total delegations = 1000, scaled to 500
    # tm total delegations = 3000
    # ez share = 500/3500
    # per ez node (ez share)/2 = 0.07142

    rewardMod.verify_validator_staking_pos_rewards(
        epoch=epoch_seq,
        global_reward_bal=1,
        already_scaled=False,
        transfer_asset=vega_asset_id,
    )

    logging.info("069-VCBS-022 uneven delegations between the nodes, then check the maths")
    for i, node in enumerate(tendermint):
        networkMod.self_undelegate(context, node["id"], (1 + i) * 100, already_scaled=False)

    for i, node in enumerate(ersatz):
        networkMod.self_undelegate(context, node["id"], (1 + i) * 100, already_scaled=False)
    utils.pause_until_new_epoch()

    rewardMod.fund_global_reward_account(context=context, token_amount=1)
    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    ersatz_total_delegated = 0.5 * 700
    tendermint_total_delegated = 2400
    all_total_delegations = ersatz_total_delegated + tendermint_total_delegated
    expected_ersatz_share = ersatz_total_delegated / all_total_delegations
    expected_tendermint_share = tendermint_total_delegated / all_total_delegations

    ersatz_share = sum([assert_reward_received(node["pubKey"], epoch_seq) for node in ersatz])
    tendermint_share = sum([assert_reward_received(node["pubKey"], epoch_seq) for node in tendermint])

    # scale it
    ersatz_share = float(ersatz_share) / float(1000000000000000000)
    tendermint_share = float(tendermint_share) / float(1000000000000000000)

    assert math.isclose(
        expected_ersatz_share, ersatz_share
    ), f"epected ersatz share: {expected_ersatz_share}, got {ersatz_share}"
    assert math.isclose(
        expected_tendermint_share, tendermint_share
    ), f"epected ersatz share: {expected_tendermint_share}, got {tendermint_share}"

    logging.info("0069-VCBS-016/0069-VCBS-017 check normalised scores")
    epoch_data = networkMod.get_api_epoch_data(int(epoch_seq))
    tendermint = [
        x for x in epoch_data["validators"] if x["rewardScore"]["validatorStatus"] == "VALIDATOR_NODE_STATUS_TENDERMINT"
    ]
    ersatz = [
        x for x in epoch_data["validators"] if x["rewardScore"]["validatorStatus"] == "VALIDATOR_NODE_STATUS_ERSATZ"
    ]
    logging.info("check tendermint scores")
    assert_normalised_scores(tendermint)
    logging.info("check ersatz scores")
    assert_normalised_scores(ersatz)


def assert_normalised_scores(node_set):
    normalised_total = 0.0
    score_total = 0.0
    for node in node_set:
        reward_score = node["rewardScore"]
        logging.info(f"score for {node['id']}: {reward_score}")
        normalised_total += float(reward_score["normalisedScore"])
        score_total += float(reward_score["validatorScore"])

    assert math.isclose(normalised_total, 1.0), f"comparing: {normalised_total}, {1.0}"

    for node in node_set:
        reward_score = node["rewardScore"]
        logging.info(f"score for {node['id']}: {reward_score}")
        normalised_score = float(reward_score["validatorScore"]) / score_total
        assert math.isclose(
            normalised_score, float(reward_score["normalisedScore"])
        ), f"compare normalised {normalised_score} to {float(reward_score['normalisedScore'])}"


@pytest.mark.validators
@pytest.mark.network_infra
def test_pending_get_no_rewards(context, require_five_nodes):
    """
    0069-VCBS-023 Pending validators get nothing
    """

    # setup a trader with some dollah
    networkMod.stakeholders(context, force_new=True, stakeholder_type=("rewards_trader", 2, 2000000000000000000000))
    network.ERC20Bridge().erc20_deposits(
        context, network.Token(), context["rewards_trader"][0][0], networkMod.get_eth_accounts()[8], 1000, True, True
    )

    # make a couple of pending nodes my force demoting 2
    governMod.param_change(context=context, keyChange="validators.epoch.length", valChange="30s")
    governMod.param_change(
        context=context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="0"
    )
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="3")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    utils.pause_until_new_epoch()

    tendermint_nodes, _, pending_nodes = utils.wait_for_node_types(4, 0, 1)
    for n in pending_nodes:
        networkMod.remove_node_from_multisig_contract(Network.get_node(n["id"]))
    for n in tendermint_nodes:
        networkMod.add_node_to_multisig_contract(Network.get_node(n["id"]))

    utils.pause_until_new_epoch()

    tendermint_nodes, _, pending_nodes = utils.wait_for_node_types(3, 0, 2)
    for n in pending_nodes:
        networkMod.remove_node_from_multisig_contract(Network.get_node(n["id"]))
    for n in tendermint_nodes:
        networkMod.add_node_to_multisig_contract(Network.get_node(n["id"]))

    for node in pending_nodes:
        capsule_node = Network.get_node(node["id"])
        networkMod.remove_node_from_multisig_contract(capsule_node)

    # fund the rewards account
    utils.pause_until_new_epoch()
    rewardMod.fund_global_reward_account(context=context, token_amount=1)
    epoch_seq = networkMod.get_api_epoch_data()["seq"]
    utils.pause_until_new_epoch()

    # check the pending nodes did not get rewards but the tendermint ones did
    for node in pending_nodes:
        logging.info(f"checking no reward is found for pending {node['id']}")
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=node["pubKey"],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
            asset_id=VEGA_ASSET_ID,
            expected_events=0,
        )

    # check tendermint nodes get some
    for node in tendermint_nodes:
        logging.info(f"checking no reward is found for tendermint {node['id']}")
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=node["pubKey"],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
            asset_id=VEGA_ASSET_ID,
        )


def set_delegation(context, node_details, target):
    # scale it
    target = target * 1000000000000000000
    for node_detail in node_details:
        to_stake = target - int(node_detail["stakedByOperator"])
        if to_stake == 0:
            continue

        if to_stake > 0:
            networkMod.self_delegate(context, node_detail["id"], to_stake, already_scaled=True)
            continue

        if to_stake < 0:
            networkMod.self_undelegate(context, node_detail["id"], abs(to_stake), already_scaled=True)
            continue


def assert_reward_received(party_id, epoch_seq, expected_amount=None):
    """
    Checks that the given party has received a reward for the given epoch through the data-node
    """
    logging.info(f"checking if {party_id} received a reward in epoch {epoch_seq}")
    rewards = rewardMod.get_api_rewards(partyId=party_id)["rewards"]

    rewards_in_epoch = [
        r for r in rewards if int(r.get("epoch")) == epoch_seq and r["rewardType"] == "ACCOUNT_TYPE_GLOBAL_REWARD"
    ]
    assert (
        len(rewards_in_epoch) == 1
    ), f"only expected one reward in epoch {epoch_seq} for {party_id}, got {len(rewards_in_epoch)}"

    reward = rewards_in_epoch[0].get("amount")
    if expected_amount is not None:
        assert int(reward) == int(expected_amount), f"expected reward of {expected_amount} got {reward}"

    return int(reward)

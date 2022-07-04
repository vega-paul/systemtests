import logging
import pytest
import math

import time
from modules.utils import utils
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.assetsMod import astsMod
from modules.bankingMod import bankingMod
from modules.smartContractsMod import contractMod

from modules.vegacapsule import vega_commands
from modules.vegacapsule.network import Network
from managers.layer import Prep_data
from settings import *

# these function should be moved into some rewardMod if they are now shared
from tests.rewards.test_rewards import fund_global_reward_account, check_reward_payouts_from_events

from .validator_utils import log_node_changes

prep_data = Prep_data()

VEGA_ASSET_ID = contractMod.return_VEGA_asset_details()[1]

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
    contractMod.undelegate_all_existing_parties(context)
    contractMod.all_nodes_undelegate()
    contractMod.all_nodes_remove_self_stake()

    
    # get the nodes into a state where the tendermint ones have 1000 delegated and the ersatz ones have 500
    ez_target_delegation = 500
    tm_target_delegation = 1000
    starting_nodes = apiMod.get_node_details()
    set_delegation(context, starting_nodes[3:], ez_target_delegation)
    set_delegation(context, starting_nodes[:3], tm_target_delegation)

     # setup a trader with some dollah
    prep_data.stakeholders(context, force_new=True, stakeholder_type=('rewards_trader', 2, 2000000000000000000000))
    contractMod.ERC20Bridge().erc20_deposits(context, contractMod.Token(), context["rewards_trader"][0][0],
                                             contractMod.get_eth_accounts()[8], 1000, True, True)
    

    # set the epoch length to 30s so that there are enough blocks for all nodes to get 1 perf scores
    governMod.param_change(context=context, keyChange="network.validators.ersatz.rewardFactor", valChange="0")
    utils.reset_epoch(context, epoch_len="30s")
    utils.pause_until_new_epoch()



    # now start the party
    logging.info("0069-VCBS-018 check tendermint rewards paid when ersatzRewardFactor is 0")    
    fund_global_reward_account(context=context, token_amount=1)

    epoch_seq = apiMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # check everyone gets a reward, even though rewardFactor is 0 because they are all TM
    for nodes in starting_nodes:
        assert_reward_received(nodes["pubKey"], epoch_seq)




    logging.info("0069-VCBS-019 with two ersatz they get no rewards when when ersatzRewardFactor is 0")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    governMod.param_change(context=context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="0.75")
    utils.pause_until_new_epoch()
    tendermint, ersatz, _ = utils.wait_for_node_types(3, 2, 0)

    for node in ersatz:
        capsule_node = Network.get_node(node["pubKey"])
        contractMod.remove_node_from_multisig_contract(capsule_node)

    fund_global_reward_account(context=context, token_amount=1)
    epoch_seq = apiMod.get_api_epoch_data()["seq"]
    utils.pause_until_new_epoch()

    # check none of the ersatz get a reward
    for n in ersatz:
        logging.info(f"checking no payout is found for {n['id']}")
        check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                         asset_id=VEGA_ASSET_ID, expected_events=0)





    logging.info("0069-VCBS-020 Ersatz validators where reward factor equals 1")
    governMod.param_change(context=context, keyChange="network.validators.ersatz.rewardFactor", valChange="1")
    utils.pause_until_new_epoch()
    fund_global_reward_account(context=context, token_amount=1)
    epoch_seq = apiMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # check that ersatz get their proportion of the rewards, we have 3 TM with twice as much stake as 2 EZ so
    for node in ersatz:
        assert_reward_received(node["pubKey"], epoch_seq, expected_amount=125000000000000000)
    
    

    
    logging.info("0069-VCBS-021 Ersatz validators where reward factor equals 0.5")
    governMod.param_change(context=context, keyChange="network.validators.ersatz.rewardFactor", valChange="0.5")
    utils.pause_until_new_epoch()

    
    fund_global_reward_account(context=context, token_amount=1)
    epoch_seq = apiMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # check that ersatz get their proportion of the rewards, we have 3 TM with twice as much stake as 2 EZ so
    # quick maths: 
    # ez total delegations = 1000, scaled to 500
    # tm total delegations = 3000
    # ez share = 500/3500 
    # per ez node (ez share)/2 = 0.07142
    for node in ersatz:
        assert_reward_received(node["pubKey"], epoch_seq, expected_amount=71428571428571450)
    for node in tendermint:
        assert_reward_received(node["pubKey"], epoch_seq)


    logging.info("069-VCBS-022 uneven delegations between the nodes, then check the maths")
    for i, node in enumerate(tendermint):
        node_idx = contractMod.get_node_idx_for_node(node['pubKey'])
        contractMod.self_undelegate(context, node_idx, (1+i)*100, already_scaled=False)

    for i, node in enumerate(ersatz):
        node_idx = contractMod.get_node_idx_for_node(node['pubKey'])
        contractMod.self_undelegate(context, node_idx, (1+i)*100, already_scaled=False)
    utils.pause_until_new_epoch()

    
    fund_global_reward_account(context=context, token_amount=1)
    epoch_seq = apiMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    ersatz_total_delegated = 0.5 * 700 
    tendermint_total_delegated = 2400
    all_total_delegations =  ersatz_total_delegated + tendermint_total_delegated
    expected_ersatz_share = ersatz_total_delegated / all_total_delegations
    expected_tendermint_share = tendermint_total_delegated / all_total_delegations

    ersatz_share = sum([assert_reward_received(node["pubKey"], epoch_seq) for node in ersatz])
    tendermint_share = sum([assert_reward_received(node["pubKey"], epoch_seq) for node in tendermint])

    # scale it
    ersatz_share = float(ersatz_share)/float(1000000000000000000)
    tendermint_share = float(tendermint_share)/float(1000000000000000000)

    assert math.isclose(expected_ersatz_share, ersatz_share), f"epected ersatz share: {expected_ersatz_share}, got {ersatz_share}"
    assert math.isclose(expected_tendermint_share, tendermint_share), f"epected ersatz share: {expected_tendermint_share}, got {tendermint_share}"


    logging.info("0069-VCBS-016/0069-VCBS-017 check normalised scores")
    epoch_data = apiMod.get_api_epoch_data(int(epoch_seq))
    tendermint = [ x for x in epoch_data["validators"] if x["rewardScore"]["validatorStatus"] == "VALIDATOR_NODE_STATUS_TENDERMINT" ]
    ersatz = [ x for x in epoch_data["validators"] if x["rewardScore"]["validatorStatus"] == "VALIDATOR_NODE_STATUS_ERSATZ" ]
    logging.info("check tendermint scores")
    assert_normalised_scores(tendermint)
    logging.info("check ersatz scores")
    assert_normalised_scores(ersatz)



def assert_normalised_scores(node_set):
    normalised_total = 0.0
    score_total = 0.0
    for node in node_set:
        reward_score = node['rewardScore']
        logging.info(f"score for {node['id']}: {reward_score}")
        normalised_total += float(reward_score['normalisedScore'])
        score_total += float(reward_score['validatorScore'])

    assert math.isclose(normalised_total, 1.0), f"comparing: {normalised_total}, {1.0}"

    for node in node_set:
        reward_score = node['rewardScore']
        logging.info(f"score for {node['id']}: {reward_score}")
        normalised_score = float(reward_score["validatorScore"])/score_total
        assert math.isclose(normalised_score, float(reward_score["normalisedScore"])), f"compare normalised {normalised_score} to {float(reward_score['normalisedScore'])}"


@pytest.mark.validators
@pytest.mark.big_network
@pytest.mark.network_infra 
def test_pending_get_no_rewards(context, require_five_nodes):
    """
    0069-VCBS-023 Pending validators get nothing
    """

    utils.reset_epoch(context, epoch_len="30s")    
    # setup a trader with some dollah
    prep_data.stakeholders(context, force_new=True, stakeholder_type=('rewards_trader', 2, 2000000000000000000000))
    contractMod.ERC20Bridge().erc20_deposits(context, contractMod.Token(), context["rewards_trader"][0][0],
                                             contractMod.get_eth_accounts()[8], 1000, True, True)

    # make a couple of pending nodes my force demoting 2
    governMod.param_change(context=context, keyChange="validators.epoch.length", valChange="30s")
    governMod.param_change(context=context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="0")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    utils.pause_until_new_epoch()

    tendermint_nodes, _, pending_nodes = utils.wait_for_node_types(3, 0, 2)
    for node in pending_nodes:
        capsule_node = Network.get_node(node["pubKey"])
        contractMod.remove_node_from_multisig_contract(capsule_node)
        
    # fund the rewards account
    utils.pause_until_new_epoch()
    fund_global_reward_account(context=context, token_amount=1)
    epoch_seq = apiMod.get_api_epoch_data()["seq"]
    utils.pause_until_new_epoch()


    # check the pending nodes did not get rewards but the tendermint ones did
    for node in pending_nodes:
        logging.info(f"checking no reward is found for pending {node['id']}")
        check_reward_payouts_from_events(event_type="Rewards", party_id=node["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                         asset_id=VEGA_ASSET_ID, expected_events=0)

    # check tendermint nodes get some
    for node in tendermint_nodes:
        logging.info(f"checking no reward is found for tendermint {node['id']}")
        check_reward_payouts_from_events(event_type="Rewards", party_id=node["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                         asset_id=VEGA_ASSET_ID)
    



def set_delegation(context, node_details, target):
    # scale it
    target = target * 1000000000000000000
    for node_detail in node_details:
        to_stake = target - int(node_detail["stakedByOperator"])
        if to_stake == 0:
            continue

        if to_stake > 0:
            node_idx = contractMod.get_node_idx_for_node(node_detail['pubKey'])
            contractMod.self_delegate(context, node_idx, to_stake, already_scaled=True)
            continue

        if to_stake < 0:
            node_idx = contractMod.get_node_idx_for_node(node_detail['pubKey'])
            contractMod.self_undelegate(context, node_idx, abs(to_stake), already_scaled=True)
            continue



def assert_reward_received(party_id, epoch_seq, expected_amount=None):
    """
    Checks that the given party has received a reward for the given epoch through the data-node
    """
    logging.info(f"checking if {party_id} received a reward in epoch {epoch_seq}")
    rewards = apiMod.get_api_rewards(partyId=party_id)["rewards"]

    rewards_in_epoch = [r for r in rewards if int(r.get('epoch')) == epoch_seq and r["rewardType"] == "ACCOUNT_TYPE_GLOBAL_REWARD"]
    assert len(rewards_in_epoch) == 1, f"only expected one reward in epoch {epoch_seq} for {party_id}, got {len(rewards_in_epoch)}"
    
    reward = rewards_in_epoch[0].get('amount')
    if expected_amount is not None:
        assert int(reward) == int(expected_amount), f"expected reward of {expected_amount} got {reward}"
    
    return int(reward)
   
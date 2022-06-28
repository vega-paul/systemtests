import logging
import math
import random
import sys
import time
import pytest
import json
import grpc
from decimal import *
from settings import *
from modules.walletMod import walletsMod
from modules.utils import utils
from modules.smartContractsMod import contractMod
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules import grpc_stub_trd_data
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from modules.govMod.governMod import Genesis
from managers import layer
from modules.assetsMod import astsMod
from modules.bankingMod import bankingMod
from modules.vegacapsule.network import Network
from modules.vegacapsule import vega_commands

genesis = Genesis()
prep_data = layer.Prep_data()


@pytest.fixture(autouse=True, scope='module')
def validator_rewards_setup(context):
    # Reset network param to something reasonable - reward.staking.delegation.minimumValidatorStake
    old_value_min_validator_stake = apiMod.return_network_param("reward.staking.delegation.minimumValidatorStake")
    old_value_epoch_length = apiMod.return_network_param("validators.epoch.length")

    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake",
                           valChange="3000000000000000000")
    governMod.param_change(context=context, keyChange="validators.epoch.length",
                           valChange="30s")
    prep_data.stakeholders(context, force_new=True,
                           stakeholder_type=('rewards_trader', 2, governMod.token_threshold(type='NetworkParam')))
    # Deposit Vega tokens for the trader to be used for the rewards transfer
    deposit_vega_tokens = 1000
    token = contractMod.Token()
    contractMod.ERC20Bridge().erc20_deposits(context, token, context["rewards_trader"][0][0],
                                             contractMod.get_eth_accounts()[8],
                                             deposit_vega_tokens,
                                             True, True)
    context["param_changes"] = []
    yield
    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake",
                           valChange=old_value_min_validator_stake)
    utils.reset_epoch(context, epoch_len=old_value_epoch_length)
    context["param_changes"] = []
    
    contractMod.all_nodes_self_delegate(context, initial_only=True)


@pytest.mark.delegator_rewards
def test_epoch_main_loop(context):
    main_eth_account = contractMod.get_eth_accounts()[0]
    test_eth_account1 = contractMod.get_eth_accounts()[1]
    test_eth_account2 = contractMod.get_eth_accounts()[2]
    context['test_eth_account1'] = test_eth_account1
    context['test_eth_account2'] = test_eth_account2
    context['main_eth_account'] = main_eth_account
    token = contractMod.Token()
    validators_epoch_length = genesis.validators_epoch_length
    if validators_epoch_length != "1m":
        reset_epoch_length = True
        utils.reset_epoch(context, epoch_len='1m')
        validators_epoch_length = '1m'
    contractMod.setup_reward_pool(context, wait_for_balance=True)

    context['mismatches'] = 0
    rewards_eth_wallet = main_eth_account
    tokens = 100
    vega_pool = '0' * 64

    contractMod.ERC20Bridge().erc20_deposit_workflow(
        wallet_public_key=vega_pool,
        test_eth_account=rewards_eth_wallet,
        no_of_tokens_to_mint_override=token.erc20_token_formatter(fixed=tokens)
    )
    context["rewards_eth_wallet"] = rewards_eth_wallet

    # Flags to reset network params after tests
    reset_epoch_length = False
    reset_min_validator_stake = False
    reset_max_reward_payout_per_participant = False

    params = apiMod.GetNetworkParams()
    nps = params["networkParameters"]

    # Retrieve and store the network params required for rewards calculations
    delegator_share = genesis.reward_staking_delegation_delegatorShare
    delegator_share = float(delegator_share)
    validator_share = 1 - delegator_share
    payoutFraction = genesis.reward_staking_delegation_payoutFraction
    payoutFraction = Decimal(payoutFraction)

    # Set the network param reward.staking.delegation.minimumValidatorStake = 0
    # To ensure validator rewards are calculated and paid out
    validators_rewards_minimumValidatorStake = genesis.reward_staking_delegation_minimumValidatorStake
    if int(validators_rewards_minimumValidatorStake) > 0:
        reset_min_validator_stake = True
        governMod.param_change(context, "reward.staking.delegation.minimumValidatorStake", "0")

    max_reward_payout_per_participant = genesis.reward_staking_delegation_maxPayoutPerParticipant
    if int(max_reward_payout_per_participant) > 0:
        reset_max_reward_payout_per_participant = True
        governMod.param_change(context, "reward.staking.delegation.maxPayoutPerParticipant", "0")

    staked_tokens = contractMod.erc20_token_formatter(fixed=10)
    delegated_tokens = 1

    # setup stakeholder matrix

    stake_holders = []
    stake_holderskeys = {}
    for sh in range(2):
        start = time.time()
        logging.info("Setup stakeholder - start %s " % time.time())
        stake_holder, pub_wallet, test_eth_account1, no_tokens = contractMod.set_stake_holder(context, staked_tokens)
        pk = context["pubkeys"][stake_holder]
        logging.info(f"Setup stakeholder {pk} - {(time.time() - start)} %s secs")
        stake_holderskeys[stake_holder] = pk
        stake_holders.append(stake_holder)

    # Get Node details and store the number of validators
    node_details = apiMod.get_node_details()
    numVall = len(node_details)

    # Retrieve and store the network params for validator score calculation for rewards
    # Minimum number of Validators
    minVal = int(genesis.reward_staking_delegation_minValidators)
    # Competition Level
    compLevel = float(genesis.reward_staking_delegation_competitionLevel)
    # Optimal stake multiplier
    optimal_stake_multiplier = float(genesis.reward_staking_delegation_optimalStakeMultiplier)

    no_of_epochs = 3

    reward_balance = int(
        grpc_stub_trd_data().GlobalRewardPoolAccounts(trd.GlobalRewardPoolAccountsRequest()).accounts[0].balance)

    logging.info(f"TEST START Reward Pool {reward_balance}")

    for ep in range(no_of_epochs):
        # Get Node details and perform some delegations to validators
        node_details = apiMod.get_node_details()
        for n in node_details:
            n_id = n["id"]
            # Select a random stakeholder and perform delegation to node
            stake_holder = random.choice(stake_holders)
            user_delegated_tokens = contractMod.erc20_token_formatter(fixed=delegated_tokens)
            cur_epoch = int(grpc_stub_trd_data().GetEpoch(Empty()).epoch.seq)
            logging.debug(f"{stake_holder} Delegating in epoch {cur_epoch}")
            # submit delegation for party
            submit_delegation(context, user_delegated_tokens, n_id, stake_holder)

        # Pause until next epoch to ensure the delegations are successfully processed
        utils.pause_until_new_epoch()
        reward_balance = int(
            grpc_stub_trd_data().GlobalRewardPoolAccounts(trd.GlobalRewardPoolAccountsRequest()).accounts[0].balance)
        assert reward_balance > 0, f"Reward Balance is zero - unable to generate more reward payments"

        logging.info(f"NEW EPOCH START Reward Pool {reward_balance}")

        stakedTotal = {}
        stakedByOperator = {}
        stakedByDelegates = {}
        total_party_delegation = {}
        totalStake = 0
        node_details = apiMod.get_node_details()
        logging.info(f"Aggregate previous epoch delegations across all nodes...")
        for n in node_details:
            n_id = n["id"]
            for d in n["delegations"]:
                total_party_delegation.setdefault(n_id, {})[d["party"]] = d["amount"]
            stakedTotal[n_id] = int(n["stakedTotal"])
            stakedByOperator[n_id] = int(n["stakedByOperator"])
            stakedByDelegates[n_id] = int(n["stakedByDelegates"])
            totalStake += int(n["stakedTotal"])
        logging.debug("Obtained all delegation data from nodes")
        cur_epoch = int(grpc_stub_trd_data().GetEpoch(Empty()).epoch.seq)
        logging.debug(f"Delegation on node - cur_epoch now {cur_epoch}")

        if stakedTotal == {}:
            logging.info("Node details have no delegations - pausing for next epoch")
            # utils.pause_until_new_epoch()
            continue

        # iterate over nodes and aggregate rewards for parties
        node_delegator_per = {}
        validator_per = {}
        party_per = {}
        for n in node_details:
            n_id = n["id"]
            # Get Validator Scores - New Logic for rewards with penalty calcs
            validator_score, total_validator_score = get_validator_score(node_details, n_id, totalStake, minVal,
                                                                         numVall, compLevel, optimal_stake_multiplier)
            logging.info(f"Validator Score is {validator_score} and total validator score is {total_validator_score}")
            # Calculate Node and Delegator reward amounts based on new validator scores
            if total_validator_score != 0:
                node_reward_amount = (Decimal(reward_balance) * payoutFraction) * Decimal(validator_score) / Decimal(
                    total_validator_score)
            else:
                node_reward_amount = 0
            validator_reward_amount = Decimal(validator_share) * Decimal(node_reward_amount)
            delegators_reward_amount = Decimal(delegator_share) * Decimal(node_reward_amount)
            for d in n["delegations"]:
                c = d['epochSeq']
                p = d["party"]
                # New logic for calculating rewards percentage for delegators
                if stakedByOperator[n_id] >= int(validators_rewards_minimumValidatorStake):
                    per = (delegators_reward_amount * (
                            Decimal((total_party_delegation[n_id])[p]) / Decimal(stakedTotal[n_id]))) / (
                                  Decimal(reward_balance) * Decimal(payoutFraction) * 1) * 100
                else:
                    per = (delegators_reward_amount * (
                            Decimal((total_party_delegation[n_id])[p]) / Decimal(stakedByDelegates[n_id]))) / (
                                  Decimal(reward_balance) * Decimal(payoutFraction) * Decimal(delegator_share)) * 100

                if validator_score > 0:
                    if p not in party_per:
                        party_per[p] = per
                        node_delegator_per.setdefault(p, {})[c] = per
                    else:
                        party_per[p] += per
                        node_delegator_per.setdefault(p, {})[c] += per

            if stakedTotal[n_id] > 0:
                # New logic for calculating rewards percentage for validators
                validator_per[n_id] = validator_share * (validator_score / total_validator_score) * float(
                    (Decimal(stakedByDelegates[n_id]) + Decimal(stakedByOperator[n_id])) / Decimal(
                        stakedTotal[n_id])) * 100

                # # Get the validator node details from the node wallet
                # validator_pub_key, validator_node_id = contractMod.get_validator_details_from_nodewallet()
                # if n["pubKey"] == validator_pub_key:
                #     if validator_pub_key in party_per:
                #         party_per[validator_pub_key] += Decimal(validator_per[n_id])
                #         node_delegator_per.setdefault(validator_pub_key, {})[c] += Decimal(
                #             validator_per[n_id])

            else:
                validator_per[n_id] = 0

        if party_per == {}:
            logging.info(f'Sum of all Node stakedByDelegates is zero {party_per}')
            continue

        prev_epoch = int(grpc_stub_trd_data().GetEpoch(Empty()).epoch.seq)

        reward_balance = int(
            grpc_stub_trd_data().GlobalRewardPoolAccounts(trd.GlobalRewardPoolAccountsRequest()).accounts[0].balance)
        # old_rb = reward_balance
        logging.info(f"Reward Pool {reward_balance}")
        payout_reward = Decimal(reward_balance) * payoutFraction
        logging.info(f"Reward Pool Payout Fraction {payout_reward}")

        utils.pause_until_new_epoch()
        cur_epoch = int(grpc_stub_trd_data().GetEpoch(Empty()).epoch.seq)
        logging.info(f"Calculating rewards - cur_epoch now {cur_epoch}")

        # new epoch but calc rewards for previous

        total_rew = Decimal(0)
        total_parties_payment_for_epoch = Decimal(0)

        for party, epoch_percent in node_delegator_per.items():
            (node_epoch, node_percent), = epoch_percent.items()
            pper = f'{node_percent:.6f}'
            waiting_for_epoch = True
            while waiting_for_epoch:
                try:
                    logging.debug(f"API request GetRewardDetails {party}")
                    reward_req = trd.GetRewardsRequest(
                        party_id=party)
                    response = grpc_stub_trd_data().GetRewards(reward_req)
                except grpc.RpcError as rpc_error:
                    if rpc_error.code() == grpc.StatusCode.UNKNOWN:
                        logging.info(rpc_error.args[0].details)
                        time.sleep(1)
                        continue
                    else:
                        logging.info(f"grpc error reading GetRewardDetails {reward_req}")
                        return False
                rd = json.loads(MessageToJson(response, including_default_value_fields=True))["rewards"]

                logging.debug(f"Processing GetRewardDetailsResponse to find {node_epoch}")
                found_epoch_object = False
                for core_reward_details in rd:
                    if int(core_reward_details["epoch"]) == int(node_epoch):
                        found_epoch_object = True
                        logging.debug(
                            f"Found GetRewardDetailsResponse containing {party} reward details for {node_epoch}")
                        waiting_for_epoch = False
                        parties_payment_for_epoch = Decimal(
                            check_reward_Details(node_epoch, party, pper, core_reward_details, context))
                        total_parties_payment_for_epoch += parties_payment_for_epoch

                        logging.info(
                            f"***Core rewards calculated for Epoch {node_epoch} pk={party} val% {pper} Reward {parties_payment_for_epoch}")
                        break
                if not found_epoch_object:
                    logging.info(f"Cant find {int(node_epoch)} in GetRewardDetails response {rd}")

        # now we need to aggregate the node payments

        for n in node_details:
            n_id = n["id"]
            vper = f'{validator_per[n_id]:.6f}'
            v_rew = format((Decimal(payout_reward) * Decimal(vper)) / 100, '.0f')
            total_rew += Decimal(v_rew)
            logging.info(
                f"Node validator rewards calculated for Epoch {prev_epoch} pk={n_id} val% {vper} Reward {v_rew}")
            if stakedByOperator[n_id] == 0:
                total_parties_payment_for_epoch += Decimal(v_rew)

        if math.isclose(total_parties_payment_for_epoch, payout_reward, rel_tol=1e-5):
            logging.info(
                f"********* Total epoch payouts {total_parties_payment_for_epoch} are within tolerance of payout reward {payout_reward} *********")
        else:
            logging.info(
                f"********* Total epoch payouts {total_parties_payment_for_epoch} are NOT within tolerance of payout reward {payout_reward} *********")
            sys.exit(1)

        logging.info(f"Total mismatches {context['mismatches']}")

    # Reset network params to original values
    # TODO: To be revisited during refactor
    if reset_epoch_length == True:
        reset_network_param("validators.epoch.length", validators_epoch_length, context)

    if reset_min_validator_stake == True:
        reset_network_param("reward.staking.delegation.minimumValidatorStake", validators_rewards_minimumValidatorStake,
                            context)

    if reset_max_reward_payout_per_participant == True:
        reset_network_param("reward.staking.delegation.maxPayoutPerParticipant", max_reward_payout_per_participant,
                            context)


@pytest.mark.full
@pytest.mark.testrewards
@pytest.mark.skip(reason='https://github.com/vegaprotocol/data-node/issues/697')
def test_rewards_minimum_validator_stake(context):
    """
    Test to satisfy Acceptance Criteria - 0061-REWP-002
    """
    # Retrieve and store the network param - reward.staking.delegation.minimumValidatorStake
    min_validator_stake = int(apiMod.return_network_param("reward.staking.delegation.minimumValidatorStake"))

    # Set tokens to greater than the reward.staking.delegation.minimumValidatorStake param
    tokens_above_min_validator_stake = 3.45
    token = contractMod.Token()
    scaled_token = token.erc20_token_formatter(fixed=tokens_above_min_validator_stake)
    assert scaled_token > min_validator_stake

    # First get Node details
    node_details = apiMod.get_node_details()

    # Iterate through the node details and ensure same number of tokens are delegated to all nodes
    for n in node_details:
        # undelegate the self delegated
        n_staked_total = int(n["stakedByOperator"])
        node_idx = contractMod.get_node_idx_for_node(node_pubkey=n["pubKey"])
        if n_staked_total > 0:
            # Un delegate all the tokens from the node
            contractMod.self_undelegate(context, node_idx, n_staked_total, already_scaled=True)
        # Delegate pre-determined nuber of tokens to each node
        contractMod.self_delegate(context, node_idx, tokens_above_min_validator_stake)

    # Now that the delegations are done , wait for a fresh epoch
    # for the delegations to be updated
    utils.pause_until_new_epoch()

    # Now that we are in a fresh epoch , fund the global rewards account
    fund_global_reward_account(context=context, token_amount=120)

    # Wait for another epoch for the rewards payouts to happen
    epoch_seq = apiMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    vega_asset_id = contractMod.return_VEGA_asset_details()[1]

    # Check events to assert if validator rewards are paid out
    node_details = apiMod.get_node_details()
    # Iterate through the node details and ensure reward payouts are made
    for n in node_details:
        check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                         asset_id=vega_asset_id)

        # TODO: To be turned ON after data node defect is closed - https://github.com/vegaprotocol/data-node/issues/649
        # Data node not returning rewards / reward summaries
        # Also check via the data node api
        # reward_amount = Decimal(
        #     get_reward_amount_party_epoch(epoch_seq, n["pubKey"]))
        # logging.info(f"Retrieved rewards for party is {reward_amount}")
        # assert reward_amount > Decimal(
        #     0), f"Rewards generated {reward_amount} for validator when validator stake is less than minimumValidatorStake param"
        # logging.info(
        #     "NO rewards generated for validator when validator self delegation less than minimumValidatorStake param")

    # Now update the reward.staking.delegation.minimumValidatorStake param to be more than the available delegations

    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake",
                           valChange=str(min_validator_stake * 10))

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()

    # Top up the rewards pool
    fund_global_reward_account(context=context, token_amount=100)

    # Wait for a fresh epoch
    for i in range(0, 3):
        utils.pause_until_new_epoch()
        epoch_seq = apiMod.getEpochData().epoch.seq
        node_details = apiMod.get_node_details()
        # Iterate through the node details and ensure reward payouts are NOT made
        for n in node_details:
            check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                             epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                             asset_id=vega_asset_id, expected_events=0)

        # TODO: To be turned ON after data node defect is closed - https://github.com/vegaprotocol/data-node/issues/649
        # Data node not returning rewards / reward summaries
        # Also check via the data node api
        # reward_amount = Decimal(
        #     get_reward_amount_party_epoch(epoch_seq, n["pubKey"]))
        # logging.info(f"Retrieved rewards for party is {reward_amount}")
        # assert reward_amount <= Decimal(
        #     0), f"Rewards generated {reward_amount} for validator when validator stake is less than minimumValidatorStake param"
        # logging.info(
        #     "NO rewards generated for validator when validator self delegation less than minimumValidatorStake param")

    # Now undelegate all validator self delegations from the nodes , so that other tests are unaffected
    undelegate_all_validator_self_delegations(context=context, amount=str(scaled_token))


@pytest.mark.full
@pytest.mark.testrewards
@pytest.mark.skip(reason='https://github.com/vegaprotocol/data-node/issues/697')
def test_rewards_validator_delegation_share(context):
    """
    Test to satisfy Acceptance Criteria - 0061-REWP-003, 0061-REWP-004, 0061-REWP-005
    """
    # Retrieve and store the delegator share
    val_rewards_delegation_share = float(apiMod.return_network_param("reward.staking.delegation.delegatorShare"))

    # Delegate to nodes the same amounts
    tokens_above_min_validator_stake = 3.89
    token = contractMod.Token()
    scaled_token = token.erc20_token_formatter(fixed=tokens_above_min_validator_stake)

    # First get Node details
    node_details = apiMod.get_node_details()

    # Iterate through the node details and ensure same number of tokens are delegated to all nodes
    for n in node_details:
        n_staked_total = int(n["stakedByOperator"])
        node_idx = contractMod.get_node_idx_for_node(node_pubkey=n["pubKey"])
        if n_staked_total > 0:
            # Un delegate all the tokens from the node
            contractMod.self_undelegate(context, node_idx, n_staked_total, already_scaled=True)
        # Delegate pre-determined nuber of tokens to each node
        contractMod.self_delegate(context, node_idx, tokens_above_min_validator_stake)

    # Make sure there are delegations from users
    tokens_to_delegate = str(1500000000000000000)
    i = 0
    for n in node_details:
        contractMod.Delegate_Submission(context=context, node_id=n["id"], trader=context["rewards_trader"][i][0],
                                        amount=tokens_to_delegate)
        i += 1

    # Now that the delegations are done , wait for a fresh epoch
    # for the delegations to be updated
    utils.pause_until_new_epoch()

    # Now that we are in a fresh epoch , fund the global rewards account
    fund_global_reward_account(context=context, token_amount=12)

    # Wait for another epoch for the rewards payouts to happen
    epoch_seq = apiMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    vega_asset_id = contractMod.return_VEGA_asset_details()[1]

    # Check events to assert if validator rewards are paid out
    node_details = apiMod.get_node_details()
    # Iterate through the node details and ensure reward payouts are made
    for n in node_details:
        check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                         asset_id=vega_asset_id)
        check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                                         asset_id=vega_asset_id)

    # Iterate through the  traders and ensure reward payouts are made
    for i in range(0, 1):
        check_reward_payouts_from_events(event_type="Rewards",
                                         party_id=context["pubkeys"][context["rewards_trader"][i][0]],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                         asset_id=vega_asset_id)
        check_reward_payouts_from_events(event_type="Rewards",
                                         party_id=context["pubkeys"][context["rewards_trader"][i][0]],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                                         asset_id=vega_asset_id)

    # Now that both the validators and delegators are being paid the rewards , change the delegator share param to 0
    # Then only the validators will receive rewards and the delegators will NOT receive any rewards
    governMod.param_change(context=context, keyChange="reward.staking.delegation.delegatorShare",
                           valChange="0")

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()

    # Now that we are in a fresh epoch , fund the global rewards account
    fund_global_reward_account(context=context, token_amount=12)

    # Wait for a fresh epoch for the rewards to be paid out
    val_rewards_delegation_share = float(apiMod.return_network_param("reward.staking.delegation.delegatorShare"))
    logging.info(f"Delegator share is {val_rewards_delegation_share}")
    epoch_seq = apiMod.getEpochData().epoch.seq
    logging.info(f"Epoch seq of fund transfer is {epoch_seq}")
    utils.pause_until_new_epoch()

    # Iterate through the node details and ensure reward payouts are made
    for n in node_details:
        check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                         asset_id=vega_asset_id)
        check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                                         asset_id=vega_asset_id)

    # Iterate through the  traders and ensure NO reward payouts are made
    for i in range(0, 1):
        logging.info(f"Rewards Trader {i} is {context['pubkeys'][context['rewards_trader'][i][0]]}")
        check_reward_payouts_from_events(event_type="Rewards",
                                         party_id=context["pubkeys"][context["rewards_trader"][i][0]],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                         asset_id=vega_asset_id, expected_events=0)
        check_reward_payouts_from_events(event_type="Rewards",
                                         party_id=context["pubkeys"][context["rewards_trader"][i][0]],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                                         asset_id=vega_asset_id, expected_events=0)

    # Now change the delegator share param to 1
    # Then only the delegators will receive rewards and the validators will NOT receive any rewards
    # Question: is the validator still a delegator - if so will reward be paid ???

    governMod.param_change(context=context, keyChange="reward.staking.delegation.delegatorShare",
                           valChange="1")

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()

    # Now that we are in a fresh epoch , fund the global rewards account
    fund_global_reward_account(context=context, token_amount=12)

    # Wait for a fresh epoch for the rewards to be paid out
    epoch_seq = apiMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # Iterate through the node details and ensure reward payouts are made
    # Wait for Zohar's response and then update test
    for n in node_details:
        check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                         asset_id=vega_asset_id)
        check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                                         asset_id=vega_asset_id)

    # Iterate through the  traders and ensure reward payouts are made
    for i in range(0, 1):
        check_reward_payouts_from_events(event_type="Rewards",
                                         party_id=context["pubkeys"][context["rewards_trader"][i][0]],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                         asset_id=vega_asset_id)
        check_reward_payouts_from_events(event_type="Rewards",
                                         party_id=context["pubkeys"][context["rewards_trader"][i][0]],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                                         asset_id=vega_asset_id)

    # Now change the delegator share param to 0.5
    # Then both the delegators and validators will receive rewards
    governMod.param_change(context=context, keyChange="reward.staking.delegation.delegatorShare",
                           valChange="0.5")

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()

    # Now that we are in a fresh epoch , fund the global rewards account
    fund_global_reward_account(context=context, token_amount=12)

    # Wait for a fresh epoch for the rewards to be paid out
    epoch_seq = apiMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # Iterate through the node details and ensure reward payouts are made
    for n in node_details:
        check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                         asset_id=vega_asset_id)
        check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                                         asset_id=vega_asset_id)

    # Iterate through the  traders and ensure reward payouts are made
    for i in range(0, 1):
        check_reward_payouts_from_events(event_type="Rewards",
                                         party_id=context["pubkeys"][context["rewards_trader"][i][0]],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                         asset_id=vega_asset_id)
        check_reward_payouts_from_events(event_type="Rewards",
                                         party_id=context["pubkeys"][context["rewards_trader"][i][0]],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                                         asset_id=vega_asset_id)

    # Now undelegate all validator self delegations from the nodes , so that other tests are unaffected
    undelegate_all_validator_self_delegations(context=context, amount=str(scaled_token))

    # Also, undelegate all delegator delegations from the nodes, so that other tests are unaffected
    undelegate_all_delegator_delegations(context=context, amount=tokens_to_delegate)


@pytest.mark.network_infra
@pytest.mark.big_network
@pytest.mark.testrewards
def test_rewards_five_validator_tm_ersatz_pending(context, require_five_nodes):
    """
    Test to satisfy Acceptance Criteria - 0061-REWP-001
    Rewards payment when TM validator goes offline but the multi sig key NOT removed
    i.e. spare key on the multi sig contract
    """
    # Change network param
    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake",
                           valChange="0")

    # First get Node details
    node_details = apiMod.get_node_details()

    # Get the number of signers on the multisig contract
    node = Network.get_node(node_details[0]['pubKey'])
    submitter = node.get_ethereum_address()

    multisig = contractMod.MultiSigControlContract(node.get_ethereum_private_key(), submitter)
    multisig_valid_signers = multisig.get_valid_signer_count()

    # Wait for an epoch for the delegations to be processed
    utils.pause_until_new_epoch()

    # All nodes have equal delegations, now fund the reward pool
    vega_asset_id = contractMod.return_VEGA_asset_details()[1]
    fund_global_reward_account(context=context, token_amount=12)

    # Wait for a fresh epoch for the rewards to be paid out
    epoch_seq = apiMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # Iterate through the node details and ensure reward payouts are made
    for n in node_details:
        check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                         asset_id=vega_asset_id)
        check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                                         asset_id=vega_asset_id)

    # Now that all nodes get reward payments, change network param so that
    # one of the nodes is demoted and there is a spare key on the multisig contract
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number",
                           valChange="4")

    utils.pause_until_new_epoch(no_epochs=1)
    utils.wait_for_node_types(n_tendermint=4, n_ersatz=1, n_pending=0)

    # Once again get the number of signers after the node has been removed
    new_multisig_valid_signers = multisig.get_valid_signer_count()

    # Now there is definitely a spare key on the multisig contract
    logging.info(
        f"Valid signers on multisig contract is {new_multisig_valid_signers},network.validators.tendermint.number is 4")

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()

    # Top up the rewards account
    fund_global_reward_account(context=context, token_amount=12)

    # Identify the ersatz validator
    node_details = apiMod.get_node_details()
    for n in node_details:
        if n['rankingScore']['status'] == 'VALIDATOR_NODE_STATUS_ERSATZ':
            logging.info("Found the ersatz validator")
            ersatz_validator_pub_key = n["pubKey"]
            ersatz_validator_node_id = n["id"]

    # Wait for a fresh epoch
    epoch_seq = apiMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # Ensure the ersatz validator gets reward payments
    check_reward_payouts_from_events(event_type="Rewards", party_id=ersatz_validator_pub_key,
                                     epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                     asset_id=vega_asset_id)
    check_reward_payouts_from_events(event_type="Rewards", party_id=ersatz_validator_pub_key,
                                     epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                                     asset_id=vega_asset_id)

    # Iterate through the node details and ensure NO reward payouts are made for the TM validators
    for n in node_details:
        if n["pubKey"] != ersatz_validator_pub_key:
            check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                             epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                             asset_id=vega_asset_id, expected_events=0)
            check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                             epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                                             asset_id=vega_asset_id, expected_events=0)

    governMod.param_change(context=context, keyChange="network.validators.tendermint.number",
                           valChange="5")


@pytest.mark.network_infra
@pytest.mark.big_network
@pytest.mark.testrewards
def test_rewards_five_validator_no_multisig_for_ersatz(context, require_five_nodes):
    """
    Test to satisfy Acceptance Criteria - 0061-REWP-006
    Reward payments when multisig contract NOT updated after a validator set change
    """
    # Change network param
    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake",
                           valChange="0")

    # Delegate to nodes the same amounts
    tokens_above_min_validator_stake = 3.89
    token = contractMod.Token()
    scaled_token = token.erc20_token_formatter(fixed=tokens_above_min_validator_stake)

    # First get Node details
    node_details = apiMod.get_node_details()

    # Iterate through the node details and ensure same number of tokens are delegated to all nodes
    for n in node_details:
        n_staked_total = int(n["stakedByOperator"])
        node_idx = contractMod.get_node_idx_for_node(node_pubkey=n["pubKey"])
        if n_staked_total > 0:
            # Un delegate all the tokens from the node
            contractMod.self_undelegate(context, node_idx, n_staked_total, already_scaled=True)
        # Delegate pre-determined nuber of tokens to each node
        contractMod.self_delegate(context, node_idx, tokens_above_min_validator_stake)

    # Get the number of signers on the multisig contract
    node = Network.get_node(node_details[0]['pubKey'])
    submitter = node.get_ethereum_address()

    multisig = contractMod.MultiSigControlContract(node.get_ethereum_private_key(), submitter)
    multisig_valid_signers = multisig.get_valid_signer_count()

    # Wait for an epoch for the delegations to be processed
    utils.pause_until_new_epoch()

    # All nodes have equal delegations, now fund the reward pool
    vega_asset_id = contractMod.return_VEGA_asset_details()[1]
    fund_global_reward_account(context=context, token_amount=12)

    # Wait for a fresh epoch for the rewards to be paid out
    epoch_seq = apiMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # Iterate through the node details and ensure reward payouts are made
    for n in node_details:
        check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                         asset_id=vega_asset_id)
        check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                                         asset_id=vega_asset_id)

    # Now that all nodes get reward payments, change network param to 4
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number",
                           valChange="4")
    # governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners",
    #                        valChange="4")

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()

    # Wait for the nodes to be updated
    utils.wait_for_node_types(n_tendermint=4, n_ersatz=1, n_pending=0)

    # Now, there will be 3 TM , 1 ersatz and 1 pending validator
    # Identify the ersatz validator and remove their multisig key
    node_details = apiMod.get_node_details()

    for n in node_details:
        if n['rankingScore']['status'] == 'VALIDATOR_NODE_STATUS_ERSATZ':
            logging.info("Found the ersatz validator")
            ersatz_validator_pub_key = n["pubKey"]
            ersatz_validator_node_id = n["id"]
            remove_node_from_multisig_contract(ersatz_validator_pub_key)

    # Once again get the number of signers after the node has been removed
    new_multisig_valid_signers = multisig.get_valid_signer_count()
    assert multisig_valid_signers > new_multisig_valid_signers

    # Now undelegate from one of the TM validators , so that they are pushed down and the ersatz validator is promoted
    node_details = apiMod.get_node_details()
    for n in node_details:
        if n['rankingScore']['status'] == 'VALIDATOR_NODE_STATUS_TENDERMINT':
            validator_to_be_demoted_pk = n["pubKey"]
            validator_to_be_demoted_node_id = n["id"]
            n_staked_total = int(n["stakedByOperator"])
            node_idx = contractMod.get_node_idx_for_node(node_pubkey=n["pubKey"])
            if n_staked_total > 0:
                # Un delegate some the tokens from the node
                contractMod.self_undelegate(context, node_idx, int(n_staked_total - 3000000000000000000),
                                            already_scaled=True)
                break

    # Wait for an epoch for the undelegation to be applied
    utils.pause_until_new_epoch(no_epochs=2)

    # Check if the validator status have changed
    # First check if the ersatz validator has been upgraded to TM
    node_details = apiMod.get_node_details(node=ersatz_validator_node_id)
    assert node_details['rankingScore']['status'] == "VALIDATOR_NODE_STATUS_TENDERMINT"

    # Next check if the ersatz validator has been upgraded to TM
    node_details = apiMod.get_node_details(node=validator_to_be_demoted_node_id)
    assert node_details['rankingScore']['status'] == "VALIDATOR_NODE_STATUS_ERSATZ"

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()

    # Top up the rewards account
    fund_global_reward_account(context=context, token_amount=12)

    # Wait for a fresh epoch
    epoch_seq = apiMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # Ensure reward payouts are made for the demoted node i.e. the new ersatz validator
    check_reward_payouts_from_events(event_type="Rewards", party_id=validator_to_be_demoted_pk,
                                     epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                     asset_id=vega_asset_id)
    check_reward_payouts_from_events(event_type="Rewards", party_id=validator_to_be_demoted_pk,
                                     epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                                     asset_id=vega_asset_id)

    # Iterate through the node details and ensure reward payouts are made for all validators except
    # for the promoted ersatz validator who does not have the mutlisig key
    node_details = apiMod.get_node_details()
    for n in node_details:
        if n["pubKey"] != validator_to_be_demoted_pk:
            check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                             epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                             asset_id=vega_asset_id, expected_events=0)
            check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                             epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                                             asset_id=vega_asset_id, expected_events=0)

    governMod.param_change(context=context, keyChange="network.validators.tendermint.number",
                           valChange="5")


@pytest.mark.network_infra
@pytest.mark.big_network
@pytest.mark.testrewards
def test_validator_score_competition_level(context, require_five_nodes):
    """
    Test to satisfy Acceptance Criteria
    0061-REWP-008 - Change of network parameter reward.staking.delegation.competitionLevel
    will change the level of competition of the validators
    0061-REWP-009 - Change of network parameter reward.staking.delegation.minimumValidatorStake
    will change minimum amount required for own stake a validator has.
    """
    # Change network param
    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake",
                           valChange="8000000000000000000")

    utils.pause_until_new_epoch(no_epochs=2)
    epoch_seq = apiMod.getEpochData().epoch.seq
    epoch_details = apiMod.getEpochData(id=epoch_seq-1, return_json=True)

    for validator in epoch_details["epoch"]["validators"]:
        assert float(validator["rewardScore"]["validatorScore"]) == 0

    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake",
                           valChange="0")

    utils.pause_until_new_epoch(no_epochs=2)
    epoch_seq = apiMod.getEpochData().epoch.seq

    epoch_details = apiMod.getEpochData(id=epoch_seq - 1, return_json=True)

    for validator in epoch_details["epoch"]["validators"]:
        assert float(validator["rewardScore"]["validatorScore"]) > 0

    node_details = apiMod.get_node_details()

    total_staked = 0
    number_of_nodes = 0
    for n in node_details:
        n_id = n["id"]
        n_pub_key = n["pubKey"]
        n_staked_total = n["stakedTotal"]
        total_staked += int(n["stakedTotal"])
        number_of_nodes += 1

    # Retrieve the network params to calculate the validator score
    min_number_of_validators = int(apiMod.return_network_param("reward.staking.delegation.minValidators"))
    competition_level = float(apiMod.return_network_param("reward.staking.delegation.competitionLevel"))
    optimal_stake_multiplier = float(apiMod.return_network_param("reward.staking.delegation.optimalStakeMultiplier"))

    epoch_seq = apiMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    n_linear_score, n_total_val_score = get_validator_score(node_details=node_details, node_id=n_id,
                                                            totalStake=total_staked,
                                                            minVal=min_number_of_validators, numVall=number_of_nodes,
                                                            compLevel=competition_level,
                                                            optimal_stake_multiplier=optimal_stake_multiplier)

    logging.info(f"raw val score calculated is {n_linear_score}")

    # Assert the value against the values from the api
    epoch_details = apiMod.getEpochData(id=epoch_seq, return_json=True)
    for validator in epoch_details["epoch"]["validators"]:
        if validator["id"] == n_id:
            assert math.isclose(float(n_linear_score), float(validator["rewardScore"]["rawValidatorScore"]))

    # Amend the competition level network param
    governMod.param_change(context=context, keyChange="reward.staking.delegation.competitionLevel",
                           valChange="3.1")
    competition_level = float(apiMod.return_network_param("reward.staking.delegation.competitionLevel"))

    utils.pause_until_new_epoch()
    n_linear_score, n_total_val_score = get_validator_score(node_details=node_details, node_id=n_id,
                                                            totalStake=total_staked,
                                                            minVal=min_number_of_validators, numVall=number_of_nodes,
                                                            compLevel=competition_level,
                                                            optimal_stake_multiplier=optimal_stake_multiplier)

    logging.info(f"raw val score calculated after comp level param change is {n_linear_score}")
    epoch_details = apiMod.getEpochData(id=epoch_seq, return_json=True)
    for validator in epoch_details["epoch"]["validators"]:
        if validator["id"] == n_id:
            assert math.isclose(float(n_linear_score), float(validator["rewardScore"]["rawValidatorScore"]))

@pytest.mark.skip(reason='https://github.com/vegaprotocol/data-node/issues/697')
@pytest.mark.testrewards
def test_no_cap_delegation_amount(context,
                                  ):
    """
    No max cap on delegation amount is applied
    Delegators and validators are free to delegate any number of tokens
    Refer to Ticket for details - https://github.com/vegaprotocol/vega/pull/4391
    """
    reset_epoch_length = False

    # Get the Network Params, check and update them as appropriate
    params = apiMod.GetNetworkParams()
    nps = params["networkParameters"]

    validators_epoch_length = \
        [x["value"] for x in nps if
         x["key"] == "validators.epoch.length"][0]
    if validators_epoch_length != "1m":
        reset_epoch_length = True
        utils.reset_epoch(context, '1m')

    # Set up the config for the Web 3 instances to mint, stake and delegate tokens
    main_eth_account = contractMod.get_eth_accounts()[0]
    test_eth_account1 = contractMod.get_eth_accounts()[1]
    test_eth_account2 = contractMod.get_eth_accounts()[2]
    context['test_eth_account1'] = test_eth_account1
    context['test_eth_account2'] = test_eth_account2
    context['main_eth_account'] = main_eth_account
    token = contractMod.Token()

    # Set up the stakeholders to delegate tokens to the nodes
    stake_holders = []
    stake_holderskeys = {}
    staked_tokens = token.erc20_token_formatter(fixed=1000000)
    for sh in range(2):
        start = time.time()
        logging.info("Setup stakeholder - start %s " % time.time())
        stake_holder, pub_wallet, test_eth_account1, no_tokens = contractMod.set_stake_holder(context, staked_tokens,
                                                                                              already_scaled=True)
        pk = context["pubkeys"][stake_holder]
        logging.info(f"Setup stakeholder {pk} - {(time.time() - start)} %s secs")
        stake_holderskeys[stake_holder] = pk
        stake_holders.append(stake_holder)

    # Get node details and store the total stake
    before_stakedByDelegates = {}
    after_stakedByDelegates = {}
    node_details = apiMod.get_node_details()
    n = node_details[0]
    n_id = n["id"]
    before_stakedByDelegates = int(n["stakedByDelegates"])

    # Delegate large number of tokens - 1M to a node - No cap should be applied and the delegation should be successful

    staked_total_node1 = before_stakedByDelegates
    delegated_tokens_large = 1000000
    user_delegated_tokens = token.erc20_token_formatter(fixed=delegated_tokens_large)
    cur_epoch = int(grpc_stub_trd_data().GetEpoch(Empty
                                                  ()).epoch.seq)
    logging.info(f"{stake_holders[0]} Delegating {user_delegated_tokens} tokens in epoch {cur_epoch}")
    # submit delegation for party
    submit_delegation(context, user_delegated_tokens, n_id, stake_holders[0])

    utils.pause_until_new_epoch()

    node_details = apiMod.get_node_details()
    n = node_details[0]
    after_stakedByDelegates = int(n["stakedByDelegates"])

    logging.info(
        f"Node [n_id] total stake before large delegation {staked_total_node1}, after delegating {user_delegated_tokens} tokens total now {after_stakedByDelegates}")
    # assert before_stakedByDelegates + user_delegated_tokens == after_stakedByDelegates, "Large value delegation unsuccessful"

    # now self delegate super large amount

    before_stakedByOperator = int(n["stakedByOperator"])
    after_stakedByOperator = {}
    operator_delegated_tokens = 1000000

    # operator self delegates
    contractMod.self_delegate(context, n_id, operator_delegated_tokens)
    utils.pause_until_new_epoch()

    node_details = apiMod.get_node_details()
    n = node_details[0]
    after_stakedByOperator = int(n["stakedByOperator"])

    logging.info(
        f"Node total stake before large self delegation {before_stakedByOperator}, after delegating {user_delegated_tokens} tokens total now {after_stakedByOperator}")
    # assert before_stakedByOperator + operator_delegated_tokens == after_stakedByOperator, "Large value self delegation unsuccessful"


    # Reset network params to original values
    # TODO: To be revisited during refactor
    if reset_epoch_length == True:
        reset_network_param("validators.epoch.length", validators_epoch_length, context)


@pytest.mark.skip(reason='https://github.com/vegaprotocol/data-node/issues/697')
@pytest.mark.testrewards
def test_validator_self_staking_delegation(context,
                                           ):
    """
    Validator Self staking and delegation
    """
    reset_epoch_length = False
    # Get the Network Params, check and update them as appropriate
    params = apiMod.GetNetworkParams()
    nps = params["networkParameters"]

    validators_epoch_length = \
        [x["value"] for x in nps if
         x["key"] == "validators.epoch.length"][0]
    if validators_epoch_length != "1m":
        utils.reset_epoch(context, '1m')

    # Set up the config for the Web 3 instances to mint, stake and delegate tokens
    main_eth_account = contractMod.get_eth_accounts()[0]
    test_eth_account1 = contractMod.get_eth_accounts()[1]
    test_eth_account2 = contractMod.get_eth_accounts()[2]
    context['test_eth_account1'] = test_eth_account1
    context['test_eth_account2'] = test_eth_account2
    context['main_eth_account'] = main_eth_account
    token = contractMod.Token()

    # Get the validator node details from the node wallet
    validator_pub_key, validator_node_id = contractMod.get_validator_details_from_nodewallet()

    # Get and store Validator delegation to check against later
    staked_by_validator = 0

    node_details = apiMod.get_node_details()
    for n in node_details:
        n_id = n["id"]
        if n_id == validator_node_id:
            staked_by_validator = int(n["stakedByOperator"])

    logging.info(f"Self stake by validator is {staked_by_validator}")

    # Set up the stakeholders to delegate tokens to the node
    stake_holders = []
    stake_holderskeys = {}
    staked_tokens = token.erc20_token_formatter(fixed=100)
    for sh in range(2):
        start = time.time()
        logging.info("Setup stakeholder - start %s " % time.time())
        stake_holder, pub_wallet, test_eth_account1, no_tokens = contractMod.set_stake_holder(context,
                                                                                              staked_tokens,
                                                                                              pub_wallet=validator_pub_key,
                                                                                              stake_holder=
                                                                                              VALIDATOR_CONSTANTS[
                                                                                                  "validator_node0_wallet"])
        stake_holder = VALIDATOR_CONSTANTS["validator_node0_wallet"]
        pk = validator_pub_key
        context["pubkeys"][stake_holder] = pk
        logging.info(f"Setup stakeholder {pk} - {(time.time() - start)} %s secs")
        stake_holderskeys[stake_holder] = pk
        stake_holders.append(stake_holder)
        user_delegated_tokens = token.erc20_token_formatter(fixed=1)
        submit_delegation(context, user_delegated_tokens, validator_node_id,
                          stake_holders[0])

    # Pause for an epoch to ensure the delegations are processed
    utils.pause_until_new_epoch()

    # Get node details and once again store the validator self stake
    staked_by_validator_after_delegation = 0

    node_details = apiMod.get_node_details()
    for n in node_details:
        n_id = n["id"]
        if n_id == validator_node_id:
            staked_by_validator_after_delegation = int(n["stakedByOperator"])
            staked_by_validator_after_delegation += int(n["pendingStake"])
            break

    logging.info(
        f"Total staked by validator {n_id} before is {staked_by_validator} and after is {staked_by_validator_after_delegation}")
    assert staked_by_validator_after_delegation > staked_by_validator, f"Self delegation to node {n_id} unsuccessful"

    # Reset network params to original values
    # TODO: To be revisited during refactor
    if reset_epoch_length == True:
        reset_network_param("validators.epoch.length", validators_epoch_length, context)


def get_normalised_score(node_details, node_id, totalStake, minVal, numVall, compLevel):
    valScore = {}
    totalValScore = 0
    for n in node_details:
        n_id = n["id"]
        if int(n["stakedTotal"]) == 0:
            valScore[n_id] = 0
        else:
            valScore[n_id] = min(int(n["stakedTotal"]) / totalStake, 1 / max(minVal, numVall / compLevel))
        totalValScore += valScore[n_id]

    if totalValScore != 0:
        normalisedScore = valScore[node_id] / totalValScore
    else:
        normalisedScore = 1.0
    logging.info(f"normalisedScore is {normalisedScore}")
    return normalisedScore


def get_validator_score(node_details, node_id, totalStake, minVal, numVall, compLevel, optimal_stake_multiplier):
    """
    New Logic for calculate validator score
    Refer Specs for more details - https://github.com/vegaprotocol/specs-internal/blob/master/protocol/0061-simple-POS-rewards-SweetWater.md
    """
    valScore = {}
    totalValScore = 0
    linearScore = 0
    for n in node_details:
        n_id = n["id"]
        if int(n["stakedTotal"]) == 0:
            valScore[n_id] = 0
        else:
            a = max(minVal, (numVall / compLevel))
            logging.debug(f"Value of a is {a}")
            optStake = totalStake / a
            penaltyFlatAmt = max(0.0, int(n["stakedTotal"]) - optStake)
            penaltyDownAmt = max(0.0, int(n["stakedTotal"]) - optimal_stake_multiplier * optStake)
            valScore[n_id] = (int(n["stakedTotal"]) - penaltyFlatAmt - penaltyDownAmt) / totalStake
            valScore[n_id] = min(1.0, max(0.0, valScore[n_id]))
            if n_id == node_id:
                linearScore = valScore[n_id]
        totalValScore += valScore[n_id]

    logging.info(f"Linear Score is {linearScore}")
    logging.info(f"Total validator Score is {totalValScore}")
    return linearScore, totalValScore


def get_reward_amount_party_epoch(epoch, party):
    node_details = apiMod.get_node_details()
    for n in node_details:
        waiting_for_epoch = True
        party_pubKey = n["pubKey"]
        if party_pubKey == party:
            while waiting_for_epoch:
                try:
                    logging.debug(f"API request GetRewardDetails {party}")
                    reward_req = trd.GetRewardsRequest(party_id=party)
                    response = grpc_stub_trd_data().GetRewards(reward_req)
                except grpc.RpcError as rpc_error:
                    if rpc_error.code() == grpc.StatusCode.UNKNOWN:
                        logging.info(rpc_error.args[0].details)
                        time.sleep(1)
                        continue
                    else:
                        logging.info(f"grpc error reading GetRewardDetails {reward_req}")
                        return False
                rd = json.loads(MessageToJson(response, including_default_value_fields=True))["rewards"]

                logging.debug(f"Processing GetRewardDetailsResponse to find {epoch}")
                found_epoch_object = False
                for core_reward_details in rd:
                    if int(core_reward_details["epoch"]) == int(epoch):
                        found_epoch_object = True
                        logging.debug(
                            f"Found GetRewardDetailsResponse containing {party} reward details for {epoch}")
                        waiting_for_epoch = False
                        reward_amount = int(core_reward_details["amount"])
                        logging.info(
                            f"***Core rewards for Epoch {epoch} pk={party} amount {reward_amount} ")
                        return reward_amount
                        break
                if not found_epoch_object:
                    logging.info(f"Cant find {int(epoch)} in GetRewardDetails response {rd}")
                    return -1


def check_reward_Details(node_epoch, party, percent,
                         core_reward_details,
                         context):
    amount = Decimal(core_reward_details["amount"])
    logging.debug(f"Processing reward payment {amount}")
    # we found epoch reward payment for party - check percentage reward payment
    core_reward_per = core_reward_details["percentageOfTotal"]

    logging.info(
        f"***Test rewards calculated for Epoch {node_epoch} pk={party} val% {percent} Reward {amount}")
    logging.info(
        f"***Core rewards retrieved  for Epoch {node_epoch} pk={party} val% {core_reward_per} Reward {amount}")

    if round(float(core_reward_per), 2) != round(float(percent), 2):
        logging.info('MISMATCH')
        context['mismatches'] += 1
        # sys.exit(1)
    return amount


def submit_delegation(
        context,
        delegated_tokens,
        node_id,
        stake_holder
):


    resp = contractMod.Delegate_Submission(context, node_id, stake_holder,
                                           str(delegated_tokens).encode('utf-8'))
    if "errors" in resp:
        return False
    pk = context["pubkeys"][stake_holder]
    logging.info(f"{pk} Delegated {delegated_tokens} to node {node_id}")
    return


def reset_network_param(network_param_name,
                        network_param_value,
                        context):
    governMod.param_change(context, network_param_name, network_param_value)


def fund_global_reward_account(context, token_amount=None):
    # Fund the global rewards account
    vega_asset_id = contractMod.return_VEGA_asset_details()[1]
    transfer_from_account = context["rewards_trader"][0][0]
    transfer_to_account = contractMod.return_VEGA_asset_details()[1]
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=token_amount)

    # All set - perform the transfer
    transfers = bankingMod.Transfers(context=context,
                                     transfer_from_account=transfer_from_account,
                                     transfer_to_account=transfer_to_account,
                                     transfer_asset=vega_asset_id,
                                     transfer_to_account_type="Reward",
                                     transfer_amount=str(transfer_amount))

    transfers.transfer_oneoff()

    # Check for Balances after Transfer
    i = 0
    while i < 20:
        balance = apiMod.get_api_asset_reward_pool(asset=vega_asset_id)
        if balance >= transfer_amount:
            break
        time.sleep(0.2)
        i += 1
    assert abs(
        balance - transfer_amount) < 5, f"Balance mismatch in transfer to account - expected {transfer_amount} found {balance}"


def check_reward_payouts_from_events(event_type=None, max_wait=5, party_id=None, epoch_seq=None,
                                     reward_type=None, market_id=None, amount=None,
                                     asset_id=None, percentage_reward=None, expected_events=None):
    search_list = [
        f'"party":"{party_id}',
        f'"epochSeq":"{str(epoch_seq)}',
        f'"asset":"{asset_id}',
        f'"rewardType":"{reward_type}',
    ]

    reward_payouts = utils.scan_events(busEventTypeDict.get(event_type)["Name"],
                                       tmout=time.time() + max_wait,
                                       search_list=search_list
                                       )

    # Assert the data
    if expected_events == 0:
        assert reward_payouts == [], f"Expected no events BUT received {reward_payouts}"
    else:
        assert len(reward_payouts) > 0, f"Expected at least 1 event BUT received NONE {reward_payouts}"
        for reward_payout in reward_payouts:
            logging.info(f"Reward Payout is {reward_payout}")
            reward_payout = json.loads(reward_payout)
            assert reward_payout["rewardPayout"]["party"] == party_id
            assert reward_payout["rewardPayout"]["asset"] == asset_id
            assert reward_payout["rewardPayout"]["epochSeq"] == str(epoch_seq)
            assert reward_payout["rewardPayout"]["rewardType"] == reward_type
            if amount is not None:
                assert reward_payout["rewardPayout"]["amount"] == str(amount)
            if percentage_reward is not None:
                assert reward_payout["rewardPayout"]["percentOfTotalReward"] == str(percentage_reward)


def undelegate_all_validator_self_delegations(context=None, amount=None):
    node_details = apiMod.get_node_details()

    # Iterate through the node details and undelegate
    for n in node_details:
        n_staked_by_operator = int(n["stakedByOperator"])
        node_idx = contractMod.get_node_idx_for_node(node_pubkey=n["pubKey"])
        if n_staked_by_operator > 0:
            # Un delegate all the tokens from the node
            contractMod.self_undelegate(context, node_idx, amount, already_scaled=True)


def undelegate_all_delegator_delegations(context=None, amount=None):
    node_details = apiMod.get_node_details()
    i = 0
    for n in node_details:
        n_staked_by_delegator = int(n["stakedByDelegates"])
        contractMod.undelegate_Submission(context=context, node_id=n["id"], trader=context["rewards_trader"][i][0],
                                          amount=amount)
        i += 1


def remove_node_from_multisig_contract(node_pubkey=None):
    nodes = apiMod.get_node_details()

    node = Network.get_node(nodes[0]['pubKey'])
    submitter = node.get_ethereum_address()

    multisig = contractMod.MultiSigControlContract(node.get_ethereum_private_key(), submitter)
    initial_no_valid_signers = multisig.get_valid_signer_count()

    network_nodes = Network.list_nodes(mode='validator')

    for n in network_nodes:

        if n.get_vega_pub_key() == node_pubkey:

            signer_to_add = n.get_ethereum_address()
            signature_bundle = '0x'
            logging.info(f"Building signature bundle from validators")
            nonce = contractMod.make_nonce()
            for nn in network_nodes:
                private_key = nn.get_ethereum_private_key()[2:]  # remove 0x
                signature = vega_commands.vega_bridge_erc20_remove_signer(
                    nn.get_vega_home(), signer_to_add, submitter, str(nonce), private_key
                )
                signature_bundle += signature[2:].strip('\n')
            multisig.remove_signer(signer_to_add, nonce, signature_bundle)

    new_no_valid_signers = multisig.get_valid_signer_count()
    logging.info(f"Old signer count {initial_no_valid_signers} new signer count {new_no_valid_signers}")

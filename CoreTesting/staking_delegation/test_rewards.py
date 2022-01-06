import math
import random
import sys
import time
import logging
from google.protobuf.empty_pb2 import Empty
from definitions import ROOT_DIR
from CoreTesting.modules.apiMod.apiMod import *
from decimal import *
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from settings import ROOT_DIR, BASE_URL, VALIDATOR_CONSTANTS
from CoreTesting.modules.walletMod import walletsMod as Wallet

LOGGER = logging.getLogger(__name__)


@pytest.mark.testrewards
@pytest.mark.asyncio
async def test_epoch_main_loop(fix_web3_instance,
                               context,
                               pause_until_new_epoch,
                               getEpochData,
                               UpdateNetworkParam,
                               CheckNetworkParam,
                               get_node_details,
                               grpc_stub_trd_data,
                               submit_delegation,
                               wallet_create_auth,
                               balanceOfToken,
                               transferToken,
                               fix_all_eth_accounts,
                               ERC20Deposit,
                               random_token_amount,
                               get_api_asset_reward_pool,
                               set_stake_holder,
                               stakingBridgeBalance,
                               GetNetworkParams):
    web3_instances = {
        'token': fix_web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
        'bridge': fix_web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
    }
    context['web3_instances'] = web3_instances
    main_eth_account = fix_all_eth_accounts[0]
    test_eth_account1 = fix_all_eth_accounts[1]
    test_eth_account2 = fix_all_eth_accounts[2]
    context['test_eth_account1'] = test_eth_account1
    context['test_eth_account2'] = test_eth_account2
    context['main_eth_account'] = main_eth_account
    token_instance = context['web3_instances']['token'][0]

    context['mismatches'] = 0
    rewards_eth_wallet = main_eth_account
    tokens = 100
    vega_pool = '0' * 64
    deposit_logs = await ERC20Deposit(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=vega_pool,
        test_eth_account=rewards_eth_wallet,
        main_eth_account=context['main_eth_account'],
        no_of_tokens_to_mint_override=random_token_amount(token_instance, fixed=tokens)
    )
    context["rewards_eth_wallet"] = rewards_eth_wallet

    # Flags to reset network params after tests
    reset_epoch_length = False
    reset_min_validator_stake = False
    reset_max_reward_payout_per_participant = False

    params = GetNetworkParams()
    nps = params["networkParameters"]

    # Retrieve and store the network params required for rewards calculations
    delegator_share = \
        [x["value"] for x in nps if
         x["key"] == "reward.staking.delegation.delegatorShare"][0]
    delegator_share = float(delegator_share)
    validator_share = 1 - delegator_share

    payoutFraction = \
        [x["value"] for x in nps if
         x["key"] == "reward.staking.delegation.payoutFraction"][0]
    payoutFraction = Decimal(payoutFraction)

    validators_epoch_length = \
        [x["value"] for x in nps if
         x["key"] == "validators.epoch.length"][0]
    if validators_epoch_length != "1m":
        reset_epoch_length = True
        await UpdateNetworkParam(
            proposer=context["stake_holders"][0],
            voter=context["stake_holders"][1],
            keyChange="validators.epoch.length",
            valChange="1m",
        )
        CheckNetworkParam('validators.epoch.length', '1m')

    # Set the network param reward.staking.delegation.minimumValidatorStake = 0
    # To ensure validator rewards are calculated and paid out
    validators_rewards_minimumValidatorStake = \
        [x["value"] for x in nps if
         x["key"] == "reward.staking.delegation.minimumValidatorStake"][0]
    if int(validators_rewards_minimumValidatorStake) > 0:
        reset_min_validator_stake = True
        await UpdateNetworkParam(
            proposer=context["stake_holders"][0],
            voter=context["stake_holders"][1],
            keyChange="reward.staking.delegation.minimumValidatorStake",
            valChange="0",
        )
        CheckNetworkParam('reward.staking.delegation.minimumValidatorStake', '0')

    max_reward_payout_per_participant = \
        [x["value"] for x in nps if
         x["key"] == "reward.staking.delegation.maxPayoutPerParticipant"][0]
    if int(max_reward_payout_per_participant) > 0:
        reset_max_reward_payout_per_participant = True
        await UpdateNetworkParam(
            proposer=context["stake_holders"][0],
            voter=context["stake_holders"][1],
            keyChange="reward.staking.delegation.maxPayoutPerParticipant",
            valChange="0",
        )
        CheckNetworkParam('reward.staking.delegation.maxPayoutPerParticipant', '0')

    spam_protection_proposal_min_tokens = \
        [x["value"] for x in nps if
         x["key"] == "spam.protection.proposal.min.tokens"][0]
    context["spam_protection_proposal_min_tokens"] = spam_protection_proposal_min_tokens

    staked_tokens = random_token_amount(web3_instances["token"][0], fixed=10)
    delegated_tokens = 1

    # setup stakeholder matrix

    stake_holders = []
    stake_holderskeys = {}
    for sh in range(2):
        start = time.time()
        LOGGER.info("Setup stakeholder - start %s " % time.time())
        stake_holder, test_eth_account1, no_tokens, tx_hash = await set_stake_holder(staked_tokens)
        pk = context["walletsPubKeys"][stake_holder]
        LOGGER.info(f"Setup stakeholder {pk} - {(time.time() - start)} %s secs")
        stake_holderskeys[stake_holder] = pk
        stake_holders.append(stake_holder)

    # Get the validator node details from the node wallet
    validator_pub_key, validator_node_id = get_validator_details_from_nodewallet(get_node_details)

    # Get Node details and store the number of validators
    node_details = get_node_details()
    numVall = len(node_details)

    # Retrieve and store the network params for validator score calculation for rewards
    # Minimum number of Validators
    minVal = \
        [x["value"] for x in nps if
         x["key"] == "reward.staking.delegation.minValidators"][0]
    minVal = int(minVal)

    # Competition Level
    compLevel = \
        [x["value"] for x in nps if
         x["key"] == "reward.staking.delegation.competitionLevel"][0]
    compLevel = float(compLevel)

    # Optimal stake multiplier
    optimal_stake_multiplier = \
        [x["value"] for x in nps if
         x["key"] == "reward.staking.delegation.optimalStakeMultiplier"][0]
    optimal_stake_multiplier = float(optimal_stake_multiplier)

    no_of_epochs = 3

    reward_balance = int(
        grpc_stub_trd_data.GlobalRewardPoolAccounts(trd.GlobalRewardPoolAccountsRequest()).accounts[0].balance)
    # old_rb = reward_balance

    LOGGER.info(f"START Reward Pool {reward_balance}")

    for ep in range(no_of_epochs):
        # Get Node details and perform some delegations to validators
        node_details = get_node_details()
        for n in node_details:
            n_id = n["id"]
            # Select a random stakeholder and perform delegation to node
            stake_holder = random.choice(stake_holders)
            user_delegated_tokens = random_token_amount(web3_instances["token"][0], fixed=delegated_tokens)
            cur_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
            LOGGER.debug(f"{stake_holder} Delegating in epoch {cur_epoch}")

            # submit delegation for party
            submit_delegation(user_delegated_tokens, n_id, stake_holder)

        # Pause until next epoch to ensure the delegations are successfully processed
        pause_until_new_epoch()

        reward_balance = int(
            grpc_stub_trd_data.GlobalRewardPoolAccounts(trd.GlobalRewardPoolAccountsRequest()).accounts[0].balance)

        LOGGER.info(f"START Reward Pool {reward_balance}")

        stakedTotal = {}
        stakedByOperator = {}
        stakedByDelegates = {}
        total_party_delegation = {}
        totalStake = 0
        node_details = get_node_details()
        LOGGER.info(f"Total delegations on all nodes...")
        for n in node_details:
            n_id = n["id"]
            for d in n["delegations"]:
                total_party_delegation.setdefault(n_id, {})[d["party"]] = d["amount"]
            stakedTotal[n_id] = int(n["stakedTotal"])
            stakedByOperator[n_id] = int(n["stakedByOperator"])
            stakedByDelegates[n_id] = int(n["stakedByDelegates"])
            totalStake += int(n["stakedTotal"])
        LOGGER.debug("Obtained all delegation data from nodes")
        cur_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
        LOGGER.debug(f"Delegation on node - cur_epoch now {cur_epoch}")

        if stakedTotal == {}:
            LOGGER.info("Node details have no delegations - pausing for next epoch")
            pause_until_new_epoch()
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
            LOGGER.info(f"Validator Score is {validator_score} and total validator score is {total_validator_score}")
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
                if n["pubKey"] == validator_pub_key:
                    if validator_pub_key in party_per:
                        party_per[validator_pub_key] += Decimal(validator_per[n_id])
                        node_delegator_per.setdefault(validator_pub_key, {})[c] += Decimal(
                            validator_per[n_id])

            else:
                validator_per[n_id] = 0

        if party_per == {}:
            LOGGER.info(f'Sum of all Node stakedByDelegates is zero {party_per}')
            continue

        prev_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)

        reward_balance = int(
            grpc_stub_trd_data.GlobalRewardPoolAccounts(trd.GlobalRewardPoolAccountsRequest()).accounts[0].balance)
        # old_rb = reward_balance
        LOGGER.info(f"Reward Pool {reward_balance}")
        payout_reward = Decimal(reward_balance) * payoutFraction
        LOGGER.info(f"Reward Pool Payout Fraction {payout_reward}")

        pause_until_new_epoch()
        cur_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
        LOGGER.info(f"Calculating rewards - cur_epoch now {cur_epoch}")

        # new epoch but calc rewards for previous

        total_rew = Decimal(0)

        total_parties_payment_for_epoch = Decimal(0)

        for party, epoch_percent in node_delegator_per.items():
            (node_epoch, node_percent), = epoch_percent.items()
            pper = f'{node_percent:.6f}'
            waiting_for_epoch = True
            while waiting_for_epoch:

                try:
                    LOGGER.debug(f"API request GetRewardDetails {party}")
                    reward_req = trd.GetRewardsRequest(party_id=party)
                    response = grpc_stub_trd_data.GetRewards(reward_req)
                except grpc.RpcError as rpc_error:
                    if rpc_error.code() == grpc.StatusCode.UNKNOWN:
                        LOGGER.info(rpc_error.args[0].details)
                        time.sleep(1)
                        continue
                    else:
                        LOGGER.info(f"grpc error reading GetRewardDetails {reward_req}")
                        return False
                rd = json.loads(MessageToJson(response, including_default_value_fields=True))["rewards"]

                LOGGER.debug(f"Processing GetRewardDetailsResponse to find {node_epoch}")
                found_epoch_object = False
                for core_reward_details in rd:
                    if int(core_reward_details["epoch"]) == int(node_epoch):
                        found_epoch_object = True
                        LOGGER.debug(
                            f"Found GetRewardDetailsResponse containing {party} reward details for {node_epoch}")
                        waiting_for_epoch = False
                        parties_payment_for_epoch = Decimal(
                            check_reward_Details(node_epoch, party, pper, core_reward_details, context))
                        total_parties_payment_for_epoch += parties_payment_for_epoch
                        break
                if not found_epoch_object:
                    LOGGER.info(f"Cant find {int(node_epoch)} in GetRewardDetails response {rd}")

        # now we need to aggregate the node payments

        for n in node_details:
            n_id = n["id"]
            vper = f'{validator_per[n_id]:.6f}'
            v_rew = format((Decimal(payout_reward) * Decimal(vper)) / 100, '.0f')
            total_rew += Decimal(v_rew)
            LOGGER.info(
                f"Node validator rewards calculated for Epoch {prev_epoch} pk={n_id} val% {vper} Reward {v_rew}")
            if stakedByOperator[n_id] == 0:
                total_parties_payment_for_epoch += Decimal(v_rew)

        if math.isclose(total_parties_payment_for_epoch, payout_reward, rel_tol=1e-5):
            LOGGER.info(
                f"********* Total epoch payouts {total_parties_payment_for_epoch} are within tolerance of payout reward {payout_reward} *********")
        else:
            LOGGER.info(
                f"********* Total epoch payouts {total_parties_payment_for_epoch} are NOT within tolerance of payout reward {payout_reward} *********")
            sys.exit(1)
            context['mismatches'] += 1

        LOGGER.info(f"Total mismatches {context['mismatches']}")

    # Reset network params to original values
    # TODO: To be revisited during refactor
    if reset_epoch_length == True:
        await reset_network_param("validators.epoch.length", validators_epoch_length, UpdateNetworkParam,
                        CheckNetworkParam, context)

    if reset_min_validator_stake == True:
        await reset_network_param("reward.staking.delegation.minimumValidatorStake", validators_rewards_minimumValidatorStake,
                            UpdateNetworkParam, CheckNetworkParam, context)

    if reset_max_reward_payout_per_participant == True:
        await reset_network_param("reward.staking.delegation.maxPayoutPerParticipant", max_reward_payout_per_participant,
                            UpdateNetworkParam, CheckNetworkParam, context)

@pytest.mark.testrewards
@pytest.mark.asyncio
async def test_rewards_minimum_validator_stake(fix_web3_instance,
                                               context,
                                               pause_until_new_epoch,
                                               getEpochData,
                                               UpdateNetworkParam,
                                               CheckNetworkParam,
                                               get_node_details,
                                               grpc_stub_trd_data,
                                               submit_delegation,
                                               wallet_create_auth,
                                               fix_all_eth_accounts,
                                               ERC20Deposit,
                                               random_token_amount,
                                               get_api_asset_reward_pool,
                                               set_stake_holder,
                                               stakingBridgeBalance,
                                               GetNetworkParams):
    """
    Network param reward.staking.delegation.minimumValidatorStake
    This param defines the minimum stake the validator should self delegate
    for rewards to be paid out to the validator
    """
    web3_instances = {
        'token': fix_web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
        'bridge': fix_web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
    }
    context['web3_instances'] = web3_instances
    main_eth_account = fix_all_eth_accounts[0]
    test_eth_account1 = fix_all_eth_accounts[1]
    test_eth_account2 = fix_all_eth_accounts[2]
    context['test_eth_account1'] = test_eth_account1
    context['test_eth_account2'] = test_eth_account2
    context['main_eth_account'] = main_eth_account
    token_instance = context['web3_instances']['token'][0]

    context['mismatches'] = 0
    rewards_eth_wallet = main_eth_account
    tokens = 100
    vega_pool = '0' * 64
    deposit_logs = await ERC20Deposit(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=vega_pool,
        test_eth_account=rewards_eth_wallet,
        main_eth_account=context['main_eth_account'],
        no_of_tokens_to_mint_override=random_token_amount(token_instance, fixed=tokens)
    )
    context["rewards_eth_wallet"] = rewards_eth_wallet

    reset_epoch_length = False

    params = GetNetworkParams()
    nps = params["networkParameters"]

    # Check and update network params as appropriate
    validators_epoch_length = \
        [x["value"] for x in nps if
         x["key"] == "validators.epoch.length"][0]
    if validators_epoch_length != "5s":
        reset_epoch_length = True
        await UpdateNetworkParam(
            proposer=context["stake_holders"][0],
            voter=context["stake_holders"][1],
            keyChange="validators.epoch.length",
            valChange="5s",
        )
        CheckNetworkParam('validators.epoch.length', '5s')

    # Get the minimum validator stake network param value
    validators_rewards_minimumValidatorStake = \
        [x["value"] for x in nps if
         x["key"] == "reward.staking.delegation.minimumValidatorStake"][0]

    stakedByOperator = {}
    max_operator_stake = 0

    node_details = get_node_details()
    for n in node_details:
        n_id = n["id"]
        stakedByOperator[n_id] = int(n["stakedByOperator"])
        if stakedByOperator[n_id] > max_operator_stake:
            max_operator_stake = stakedByOperator[n_id]

    # Get the validator node details from the node wallet
    validator_pub_key, validator_node_id = get_validator_details_from_nodewallet(get_node_details)

    # Self delegate to validator if no validator stakes are already available
    stake_holders = []
    stake_holderskeys = {}
    pk = validator_pub_key

    if max_operator_stake == 0:
        conftest.good_pass = VALIDATOR_CONSTANTS["validator_node0_nodewallet_pass"]
        staked_tokens = random_token_amount(web3_instances["token"][0], fixed=10)
        start = time.time()
        LOGGER.info("Assign stakes to validator - start %s " % time.time())
        stake_holder, test_eth_account1, no_tokens, tx_hash = await set_stake_holder(staked_tokens,
                                                                                     pub_wallet=validator_pub_key,
                                                                                     stake_holder=VALIDATOR_CONSTANTS[
                                                                                         "validator_node0_wallet"])
        LOGGER.info(f"Setup stakeholder {pk} - {(time.time() - start)} %s secs")
        stake_holderskeys[stake_holder] = pk
        stake_holders.append(stake_holder)
        user_delegated_tokens = random_token_amount(web3_instances["token"][0], fixed=1)
        submit_delegation(user_delegated_tokens, validator_node_id,
                          stake_holders[0])
        conftest.good_pass = BASE_URL["walletpass"]
        max_operator_stake = user_delegated_tokens
        pause_until_new_epoch()

    # If the network param value is less than the validator stake
    # update the network param value to slightly higher so that NO rewards are generated
    if int(validators_rewards_minimumValidatorStake) < int(max_operator_stake):
        await UpdateNetworkParam(
            proposer=context["stake_holders"][0],
            voter=context["stake_holders"][1],
            keyChange="reward.staking.delegation.minimumValidatorStake",
            valChange=str(max_operator_stake + 10000),
        )
        CheckNetworkParam('reward.staking.delegation.minimumValidatorStake', str(max_operator_stake + 10000))

    cur_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
    pause_until_new_epoch()

    # Check if rewards are paid out to the validator
    # Rewards generated for the validator must be 0 as the validator doesn't meet the minimumValidatorStake value
    reward_amount = Decimal(
        get_reward_amount_party_epoch(cur_epoch, validator_pub_key, grpc_stub_trd_data,
                                      get_node_details))
    assert reward_amount <= Decimal(
        0), f"Rewards generated {reward_amount} for validator when validator stake is less than minimumValidatorStake param"
    LOGGER.info(
        "NO rewards generated for validator when validator self delegation less than minimumValidatorStake param")

    # Now increase the delegation by validator to be greater than the minimumValidatorStake param value
    user_delegated_tokens = 20000
    conftest.good_pass = VALIDATOR_CONSTANTS["validator_node0_nodewallet_pass"]
    stake_holder, test_eth_account1, no_tokens, tx_hash = await set_stake_holder(user_delegated_tokens,
                                                                                 pub_wallet=validator_pub_key,
                                                                                 stake_holder=VALIDATOR_CONSTANTS[
                                                                                     "validator_node0_wallet"])
    stake_holderskeys[stake_holder] = pk
    stake_holders.append(stake_holder)
    submit_delegation(user_delegated_tokens, validator_node_id,
                      stake_holders[0])
    conftest.good_pass = BASE_URL["walletpass"]
    # Wait for the submitted delegation to be processed successfully
    pause_until_new_epoch()

    cur_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
    pause_until_new_epoch()

    # Check if rewards are paid out to the validator
    # Rewards generated for the validator must be greater than 0 as the validator does meet the minimumValidatorStake value
    reward_amount = Decimal(
        get_reward_amount_party_epoch(cur_epoch, validator_pub_key, grpc_stub_trd_data,
                                      get_node_details))
    assert reward_amount > Decimal(
        0), f"Rewards generated {reward_amount} for validator when validator stake is more than minimumValidatorStake param"
    LOGGER.info(
        f"Rewards are generated {reward_amount} for validator when validator self delegation greater than minimumValidatorStake param ")

    # Reset network params to original values
    # TODO: To be revisited during refactor
    if reset_epoch_length == True:
        await reset_network_param("validators.epoch.length", validators_epoch_length, UpdateNetworkParam,
                        CheckNetworkParam, context)

    await reset_network_param("reward.staking.delegation.minimumValidatorStake", "0",
                        UpdateNetworkParam, CheckNetworkParam, context)


@pytest.mark.testrewards
@pytest.mark.asyncio
async def test_no_cap_delegation_amount(fix_web3_instance,
                                        context,
                                        pause_until_new_epoch,
                                        UpdateNetworkParam,
                                        CheckNetworkParam,
                                        get_node_details,
                                        grpc_stub_trd_data,
                                        submit_delegation,
                                        wallet_create_auth,
                                        fix_all_eth_accounts,
                                        ERC20Deposit,
                                        random_token_amount,
                                        set_stake_holder,
                                        GetNetworkParams):
    """
    No max cap on delegation amount is applied
    Delegators and validators are free to delegate any number of tokens
    Refer to Ticket for details - https://github.com/vegaprotocol/vega/pull/4391
    """
    reset_epoch_length = False

    # Get the Network Params, check and update them as appropriate
    params = GetNetworkParams()
    nps = params["networkParameters"]

    validators_epoch_length = \
        [x["value"] for x in nps if
         x["key"] == "validators.epoch.length"][0]
    if validators_epoch_length != "1m":
        reset_epoch_length = True
        await UpdateNetworkParam(
            proposer=context["stake_holders"][0],
            voter=context["stake_holders"][1],
            keyChange="validators.epoch.length",
            valChange="1m",
        )
        CheckNetworkParam('validators.epoch.length', '1m')

    # Set up the config for the Web 3 instances to mint, stake and delegate tokens
    web3_instances = {
        'token': fix_web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
        'bridge': fix_web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
    }
    context['web3_instances'] = web3_instances
    main_eth_account = fix_all_eth_accounts[0]
    test_eth_account1 = fix_all_eth_accounts[1]
    test_eth_account2 = fix_all_eth_accounts[2]
    context['test_eth_account1'] = test_eth_account1
    context['test_eth_account2'] = test_eth_account2
    context['main_eth_account'] = main_eth_account
    token_instance = context['web3_instances']['token'][0]

    # Set up the stakeholders to delegate tokens to the nodes
    stake_holders = []
    stake_holderskeys = {}
    staked_tokens = random_token_amount(web3_instances["token"][0], fixed=1000000)
    for sh in range(2):
        start = time.time()
        LOGGER.info("Setup stakeholder - start %s " % time.time())
        stake_holder, test_eth_account1, no_tokens, tx_hash = await set_stake_holder(staked_tokens)
        pk = context["walletsPubKeys"][stake_holder]
        LOGGER.info(f"Setup stakeholder {pk} - {(time.time() - start)} %s secs")
        stake_holderskeys[stake_holder] = pk
        stake_holders.append(stake_holder)

    # Get node details and store the total stake
    stakedTotal = {}

    node_details = get_node_details()
    for n in node_details:
        n_id = n["id"]
        stakedTotal[n_id] = int(n["stakedTotal"])

    # Delegate large number of tokens - 1M to a node - No cap should be applied and the delegation should be successful
    node_id1 = node_details[0]["id"]
    staked_total_node1 = stakedTotal[node_id1]
    delegated_tokens_large = 1000000
    user_delegated_tokens = random_token_amount(web3_instances["token"][0], fixed=delegated_tokens_large)
    cur_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
    LOGGER.info(f"{stake_holders[0]} Delegating {delegated_tokens_large} tokens in epoch {cur_epoch}")
    # submit delegation for party
    submit_delegation(user_delegated_tokens, node_id1, stake_holders[0])

    # Delegate very small number of tokens to a node - No cap should be applied and the delegation should be successful
    node_id2 = node_details[1]["id"]
    staked_total_node2 = stakedTotal[node_id2]
    delegated_tokens_small = 100
    cur_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
    LOGGER.info(f"{stake_holders[1]} Delegating {delegated_tokens_small} tokens in epoch {cur_epoch}")
    # submit delegation for party
    submit_delegation(delegated_tokens_small, node_id2, stake_holders[1])

    pause_until_new_epoch()
    node_details = get_node_details()
    for n in node_details:
        n_id = n["id"]
        stakedTotal[n_id] = int(n["stakedTotal"])

    dps = token_instance.functions.decimals().call()
    LOGGER.info(
        f"Node total stake before large delegation {staked_total_node1}, after delegating {stakedTotal[node_id1]} and difference is {stakedTotal[node_id1] - staked_total_node1}")
    assert stakedTotal[node_id1] - staked_total_node1 == int(
        str(delegated_tokens_large) + ("0" * dps)), "Large value delegation unsuccessful"

    LOGGER.info(
        f"Node total stake before small delegation {staked_total_node2}, after delegating {stakedTotal[node_id2]} and difference is {stakedTotal[node_id2] - staked_total_node2}")
    assert stakedTotal[node_id2] - staked_total_node2 == delegated_tokens_small, "Small value delegation unsuccessful"

    # Reset network params to original values
    # TODO: To be revisited during refactor
    if reset_epoch_length == True:
        await reset_network_param("validators.epoch.length", validators_epoch_length, UpdateNetworkParam,
                        CheckNetworkParam, context)

@pytest.mark.testrewards
@pytest.mark.asyncio
async def test_validator_self_staking_delegation(fix_web3_instance,
                                                 context,
                                                 pause_until_new_epoch,
                                                 UpdateNetworkParam,
                                                 CheckNetworkParam,
                                                 get_node_details,
                                                 submit_delegation,
                                                 wallet_create_auth,
                                                 fix_all_eth_accounts,
                                                 ERC20Deposit,
                                                 random_token_amount,
                                                 set_stake_holder,
                                                 GetNetworkParams):
    """
    Validator Self staking and delegation
    """
    reset_epoch_length = False
    # Get the Network Params, check and update them as appropriate
    params = GetNetworkParams()
    nps = params["networkParameters"]

    validators_epoch_length = \
        [x["value"] for x in nps if
         x["key"] == "validators.epoch.length"][0]
    if validators_epoch_length != "1m":
        await UpdateNetworkParam(
            proposer=context["stake_holders"][0],
            voter=context["stake_holders"][1],
            keyChange="validators.epoch.length",
            valChange="1m",
        )
        CheckNetworkParam('validators.epoch.length', '1m')

    # Set up the config for the Web 3 instances to mint, stake and delegate tokens
    web3_instances = {
        'token': fix_web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
        'bridge': fix_web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
    }
    context['web3_instances'] = web3_instances
    main_eth_account = fix_all_eth_accounts[0]
    test_eth_account1 = fix_all_eth_accounts[1]
    test_eth_account2 = fix_all_eth_accounts[2]
    context['test_eth_account1'] = test_eth_account1
    context['test_eth_account2'] = test_eth_account2
    context['main_eth_account'] = main_eth_account

    # Get the validator node details from the node wallet
    validator_pub_key, validator_node_id = get_validator_details_from_nodewallet(get_node_details)

    # Get and store Validator delegation to check against later
    staked_by_validator = 0

    node_details = get_node_details()
    for n in node_details:
        n_id = n["id"]
        if n_id == validator_node_id:
            staked_by_validator = int(n["stakedByOperator"])

    LOGGER.info(f"Self stake by validator is {staked_by_validator}")

    # Set up the stakeholders to delegate tokens to the node
    stake_holders = []
    stake_holderskeys = {}
    staked_tokens = random_token_amount(web3_instances["token"][0], fixed=100)
    for sh in range(2):
        start = time.time()
        LOGGER.info("Setup stakeholder - start %s " % time.time())
        conftest.good_pass = VALIDATOR_CONSTANTS["validator_node0_nodewallet_pass"]
        stake_holder, test_eth_account1, no_tokens, tx_hash = await set_stake_holder(staked_tokens,
                                                                                     pub_wallet=validator_pub_key,
                                                                                     stake_holder=VALIDATOR_CONSTANTS[
                                                                                         "validator_node0_wallet"])
        stake_holder = VALIDATOR_CONSTANTS["validator_node0_wallet"]
        pk = validator_pub_key
        LOGGER.info(f"Setup stakeholder {pk} - {(time.time() - start)} %s secs")
        stake_holderskeys[stake_holder] = pk
        stake_holders.append(stake_holder)
        user_delegated_tokens = random_token_amount(web3_instances["token"][0], fixed=1)
        submit_delegation(user_delegated_tokens, validator_node_id,
                          stake_holders[0])

    conftest.good_pass = BASE_URL["walletpass"]
    # Pause for an epoch to ensure the delegations are processed
    pause_until_new_epoch()

    # Get node details and once again store the validator self stake
    staked_by_validator_after_delegation = 0

    node_details = get_node_details()
    for n in node_details:
        n_id = n["id"]
        if n_id == validator_node_id:
            staked_by_validator_after_delegation = int(n["stakedByOperator"])
            staked_by_validator_after_delegation += int(n["pendingStake"])
            break

    LOGGER.info(
        f"Total staked by validator {n_id} before is {staked_by_validator} and after is {staked_by_validator_after_delegation}")
    assert staked_by_validator_after_delegation > staked_by_validator, f"Self delegation to node {n_id} unsuccessful"

    # Reset network params to original values
    # TODO: To be revisited during refactor
    if reset_epoch_length == True:
        await reset_network_param("validators.epoch.length", validators_epoch_length, UpdateNetworkParam,
                        CheckNetworkParam, context)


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
    LOGGER.info(f"normalisedScore is {normalisedScore}")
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
            LOGGER.debug(f"Value of a is {a}")
            optStake = totalStake / a
            penaltyFlatAmt = max(0.0, int(n["stakedTotal"]) - optStake)
            penaltyDownAmt = max(0.0, int(n["stakedTotal"]) - optimal_stake_multiplier * optStake)
            valScore[n_id] = (int(n["stakedTotal"]) - penaltyFlatAmt - penaltyDownAmt) / totalStake
            valScore[n_id] = min(1.0, max(0.0, valScore[n_id]))
            if n_id == node_id:
                linearScore = valScore[n_id]
        totalValScore += valScore[n_id]

    LOGGER.info(f"Linear Score is {linearScore}")
    LOGGER.info(f"Total validator Score is {totalValScore}")
    return linearScore, totalValScore


def get_reward_amount_party_epoch(epoch, party, grpc_stub_trd_data, get_node_details):
    node_details = get_node_details()
    for n in node_details:
        waiting_for_epoch = True
        party_pubKey = n["pubKey"]
        if party_pubKey == party:
            while waiting_for_epoch:
                try:
                    LOGGER.debug(f"API request GetRewardDetails {party}")
                    reward_req = trd.GetRewardsRequest(party_id=party)
                    response = grpc_stub_trd_data.GetRewards(reward_req)
                except grpc.RpcError as rpc_error:
                    if rpc_error.code() == grpc.StatusCode.UNKNOWN:
                        LOGGER.info(rpc_error.args[0].details)
                        time.sleep(1)
                        continue
                    else:
                        LOGGER.info(f"grpc error reading GetRewardDetails {reward_req}")
                        return False
                rd = json.loads(MessageToJson(response, including_default_value_fields=True))["rewards"]

                LOGGER.debug(f"Processing GetRewardDetailsResponse to find {epoch}")
                found_epoch_object = False
                for core_reward_details in rd:
                    if int(core_reward_details["epoch"]) == int(epoch):
                        found_epoch_object = True
                        LOGGER.debug(
                            f"Found GetRewardDetailsResponse containing {party} reward details for {epoch}")
                        waiting_for_epoch = False
                        reward_amount = int(core_reward_details["amount"])
                        LOGGER.info(
                            f"***Core rewards for Epoch {epoch} pk={party} amount {reward_amount} ")
                        return reward_amount
                        break
                if not found_epoch_object:
                    LOGGER.info(f"Cant find {int(epoch)} in GetRewardDetails response {rd}")
                    return -1


def check_reward_Details(node_epoch, party, percent,
                         core_reward_details,
                         context):
    amount = Decimal(core_reward_details["amount"])
    LOGGER.debug(f"Processing reward payment {amount}")
    # we found epoch reward payment for party - check percentage reward payment
    core_reward_per = core_reward_details["percentageOfTotal"]

    LOGGER.info(
        f"***Test rewards calculated for Epoch {node_epoch} pk={party} val% {percent} Reward {amount}")
    LOGGER.info(
        f"***Core rewards retrieved  for Epoch {node_epoch} pk={party} val% {core_reward_per} Reward {amount}")

    if round(float(core_reward_per), 2) != round(float(percent), 2):
        LOGGER.info('MISMATCH')
        context['mismatches'] += 1
        # sys.exit(1)
    return amount


@pytest.fixture()
def submit_delegation(Delegate_Submission,
                      context,
                      random_token_amount):
    def _submit_delegation(
            delegated_tokens,
            node_id,
            stake_holder
    ):
        context["delegated_tokens"] = random_token_amount(context['web3_instances']['token'][0], fixed=delegated_tokens)
        resp = Delegate_Submission(node_id, stake_holder,
                                   str(delegated_tokens).encode('utf-8'))
        if "errors" in resp:
            return False
        pk = context["walletsPubKeys"][stake_holder]
        LOGGER.info(f"{pk} Delegated {delegated_tokens} to node {node_id}")
        return

    return _submit_delegation

@pytest.mark.asyncio
async def reset_network_param(network_param_name,
                        network_param_value,
                        UpdateNetworkParam,
                        CheckNetworkParam,
                        context):
    await UpdateNetworkParam(
        proposer=context["stake_holders"][0],
        voter=context["stake_holders"][1],
        keyChange=network_param_name,
        valChange=network_param_value,
    )
    CheckNetworkParam(network_param_name, network_param_value)

def get_validator_details_from_nodewallet(get_node_details):
    # Try logging on to the wallet
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(VALIDATOR_CONSTANTS["validator_node0_wallet"], VALIDATOR_CONSTANTS["validator_node0_nodewallet_pass"])
    keys = wcli.listkeys()
    j_keys = json.loads(keys.text)
    validator_pub_key = j_keys["keys"][0].get("pub")

    node_details = get_node_details()
    for n in node_details:
        if validator_pub_key == n["pubKey"]:
            validator_node_id = n["id"]

    return validator_pub_key, validator_node_id


# @pytest.fixture()
# def submit_undelegation(undelegate_Submission,
#                         context,
#                         random_token_amount):
#     def _submit_undelegation(
#             delegated_tokens,
#             node_id,
#             stake_holder
#     ):
#         context["delegated_tokens"] = random_token_amount(context['web3_instances']['token'][0], fixed=delegated_tokens)
#         resp = undelegate_Submission(node_id, stake_holder,
#                                      str(delegated_tokens).encode('utf-8'))
#         if "errors" in resp:
#             return False
#         pk = context["walletsPubKeys"][stake_holder]
#         LOGGER.info(f"{pk} Undelegated {delegated_tokens} to node {node_id}")
#         return
#
#     return _submit_undelegation

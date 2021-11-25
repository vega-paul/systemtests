import math
import random
import time
import logging
from google.protobuf.empty_pb2 import Empty
from definitions import ROOT_DIR
from CoreTesting.modules.apiMod.apiMod import *
from decimal import *
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd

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

    with open(ROOT_DIR / 'docker/zero-genesis.json') as f:
        genesis = json.load(f)
        np = genesis["app_state"]["network_parameters"]
        delegator_share = float(np["reward.staking.delegation.delegatorShare"])
        validator_share = 1 - delegator_share
        payoutFraction = Decimal(np["reward.staking.delegation.payoutFraction"])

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
        stake_holder, test_eth_account1, no_tokens = await set_stake_holder(staked_tokens)
        pk = context["walletsPubKeys"][stake_holder]
        LOGGER.info(f"Setup stakeholder {pk} - {(time.time() - start)} %s secs")
        stake_holderskeys[stake_holder] = pk
        stake_holders.append(stake_holder)

    minVal = 5
    compLevel = 1.1
    numVall = 2

    no_of_epochs = 10

    # pause_until_new_epoch() # no need to wait for new epoch to be able to delegate

    reward_balance = int(
        grpc_stub_trd_data.GlobalRewardPoolAccounts(trd.GlobalRewardPoolAccountsRequest()).accounts[0].balance)

    LOGGER.info(f"START Reward Pool {reward_balance}")



    for ep in range(no_of_epochs):

        # which stakeholder?

        reward_balance = int(
            grpc_stub_trd_data.GlobalRewardPoolAccounts(trd.GlobalRewardPoolAccountsRequest()).accounts[0].balance)

        stake_holder = random.choice(stake_holders)

        # which node for delegation?

        node_instance = random.randint(0, 1)

        node_id = get_node_details()[node_instance]["id"]
        user_delegated_tokens = random_token_amount(web3_instances["token"][0], fixed=delegated_tokens)
        cur_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
        LOGGER.info(f"{stake_holder} Delegating in epoch {cur_epoch}")

        # submit delegation for party
        submit_delegation(user_delegated_tokens, node_id, stake_holder)

        node_details = get_node_details()
        stakedTotal = {}
        stakedByOperator = {}
        stakedByDelegates = {}
        total_party_delegation = {}
        totalStake = 0
        node_details = get_node_details()
        LOGGER.info(f"Waiting for delegation on node...")
        for n in node_details:
            n_id = n["id"]
            for d in n["delegations"]:
                total_party_delegation.setdefault(n_id, {})[d["party"]] = d["amount"]
            stakedTotal[n_id] = int(n["stakedTotal"])
            stakedByOperator[n_id] = int(n["stakedByOperator"])
            stakedByDelegates[n_id] = int(n["stakedByDelegates"])
            totalStake += int(n["stakedTotal"])
            # time.seep(1)
        LOGGER.info("Obtained all delegation data from nodes")
        cur_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
        LOGGER.info(f"Delegation on node - cur_epoch now {cur_epoch}")

        if stakedTotal == {}:
            LOGGER.info("Node details have no delegations - pausing for next epoch")
            pause_until_new_epoch()
            continue


        normalisedScore = get_normalised_score(node_details, node_id, totalStake, minVal, numVall, compLevel)

        # iterate over nodes and aggregate rewards for parties
        node_delegator_per = {}
        validator_per = {}
        party_per = {}
        for n in node_details:
            n_id = n["id"]
            for d in n["delegations"]:
                c = d['epochSeq']
                p = d["party"]
                per = delegator_share * normalisedScore * float(
                    Decimal((total_party_delegation[n_id])[p]) / Decimal(stakedByDelegates[n_id])) * 100
                if p not in party_per:
                    party_per[p] = per
                    node_delegator_per.setdefault(p, {})[c] = per
                else:
                    party_per[p] += per
                    node_delegator_per.setdefault(p, {})[c] += per

            if stakedTotal[n_id] > 0:
                validator_per[n_id] = validator_share * normalisedScore * float(
                    (Decimal(stakedByDelegates[n_id]) + Decimal(stakedByOperator[n_id])) / Decimal(
                        stakedTotal[n_id])) * 100
            else:
                validator_per[n_id] = 0

        if party_per == {}:
            LOGGER.info(f'Sum of all Node stakedByDelegates is zero {party_per}')
            continue



        prev_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
        pause_until_new_epoch()
        cur_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
        LOGGER.info(f"Calculating rewards - cur_epoch now {cur_epoch}")

        # new epoch but calc rewards for previous



        LOGGER.info(f"Reward Pool {reward_balance}")
        payout_reward = Decimal(reward_balance) * payoutFraction
        LOGGER.info(f"Reward Pool Payout Fraction {payout_reward}")

        total_rew = Decimal(0)

        total_parties_payment_for_epoch = Decimal(0)

        for party, epoch_percent in node_delegator_per.items():
            (node_epoch, node_percent), = epoch_percent.items()
            pper = f'{node_percent:.6f}'
            '''
                          details {
                asset_id: "b4f2726571fbe8e33b442dc92ed2d7f0d810e21835b7371a7915a365f07ccd9b"
                party_id: "e24d1867f0c226b0bcc5f158401dd9dc7df7624c0d0875f70dd42b16cb65f510"
                epoch: 45
                amount: "1289642075205534688"
                percentage_of_total: "17.24228"
              }'''
            core_reward_details = {}
            waiting_for_epoch = True
            while waiting_for_epoch:

                try:
                    LOGGER.info(f"API request GetRewardDetails {party}")
                    reward_req = trd.GetRewardDetailsRequest(
                        party_id=party)
                    response = grpc_stub_trd_data.GetRewardDetails(reward_req).reward_details[0]
                except grpc.RpcError as rpc_error:
                    if rpc_error.code() == grpc.StatusCode.UNKNOWN:
                        LOGGER.info(rpc_error.args[0].details)
                        time.sleep(1)
                        continue
                    else:
                        LOGGER.info(f"grpc error reading GetRewardDetails {reward_req}")
                        return False
                rd = json.loads(MessageToJson(response, including_default_value_fields=True))["details"]

                LOGGER.info(f"Processing GetRewardDetailsResponse to find {node_epoch}")
                for core_reward_details in rd:
                    if int(core_reward_details["epoch"]) == int(node_epoch):
                        LOGGER.info(
                            f"Found GetRewardDetailsResponse containing {party} reward details for {node_epoch}")
                        waiting_for_epoch = False
                        parties_payment_for_epoch = Decimal(check_reward_Details(party, pper, core_reward_details, context))
                        total_parties_payment_for_epoch += parties_payment_for_epoch
                        LOGGER.info(
                            f"Node delegator rewards calculated for Epoch {node_epoch} pk={party} val% {pper} Reward {parties_payment_for_epoch}")
                        break

        # now we need to aggregate the node payments

        for n in node_details:
            n_id = n["id"]
            vper = f'{validator_per[n_id]:.6f}'
            v_rew = format((Decimal(payout_reward) * Decimal(vper)) / 100, '.0f')
            total_rew += Decimal(v_rew)
            LOGGER.info(
                f"Node validator rewards calculated for Epoch {prev_epoch} pk={n_id} val% {vper} Reward {v_rew}")
            total_parties_payment_for_epoch += Decimal(v_rew)

        if math.isclose(total_parties_payment_for_epoch, payout_reward, rel_tol=1e-5):
            LOGGER.info(
                f"********* Total epoch payouts {total_parties_payment_for_epoch} are within tolerance of payout reward {payout_reward} *********")
        else:
            LOGGER.info(
                f"********* Total epoch payouts {total_parties_payment_for_epoch} are NOT within tolerance of payout reward {payout_reward} *********")
            context['mismatches'] += 1

    LOGGER.info(f"Total mismatches {context['mismatches']}")
    return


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


def check_reward_Details(party, percent,
                         core_reward_details,
                         context):
    amount = Decimal(core_reward_details["amount"])
    LOGGER.info(f"Processing reward payment {amount}")
    # we found epoch reward payment for party - check percentage reward payment
    core_reward_per = core_reward_details["percentageOfTotal"]
    if round(float(core_reward_per), 2) != round(float(percent), 2):
        LOGGER.info(f"********* Found different reward% for {party} expected {percent} found {core_reward_per} *********")
        context['mismatches'] += 1
    else:
        LOGGER.info(f"********* Found same reward% for {party} expected {percent} found {core_reward_per} *********")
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

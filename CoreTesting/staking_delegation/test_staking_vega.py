import math
import sys
import time
import logging
import pytest
import asyncio
from google.protobuf.empty_pb2 import Empty
from definitions import ROOT_DIR
from pytest_bdd import given, when, then, scenario, scenarios
from CoreTesting.modules.walletMod import walletsMod as Wallet
from vegaapiclient.generated.vega.commands.v1 import commands as cmd
from CoreTesting.modules.apiMod.apiMod import *
from decimal import *

LOGGER = logging.getLogger(__name__)

scenarios("../features/staking_delegation.feature")


# async def backgroundTask():
#     print('Hello...')
#     await asyncio.sleep(1)
#     print('... World!')
#
# # Python 3.7+
# asyncio.run(backgroundTask())


def truncate(f, n):
    '''Truncates/pads a float f to n decimal places without rounding'''
    s = '%.12f' % f
    i, p, d = s.partition('.')
    return '.'.join([i, (d + '0' * n)[:n]])


@pytest.mark.stakebdd1
@scenario("../features/staking_delegation.feature", "Stake ERC20 Token and confirm balances and events")
def test_Stake_ERC20_Token_and_confirm_balances_and_events():
    pass


@pytest.mark.stakebdd
@scenario("../features/staking_delegation.feature", "Transfer Stake Token and confirm balances and events")
def test_Transfer_Stake_Token_and_confirm_balances_and_events():
    pass


@pytest.mark.stakebdd
@scenario("../features/staking_delegation.feature", "Unstake tokens and confirm balances and events")
def test_Unstake_tokens_and_confirm_balances_and_events():
    pass


@pytest.mark.stakebdd_rewards
@scenario("../features/staking_delegation.feature", "Delegate and Undelegate stake to a valid party on valid node")
def test_Delegate_and_Undelegate_stake_to_a_valid_party_on_valid_node():
    pass


@pytest.mark.stakebdd_rewards_val
@scenario("../features/staking_delegation.feature", "Self Delegation reward payment and withdrawal to eth wallet")
def test_self_delegation_rewards_and_withdrawal():
    pass


# @pytest.mark.stakebdd
# @scenario("../features/staking_delegation.feature", "Rewards withdrawal")
# def test_reward_withdrawal_to_user():
#     pass


@given("Create web3 token and staking bridge instances for token and staking bridge")
def test_create_instances(fix_web3_instance, context):
    web3_instances = {
        'token': fix_web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
        'bridge': fix_web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
    }
    context['web3_instances'] = web3_instances
    return


@pytest.mark.asyncio
@given("Create vega user wallet and pubic key")
async def test_prepare_users_wallets(wallet_create_auth, context):
    r_user = await conftest.stringRand(10)
    wallet_public_key = wallet_create_auth(r_user, conftest.good_pass)
    context["walletsPubKeys"][r_user] = wallet_public_key
    context['wallet_public_key'] = wallet_public_key
    context['trader'] = r_user
    LOGGER.info(f"Created trader for delegation {r_user}")
    return


@given("establish eth accounts for test and clear erc20 bridge eth balances")
def test_establish_eth_accounts(fix_all_eth_accounts,
                                context,
                                balanceOfToken,
                                transferToken,
                                fix_token_instance):
    main_eth_account = fix_all_eth_accounts[0]
    test_eth_account1 = fix_all_eth_accounts[1]
    test_eth_account2 = fix_all_eth_accounts[2]
    context['test_eth_account1'] = test_eth_account1
    context['test_eth_account2'] = test_eth_account2
    context['main_eth_account'] = main_eth_account

    balance = balanceOfToken(fix_token_instance, main_eth_account)
    transferToken(fix_token_instance, main_eth_account, balance)
    balance = balanceOfToken(fix_token_instance, test_eth_account1)
    transferToken(fix_token_instance, test_eth_account1, balance)
    balance = balanceOfToken(fix_token_instance, test_eth_account2)
    transferToken(fix_token_instance, test_eth_account2, balance)

    balance = balanceOfToken(fix_token_instance, fix_all_eth_accounts[9])
    transferToken(fix_token_instance, fix_all_eth_accounts[9], balance)
    return


@given("we deposit the rewards pool to ERC20 bridge")
async def test_stake_pool(
                          random_token_amount,
                          fix_token_instance,
                          context,
                          getTokenWalletBalance,
                          fix_all_eth_accounts,
                          ERC20Deposit,
                          wallet_create_auth,
                          grpc_stub_trd_data):
    vega_pool = '0' * 64
    rewards_eth_wallet = fix_all_eth_accounts[9]
    tokens = 100

    # r_user = await conftest.stringRand(10)
    # wallet_public_key = wallet_create_auth(r_user, conftest.good_pass)

    deposit_logs = await ERC20Deposit(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=vega_pool,
        test_eth_account=rewards_eth_wallet,
        main_eth_account=context['main_eth_account'],
        no_of_tokens_to_mint_override=random_token_amount(fix_token_instance, fixed=tokens)
    )

    context["rewards_eth_wallet"] = rewards_eth_wallet

    return


@given("vega event bus stream is open for staking events")
async def test_vega_event_stream_trf(grpc_stub_trd_data, context):
    evtBusTypeList = [conftest.busEventTypeDict.get("Staking")["Val"]]
    ebus_evnts = conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, context, tmout=50
    )
    context["ebus_evnts"] = ebus_evnts
    return test_vega_event_stream_trf


@given("Stake <stakes_tokens> to staking bridge and confirm staked balance is correct")
async def test_check_stake_balance_for_trf(approveTransaction,
                                           stakingBridgeBalance,
                                           fix_token_instance,
                                           fix_bridge_checksum,
                                           fix_bridge_instance,
                                           the_wallet_public_key,
                                           context,
                                           stakeAssetToStakingBridge,
                                           stakes_tokens,
                                           random_token_amount):
    eth_balance = context["eth_token_balance"]
    tokens = random_token_amount(fix_token_instance, fixed=stakes_tokens)
    test_eth_account1 = context["test_eth_account1"]
    pubkey = context['wallet_public_key']
    approve_receipt = await approveTransaction(fix_token_instance,
                                               fix_bridge_checksum,
                                               tokens,
                                               test_eth_account1)
    assert approve_receipt.status == 1

    stake_receipt = stakeAssetToStakingBridge(fix_bridge_instance,
                                              tokens,
                                              pubkey,
                                              test_eth_account1)
    assert stake_receipt.status == 1
    context['stake_logs'] = {'stake_receipt': stake_receipt}

    trf_balance = stakingBridgeBalance(fix_bridge_instance, test_eth_account1,
                                       vega_pub_key=pubkey)
    context["staked_tokens"] = tokens
    assert trf_balance == tokens, "Staked balance mismatch"
    LOGGER.info("Staked %s VEGA tokens to staking bridge eth_acount %s pubkey %s" % (tokens,
                                                                                     test_eth_account1,
                                                                                     pubkey))
    LOGGER.info("New total staked balance %s VEGA tokens" % trf_balance)
    return trf_balance


@given('mint <tokens> and confirm balance')
async def test_mint_eth_token_if_zero(fix_w3, random_token_amount, fix_token_instance, getTokenWalletBalance,
                                      issueToken, context, tokens):
    await issueToken(random_token_amount(fix_token_instance, fixed=tokens), fix_token_instance,
                     to_eth_account=context["test_eth_account1"],
                     main_eth_account=context["main_eth_account"])
    bal = getTokenWalletBalance(fix_token_instance, context["test_eth_account1"])
    assert bal > 0
    context["eth_token_minted"] = random_token_amount(fix_token_instance, fixed=tokens)
    context['eth_token_balance'] = bal
    return


@given("we get the eth account balance")
async def test_get_eth_balance(getTokenWalletBalance, fix_token_instance, context):
    bal = getTokenWalletBalance(fix_token_instance, context["test_eth_account1"])
    assert bal == context["eth_token_balance"]
    return bal


@given("we get the current staked balance")
def test_get_eth_current_staked_balance(stakingBridgeBalance, fix_bridge_instance, the_wallet_public_key, context):
    test_eth_account1 = context["test_eth_account1"]
    pubkey = context['wallet_public_key']
    balance = stakingBridgeBalance(fix_bridge_instance, test_eth_account1,
                                   vega_pub_key=pubkey)
    LOGGER.info("Current staked balance %s %s is %s tokens" % (pubkey, test_eth_account1, balance))
    return balance


@given("we use the bridge contract to approve the deposit of the new eth token balance")
async def test_approve(context,
                       fix_token_instance,
                       fix_bridge_checksum,
                       approveTransaction):
    approve_amount = context["eth_token_minted"]
    response = await approveTransaction(fix_token_instance, fix_bridge_checksum,
                                        approve_amount, context["test_eth_account1"])
    assert response.status == 1
    # time.sleep(3)
    return


@when("User <stakes_tokens> from the eth token balance to the bridge contract")
def test_bridge_stake_token(context,
                            stakeAssetToStakingBridge,
                            fix_bridge_instance,
                            stakes_tokens,
                            random_token_amount,
                            fix_token_instance):
    tokens = int(random_token_amount(fix_token_instance, fixed=stakes_tokens))
    stake_receipt = stakeAssetToStakingBridge(fix_bridge_instance,
                                              tokens,
                                              context['wallet_public_key'],
                                              context["test_eth_account1"])
    assert stake_receipt.status == 1
    context['stake_logs'] = {'stake_receipt': stake_receipt}
    context["eth_tokens_staked"] = tokens
    return


@then("confirm the <new_eth_account_bal> and the <staked_balance>")
def test_confirm_eth_account_balance(fix_bridge_instance,
                                     stakingBridgeBalance,
                                     getTokenWalletBalance,
                                     context,
                                     new_eth_account_bal,
                                     staked_balance,
                                     random_token_amount,
                                     fix_token_instance
                                     ):
    new_balance = stakingBridgeBalance(fix_bridge_instance,
                                       context['test_eth_account1'],
                                       vega_pub_key=context['wallet_public_key'])

    assert random_token_amount(fix_token_instance, fixed=staked_balance) == new_balance
    eth_bal = getTokenWalletBalance(fix_token_instance, context["test_eth_account1"])
    assert eth_bal == random_token_amount(fix_token_instance, fixed=new_eth_account_bal)
    return


@then("we get the stake deposited event logs and confirm content")
def test_get_deposited_event_logs(get_contract_deposit_trx_receipt,
                                  fix_bridge_instance,
                                  context):
    logs = get_contract_deposit_trx_receipt(fix_bridge_instance, context['stake_logs']['stake_receipt'])
    logs_args = logs[0].get("args")
    log_dict = dict(logs_args)
    assert log_dict.get("amount") == context["eth_tokens_staked"]
    assert log_dict.get("user") == context["test_eth_account1"]
    assert bytearray(log_dict.get("vega_public_key")).hex() == context['wallet_public_key']
    return log_dict


@then("we get the stake withdrawal event logs and confirm content")
def test_get_withdrawal_event_logs(get_contract_withdrawal_trx_receipt,
                                   fix_bridge_instance,
                                   context):
    logs = get_contract_withdrawal_trx_receipt(fix_bridge_instance, context['unstake_logs']['stake_receipt'])
    logs_args = logs[0].get("args")
    log_dict = dict(logs_args)
    assert log_dict.get("amount") == context["unstaked_tokens"]
    assert log_dict.get("user") == context["test_eth_account1"]
    assert bytearray(log_dict.get("vega_public_key")).hex() == context["wallet_public_key"]
    return log_dict


@then("we get the STATUS_PENDING & STATUS_ACCEPTED stake event from vega event bus")
def test_check_finalised_stake_event(
        event_stream,
        context,
        EBusGetMatchingEvents):
    values = {
        'status': 'STATUS_PENDING',
        'party': context['wallet_public_key'],
        'amount': str(context["eth_tokens_staked"]),
        'type': 'TYPE_LINK'
    }
    LOGGER.info("Searching for event %s" % json.dumps(values))
    Evts = EBusGetMatchingEvents(event_stream,
                                 object='stake_linking',
                                 values=values)
    assert Evts != [], "No events from event bus"

    values = {
        'status': 'STATUS_ACCEPTED',
        'party': context['wallet_public_key'],
        'amount': str(context["eth_tokens_staked"]),
        'type': 'TYPE_LINK'
    }
    LOGGER.info("Searching for event %s" % json.dumps(values))
    Evts = EBusGetMatchingEvents(event_stream,
                                 object='stake_linking',
                                 values=values)
    assert Evts != [], "No events from event bus"

    return


@then("we get the STATUS_ACCEPTED unstake event from vega event bus")
def test_check_finalised_unstake_event(EBusGetMatchingEvents,
                                       event_stream,
                                       context
                                       ):
    values = {
        'status': 'STATUS_ACCEPTED',
        'party': context["wallet_public_key"],
        'amount': str(context["unstaked_tokens"]),
        'type': 'TYPE_UNLINK'

    }
    LOGGER.info("Searching events for %s" % values)
    Evts = EBusGetMatchingEvents(event_stream,
                                 object='stake_linking',
                                 values={
                                     'status': 'STATUS_ACCEPTED',
                                     'party': context["wallet_public_key"],
                                     'amount': str(context["unstaked_tokens"]),
                                     'type': 'TYPE_UNLINK'
                                 }
                                 )
    assert Evts != [], "unable to match withdrawal STATUS_ACCEPTED event"

    return


# @when("confirm the current staked balance after unstaking has been reduced")
# def test_get_eth_current_staked_balance_after_withdrawal(stakingBridgeBalance,
#                                                          fix_bridge_instance,
#                                                          context):
#     balance = stakingBridgeBalance(fix_bridge_instance,
#                                    context["test_eth_account1"],
#                                    vega_pub_key=context["wallet_public_key"])
#     assert balance == 0, "Staking token balance for public key is not zero"
#     return balance


@when("we <unstake> the tokens")
def test_withdraw_stake_from_bridge(approveTransaction,
                                    context, grpc_stub_trd_data,
                                    removeStakeFromStakingBridge,
                                    fix_bridge_instance,
                                    fix_token_instance,
                                    fix_bridge_checksum,
                                    random_token_amount,
                                    unstake):
    unstake_tokens = random_token_amount(fix_token_instance, fixed=unstake)
    stake_receipt, txn_hash = removeStakeFromStakingBridge(fix_bridge_instance,
                                                           unstake_tokens,
                                                           context["wallet_public_key"],
                                                           context["test_eth_account1"])
    assert stake_receipt.status == 1
    context['unstake_logs'] = {'stake_receipt': stake_receipt, 'txn_hash': txn_hash}
    context["staked_tokens"] = context["staked_tokens"] - unstake_tokens
    context["unstaked_tokens"] = unstake_tokens
    return test_withdraw_stake_from_bridge


@when("we <transfer_stake> to another ethereum account")
def test_stake_transfer(fix_bridge_instance,
                        transferStake,
                        context,
                        transfer_stake,
                        random_token_amount,
                        fix_token_instance):
    staked_tokens = context["staked_tokens"]
    trf_tokens = random_token_amount(fix_token_instance, fixed=transfer_stake)
    stake_receipt, txn_hash = transferStake(fix_bridge_instance,
                                            trf_tokens,
                                            context["wallet_public_key"],
                                            context["test_eth_account1"],
                                            context["test_eth_account2"])
    assert stake_receipt.status == 1
    LOGGER.info("Transferred %s VEGA tokens from %s eth_account to %s eth_account" %
                (trf_tokens, context["test_eth_account1"], context["test_eth_account2"]))
    context['stake_transfer_logs'] = {'stake_receipt': stake_receipt, 'txn_hash': txn_hash}

    return


@when("we wait for confirmation of the transfer on the core")
def test_wait_for_confirmation(grpc_stub_trd_data):
    return


@then("we confirm the <from_balance> and <to_balance> on the eth_accounts")
def test_check_transfer_balances(fix_bridge_instance,
                                 context,
                                 stakingBridgeBalance,
                                 random_token_amount,
                                 from_balance,
                                 to_balance,
                                 fix_token_instance):
    from_eth_balance = stakingBridgeBalance(fix_bridge_instance, context["test_eth_account1"],
                                            vega_pub_key=context["wallet_public_key"])
    LOGGER.info("Balance of 'from' eth_account %s is %s" % (context["test_eth_account1"],
                                                            from_eth_balance))
    assert from_eth_balance == random_token_amount(fix_token_instance, fixed=from_balance)

    to_eth_balance = stakingBridgeBalance(fix_bridge_instance, context["test_eth_account2"],
                                          vega_pub_key=context["wallet_public_key"])
    LOGGER.info("Balance of 'to' eth_account %s is %s" % (context["test_eth_account2"],
                                                          to_eth_balance))
    assert to_eth_balance == random_token_amount(fix_token_instance, fixed=to_balance)
    return from_balance, to_balance


@given("we get the list of available nodes and identify one for use")
def test_get_node_info(context, get_node_details):
    context['nodes'] = get_node_details(node=0)
    context['node_id'] = context['nodes'].get("id")
    return


@given("we total all delegation balances for the all nodes")
def test_total_balances(context, get_node_details):
    # bal = 0
    party_node_balance = 0
    total_delegation_for_node = 0
    total_delegation_in_circulation = 0
    node_details = get_node_details()
    for n in node_details:
        total_delegation_in_circulation += int(n["stakedTotal"])
        if n["id"] == context["node_id"]:
            total_delegation_for_node += int(n["stakedTotal"])
            # for p in n["delegations"]:
            #     if p["party"] == context["wallet_public_key"]:
            #         party_node_balance = int(p["amount"])
            #         break

    context["total_delegation_in_circulation"] = total_delegation_in_circulation
    context["total_delegation_for_node"] = total_delegation_for_node

    return


@when("we confirm the vega delegation_balance event and confirm ok")
def test_get_delegate_events(EBusGetMatchingEvents, event_stream, context):
    tokens = str(context["proposed_party_node_balance"])
    node_id = context['nodes'].get("id")

    LOGGER.info("Searching for event node:%s pk:%s amt:%s" % (node_id, context["wallet_public_key"], tokens))

    stream = context["ebus_evnts_delegate"]
    Evts = EBusGetMatchingEvents(stream,
                                 object='delegation_balance',
                                 values={"party": context["wallet_public_key"],
                                         "amount": str(tokens),
                                         "nodeId": node_id}
                                 )
    assert Evts != [], "No matching delegation events from event bus"
    return


@given("we check the epoch length to 1m")
async def test_set_low_epoch(context, getEpochData, pause_until_new_epoch, UpdateNetworkParam, CheckNetworkParam):
    await UpdateNetworkParam(
        proposer=context["stake_holders"][0],
        voter=context["stake_holders"][1],
        keyChange="validators.epoch.length",
        valChange="1m",
    )
    CheckNetworkParam('validators.epoch.length', '1m')
    pause_until_new_epoch()
    return


@given("we check the core has seen the staking balance")
def test_check_staking_balance_on_core(get_parties_stake, context):
    LOGGER.info("Waiting for core to recognise partyStake stake_tokens pubkey %s" % context["wallet_public_key"])
    c = 0
    start = time.time()
    found = False
    stake = []
    while c < 30:
        stake = get_parties_stake(partyId=context["wallet_public_key"])
        if int(stake['currentStakeAvailable']) == int(context["staked_tokens"]):
            found = True
            break
        else:
            time.sleep(1)
            LOGGER.info(
                "currentStakeAvailable=%s, %s secs elapsed" % (stake['currentStakeAvailable'], time.time() - start))
            c += minVal
    assert found, "partyStake not updated on core"
    LOGGER.info("Core has been updated with currentStakeAvailable %s" % stake['currentStakeAvailable'])

    return


@when("we submit the delegation to a party and node in the network for <delegated_tokens>")
def test_submit_delegation_command(Delegate_Submission, context, staked_amount, delegated_tokens, random_token_amount,
                                   fix_token_instance):
    node_details = context['nodes']
    context["delegated_tokens"] = random_token_amount(fix_token_instance, fixed=delegated_tokens)
    resp = Delegate_Submission(node_details.get('id'), context['trader'],
                               str(context["delegated_tokens"]).encode('utf-8'))
    if "errors" in resp:
        return False
    return


@given("we get the historic stake balances for the target node")
def test_confirm_node_balances_before_delegation(get_node_details, context, random_token_amount):
    node_details = get_node_details()
    for n in node_details:
        if n["id"] == context["node_id"]:
            node_details = n
            break

    stakedByOperator = int(node_details['stakedByOperator'])
    stakedByDelegator = int(node_details['stakedByDelegates'])
    stakedTotal = int(node_details['stakedTotal'])
    context["node_balances_pre_delegation"] = {'stakedByOperator': stakedByOperator,
                                               'stakedByDelegator': stakedByDelegator,
                                               'stakedTotal': stakedTotal}

    LOGGER.info("historic node balance stakedByDelegator: %s" % stakedByDelegator)
    LOGGER.info("historic node balance stakedByOperator: %s" % stakedByOperator)
    LOGGER.info("historic node balance stakedTotal: %s" % stakedTotal)

    return


@when("we confirm the staked balances on the node after delegation")
def test_confirm_node_balances_after_delegation(get_node_details, context):
    prev_stakedByOperator = context["node_balances_pre_delegation"].get('stakedByOperator')
    prev_stakedByDelegator = context["node_balances_pre_delegation"].get('stakedByDelegator')
    prev_stakedTotal = context["node_balances_pre_delegation"].get('stakedTotal')

    LOGGER.info("node balances pre delegation stakedByDelegator: %s" % prev_stakedByDelegator)
    LOGGER.info("node balances pre delegation stakedByOperator: %s" % prev_stakedByOperator)
    LOGGER.info("node balances pre delegation stakedTotal: %s" % prev_stakedTotal)

    node_details = get_node_details()
    for n in node_details:
        if n["id"] == context["node_id"]:
            node_details = n
            for p in n["delegations"]:
                if p["party"] == context["wallet_public_key"]:
                    assert int(p["amount"]) == int(context["proposed_party_node_balance"])
            break

    stakedByOperator = int(node_details['stakedByOperator'])
    stakedByDelegator = int(node_details['stakedByDelegates'])
    stakedTotal = int(node_details['stakedTotal'])

    LOGGER.info("node balances post delegation now stakedByDelegator: %s" % stakedByDelegator)
    LOGGER.info("node balances post delegation now stakedByOperator: %s" % stakedByOperator)
    LOGGER.info("node balances post delegation now stakedTotal: %s" % stakedTotal)

    assert stakedByDelegator == context["proposed_total_node_balance"]

    context["node_balances_post_delegation"] = {'stakedByOperator': stakedByOperator,
                                                'stakedByDelegator': stakedByDelegator,
                                                'stakedTotal': stakedTotal}
    return


@then("we confirm the delegation balance for the party for the given node has updated")
def test_confirm_party_balances_after_delegation():
    return


@when("we apply the competitionlevel factor and use existing party node balance")
def test_apply_reward_factor(context):
    total_delegation_in_circulation = int(context["total_delegation_in_circulation"])
    total_delegation_for_node = int(context["total_delegation_for_node"])
    user_tokens = int(context["delegated_tokens"])
    max_per_node = int(math.floor(total_delegation_in_circulation + int(context["delegated_tokens"])) / 5)

    context["delegated_tokens"] = min(user_tokens, max(0, max_per_node - total_delegation_for_node))
    context["proposed_total_node_balance"] = total_delegation_for_node + context["delegated_tokens"]
    context["proposed_party_node_balance"] = context["delegated_tokens"]

    LOGGER.info("total_delegation_in_circulation %s" % total_delegation_in_circulation)
    LOGGER.info("total_delegation_for_node %s" % total_delegation_for_node)
    LOGGER.info("max_per_node %s" % max_per_node)
    LOGGER.info("proposed_total_node_balance %s" % context["proposed_total_node_balance"])
    LOGGER.info("proposed_party_node_balance %s" % context["proposed_party_node_balance"])
    return


@when("the parties delegation details including balance are correct")
def test_delegations_endpoint(get_api_delegations, context):
    party = context['wallet_public_key']
    delegation_details = get_api_delegations(party)["delegations"]
    for d in delegation_details:
        assert party == d["party"]
        assert context['nodes'].get("id") == d["nodeId"]
        assert context["delegated_tokens"] == int(d["amount"])
        assert d["epochSeq"] != ""
        LOGGER.info(d)

    return test_delegations_endpoint


@then("using <undelegate_tokens> submit a undelegate command to a party and node in the network")
def test_submit_undelegate(undelegate_Submission,
                           context,
                           get_node_details,
                           grpc_stub_trd_data,
                           undelegate_tokens,
                           random_token_amount,
                           fix_token_instance):
    LOGGER.info("Submitting undelegation %s" % context['trader'])
    node_details = get_node_details()
    for n in node_details:
        if n["id"] == context["node_id"]:
            node_details = n
            break
    tokens = str(random_token_amount(fix_token_instance, fixed=undelegate_tokens))
    resp = undelegate_Submission(node_details.get('id'), context['trader'],
                                 tokens.encode('utf-8'))
    if "errors" in resp:
        return False
    context["undelegated_tokens"] = tokens
    return test_submit_undelegate


@then("we calculate the new expected balances after undelegation")
def test_calc_undelegated_bals(context):
    requested_undelegation = int(context["undelegated_tokens"])
    context["delegation_balance"] = max(0, int(context["proposed_party_node_balance"]) - requested_undelegation)
    context["node_balance"] = int(context["proposed_total_node_balance"]) - requested_undelegation
    LOGGER.info("delegation_balance %s" % context["delegation_balance"])
    LOGGER.info("node_balance %s" % context["node_balance"])
    return


@then("we confirm the node delegation balances (after the undelegation)")
def test_undelegate_stake_confirm(context, get_node_details):
    prev_stakedByOperator = context["node_balances_post_delegation"].get('stakedByOperator')
    prev_stakedByDelegator = context["node_balances_post_delegation"].get('stakedByDelegator')
    prev_stakedTotal = context["node_balances_post_delegation"].get('stakedTotal')

    LOGGER.info("node balances post delegation stakedByDelegator: %s" % prev_stakedByDelegator)
    LOGGER.info("node balances post delegation stakedByOperator: %s" % prev_stakedByOperator)
    LOGGER.info("node balances post delegation stakedTotal: %s" % prev_stakedTotal)

    undelegated_tokens = context["undelegated_tokens"]
    LOGGER.info("Undelegated %s tokens" % undelegated_tokens)

    node_details = get_node_details()
    for n in node_details:
        if n["id"] == context["node_id"]:
            node_details = n
            for p in node_details["delegations"]:
                if p["party"] == context["wallet_public_key"]:
                    party_node_balance = p["amount"]
            break

    # can we assert the party/node balance after undelegation

    stakedByOperator = int(node_details['stakedByOperator'])
    stakedByDelegator = int(node_details['stakedByDelegates'])
    stakedTotal = int(node_details['stakedTotal'])

    LOGGER.info("node balances post undelegation stakedByDelegator: %s" % stakedByDelegator)
    LOGGER.info("node balances post undelegation stakedByOperator: %s" % stakedByOperator)
    LOGGER.info("node balances post undelegation stakedTotal: %s" % stakedTotal)

    assert (prev_stakedByDelegator - stakedByDelegator) == int(undelegated_tokens)

    context["node_balances_post_undelegation"] = {'stakedByOperator': stakedByOperator,
                                                  'stakedByDelegator': stakedByDelegator,
                                                  'stakedTotal': stakedTotal}

    return


@given("we unstake the staked balance to begin the tests")
def test_unstake_all_tokens(test_get_eth_current_staked_balance,
                            removeStakeFromStakingBridge,
                            fix_bridge_instance,
                            context):
    if test_get_eth_current_staked_balance != 0:
        test_eth_account1 = context["test_eth_account1"]
        pubkey = context['wallet_public_key']
        unstake_bal = test_get_eth_current_staked_balance
        stake_receipt, txn_hash = removeStakeFromStakingBridge(fix_bridge_instance,
                                                               unstake_bal,
                                                               pubkey,
                                                               test_eth_account1)
        assert stake_receipt.status == 1
    return


@given("we pause for a new epoch")
async def test_pause_for_epoch_given(getEpochData, pause_until_new_epoch):
    pause_until_new_epoch()
    return


@when("we pause for a new epoch")
def test_pause_for_epoch_when(getEpochData, pause_until_new_epoch):
    pause_until_new_epoch()
    return


@then("we pause for a new epoch after undelegation")
def test_pause_for_epoch_then(getEpochData, pause_until_new_epoch, context):
    new_epoch = getEpochData().epoch.seq
    context["epoch_first_rewards"] = new_epoch
    pause_until_new_epoch()
    return


@then("we pause for a new epoch to see rewards")
def test_pause_epoch_rewards(getEpochData, pause_until_new_epoch):
    pause_until_new_epoch()
    return


@when("we reduce the delegation balance according to the max delegation competitionLevel")
def test_apply_competitionlevel_factor(GetNetworkParams, context):
    key = "reward.staking.delegation.competitionLevel"
    resp = GetNetworkParams()
    paramVal = [x["value"] for x in resp["networkParameters"] if x["key"] == key]
    return


@then("we get the post undelegation delegation_balance event and confirm new balance reflected")
def test_events_after_undelegate(EBusGetMatchingEvents, event_stream, context):
    node_id = context['nodes'].get("id")
    stream = context["ebus_evnts_delegate"]
    tokens = str(context["delegation_balance"])
    LOGGER.info("Searching for event node:%s pk:%s amt:%s" % (node_id, context["wallet_public_key"], tokens))

    Evts = EBusGetMatchingEvents(stream,
                                 object='delegation_balance',
                                 values={"party": context["wallet_public_key"],
                                         "amount": tokens,
                                         "nodeId": node_id}, debug=True
                                 )
    assert Evts != [], "unable to find undelegation balance event"
    return


@given("vega event bus stream is open to listen to delegations")
async def test_listen_for_delegations(grpc_stub_trd_data, context):
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Delegation")["Val"]
    ]
    ebus_evnts = conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, context, tmout=200
    )
    context["ebus_evnts_delegate"] = ebus_evnts
    LOGGER.info("Delegate stream started....")
    return test_listen_for_delegations


@given("vega event bus stream is open to listen to rewards")
async def test_setup_listener_for_rewards(context, grpc_stub_trd_data):
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Rewards")["Val"]
    ]
    ebus_evnts = conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, context, tmout=240
    )
    context["ebus_evnts_rewards"] = ebus_evnts
    LOGGER.info("Reward stream started....")
    return test_setup_listener_for_rewards


@given("we load the genesis rewards params required for calcs")
def test_load_rewards_params(context, get_api_asset_reward_pool):
    with open(ROOT_DIR / 'docker/zero-genesis.json') as f:
        genesis = json.load(f)
        np = genesis["app_state"]["network_parameters"]
        context["delegatorShare"] = np["reward.staking.delegation.delegatorShare"]
        context["payoutFraction"] = np["reward.staking.delegation.payoutFraction"]
        context["rewardAsset"] = np["reward.asset"]
        context["rewardAssetId"] = get_api_asset_reward_pool(context["rewardAsset"])["asset"]
    return


@given("we wait for the start of a new epoch to get the reward pool")
def test_start_new_epoch(pause_until_new_epoch, context, get_api_asset_reward_pool):
    pause_until_new_epoch()
    rewardPool = get_api_asset_reward_pool(context["rewardAsset"])["balance"]
    context["rewardPool"] = rewardPool
    LOGGER.info(f"Reward Pool {rewardPool}")
    return


@then("we calculate the expected rewards")
def test_calc_rewards(context, grpc_stub_trd_data):
    rewardPool = Decimal(context["rewardPool"])
    payoutFraction = Decimal(context["payoutFraction"])
    epoch_data = grpc_stub_trd_data.GetEpoch(Empty())

    LOGGER.info(f"epoch data {epoch_data}")

    new_epoch_seq = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
    rewardPoolFrac = rewardPool * payoutFraction
    share = context["delegatorShare"]

    LOGGER.info(f"rewardPool {rewardPool}")
    LOGGER.info(f"payoutFraction {payoutFraction}")

    del_reward_share = Decimal(int(context["delegation_balance"]) / Decimal(context["node_balance"]))
    del_reward_percent = 100 * Decimal(share) * Decimal(0.5) * del_reward_share
    del_reward_amount = Decimal(rewardPoolFrac * del_reward_percent) / 100

    LOGGER.info(f"delegatorShare {share}")
    LOGGER.info(f"del_reward_share (delegation_balance / node_balance) ({del_reward_share}")
    LOGGER.info(f"del_reward_percent (delegatorShare * 1 * del_reward_share) {del_reward_percent}")
    LOGGER.info(f"del_reward_amount (rewardPoolFrac * del_reward_percent) / 100) {del_reward_amount}")

    val_reward_amount = Decimal(rewardPoolFrac - del_reward_amount)
    val_reward_percent = format(100 - float(del_reward_percent), '.6f')

    LOGGER.info(f"val_reward_amount (rewardPoolFrac - del_reward_amount) {val_reward_amount}")
    LOGGER.info(f"val_reward_percent (100 - float(del_reward_percent){val_reward_percent}")

    context["del_reward_amount"] = format(del_reward_amount, '.0f')
    context["val_reward_amount"] = format(val_reward_amount, '.0f')
    context["del_reward_percent"] = format(del_reward_percent, '.6f')
    context["val_reward_percent"] = val_reward_percent

    LOGGER.info(f"Rewards for epoch {new_epoch_seq}")
    LOGGER.info("rewardPoolFrac %s" % rewardPoolFrac)
    LOGGER.info("del_reward_share %s" % del_reward_share)
    LOGGER.info("del_reward_percent %s" % del_reward_percent)
    LOGGER.info("del_reward_amount %s" % del_reward_amount)

    return


@then("we listen for expected reward payout events for the delegated node")
def test_Listen_reward_events(EBusGetMatchingEvents, ContractEventStreamCheck, context):
    stream = context["ebus_evnts_rewards"]
    LOGGER.info("Searching for party/node rewards events")
    Evts = EBusGetMatchingEvents(stream,
                                 object='reward_payout',
                                 towait=120)
    assert Evts != [], "unable to find reward_payout balance events"

    values = {"party": context["wallet_public_key"],
              "asset": context["rewardAssetId"],
              "amount": context["del_reward_amount"],
              "percentOfTotalReward": context["del_reward_percent"],
              "epochSeq": str(context["epoch_first_rewards"])}
    LOGGER.info("Searching for event values:%s" % values)
    found = ContractEventStreamCheck(Evts, 'reward_payout', values)
    assert not found, "Unable to locate %s" % values
    LOGGER.info("Found reward event %s" % values)

    Evts = EBusGetMatchingEvents(stream,
                                 object='reward_payout',
                                 towait=60)

    values = {"party": context["node_id"],
              "asset": context["rewardAssetId"],
              "amount": str(context["val_reward_amount"]),
              "percentOfTotalReward": context["val_reward_percent"]
              }
    LOGGER.info("Searching for event values:%s" % values)
    found = ContractEventStreamCheck(stream,
                                     object='reward_payout',
                                     values=values)
    assert not found, "Unable to locate %s" % values
    LOGGER.info("Found reward event %s" % values)
    return


@then("we get the parties account balance")
def test_parties_account_balance(context, get_api_accounts):
    response = get_api_accounts(partyId=context['wallet_public_key'])

    return


@then("we check reward <asset_balance> in the parties account")
def test_rewards_balance(context):
    return


@given("Validator is given reward.staking.delegation.minimumValidatorStake")
async def test_issue_to_validator(issueToken,
                            random_token_amount,
                            fix_contract_info,
                            getTokenWalletBalance,
                            GetNetworkParams,
                            context):
    val_eth_wallet = context["test_eth_account1"]
    params = GetNetworkParams()
    nps = params["networkParameters"]
    min_stake_tokens = int([x["value"] for x in nps if
         x["key"] == "spam.protection.delegation.min.tokens"][0])
    context["val_tokens"] = min_stake_tokens
    context["val_eth_wallet"] = val_eth_wallet

    await issueToken(min_stake_tokens, fix_contract_info['token'][0], val_eth_wallet, context["main_eth_account"])
    bal = getTokenWalletBalance(fix_contract_info['token'][0], val_eth_wallet)
    assert bal > 0, f"No token balance in validators wallet?"
    return


@given("validator associates this $VEGA to their Vega key")
async def test_stake_validator(approveTransaction,
                               stakingBridgeBalance,
                               fix_token_instance,
                               fix_bridge_checksum,
                               fix_bridge_instance,
                               the_wallet_public_key,
                               context,
                               stakeAssetToStakingBridge,
                               random_token_amount,
                               GetNetworkParams,
                               get_node_details):
    tokens = context["val_tokens"]
    node = get_node_details(node=0)
    context["validator_node"] = node
    pubkey = node.get("pubKey")
    context["val_pubkey"] = pubkey
    eth_wallet = context["val_eth_wallet"]

    before_balance = stakingBridgeBalance(fix_bridge_instance, eth_wallet,
                                       vega_pub_key=pubkey)

    approve_receipt = await approveTransaction(fix_token_instance,
                                               fix_bridge_checksum,
                                               tokens,
                                               eth_wallet)
    assert approve_receipt.status == 1
    stake_receipt = stakeAssetToStakingBridge(fix_bridge_instance,
                                              tokens,
                                              pubkey,
                                              eth_wallet)
    assert stake_receipt.status == 1
    trf_balance = stakingBridgeBalance(fix_bridge_instance, eth_wallet,
                                       vega_pub_key=pubkey)
    assert before_balance + tokens == trf_balance, f"Staked balance mismatch {trf_balance} {tokens}"
    LOGGER.info(f"Staked VEGA tk={tokens} to staking bridge ew={eth_wallet} vpk={pubkey}")
    return


@given("validator self-delegates to their node")
async def test_validator_self_delegates(context,
                                        Delegate_Submission,
                                        wallet_sign_submit_txn_v2):
    node_id = context["validator_node"].get('id')
    amount = context["val_tokens"]
    bytes_amount = str(amount).encode('utf-8')
    submission = cmd.DelegateSubmission(node_id=node_id, amount=bytes_amount)
    req = {
        'delegateSubmission': MessageToDict(submission, including_default_value_fields=True)
    }
    trader = await conftest.stringRand(10)
    context["walletsPubKeys"][trader] = context["val_pubkey"]
    # passphrase = await conftest.stringRand(10)
    # wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    # r = wcli.create(walletname=trader, passphrase=passphrase)
    # assert r.status_code == 200
    # r = wcli.login(walletname=trader, passphrase=passphrase)
    # assert r.status_code == 200
    # r = wcli.importMnemonic(walletname=trader, passphrase=passphrase)
    # assert r.status_code == 200
    # r = wcli.generatekey(passphrase, [])
    # assert r.status_code == 200
    context["validator_trader"] = trader
    resp = wallet_sign_submit_txn_v2(trader, req)
    if "errors" in resp:
        return False
    return


@then("validator observes reward paid into their Vega general account")
def test_validator_reward_balance(grpc_stub_trd_data, context):
    pk = context["val_pubkey"]
    request = trd.PartyAccountsRequest(party_id=pk)
    response = grpc_stub_trd_data.PartyAccounts(request)
    reward = 0
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        i = 0
        for i in range(0, len(jsons["accounts"])):
            if "type" in jsons["accounts"][i]:
                if jsons["accounts"][i]["type"] == "GENERAL" and (
                        jsons["accounts"][i]["asset"] is not None
                ):
                    reward = 0

    context["reward_balance"] = reward
    return


@then("validator withdraws the reward via the ERC20 bridge into a Ropsten ethereum wallet of their choice")
async def test_validator_withdraws(context,
                             WithdrawAsset,
                             fix_return_erc20_asset_id,
                             EBusGetMatchingEvents,
                             grpc_stub_trd_data,
                             ERC20Withdrawal):

    pk = context["val_pubkey"]
    trader = context["validator_trader"]
    tokens = context["val_tokens"]
    eth_wallet = context["val_eth_wallet"]
    reward_balance = context["reward_balance"]

    evtBusTypeList = [conftest.busEventTypeDict.get("Withdrawal")["Val"]]
    ebus_evnts = conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, context, tmout=40
    )

    ERC20_asset, ERC20_asset_id = fix_return_erc20_asset_id
    # sign withdraw submission
    await WithdrawAsset(trader=trader,
                        assetId=ERC20_asset_id,
                        amount=reward_balance,
                        erc20_address=eth_wallet)

    # obtain withdrawal Id from event
    ext_dict = {'erc20':
                    {'receiverAddress': eth_wallet}}
    open_event = {
        'status': 'STATUS_OPEN',  # STATUS_OPEN
        'partyId': pk,
        'asset': ERC20_asset_id,
        'amount': str(reward_balance),
        'ext': ext_dict
    }
    LOGGER.info(f"Search event stream for {open_event}")
    Evts = EBusGetMatchingEvents(ebus_evnts,
                                 object='withdrawal',
                                 values=open_event, debug=True)

    assert len(Evts) == 1, "unable to match withdrawal STATUS_OPEN event"

    LOGGER.info("Found withdrawal event %s" % Evts)

    request = trd.ERC20WithdrawalApprovalRequest(withdrawal_id=Evts[0].withdrawal.id)
    LOGGER.info("ERC20WithdrawalApprovalRequest %s" % request)

    c = 0
    while True:
        try:
            response_ERC20_vega = grpc_stub_trd_data.ERC20WithdrawalApproval(request)
            break
        except Exception as err:
            LOGGER.info("Error retrieving response from grpc %s" % err)
            c += 1
            if c > 20:
                LOGGER.info("Giving up")
                sys.exit(1)
            time.sleep(1)
            continue

    LOGGER.info("ERC20WithdrawalApproval response %s" % response_ERC20_vega)

    withdrawal_logs = await ERC20Withdrawal(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=pk,
        response_ERC20_vega=response_ERC20_vega,
        test_eth_account=eth_wallet
    )



import time
import pytest
import vegaapiclient.generated.vega.events.v1 as events
from pytest_bdd import given, when, then, scenario, scenarios
from CoreTesting import conftest
import logging

LOGGER = logging.getLogger(__name__)


scenarios("../features/staking_delegation.feature")


# @pytest.mark.stakebdd
@scenario("../features/staking_delegation.feature", "Stake ERC20 Token and confirm balances and events")
def test_Stake_ERC20_Token_and_confirm_balances_and_events():
    pass


# @pytest.mark.stakebdd
@scenario("../features/staking_delegation.feature", "Transfer Stake Token and confirm balances and events")
def test_Transfer_Stake_Token_and_confirm_balances_and_events():
    pass


# @pytest.mark.stakebdd
@scenario("../features/staking_delegation.feature", "Unstake Tokens and confirm balances and events")
def test_Unstake_Tokens_and_confirm_balances_and_events():
    pass


@pytest.mark.stakebdd
@scenario("../features/staking_delegation.feature", "Delegate and Undelegate stake to a valid party on valid node")
def test_Delegate_and_Undelegate_stake_to_a_valid_party_on_valid_node():
    pass


@given("Create web3 token and staking bridge instances for token and staking bridge")
def test_create_instances(fix_web3_instance, context):
    web3_instances = {
        'token': fix_web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
        'bridge': fix_web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
    }
    context['web3_instances'] = web3_instances
    return


@given("Create vega user wallet and pubic key")
def test_prepare_users_wallets(wallet_create_auth, context):
    r_user = conftest.stringRand(10)
    wallet_public_key = wallet_create_auth(r_user, conftest.good_pass)
    pytest.walletsPubKeys[r_user] = wallet_public_key
    context['wallet_public_key'] = wallet_public_key
    context['trader'] = r_user
    return


@given("establish eth accounts for test")
def test_establish_eth_accounts(fix_all_eth_accounts, context):
    main_eth_account = fix_all_eth_accounts[0]
    from_eth_account = fix_all_eth_accounts[1]
    to_eth_account = fix_all_eth_accounts[2]
    context['from_eth_account'] = from_eth_account
    context['to_eth_account'] = to_eth_account
    context['main_eth_account'] = main_eth_account
    return


@given("vega event bus stream is open")
async def test_vega_event_stream(grpc_stub_trd_data, context):
    evtBusTypeList = [conftest.busEventTypeDict.get("Staking")["Val"]]
    ebus_evnts = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=50
    )
    context["ebus_evnts"] = ebus_evnts
    return test_vega_event_stream


@given("vega event bus stream is open for transfer")
async def test_vega_event_stream_trf(grpc_stub_trd_data, context):
    evtBusTypeList = [conftest.busEventTypeDict.get("Staking")["Val"]]
    ebus_evnts = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=50
    )
    context["ebus_evnts"] = ebus_evnts
    return test_vega_event_stream_trf


@given("Stake balance exists on staking contract")
async def test_check_stake_balance_for_trf(approveTransaction, stakingBridgeBalance, token_instance, bridge_checksum,
                                     bridge_instance, from_eth_account,
                                     the_wallet_public_key, context, stakeAssetToStakingBridge):


    tokens = context["eth_beginning_balance"]
    approve_receipt = await approveTransaction(token_instance, bridge_checksum,
                                        tokens, from_eth_account)
    assert approve_receipt.status == 1

    stake_receipt, txn_hash = stakeAssetToStakingBridge(bridge_instance,
                                                        tokens,
                                                        the_wallet_public_key,
                                                        from_eth_account)
    assert stake_receipt.status == 1
    context['stake_logs'] = {'stake_receipt': stake_receipt, 'txn_hash': txn_hash}

    trf_balance = stakingBridgeBalance(bridge_instance, from_eth_account,
                                       vega_pub_key=the_wallet_public_key)
    context["staked_tokens"] = tokens
    assert trf_balance == tokens, "Staked balance mismatch"
    return trf_balance


@given('mint a random number of tokens and confirm balance')
async def test_mint_eth_token_if_zero(fix_w3, random_token_amount, token_instance, getTokenWalletBalance, from_eth_account,
                                      issueToken, context):
    # bal = await getTokenWalletBalance(token_instance, from_eth_account)
    issueToken(random_token_amount(token_instance), token_instance, from_eth_account)
    bal = await getTokenWalletBalance(token_instance, from_eth_account)
    assert bal > 0
    context['eth_beginning_balance'] = bal
    return


@given("we get the eth account balance")
async def test_get_eth_balance(getTokenWalletBalance, token_instance, from_eth_account):
    bal = await getTokenWalletBalance(token_instance, from_eth_account)
    return bal


@given("we get the current staked balance")
def test_get_eth_current_staked_balance(stakingBridgeBalance, bridge_instance, from_eth_account, the_wallet_public_key):
    balance = stakingBridgeBalance(bridge_instance, from_eth_account,
                                   vega_pub_key=the_wallet_public_key)
    return balance


# @given("we get the current staked balance again after transfer")
# def test_get_eth_current_staked_balance(stakingBridgeBalance, bridge_instance, to_eth_account, the_wallet_public_key):
#     balance = stakingBridgeBalance(bridge_instance, to_eth_account,
#                                    vega_pub_key=the_wallet_public_key)
#     return balance


@given("we use the bridge contract to approve the deposit of the new eth token balance")
async def test_approve(context, token_instance, bridge_checksum, approveTransaction, eth_beginning_balance,
                       from_eth_account):
    stake_amount = eth_beginning_balance
    context["staked_amount"] = stake_amount
    response = await approveTransaction(token_instance, bridge_checksum,
                                        stake_amount, from_eth_account)
    assert response.status == 1
    time.sleep(3)
    return


@when("we use the bridge contract to stake the eth token balance")
def test_bridge_stake_token(context, stakeAssetToStakingBridge, eth_beginning_balance, bridge_instance,
                            the_wallet_public_key, from_eth_account):
    stake_receipt, txn_hash = stakeAssetToStakingBridge(bridge_instance,
                                                        eth_beginning_balance,
                                                        the_wallet_public_key,
                                                        from_eth_account)
    assert stake_receipt.status == 1
    context['stake_logs'] = {'stake_receipt': stake_receipt, 'txn_hash': txn_hash}
    return


@then("confirm the eth account balance has been reduced and the staking balance has been increased")
def test_confirm_eth_account_balance(bridge_instance,
                                     test_get_eth_current_staked_balance,
                                     stakingBridgeBalance,
                                     staked_amount,
                                     from_eth_account,
                                     the_wallet_public_key):
    new_balance = stakingBridgeBalance(bridge_instance, from_eth_account,
                                       vega_pub_key=the_wallet_public_key)
    assert test_get_eth_current_staked_balance + staked_amount == new_balance, "Staking Bridge balance has not been increased"
    return


@then("we get the stake deposited event logs and confirm content")
def test_get_deposited_event_logs(get_contract_deposit_trx_receipt, bridge_instance, context, from_eth_account,
                                  the_wallet_public_key, staked_amount):
    logs = get_contract_deposit_trx_receipt(bridge_instance, context['stake_logs']['stake_receipt'])
    logs_args = logs[0].get("args")
    log_dict = dict(logs_args)
    assert log_dict.get("amount") == staked_amount
    assert log_dict.get("user") == from_eth_account
    assert bytearray(log_dict.get("vega_public_key")).hex() == the_wallet_public_key
    return log_dict


@when("we get the stake withdrawal event logs and confirm content")
def test_get_withdrawal_event_logs(get_contract_withdrawal_trx_receipt, bridge_instance, context, from_eth_account,
                                   the_wallet_public_key, staked_amount):
    logs = get_contract_withdrawal_trx_receipt(bridge_instance, context['unstake_logs']['stake_receipt'])
    logs_args = logs[0].get("args")
    log_dict = dict(logs_args)
    assert log_dict.get("amount") == staked_amount
    assert log_dict.get("user") == from_eth_account
    assert bytearray(log_dict.get("vega_public_key")).hex() == the_wallet_public_key
    return log_dict


@then("we get the STATUS_PENDING & STATUS_ACCEPTED stake event from vega event bus")
def test_check_finalised_stake_event(EBusGetAllEvents,
                                     event_stream,
                                     the_wallet_public_key,
                                     staked_amount,
                                     ContractEventStreamCheck):
    Evts = EBusGetAllEvents(event_stream)
    assert Evts != [], "No events from event bus"

    # chk events contain withdraw event STATUS_ACCEPTED
    finalised_event = {
        'status': str(events.events.StakeLinking.STATUS_PENDING),
        'party': the_wallet_public_key,
        'amount': str(staked_amount),
        'type': str(events.events.StakeLinking.TYPE_LINK)
    }
    found, match_event = ContractEventStreamCheck(Evts, 'stake_linking', finalised_event)
    assert found, "unable to match withdrawal STATUS_PENDING event"

    finalised_event = {
        'status': str(events.events.StakeLinking.STATUS_ACCEPTED),
        'party': the_wallet_public_key,
        'amount': str(staked_amount),
        'type': str(events.events.StakeLinking.TYPE_LINK)
    }
    found, match_event = ContractEventStreamCheck(Evts, 'stake_linking', finalised_event)
    assert found, "unable to match withdrawal STATUS_ACCEPTED event"

    return


@then("we get the STATUS_ACCEPTED unstake event from vega event bus")
def test_check_finalised_unstake_event(EBusGetAllEvents,
                                       event_stream,
                                       the_wallet_public_key,
                                       staked_amount,
                                       ContractEventStreamCheck):
    Evts = EBusGetAllEvents(event_stream)
    assert Evts != [], "No events from event bus"

    # chk events contain withdraw event STATUS_ACCEPTED
    finalised_event = {
        'status': str(events.events.StakeLinking.STATUS_PENDING),
        'party': the_wallet_public_key,
        'amount': str(staked_amount),
        'type': str(events.events.StakeLinking.TYPE_UNLINK)
    }
    found, match_event = ContractEventStreamCheck(Evts, 'stake_linking', finalised_event)
    assert found, "unable to match withdrawal STATUS_PENDING event"

    finalised_event = {
        'status': str(events.events.StakeLinking.STATUS_ACCEPTED),
        'party': the_wallet_public_key,
        'amount': str(staked_amount),
        'type': str(events.events.StakeLinking.TYPE_UNLINK)
    }
    found, match_event = ContractEventStreamCheck(Evts, 'stake_linking', finalised_event)
    assert found, "unable to match withdrawal STATUS_ACCEPTED event"

    return


@when("confirm the current staked balance after unstaking has been reduced")
def test_get_eth_current_staked_balance_after_withdrawal(stakingBridgeBalance, bridge_instance, from_eth_account,
                                                         the_wallet_public_key):
    balance = stakingBridgeBalance(bridge_instance, from_eth_account,
                                   vega_pub_key=the_wallet_public_key)
    assert balance == 0, "Staking token balance for public key is not zero"
    return balance


@given("we ensure there are some staked tokens")
async def test_setup_stake_for_unstaking(approveTransaction,
                                         stakeAssetToStakingBridge,
                                         issueToken,
                                         context, grpc_stub_trd_data,
                                         removeStakeFromStakingBridge,
                                         bridge_instance,
                                         token_instance,
                                         bridge_checksum,
                                         the_wallet_public_key,
                                         from_eth_account,
                                         random_token_amount):
    tokens = random_token_amount(token_instance)
    context["staked_amount"] = tokens
    issueToken(tokens, token_instance, from_eth_account)
    response = await approveTransaction(token_instance, bridge_checksum,
                                        tokens, from_eth_account)
    assert response.status == 1
    stake_receipt, txn_hash = stakeAssetToStakingBridge(bridge_instance,
                                                        tokens,
                                                        the_wallet_public_key,
                                                        from_eth_account)
    assert stake_receipt.status == 1

    evtBusTypeList = [conftest.busEventTypeDict.get("Staking")["Val"]]
    ebus_evnts = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=30
    )
    context["ebus_evnts"] = ebus_evnts
    return


@when("we unstake the tokens")
def test_withdraw_stake_from_bridge(approveTransaction,
                                    stakeAssetToStakingBridge,
                                    issueToken,
                                    context, grpc_stub_trd_data,
                                    removeStakeFromStakingBridge,
                                    bridge_instance,
                                    token_instance,
                                    bridge_checksum,
                                    the_wallet_public_key,
                                    from_eth_account,
                                    random_token_amount):
    staked_tokens = context["staked_amount"]
    stake_receipt, txn_hash = removeStakeFromStakingBridge(bridge_instance,
                                                           staked_tokens,
                                                           the_wallet_public_key,
                                                           from_eth_account)
    assert stake_receipt.status == 1
    context['unstake_logs'] = {'stake_receipt': stake_receipt, 'txn_hash': txn_hash}
    return test_withdraw_stake_from_bridge


@when("we transfer the stake to another ethereum account")
def test_stake_transfer(bridge_instance, transferStake, the_wallet_public_key, fix_all_eth_accounts,
                        from_eth_account,
                        to_eth_account,
                        context):
    staked_tokens = context["staked_tokens"]
    context["to_eth_account"] = fix_all_eth_accounts
    stake_receipt, txn_hash = transferStake(bridge_instance,
                                            staked_tokens,
                                            the_wallet_public_key,
                                            from_eth_account,
                                            to_eth_account)
    assert stake_receipt.status == 1
    context['stake_transfer_logs'] = {'stake_receipt': stake_receipt, 'txn_hash': txn_hash}

    return


@then("we see the balance transferred between the accounts")
def test_check_transfer_balances(bridge_instance, context, the_wallet_public_key, from_eth_account,
                                 to_eth_account, stakingBridgeBalance):
    from_balance = stakingBridgeBalance(bridge_instance, from_eth_account,
                                        vega_pub_key=the_wallet_public_key)
    staked_tokens = context["staked_tokens"]
    to_balance = stakingBridgeBalance(bridge_instance, to_eth_account,
                                      vega_pub_key=the_wallet_public_key)
    assert from_balance == 0, "From account still has non-zero staking balance after transfer"
    assert to_balance == int(staked_tokens), "To account does not contain staking balance after transfer"
    return from_balance, to_balance


@given("A party with existing stake amount")
async def test_nominator_party(grpc_stub_trd_data, stakeAssetToStakingBridge, approveTransaction, issueToken,
                               the_wallet_public_key, bridge_instance, bridge_checksum, random_token_amount,
                               token_instance, context, from_eth_account, main_eth_account):
    tokens = random_token_amount(token_instance)
    context["eth_beginning_balance"] = tokens
    issueToken(tokens, token_instance, from_eth_account, main_eth_account)

    response = await approveTransaction(token_instance, bridge_checksum,
                                        tokens, from_eth_account)
    assert response.status == 1
    stake_receipt = stakeAssetToStakingBridge(bridge_instance,
                                                        tokens,
                                                        the_wallet_public_key,
                                                        from_eth_account)
    assert stake_receipt.status == 1
    context["staked_amount"] = tokens
    evtBusTypeList = [conftest.busEventTypeDict.get("Staking")["Val"]]
    ebus_evnts = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=30
    )
    context["ebus_evnts"] = ebus_evnts
    return


@given("we get the list of available nodes")
def test_get_node_info(context, get_node_details):
    context['node_stake'] = get_node_details(node=0)
    return


@given("vega event bus stream is open for delegations")
async def test_vega_event_stream_delegations(grpc_stub_trd_data, context):
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Staking")["Val"],
        conftest.busEventTypeDict.get("Delegation")["Val"]
    ]
    ebus_evnts = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=50
    )
    context["ebus_evnts"] = ebus_evnts
    return test_vega_event_stream_delegations

@given("we check the epoch length to 5s")
async def test_set_low_epoch(context, UpdateNetworkParam, CheckNetworkParam):
    # epoch should be set in zero-genesis.json
    CheckNetworkParam('validators.epoch.length', '5s')


@when("we submit a delegation command to a party and node in the network")
def test_submit_delegation_command(Delegate_Submission, context, staked_amount):
    node_details = context['node_stake']
    resp = Delegate_Submission(node_details.get('id'), context['trader'], str(context["staked_amount"]).encode('utf-8'))
    if "errors" in resp:
        return False
    return


@then("we get the vega delegation events and confirm ok")
def test_get_delegate_events(EBusGetAllEvents, event_stream, ContractEventStreamCheck, context):
    Evts = EBusGetAllEvents(event_stream)
    assert Evts != [], "No events from event bus"

    pubkey = context['wallet_public_key']
    delegated_amt = str(context["staked_amount"])
    node_id = context['node_stake'].get("id")
    # chk events contain withdraw event STATUS_ACCEPTED
    finalised_event = {
        'status': str(events.events.StakeLinking.STATUS_ACCEPTED),
        'party': pubkey,
        'amount': str(delegated_amt),
        'type': str(events.events.StakeLinking.TYPE_LINK)
    }
    found, match_event = ContractEventStreamCheck(Evts, 'stake_linking', finalised_event)
    assert found, "unable to match withdrawal STATUS_ACCEPTED event"

    delegation_event = {
        'party': pubkey,
        'node_id': node_id,
        'amount': str(delegated_amt)
    }

    found, match_event = ContractEventStreamCheck(Evts, 'delegation_balance', delegation_event)
    assert found, "unable to match delegationBalance event"

    return

@then("we confirm the stake for the target node contains the correct total stake")
def test_confirm_node_balances_after_delegation(get_node_details):
    node_details = get_node_details(node=0)
    stakedByOperator = int(node_details['stakedByOperator'])
    stakedByDelegator = int(node_details['stakedByDelegates'])
    stakedTotal = int(node_details['stakedTotal'])
    assert stakedByOperator > 0
    return


@then("we confirm the delegation balance for the party for the given node has updated")
def test_confirm_party_balances_after_delegation():
    return


@then("the delegation rest endpoint holds the correct details including balance")
def test_delegations_endpoint(get_delegation_details, context):
    party = context['wallet_public_key']
    delegation_details = get_delegation_details(party)
    assert party == delegation_details["party"]
    assert context['node_stake'].get("id") == delegation_details["node"]
    assert context["staked_amount"] == delegation_details["amount"]
    assert delegation_details["epochSeq"] != ""
    return





@then("we submit a undelegate command to a party and node in the network")
def test_undelegate_stake(undelegate_Submission, context):
    node_details = context['node_stake']
    resp = undelegate_Submission(node_details.get('id'), context['trader'], str(context["staked_amount"]).encode('utf-8'))
    if "errors" in resp:
        return False
    return


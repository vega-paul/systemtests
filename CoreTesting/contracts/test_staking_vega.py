import pytest
from CoreTesting import conftest
from proto.vega import vega_pb2 as vega
from proto.vega import events as events
from web3 import Web3, HTTPProvider
from pytest_bdd import given, when, then, scenario, scenarios, parsers
import random

scenarios("../features/contracts.feature")


@pytest.fixture(scope='function')
def context():
    return {}


@pytest.fixture()
def random_token_amount(token_instance, w3):
    dps = token_instance.functions.decimals().call()
    tokens = random.getrandbits(20)
    return tokens


@pytest.fixture()
def event_stream(context):
    return context.get('ebus_evnts')


@pytest.fixture()
def bridge_instance(context):
    return context.get('web3_instances')['bridge'][0]


@pytest.fixture()
def token_instance(context):
    return context.get('web3_instances')['token'][0]


@pytest.fixture()
def bridge_checksum(context):
    return context.get('web3_instances')['bridge'][1]


@pytest.fixture()
def token_checksum(context):
    return context.get('web3_instances')['token'][1]


@pytest.fixture()
def w3(context):
    return context.get('web3_instances')['w3']


@pytest.fixture()
def the_wallet_public_key(context):
    return context.get('wallet_public_key')


@pytest.fixture()
def staked_amount(context):
    return context.get('staked_amount')


@pytest.fixture()
def eth_beginning_balance(context):
    return context.get('eth_beginning_balance')


@pytest.fixture()
def to_eth_account(context):
    return context.get("to_eth_account")


@pytest.fixture()
def from_eth_account(context):
    return context.get("from_eth_account")


# @pytest.fixture()
# def eth_account(w3, account=0):
#     accounts = w3.eth.get_accounts()
#     return accounts[account]


@pytest.fixture()
def all_eth_accounts(w3):
    return w3.eth.get_accounts()


# @pytest.mark.stakebdd
@scenario("../features/contracts.feature", "Stake ECR20 Token and confirm balances and events")
def test_stake_tokens():
    pass


# @pytest.mark.stakebdd
@scenario("../features/contracts.feature", "Transfer Stake Token and confirm balances and events")
def test_transfer_stake_tokens():
    pass


@pytest.mark.stakebdd
@scenario("../features/contracts.feature", "Unstake Tokens and confirm balances and events")
def test_transfer_unstake_tokens():
    pass


@pytest.mark.stakebdd
@scenario("../features/contracts.feature", "Nominate stake to a valid party on valid node")
def test_stake_nominate():
    pass


@given("Create web3 token and staking bridge instances for token and staking bridge")
def test_create_instances(fix_web3_instance, context):
    w3 = Web3(HTTPProvider("http://localhost:1545"))
    web3_instances = {
        'w3': w3,
        'token': fix_web3_instance(w3, 'tVOTE', 'Base_Faucet_Token_ABI'),
        'bridge': fix_web3_instance(w3, 'staking_bridge', 'Vega_Staking_Bridge_ABI')
    }
    context['web3_instances'] = web3_instances
    return


@given("Create vega user wallet and pubic key")
def test_prepare_users_wallets(wallet_create_auth, context):
    r_user = conftest.stringRand(10)
    wallet_public_key = wallet_create_auth(r_user, conftest.good_pass)
    # conftest.walletsPubKeys[r_user] = wallet_public_key
    context['wallet_public_key'] = wallet_public_key
    return


@given("establish eth accounts for test")
def test_establish_eth_accounts(all_eth_accounts, context):
    from_eth_account = all_eth_accounts[0]
    to_eth_account = all_eth_accounts[1]
    context['from_eth_account'] = from_eth_account
    context['to_eth_account'] = to_eth_account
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
def test_check_stake_balance_for_trf(stakingBridgeBalance, bridge_instance, from_eth_account,
                                     the_wallet_public_key, context, stakeAssetToStakingBridge,
                                     random_token_amount):
    stake_receipt, txn_hash = stakeAssetToStakingBridge(bridge_instance,
                                                        random_token_amount,
                                                        the_wallet_public_key,
                                                        from_eth_account)
    assert stake_receipt.status == 1
    context['stake_logs'] = {'stake_receipt': stake_receipt, 'txn_hash': txn_hash}

    trf_balance = stakingBridgeBalance(bridge_instance, from_eth_account,
                                       vega_pub_key=the_wallet_public_key)
    assert trf_balance > 0, "There is no staking balance to transfer"
    return trf_balance


@given('check eth account balance and mint an eth token if balance is 0')
async def test_mint_eth_token_if_zero(w3, random_token_amount, token_instance, getTokenWalletBalance, from_eth_account,
                                      mintToken, context):
    # bal = await getTokenWalletBalance(token_instance, from_eth_account)
    mintToken(random_token_amount, token_instance, from_eth_account)
    bal = await getTokenWalletBalance(token_instance, from_eth_account)
    assert bal > 0
    context['eth_beginning_balance'] = bal
    return


@given("we get the eth account balance")
async def test_get_eth_balance(getTokenWalletBalance, token_instance, from_eth_account):
    return await getTokenWalletBalance(token_instance, from_eth_account)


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
async def test_approve(context, token_instance, w3, bridge_checksum, approveTransaction, eth_beginning_balance,
                       from_eth_account):
    stake_amount = eth_beginning_balance
    context["staked_amount"] = stake_amount
    response = await approveTransaction(token_instance, bridge_checksum,
                                        stake_amount, from_eth_account, w3)
    assert response.status == 1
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


@given("we get the stake withdrawal event logs and confirm content")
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


@given("confirm the current staked balance after withdrawal has been reduced")
def test_get_eth_current_staked_balance_after_withdrawal(stakingBridgeBalance, bridge_instance, from_eth_account,
                                                         the_wallet_public_key):
    balance = stakingBridgeBalance(bridge_instance, from_eth_account,
                                   vega_pub_key=the_wallet_public_key)
    assert balance == 0, "Staking token balance for puplic key is not zero"
    return balance


#
# @pytest.mark.asyncio
# async def test_stake_token_on_bridge(grpc_stub_trd_data,
#                                      EBusGetAllEvents,
#                                      ERC20Stake, wallet_create_auth,
#                                      ContractEventStreamCheck,
#                                      stakingBridgeBalance):
#     """
#     Test will create vega wallet with tokens and use staking contract to
#     move tokens to staking bridge
#     """
#
#     r_user = conftest.stringRand(10)
#     wallet_public_key = wallet_create_auth(r_user, conftest.good_pass)
#     conftest.walletsPubKeys[r_user] = wallet_public_key
#
#     evtBusTypeList = [conftest.busEventTypeDict.get("Staking")["Val"]]
#
#     ebus_evnts = await conftest.events_bus_sub(
#         grpc_stub_trd_data, evtBusTypeList, tmout=30
#     )
#
#     """
#     Exec staking function on bridge contract and get event logs
#     """
#
#     accounts = w3.eth.get_accounts()
#
#     stake_logs, staked_amount = await ERC20Stake(
#         bridge_contract=('staking_bridge', 'Vega_Staking_Bridge_ABI'),
#         token_contract=('tVOTE', 'Base_Faucet_Token_ABI'),
#         wallet_public_key=wallet_public_key,
#         target_account=accounts[0]
#     )
#     assert stake_logs.get("amount") == staked_amount
#     assert stake_logs.get("user") == accounts[0]
#     assert stake_logs.get("vega_public_key") == wallet_public_key
#     Evts = EBusGetAllEvents(ebus_evnts)
#
#     # chk events contain withdraw event STATUS_FINALISED
#     finalised_event = {
#         'status': str(vega.Withdrawal.STATUS_FINALIZED),
#         'party_id': wallet_public_key,
#         'amount': str(stake_logs.get("amount")),
#         'type': 'TYPE_LINK'
#     }
#
#     found, match_event = ContractEventStreamCheck(Evts, 'stake_linking', finalised_event)
#     assert found, "unable to match withdrawal STATUS_FINALIZED event"
#
#     return test_stake_token_on_bridge


# @when("if nothing staked then stake tokens to bridge")
# def test_stake_tokens_if_none_found(stakeAssetToStakingBridge, approveTransaction,
#                                     context, eth_account):
#     if test_get_eth_current_staked_balance == 0:
#         stake_amount = test_get_eth_balance
#         context["staked_amount"] = stake_amount
#         response = await approveTransaction(token_instance, bridge_checksum,
#                                             stake_amount, eth_account, w3)
#         assert response.status == 1
#         stake_receipt, txn_hash = stakeAssetToStakingBridge(bridge_instance,
#                                                             test_get_eth_balance,
#                                                             the_wallet_public_key,
#                                                             eth_account,
#                                                             w3)
#         assert stake_receipt.status == 1
#         context['staked_amount'] = 1
#         return


@given("we unstake the tokens")
async def test_withdraw_stake_from_bridge(approveTransaction,
                                          stakeAssetToStakingBridge,
                                          mintToken,
                                          context, grpc_stub_trd_data,
                                          removeStakeFromStakingBridge,
                                          bridge_instance,
                                          token_instance,
                                          bridge_checksum,
                                          the_wallet_public_key,
                                          from_eth_account,
                                          random_token_amount):

    tokens = random_token_amount
    context["staked_amount"] = tokens
    mintToken(tokens, token_instance, from_eth_account)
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
    stake_receipt, txn_hash = removeStakeFromStakingBridge(bridge_instance,
                                                           tokens,
                                                           the_wallet_public_key,
                                                           from_eth_account)
    assert stake_receipt.status == 1
    context['unstake_logs'] = {'stake_receipt': stake_receipt, 'txn_hash': txn_hash}
    return test_withdraw_stake_from_bridge


@then("when we transfer the stake to another ethereum account")
def test_stake_transfer(bridge_instance, transferStake, the_wallet_public_key, all_eth_accounts, staked_amount,
                        from_eth_account,
                        to_eth_account,
                        context):
    context["to_eth_account"] = all_eth_accounts
    stake_receipt, txn_hash = transferStake(bridge_instance,
                                            staked_amount,
                                            the_wallet_public_key,
                                            from_eth_account,
                                            to_eth_account)
    assert stake_receipt.status == 1
    context['stake_transfer_logs'] = {'stake_receipt': stake_receipt, 'txn_hash': txn_hash}

    return


@then("we see the balance transferred between the accounts")
def test_check_transfer_balances(bridge_instance, context, staked_amount, the_wallet_public_key, to_eth_account,
                                 from_eth_account, stakingBridgeBalance):
    from_balance = stakingBridgeBalance(bridge_instance, from_eth_account,
                                        vega_pub_key=the_wallet_public_key)

    to_balance = stakingBridgeBalance(bridge_instance, to_eth_account,
                                      vega_pub_key=the_wallet_public_key)
    assert from_balance == 0, "From account still has non-zero staking balance after transfer"
    assert to_balance == int(staked_amount), "To account does not contain staking balance after transfer"
    return from_balance, to_balance


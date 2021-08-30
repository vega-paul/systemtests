import pytest
from CoreTesting import conftest
from proto.vega import vega_pb2 as vega
from web3 import Web3, HTTPProvider
from pytest_bdd import given, when, then, scenario, scenarios, parsers

scenarios("../features/contracts.feature")


@pytest.fixture(scope='function')
def context():
    return {}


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
    return context.get('web3_instances')['w3'][0]


@pytest.fixture()
def the_wallet_public_key(context):
    return context.get('wallet_public_key')


@pytest.fixture()
def staked_amount(context):
    return context.get('staked_amount')


@pytest.fixture()
def eth_beginning_balance(context):
    return context.get('eth_beginning_balance')


@pytest.mark.stakebdd
@scenario("../features/contracts.feature", "Stake then Withdraw ERC20 Token and confirm balances and events")
def test_stake_tokens_check_balances():
    pass


# @pytest.mark.stakebdd
# @scenario("../features/contracts.feature", "Withdraw ERC20 Token and confirm balances and events")
# def test_remove_stake_check_balances():
#     pass


@given("Create web3 token and staking bridge instances for token and staking bridge")
def test_create_instances(fix_web3_instance, context):
    w3 = Web3(HTTPProvider("http://localhost:1545"))
    web3_instances = {
        'w3': w3,
        'token': fix_web3_instance(w3, 'tVOTE', 'Base_Faucet_Token_ABI'),
        'bridge': fix_web3_instance(w3, 'staking_bridge', 'Vega_Staking_Bridge_ABI')
    }
    context['web3_instances'] = web3_instances


@given("Create vega user wallet and pubic key")
def test_prepare_users_wallets(wallet_create_auth, context):
    r_user = conftest.stringRand(10)
    wallet_public_key = wallet_create_auth(r_user, conftest.good_pass)
    # conftest.walletsPubKeys[r_user] = wallet_public_key
    context['wallet_public_key'] = wallet_public_key
    return


@given("vega event bus stream is open")
async def test_vega_event_stream(grpc_stub_trd_data, context):
    evtBusTypeList = [conftest.busEventTypeDict.get("Staking")["Val"]]
    ebus_evnts = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=10
    )
    context["ebus_evnts"] = ebus_evnts
    return test_vega_event_stream


@given('check eth account balance and mint an eth token if balance is 0')
async def test_mint_eth_token_if_zero(w3, token_instance, getTokenWalletBalance, eth_account, mintToken, context):
    # bal = await getTokenWalletBalance(token_instance, eth_account)
    for i in range(2):
        mintToken(token_instance, eth_account, w3)
    bal = await getTokenWalletBalance(token_instance, eth_account)
    assert bal > 0
    context['eth_beginning_balance'] = await getTokenWalletBalance(token_instance, eth_account)
    return


@given("we get the eth account balance")
async def test_get_eth_balance(getTokenWalletBalance, token_instance, eth_account):
    return await getTokenWalletBalance(token_instance, eth_account)


@given("we get the current staked balance")
def test_get_eth_current_staked_balance(stakingBridgeBalance, bridge_instance, eth_account, the_wallet_public_key):
    balance = stakingBridgeBalance(bridge_instance, eth_account,
                                   vega_pub_key=the_wallet_public_key)
    return balance


@given("we get the current staked balance again")
def test_get_eth_current_staked_balance(stakingBridgeBalance, bridge_instance, eth_account, the_wallet_public_key):
    balance = stakingBridgeBalance(bridge_instance, eth_account,
                                   vega_pub_key=the_wallet_public_key)
    return balance


@given("we use the bridge contract to approve the deposit of the new eth token balance")
async def test_approve(context, token_instance, w3, bridge_checksum, approveTransaction, test_get_eth_balance,
                       eth_account):
    stake_amount = test_get_eth_balance
    context["staked_amount"] = stake_amount
    response = await approveTransaction(token_instance, bridge_checksum,
                                        stake_amount, eth_account, w3)
    assert response.status == 1
    return


@when("we use the bridge contract to stake the eth token balance")
def test_bridge_stake_token(context, stakeAssetToStakingBridge, test_get_eth_balance, bridge_instance,
                            the_wallet_public_key, eth_account):
    stake_receipt, txn_hash = stakeAssetToStakingBridge(bridge_instance,
                                                        test_get_eth_balance,
                                                        the_wallet_public_key,
                                                        eth_account,
                                                        w3)
    assert stake_receipt.status == 1
    context['stake_logs'] = {'stake_receipt': stake_receipt, 'txn_hash': txn_hash}
    return


@then("confirm the eth account balance has been reduced and the staking balance has been increased")
def test_confirm_eth_account_balance(bridge_instance,
                                     test_get_eth_current_staked_balance,
                                     stakingBridgeBalance,
                                     staked_amount,
                                     eth_account,
                                     the_wallet_public_key):
    new_balance = stakingBridgeBalance(bridge_instance, eth_account,
                                       vega_pub_key=the_wallet_public_key)
    assert test_get_eth_current_staked_balance + staked_amount == new_balance, "Staking Bridge balance has not been increased"
    return


@then("we get the stake deposited event logs and confirm content")
def test_get_deposited_event_logs(get_contract_deposit_trx_receipt, bridge_instance, context, eth_account,
                                  the_wallet_public_key, staked_amount):
    logs = get_contract_deposit_trx_receipt(bridge_instance, context['stake_logs']['stake_receipt'])
    logs_args = logs[0].get("args")
    log_dict = dict(logs_args)
    assert log_dict.get("amount") == staked_amount
    assert log_dict.get("user") == eth_account
    assert bytearray(log_dict.get("vega_public_key")).hex() == the_wallet_public_key
    return log_dict


@then("we get the stake withdrawal event logs and confirm content")
def test_get_withdrawal_event_logs(get_contract_withdrawal_trx_receipt, bridge_instance, context, eth_account,
                                   the_wallet_public_key, staked_amount):
    logs = get_contract_withdrawal_trx_receipt(bridge_instance, context['unstake_logs']['stake_receipt'])
    logs_args = logs[0].get("args")
    log_dict = dict(logs_args)
    assert log_dict.get("amount") == staked_amount
    assert log_dict.get("user") == eth_account
    assert bytearray(log_dict.get("vega_public_key")).hex() == the_wallet_public_key
    return log_dict


@then("we get the STATUS_FINALISED stake event from vega event bus")
def test_check_finalised_stake_event(EBusGetAllEvents,
                                     event_stream,
                                     the_wallet_public_key,
                                     staked_amount,
                                     ContractEventStreamCheck):
    Evts = EBusGetAllEvents(event_stream)

    # chk events contain withdraw event STATUS_FINALISED
    finalised_event = {
        'status': str(vega.Withdrawal.STATUS_FINALIZED),
        'party_id': the_wallet_public_key,
        'amount': str(staked_amount),
        'type': 'TYPE_LINK'
    }
    found, match_event = ContractEventStreamCheck(Evts, 'stake_linking', finalised_event)
    assert found, "unable to match withdrawal STATUS_FINALIZED event"
    return


@then("we get the STATUS_FINALISED unstake event from vega event bus")
def test_check_finalised_unstake_event(EBusGetAllEvents,
                                       event_stream,
                                       the_wallet_public_key,
                                       staked_amount,
                                       ContractEventStreamCheck):
    Evts = EBusGetAllEvents(event_stream)

    # chk events contain withdraw event STATUS_FINALISED
    finalised_event = {
        'status': str(vega.Withdrawal.STATUS_FINALIZED),
        'party_id': the_wallet_public_key,
        'amount': str(staked_amount),
        'type': 'TYPE_UNLINK'}

    found, match_event = ContractEventStreamCheck(Evts, 'stake_linking', finalised_event)
    assert found, "unable to match withdrawal STATUS_FINALIZED event"
    return


@then("confirm the current staked balance after withdrawal has been reduced")
def test_get_eth_current_staked_balance_after_withdrawal(stakingBridgeBalance, bridge_instance, eth_account,
                                                         the_wallet_public_key):
    balance = stakingBridgeBalance(bridge_instance, eth_account,
                                   vega_pub_key=the_wallet_public_key)
    assert balance == 0, "Staking token balance for puplic key is not zero"
    return balance


w3 = Web3(HTTPProvider("http://localhost:1545"))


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


@then("we remove stake from bridge for the account")
def test_withdraw_stake_from_bridge(context, removeStakeFromStakingBridge, staked_amount, bridge_instance,
                                    token_instance,
                                    the_wallet_public_key, eth_account):
    stake_receipt, txn_hash = removeStakeFromStakingBridge(bridge_instance,
                                                           staked_amount,
                                                           the_wallet_public_key,
                                                           eth_account)
    assert stake_receipt.status == 1
    context['unstake_logs'] = {'stake_receipt': stake_receipt, 'txn_hash': txn_hash}
    return


@pytest.mark.asyncio
async def test_remove_stake_from_bridge(grpc_stub_trd_data,
                                        EBusGetAllEvents,
                                        ERC20RemoveStake, wallet_create_auth,
                                        ContractEventStreamCheck):
    """
    Test will create vega wallet with tokens and use staking contract to
    move tokens to staking bridge
    """

    r_user = conftest.stringRand(10)
    wallet_public_key = wallet_create_auth(r_user, conftest.good_pass)
    conftest.walletsPubKeys[r_user] = wallet_public_key

    evtBusTypeList = [conftest.busEventTypeDict.get("Staking")["Val"]]

    ebus_evnts = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=30
    )

    """
    Exec staking function on bridge contract and get event logs
    """

    accounts = w3.eth.get_accounts()

    stake_logs = await ERC20RemoveStake(
        bridge_contract=('staking_bridge', 'Vega_Staking_Bridge_ABI'),
        token_contract=('tVOTE', 'Base_Faucet_Token_ABI'),
        wallet_public_key=wallet_public_key,
        from_account=accounts[0]
    )
    assert stake_logs.get("amount") == 1
    assert stake_logs.get("user") == accounts[0]
    assert stake_logs.get("vega_public_key") == wallet_public_key
    Evts = EBusGetAllEvents(ebus_evnts)

    # chk events contain withdraw event STATUS_FINALISED
    finalised_event = {
        'status': str(vega.Withdrawal.STATUS_FINALIZED),
        'party_id': wallet_public_key,
        'amount': str(stake_logs.get("amount")),
        'type': 'TYPE_UNLINK'}

    found, match_event = ContractEventStreamCheck(Evts, 'stake_linking', finalised_event)
    assert found, "unable to match withdrawal STATUS_FINALIZED event"


@pytest.mark.asyncio
async def test_transfer_stake(grpc_stub_trd_data,
                              EBusGetAllEvents,
                              ERC20TransferStake,
                              wallet_create_auth,
                              ContractEventStreamCheck):
    """
    Test will create vega wallet with tokens and use staking contract to
    move tokens to staking bridge
    """

    r_user = conftest.stringRand(10)
    wallet_public_key = wallet_create_auth(r_user, conftest.good_pass)
    conftest.walletsPubKeys[r_user] = wallet_public_key

    evtBusTypeList = [conftest.busEventTypeDict.get("Staking")["Val"]]

    ebus_evnts = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=30
    )

    """
    Exec staking function on bridge contract and get event logs
    """

    accounts = w3.eth.get_accounts()

    stake_logs = await ERC20TransferStake(
        bridge_contract=('staking_bridge', 'Vega_Staking_Bridge_ABI'),
        token_contract=('tVOTE', 'Base_Faucet_Token_ABI'),
        from_eth_address=accounts[0],
        to_eth_address=accounts[1],
        wallet_public_key=wallet_public_key
    )
    assert stake_logs.get("amount") == 1
    assert stake_logs.get("vega_public_key") == wallet_public_key
    assert stake_logs.get("from") == accounts[0]
    assert stake_logs.get("to") == accounts[1]
    Evts = EBusGetAllEvents(ebus_evnts)

    # chk events contain withdraw event STATUS_FINALISED
    finalised_event = {
        'status': str(vega.Withdrawal.STATUS_FINALIZED),
        'party_id': wallet_public_key,
        'amount': str(stake_logs.get("amount")),
        'type': 'TYPE_LINK',
        'tx_hash': stake_logs['txn_hash']}

    found, match_event = ContractEventStreamCheck(Evts, 'stake_linking', finalised_event)
    assert found, "unable to match withdrawal STATUS_FINALIZED event"

import pytest
from CoreTesting import conftest
from proto.vega import vega_pb2 as vega
from web3 import Web3, HTTPProvider
from pytest_bdd import given, when, then, scenario, scenarios, parsers

# w3 = Web3(HTTPProvider("http://localhost:1545"))
scenarios("../features/contracts.feature")


@pytest.mark.stakebdd
@given('Create web3 <instance> using <contract> and <abi>')
def test_setup_web3(web3_instance, instance, contract, abi):
    cr = web3_instance(instance, contract, abi)
    return




@pytest.mark.asyncio
async def test_stake_token_on_bridge(w3, grpc_stub_trd_data,
                                     EBusGetAllEvents,
                                     ERC20Stake, wallet_create_auth,
                                     ContractEventStreamCheck,
                                     stakingBridgeBalance):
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

    stake_logs, staked_amount = await ERC20Stake(
        bridge_contract=('staking_bridge', 'Vega_Staking_Bridge_ABI'),
        token_contract=('tVOTE', 'Base_Faucet_Token_ABI'),
        wallet_public_key=wallet_public_key,
        target_account=accounts[0]
    )
    assert stake_logs.get("amount") == staked_amount
    assert stake_logs.get("user") == accounts[0]
    assert stake_logs.get("vega_public_key") == wallet_public_key
    Evts = EBusGetAllEvents(ebus_evnts)

    # chk events contain withdraw event STATUS_FINALISED
    finalised_event = {
        'status': str(vega.Withdrawal.STATUS_FINALIZED),
        'party_id': wallet_public_key,
        'amount': str(stake_logs.get("amount")),
        'type': 'TYPE_LINK'
    }

    found, match_event = ContractEventStreamCheck(Evts, 'stake_linking', finalised_event)
    assert found, "unable to match withdrawal STATUS_FINALIZED event"

    return test_stake_token_on_bridge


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

import time
import pytest
from CoreTesting import conftest
from CoreTesting.modules.smartContractsMod.stakingMod import ContractsClient
from vegaapiclient.generated.vega import vega_pb2 as vega
import json
import os
import logging

LOGGER = logging.getLogger(__name__)

from vegaapiclient.generated.data_node.api.v1 import trading_data as trd


@pytest.mark.asyncio
async def test_ERC20_DepositWithdrawal_RoundTrip(grpc_stub_trd_data,
                                                 EBusGetAllEvents,
                                                 ERC20Deposit,
                                                 wallet_create_auth,
                                                 ContractEventStreamCheck,
                                                 prepare_submit_wallet_bal,
                                                 DepositAsset,
                                                 WithdrawAsset,
                                                 ERC20Withdrawal,
                                                 fix_w3,
                                                 fix_worker_id,
                                                 fix_return_erc20_asset_id):
    """
    ERC20 Deposit - mints ERC20 token if needed and deposits using bridge contact
    to a vega wallet
    Then withdraw token from vega wallet back the ERC20 bridge
    """
    main_eth_account = fix_w3.eth.get_accounts()[0]
    from_eth_account = fix_w3.eth.get_accounts()[1]
    to_eth_account = fix_w3.eth.get_accounts()[2]

    # create vega pubkey to deposit to
    r_user = conftest.stringRand(10)
    wallet_public_key = wallet_create_auth(r_user, conftest.good_pass)
    pytest.walletsPubKeys[r_user] = wallet_public_key
    evtBusTypeList = [conftest.busEventTypeDict.get("Deposit")["Val"]]

    ebus_evnts = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=40
    )

    # Mint token if needed and approve/deposit of ERC20 token to local vega wallet

    deposit_logs = await ERC20Deposit(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=wallet_public_key,
        test_eth_account=from_eth_account,
        main_eth_account=main_eth_account
    )
    time.sleep(5)
    Evts = EBusGetAllEvents(ebus_evnts)
    assert Evts is not [], 'No deposit events found in grpc stream'
    open_event = {
        'status': str(vega.Deposit.STATUS_OPEN),  # STATUS_OPEN
        'party_id': bytearray(deposit_logs['vega_public_key']).hex(),
        'asset': bytearray(deposit_logs['asset_id']).hex(),
        'amount': str(deposit_logs['amount']),
        'tx_hash': '0x' + deposit_logs['txn_hash'],
    }

    found_open, event = ContractEventStreamCheck(Evts, 'deposit', open_event)
    assert found_open, "unable to match deposit STATUS_OPEN event"

    finalised_event = {
        'status': str(vega.Deposit.STATUS_FINALIZED),
        'party_id': bytearray(deposit_logs['vega_public_key']).hex(),
        'asset': bytearray(deposit_logs['asset_id']).hex(),
        'amount': str(deposit_logs['amount']),
        'tx_hash': '0x' + deposit_logs['txn_hash'],
    }

    found_finalised, event = ContractEventStreamCheck(Evts, 'deposit', finalised_event)
    assert found_finalised, "unable to match deposit STATUS_FINALIZED event"

    time.sleep(10)
    balance_after = json.loads(prepare_submit_wallet_bal(r_user, wallet_public_key))

    #  confirm vega wallet contains the token balance
    assert int(balance_after["data"]["party"]["accounts"][0]["balance"]) == int(deposit_logs['amount'])

    """
    Withdrawal
    """

    # add a balance to vega wallet / confirm

    ERC20_asset, ERC20_asset_id = fix_return_erc20_asset_id

    evtBusTypeList = [conftest.busEventTypeDict.get("Withdrawal")["Val"]]
    ebus_evnts = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20
    )

    # snd withdrawSubmission for partyid/amount with ERC20Withdraw
    withdrawal_amt = 1
    client = ContractsClient(conftest.envs[conftest.env]["smart_contracts"])
    ERC20_address = client.getEthereumAddresses(ERC20_asset)

    WithdrawAsset(trader=r_user, assetId=ERC20_asset_id, amount=withdrawal_amt, erc20_address=to_eth_account)

    time.sleep(10)
    Evts = EBusGetAllEvents(ebus_evnts)
    assert Evts is not [], "No events found - grpc event stream is empty "
    # chk events contain withdraw event STATUS_OPEN

    open_event = {
        'status': str(vega.Withdrawal.STATUS_OPEN),  # STATUS_OPEN
        'party_id': wallet_public_key,
        'asset': ERC20_asset_id,
        'amount': str(withdrawal_amt),
        'ext': 'erc20 {  receiver_address: "' + to_eth_account + '"}'
    }


    found, event = ContractEventStreamCheck(Evts, 'withdrawal', open_event)
    assert found, "unable to match withdrawal STATUS_OPEN event"
    LOGGER.info("Found Withdrawal Open Event %s" % event)

    evtBusTypeList = [conftest.busEventTypeDict.get("Withdrawal")["Val"]]
    ebus_evnts = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=30
    )


    # call API grpc ERC20WithdrawalApproval returns asset_source, etc, signature
    request = trd.ERC20WithdrawalApprovalRequest(withdrawal_id=event.withdrawal.id)
    response_ERC20_vega = grpc_stub_trd_data.ERC20WithdrawalApproval(request)

    LOGGER.info("ERC20WithdrawalApproval response %s" % response_ERC20_vega)

    # call ERC20 bridge withdraw_asset
    withdrawal_logs = await ERC20Withdrawal(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=wallet_public_key,
        response_ERC20_vega=response_ERC20_vega,
        test_eth_account=to_eth_account
    )
    assert withdrawal_logs.get("amount") == 1
    assert withdrawal_logs.get("user_address") == to_eth_account
    assert withdrawal_logs.get("asset_source") == ERC20_address
    Evts = EBusGetAllEvents(ebus_evnts)

    # chk events contain withdraw event STATUS_FINALISED
    finalised_event = {
        'status': str(vega.Withdrawal.STATUS_FINALIZED),
        'party_id': wallet_public_key,
        'asset': ERC20_asset_id,
        'amount': str(withdrawal_amt)
    }

    found, match_event = ContractEventStreamCheck(Evts, 'withdrawal', finalised_event)
    assert found, "unable to match withdrawal STATUS_FINALIZED event"

# chk event for above STATUS_FINALISED
# chk ethereum wallet for balance


@pytest.fixture(scope="module")
def process_erc20_withdrawal():



    return

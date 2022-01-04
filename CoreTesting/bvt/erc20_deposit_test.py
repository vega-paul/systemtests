import sys
import time

import grpc
import pytest
from CoreTesting import conftest
from CoreTesting.modules.smartContractsMod.stakingMod import ContractsClient
from vegaapiclient.generated.vega import vega_pb2 as vega
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from google.protobuf.json_format import MessageToJson
from settings import BASE_URL
import json
import os
import logging

LOGGER = logging.getLogger(__name__)



@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.asyncio
async def test_ERC20_DepositWithdrawal_RoundTrip(grpc_stub_trd_data,
                                                 EBusGetMatchingEvents,
                                                 ERC20Deposit, wallet_create_auth,
                                                 prepare_submit_wallet_bal,
                                                 DepositAsset,
                                                 WithdrawAsset,
                                                 ERC20Withdrawal,
                                                 fix_w3,
                                                 fix_worker_id,
                                                 fix_return_erc20_asset_id,
                                                 context):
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
    context["walletsPubKeys"][r_user] = wallet_public_key

    # Mint token if needed and approve/deposit of ERC20 token to local vega wallet

    deposit_logs = await ERC20Deposit(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=wallet_public_key,
        test_eth_account=from_eth_account,
        main_eth_account=main_eth_account
    )

    now = time.time()
    ebus_evnts = conftest.events_bus_sub(
        conftest.busEventTypeDict.get("Deposit")["Name"], context=context, tmout=now+10, pubkey=wallet_public_key
    )

    values = {
        'status': 'STATUS_FINALIZED',
        'partyId': bytearray(deposit_logs['vega_public_key']).hex(),
        'asset': bytearray(deposit_logs['asset_id']).hex(),
        'amount': str(deposit_logs['amount']),
        'txHash': '0x' + deposit_logs['txn_hash'],
    }
    LOGGER.info("Searching for deposit event matching %s" % values)
    Evts = EBusGetMatchingEvents(ebus_evnts,
                                 object='deposit',
                                 values=values)
    assert Evts is not [], 'No deposit STATUS_FINALIZED events found in grpc stream'

    c = 0
    wallet_balance = None
    while wallet_balance is None:
        c += 1
        time.sleep(1)
        if c > 60:
            LOGGER.info(f"Unable to obtain vega wallet balance for {wallet_public_key}")
            sys.exit()
        try:
            LOGGER.info(f"Returning party asset balance for {wallet_public_key}")
            balance_after = json.loads(prepare_submit_wallet_bal(r_user, wallet_public_key))
            wallet_balance = int(balance_after["data"]["party"]["accounts"][0]["balance"])
            # confirm vega wallet contains the token balance
            assert wallet_balance == int(deposit_logs['amount'])
            LOGGER.info(f"Party balance {wallet_public_key} matches expected after deposit")
        except TypeError as err:
            continue


    """
    Withdrawal
    """
    ERC20_asset, ERC20_asset_id = fix_return_erc20_asset_id

    # snd withdrawSubmission for partyid/amount with ERC20Withdraw
    withdrawal_amt = 1
    client = ContractsClient(BASE_URL["smart_contracts"])
    ERC20_address = client.getEthereumAddresses(ERC20_asset)

    retry_withdraw = True
    retry_withdraw_count = 0
    while retry_withdraw and retry_withdraw_count < 3:
        await WithdrawAsset(trader=r_user, assetId=ERC20_asset_id, amount=withdrawal_amt, erc20_address=to_eth_account)

        ext_dict = {'erc20':
                        {'receiverAddress': to_eth_account}}
        open_event = {
            'status': 'STATUS_OPEN',  # STATUS_OPEN
            'partyId': wallet_public_key,
            'asset': ERC20_asset_id,
            'amount': str(withdrawal_amt),
            'ext': ext_dict
        }
        LOGGER.info("Searching for events matching %s" % open_event)
        now = time.time()
        ebus_evnts = conftest.events_bus_sub(
            conftest.busEventTypeDict.get("Withdrawal")["Name"], context=context, tmout=now+60, pubkey=wallet_public_key
        )
        Evts = EBusGetMatchingEvents(ebus_evnts,
                                     object='withdrawal',
                                     values=open_event)
        if len(Evts) > 0:
            retry_withdraw = False
        else:
            retry_withdraw_count += 1
            LOGGER.info(f"Failed to find STATUS_OPEN event so retrying WithdrawAsset submission")

    assert Evts != [],  "unable to match withdrawal STATUS_OPEN event"

    # call API grpc ERC20WithdrawalApproval returns asset_source, etc, signature
    with_try_count = 0
    while with_try_count < 20:
        with_try_count += 1
        try:
            request = trd.ERC20WithdrawalApprovalRequest(withdrawal_id=json.loads(Evts[0])['withdrawal']['id'])
            response_ERC20_vega = grpc_stub_trd_data.ERC20WithdrawalApproval(request)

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

            # chk events contain withdraw event STATUS_FINALISED
            ext_dict = {'erc20':
                            {'receiverAddress': to_eth_account}}
            finalised_event = {
                'status': 'STATUS_FINALIZED',
                'partyId': wallet_public_key,
                'asset': ERC20_asset_id,
                'amount': str(withdrawal_amt),
                'ext': ext_dict
            }
            now = time.time()
            ebus_evnts = conftest.events_bus_sub(
                conftest.busEventTypeDict.get("Withdrawal")["Name"], context=context, tmout=now+10, pubkey=wallet_public_key
            )

            Evts = EBusGetMatchingEvents(ebus_evnts,
                                         object='withdrawal',
                                         values=finalised_event)
            assert Evts != "", "unable to match withdrawal STATUS_FINALIZED event"
            return
        except grpc.RpcError:
            time.sleep(1)
            continue
        else:
            break
    assert with_try_count < 20, f"Was unable to get an ERC20WithdrawalApproval response for {Evts[0].withdrawal.id}"

    return
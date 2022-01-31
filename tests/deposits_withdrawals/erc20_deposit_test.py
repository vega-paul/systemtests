import time
import grpc
import pytest
from modules.smartContractsMod.stakingMod import ContractsClient
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from settings import *
from modules.smartContractsMod import stakingMod
from modules.walletMod import walletsMod
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.utils import utils
from modules import grpc_stub_trd_data
import json
import logging

@pytest.mark.smoke
@pytest.mark.full
def test_ERC20_DepositWithdrawal_RoundTrip(context):
    """
    ERC20 Deposit - mints ERC20 token if needed and deposits using bridge contact
    to a vega wallet
    Then withdraw token from vega wallet back the ERC20 bridge
    """
    ERC20_asset, ERC20_asset_id = stakingMod.return_erc20_asset_id()
    main_eth_account = stakingMod.get_eth_accounts()[0]
    from_eth_account = stakingMod.get_eth_accounts()[1]
    to_eth_account = stakingMod.get_eth_accounts()[2]

    # create vega pubkey to deposit to
    r_user = utils.stringRand(10)
    wallet_public_key = walletsMod.wallet_create_auth(r_user, good_pass)
    context["walletsPubKeys"][r_user] = wallet_public_key

    # Mint token if needed and approve/deposit of ERC20 token to local vega wallet

    deposit_logs = stakingMod.ERC20Deposit(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=wallet_public_key,
        test_eth_account=from_eth_account,
        main_eth_account=main_eth_account
    )
    deposit_amt = deposit_logs['amount']
    logging.info("Locating EEF deposit event in core events...")
    now = time.time()
    ebus_evnts = utils.events_bus_sub(
        busEventTypeDict.get("Deposit")["Name"],
        state='STATUS_FINALIZED',
        context=[],
        tmout=now+60,
        rows_reqd=1,
        pubkey=wallet_public_key
    )

    assert len(ebus_evnts) > 0, "unable to find deposit STATUS_FINALIZED event"

    wait_for_bal = True
    now = time.time()
    bal = 0
    while wait_for_bal and (time.time() < now + 60):
        bal = accountsMod.GetPartyAccountBal(context, r_user, "General", ERC20_asset_id)
        if int(bal) > 0:
            wait_for_bal = False
        else:
            time.sleep(1)
            logging.info(f"vega wallet balance not yet updated for party {wallet_public_key}")
    assert int(bal) > 0, f"Unable to confirm deposit balance for party {wallet_public_key}"
    logging.info(f"Vega wallet deposit confirmed for party {wallet_public_key} for {deposit_amt}")


    """
    Withdrawal
    """

    # snd withdrawSubmission for partyid/amount with ERC20Withdraw
    withdrawal_amt = 1
    client = ContractsClient(BASE_URL["smart_contracts"])
    ERC20_address = client.getEthereumAddresses(ERC20_asset)

    logging.info(f"Initiate withdrawing {withdrawal_amt} tokens from vega wallet {wallet_public_key} to ethererum wallet {to_eth_account}")
    astsMod.WithdrawAsset(context, trader=r_user, assetId=ERC20_asset_id, amount=withdrawal_amt, erc20_address=to_eth_account)
    logging.info("Locating EEF withdrawal event in core events (without hash)...")
    ebus_evnts = utils.events_bus_sub(
        busEventTypeDict.get("Withdrawal")["Name"],
        context=[],
        tmout=time.time() + 60,
        pubkey=wallet_public_key,
        state='STATUS_FINALIZED',
        rows_reqd=1
    )
    assert len(ebus_evnts) == 1,f"Unable to locate STATUS_FINALIZED EEF event in core events"
    assert to_eth_account in ebus_evnts[0]
    assert to_eth_account in ebus_evnts[0]
    assert 'txHash' not in ebus_evnts[0]

    # call API grpc ERC20WithdrawalApproval returns asset_source, etc, signature
    logging.info("Now we need to gain core approval for withdrawal")
    with_try_count = 0
    while with_try_count < 20:
        with_try_count += 1
        try:
            request = trd.ERC20WithdrawalApprovalRequest(withdrawal_id=json.loads(ebus_evnts[0])['withdrawal']['id'])
            response_ERC20_vega = grpc_stub_trd_data().ERC20WithdrawalApproval(request)

            # call ERC20 bridge withdraw_asset
            logging.info("Running ERC20 bridge withdrawal function")
            withdrawal_logs = stakingMod.ERC20Withdrawal(
                bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
                token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
                wallet_public_key=wallet_public_key,
                response_ERC20_vega=response_ERC20_vega,
                test_eth_account=to_eth_account
            )
            assert withdrawal_logs.get("amount") == 1
            assert withdrawal_logs.get("user_address") == to_eth_account
            assert withdrawal_logs.get("asset_source") == ERC20_address
            logging.info("Core has validator signatures")

            ext_dict = {'erc20':
                            {'receiverAddress': to_eth_account}}
            now = time.time()
            ebus_evnts = utils.events_bus_sub(
                busEventTypeDict.get("Withdrawal")["Name"],
                context=[ext_dict],
                tmout=now+20,
                pubkey=wallet_public_key,
                rows_reqd=1,
                state='STATUS_FINALIZED'
            )

            assert ebus_evnts != "", "unable to match final withdrawal STATUS_FINALIZED event"
            return
        except grpc.RpcError:
            time.sleep(1)
            continue
        else:
            break

    assert with_try_count < 20, f"Was unable to get an ERC20WithdrawalApproval response for {ebus_evnts[0].withdrawal.id}"
    logging.info("ERC20 Deposit and Withdrawal via ERC20 bridge successful")
    return
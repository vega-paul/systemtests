from decimal import Decimal
import cmd
import logging
import time
import json
import calendar

import pytest

from modules.assetsMod import astsMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.bankingMod import bankingMod
from modules.acctsMod import accountsMod
from modules.govMod import governMod
from modules.utils import utils
from modules.apiMod import apiMod
from modules.walletMod import walletsMod
from modules.smartContractsMod import contractMod
from managers import layer
from modules.govMod.governMod import Market, NetworkParam, Genesis
from settings import *

np = Genesis()

prep_data = layer.Prep_data()


def add_aprec(asset, amount):
    return astsMod.scale_to_asset_decimal_places(asset=asset, amount=amount)


@pytest.fixture(scope='module', autouse=True)
def transfers_asset_setup(context):
    # Create a new Asset for the transfers tests to use
    if 'AssetID' in context:
        logging.info(f"AssetID before reset in transfer tests is {context['AssetID']}")
        context.pop('AssetID')
    prep_data.create_asset(context=context, create_new=True)


@pytest.fixture(autouse=True)
def transfers_setup(context):
    prep_data.traders(context, count=1, deposit=False, deposit_amount=0, new_trader_set=True,
                      trader_type='no_balance_trader')
    prep_data.stakeholders(context,force_new=True,
                           stakeholder_type=('trader', 2, governMod.token_threshold(type='np')))

    return


@pytest.mark.parametrize(
    "order_param",
    (
            ["Immediate"],
            ["Delayed"],
    ),
    indirect=True,
)
@pytest.mark.smoke
@pytest.mark.transfers
def test_transfer_general_to_general_oneoff(context, order_param):
    """
    0057-TRAN-001
    As a user I can transfer funds from a general account I control to another party's general account
    Immediate or Delayed Transfer

    The transfers and margin requirements are in asset precision. ( 0070-MKTD-008)
    """

    # Immediate OR Delayed One Off Transfer
    logging.info(f"Type of One Off Transfer - {order_param[0]}")
    transfer_delay_time = 10
    # Set up the users

    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1200)

    # Store the balances before transfer
    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(context=context, trader=transfer_from_account,
                                                                  accType="General",
                                                                  asset=context["AssetID"])
    bal_before_transfer_to_acc = accountsMod.GetPartyAccountBal(context=context,
                                                                trader=context["no_balance_trader"][0],
                                                                accType="General",
                                                                asset=context["AssetID"])

    # Retrieve the Network Params of Interest and store
    np_transfer_fee_factor = float(apiMod.return_network_param("transfer.fee.factor"))

    # Set the Delay time if the transfer is a delayed transfer
    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None

    # All set - perform the transfer
    transfers = bankingMod.transfers(context=context,
                                     transfer_asset=context["AssetID"],
                                     transfer_to_account=transfer_to_account,
                                     transfer_amount=str(transfer_amount))

    transfer_resp = transfers.transfer_oneoff(deliver_on)
    assert "txHash" in transfer_resp, f"Transfer submission error in wallet {transfer_resp}"

    # This is inevitable - as for a delayed transfer we need to wait for that amount of time before the transfer can happen !!!
    if order_param[0] == "Delayed":
        time.sleep(transfer_delay_time)

    # Check for the Transfer Events
    transfer_events = utils.scan_events(busEventTypeDict.get("Txfer")["Name"],
                                        search_list=[]
                                        )
    # TODO: Need to see what meaningful checks can be done here - update in the next commit

    # Calculate expected Balances after Transfer
    transfer_fees_calculated = int(np_transfer_fee_factor * transfer_amount)
    bal_expected_after_transfer_from_acc = bal_before_transfer_from_acc - (
            transfer_amount + transfer_fees_calculated)
    bal_expected_after_transfer_to_acc = bal_before_transfer_to_acc + transfer_amount

    # Check for Balances after Transfer
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"],
                                          expbal=bal_expected_after_transfer_to_acc,
                                          )
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["trader"][0][0], accType="General",
                                          assetId=context["AssetID"],
                                          expbal=bal_expected_after_transfer_from_acc)

    # Check the data node for the transfer and assert the balances
    # Check the balance of the from account
    balance = accountsMod.get_balances([context["trader"][0][0]], asset=context["AssetID"])
    assert balance[
               0] == bal_expected_after_transfer_from_acc, f"Balance mismatch in transfer from account - expected {bal_expected_after_transfer_from_acc} found {balance[0]}"

    balance = accountsMod.get_balances([context["no_balance_trader"][0]], asset=context["AssetID"])
    assert balance[
               0] == bal_expected_after_transfer_to_acc, f"Balance mismatch in transfer to account - expected {bal_expected_after_transfer_to_acc} found {balance[0]}"


@pytest.mark.full
@pytest.mark.transfers
def test_transfer_oneoff_immediate(context):
    """
    0057-TRAN-001
    As a user I can transfer funds from a general account I control to an other party's general account.
    """
    # Set up the users

    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    logging.info(f"Transfer To Acc is {transfer_to_account}")
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=2456)

    # Check balance before making the transfer
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=0)

    transfers = bankingMod.transfers(context=context, transfer_to_account=transfer_to_account,
                                     transfer_amount=str(transfer_amount))
    transfers.transfer_oneoff()

    # Check Account Balance of the to account
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"],
                                          expbal=transfer_amount)


@pytest.mark.full
@pytest.mark.transfers
def test_transfer_oneoff_delayed(context):
    """
    0057-TRAN-001
    As a user I can transfer funds from a general account I control to an other party's general account.
    """
    # Set up the users

    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    logging.info(f"Transfer To Acc is {transfer_to_account}")
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1346)
    # Check balance before making the transfer
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=0)
    transfers = bankingMod.transfers(context=context, transfer_to_account=transfer_to_account,
                                     transfer_amount=str(transfer_amount))
    deliver_on = calendar.timegm(time.gmtime()) + 20
    transfers.transfer_oneoff(transfer_deliver_on=deliver_on)

    # NO OPTION - Wait for 20 secs for the transfer to happen as this is a delayed transfer
    time.sleep(20)

    # Check account balance to ensure transfer has happened
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"],
                                          expbal=transfer_amount)


@pytest.mark.parametrize(
    "order_param",
    (
            ["Immediate"],
            ["Delayed"],
    ),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.transfers
def test_transfer_general_to_rewards_oneoff(context, order_param):
    """
    0057-TRAN-002
    As a user I can transfer funds from a general account I control to reward account.
    Immediate OR Delayed Transfer
    """
    # Immediate OR Delayed One Off Transfer
    logging.info(f"Type of One Off Transfer - {order_param[0]}")
    transfer_delay_time = 10

    # Set up the users

    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["AssetID"]
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1200)

    # Store the balances before transfer
    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(context=context, trader=transfer_from_account,
                                                                  accType="General",
                                                                  asset=context["AssetID"])

    bal_before_transfer_to_acc = apiMod.get_api_asset_reward_pool(asset=context["AssetID"])

    # Retrieve the Network Params of Interest and store
    # np_spam_max_user_transfers_per_epoch = apiMod.return_network_param("spam.protection.maxUserTransfersPerEpoch")
    # np_min_transfer_quantum_multiple = apiMod.return_network_param("transfer.minTransferQuantumMultiple")
    np_transfer_fee_factor = float(apiMod.return_network_param("transfer.fee.factor"))

    # All set - perform the transfer
    transfers = bankingMod.transfers(context=context,
                                     transfer_to_account=transfer_to_account,
                                     transfer_to_account_type="Reward",
                                     transfer_amount=str(transfer_amount))
    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None
    transfers.transfer_oneoff(deliver_on)

    if order_param[0] == "Delayed":
        time.sleep(transfer_delay_time)
    # Check for the Transfer Events
    transfer_events = utils.scan_events(busEventTypeDict.get("Txfer")["Name"],
                                        search_list=[]
                                        )

    # Calculate expected Balances after Transfer
    transfer_fees_calculated = int(np_transfer_fee_factor * transfer_amount)
    bal_expected_after_transfer_from_acc = bal_before_transfer_from_acc - (
            transfer_amount + transfer_fees_calculated)
    bal_expected_after_transfer_to_acc = bal_before_transfer_to_acc + transfer_amount

    # Check for Balances after Transfer
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["trader"][0][0], accType="General",
                                          assetId=context["AssetID"],
                                          expbal=bal_expected_after_transfer_from_acc)

    # Check the data node for the transfer and assert the balances
    # Check the balance of the from account
    balance = accountsMod.get_balances([context["trader"][0][0]], asset=context["AssetID"])
    assert balance[
               0] == bal_expected_after_transfer_from_acc, f"Balance mismatch in transfer from account - expected {bal_expected_after_transfer_from_acc} found {balance[0]}"

    balance = apiMod.get_api_asset_reward_pool(asset=context["AssetID"])
    assert balance == bal_expected_after_transfer_to_acc, f"Balance mismatch in transfer to account - expected {bal_expected_after_transfer_to_acc} found {balance[0]}"


@pytest.mark.parametrize(
    "order_param",
    (
            ["SameTrader"],
            ["DifferentTrader"],
    ),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.transfers
def test_transfer_oneoff_immediate_different_keys_for_signing(context, order_param):
    """
    0057-TRAN-005, 0022-AUTH-010, 0022-AUTH-011
    As a user I cannot transfer funds from accounts that I do not control.
    NOTE: Its is NOT possible using the wallet service to sign a transaction for a specific public key using a different public key
    The wallet service retrieves the pubkey from the transaction request and creates the signature if the key is valid for the JWT token
    """
    # Set up the users

    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    logging.info(f"Transfer To Acc is {transfer_to_account}")
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1886)

    # Check balance before making the transfer
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=0)

    transfers = bankingMod.transfers(context=context, transfer_to_account=transfer_to_account,
                                     transfer_amount=str(transfer_amount))
    if order_param[0] == "SameTrader":
        transfer_resp = transfers.transfer_oneoff(different_keys=True)
        expected_bal = transfer_amount
    else:
        transfer_resp = transfers.transfer_oneoff(different_traders=True)
        assert '{"error":"couldn\'t sign transaction: public key does not exist"}' in transfer_resp, f"Expected error in transfer response but received {transfer_resp}"
        expected_bal = 0

    # Check Account Balance of the to account
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"],
                                          expbal=expected_bal)


@pytest.mark.parametrize(
    "order_param",
    (
            ["Immediate"],
            ["Delayed"],
    ),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.transfers
def test_transfer_margin_to_general_oneoff(context, order_param):
    """
    0057-TRAN-006, 0057-TRAN-008
    As a user I cannot transfer funds from accounts I own but from the type is not supported (e.g. margin, staking).
    Immediate OR Delayed Transfer
    """
    # Set up the users
    prep_data.traders(context, count=1, deposit=True, new_trader_set=True,
                      trader_type='traders')

    # First create a market and make sure there are some trades and margin account for traders
    prep_data.market(context, create_new=True)

    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=context["MarketID"],
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][0],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, ord_id = ordersMod.market_order_submit(context,
                                                    market=context["MarketID"],
                                                    size=2,
                                                    side="Sell",
                                                    trader=context["trader"][0][0],
                                                    tforce="IOC")

    # Immediate OR Delayed One Off Transfer
    logging.info(f"Type of One Off Transfer - {order_param[0]}")
    transfer_delay_time = 10

    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    # transfer_to_account = context["no_balance_trader"][0]
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1200)

    # Wait for a fresh epoch to start the test
    utils.pause_until_new_epoch()

    # Store the balances before transfer
    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(context=context, trader=transfer_from_account,
                                                                  accType="Margin",
                                                                  asset=context["AssetID"])

    bal_before_transfer_to_acc = accountsMod.GetPartyAccountBal(context=context,
                                                                trader=context["no_balance_trader"][0],
                                                                accType="General",
                                                                asset=context["AssetID"])

    # All set - perform the transfer
    # From a margin account to a general account - should fail
    transfers = bankingMod.transfers(context=context,
                                     transfer_from_account_type="Margin",
                                     transfer_to_account=transfer_to_account,
                                     transfer_amount=str(transfer_amount))

    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None

    response = transfers.transfer_oneoff(deliver_on)
    txn_hash = response["txHash"]

    if order_param[0] == "Delayed":
        time.sleep(transfer_delay_time)

    # Check for the Tx Error Events for the failed Transfer
    assert "unsupported from account type" in str(
        utils.scan_events(busEventTypeDict.get("TxErrEvent")["Name"], search_list=[txn_hash],
                          tmout=time.time() + 10)), f"Transfer error not found in TX_ERROR event"

    # Check Account balances to ensure money movement hasn't happened
    # and the account balances are unchanged
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"],
                                          expbal=bal_before_transfer_to_acc)
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["trader"][0][0], accType="Margin",
                                          assetId=context["AssetID"],
                                          expbal=bal_before_transfer_from_acc)

    # Check the data node for the transfer and assert the balances
    # Check the balance of the from account
    balance = accountsMod.get_balances([context["trader"][0][0]], type="ACCOUNT_TYPE_MARGIN", asset=context["AssetID"])
    assert balance[
               0] == bal_before_transfer_from_acc, f"Balance mismatch in transfer from account - expected {bal_before_transfer_from_acc} found {balance[0]}"

    balance = accountsMod.get_balances([context["no_balance_trader"][0]], asset=context["AssetID"])
    assert balance[
               0] == bal_before_transfer_to_acc, f"Balance mismatch in transfer to account - expected {bal_before_transfer_to_acc} found {balance[0]}"


@pytest.mark.parametrize(
    "order_param",
    (
            ["Immediate"],
            ["Delayed"],
    ),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.transfers
def test_transfer_min_transfer_amount_oneoff(context, order_param):
    """
    0057-TRAN-additional-tests
    The minimum transfer amount is transfer.minTransferQuantumMultiple x quantum.
    """

    # Immediate OR Delayed One Off Transfer
    logging.info(f"Type of One Off Transfer - {order_param[0]}")
    transfer_delay_time = 10

    # Set up the users

    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]

    # Retrieve the network param
    reset_network_param = False
    np_min_transfer_quantum_multiple = apiMod.return_network_param("transfer.minTransferQuantumMultiple")

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=50)

    # Store the balances before transfer
    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(context=context, trader=transfer_from_account,
                                                                  accType="General",
                                                                  asset=context["AssetID"])

    bal_before_transfer_to_acc = accountsMod.GetPartyAccountBal(context=context,
                                                                trader=context["no_balance_trader"][0],
                                                                accType="General",
                                                                asset=context["AssetID"])

    if np_min_transfer_quantum_multiple != add_aprec(context["AssetID"], "100"):
        reset_network_param = True
        governMod.param_change(context, "transfer.minTransferQuantumMultiple",add_aprec(context["AssetID"], "100"))

    # All set - perform the transfer
    transfers = bankingMod.transfers(context=context,
                                     transfer_from_account_type="General",
                                     transfer_to_account=transfer_to_account,
                                     transfer_amount=str(transfer_amount))

    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None

    response = transfers.transfer_oneoff(deliver_on)
    txn_hash = response["txHash"]

    if order_param[0] == "Delayed":
        time.sleep(transfer_delay_time)

    # Check for the Tx Error Events for the failed Transfer
    assert "could not transfer funds, less than minimal amount requested to transfer" in str(
        utils.scan_events(busEventTypeDict.get("TxErrEvent")["Name"], search_list=[txn_hash],
                          tmout=time.time() + 10)), f"Transfer error not found in TX_ERROR event"

    # Check Account balances to ensure money movement hasn't happened
    # and the account balances are unchanged
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"],
                                          expbal=bal_before_transfer_to_acc)
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["trader"][0][0], accType="General",
                                          assetId=context["AssetID"],
                                          expbal=bal_before_transfer_from_acc)

    # Check the data node for the transfer and assert the balances
    # Check the balance of the from account
    balance = accountsMod.get_balances([context["trader"][0][0]], asset=context["AssetID"])
    assert balance[
               0] == bal_before_transfer_from_acc, f"Balance mismatch in transfer from account - expected {bal_before_transfer_from_acc} found {balance[0]}"

    balance = accountsMod.get_balances([context["no_balance_trader"][0]], asset=context["AssetID"])
    assert balance[
               0] == bal_before_transfer_to_acc, f"Balance mismatch in transfer to account - expected {bal_before_transfer_to_acc} found {balance[0]}"

    # Reset back the network param
    if reset_network_param:
        governMod.param_change(context, "transfer.minTransferQuantumMultiple", np_min_transfer_quantum_multiple)


@pytest.mark.parametrize(
    "order_param",
    (
            ["Delayed"],
    ),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.transfers
def test_transfer_spam_protection_oneoff(context, order_param):
    """
    0057-TRAN-009
    The spam protection mechanics prevent me to do more than spam.protection.maxUserTransfersPerEpoch transfers per epoch.
    Immediate OR Delayed Transfer
    """

    # Immediate OR Delayed One Off Transfer
    logging.info(f"Type of One Off Transfer - {order_param[0]}")
    transfer_delay_time = 10

    # Set up the users

    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    # transfer_to_account = context["no_balance_trader"][0]

    # Retrieve the network param
    reset_network_param = False
    spam_max_user_transfers_per_epoch = "3"
    np_spam_max_user_transfers_per_epoch = apiMod.return_network_param("spam.protection.maxUserTransfersPerEpoch")
    if np_spam_max_user_transfers_per_epoch != spam_max_user_transfers_per_epoch:
        reset_network_param = True
        governMod.param_change(context, "spam.protection.maxUserTransfersPerEpoch", spam_max_user_transfers_per_epoch)

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1832)

    # Store the balances before transfer
    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(context=context, trader=transfer_from_account,
                                                                  accType="General",
                                                                  asset=context["AssetID"])

    bal_before_transfer_to_acc = accountsMod.GetPartyAccountBal(context=context,
                                                                trader=context["no_balance_trader"][0],
                                                                accType="General",
                                                                asset=context["AssetID"])

    # All set - perform the transfer
    transfers = bankingMod.transfers(context=context,
                                     transfer_from_account_type="General",
                                     transfer_to_account=transfer_to_account,
                                     transfer_amount=str(transfer_amount))

    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None

    # Wait for the start of the new epoch
    utils.pause_until_new_epoch()
    for i in range(5):
        logging.info(f"Tranfer Number {i}")
        response = transfers.transfer_oneoff(deliver_on)
    txn_hash = response["txHash"]

    if order_param[0] == "Delayed":
        time.sleep(transfer_delay_time)

    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False)
    logging.info(f"List of Transfers is {transfers}")
    # Ensure the total number of transfers returned is equal to the network param for spam protection
    # Meaning although we pumped in more transfers within the epoch , the system accepts / processes only spam.protection.maxUserTransfersPerEpoch
    # In the test above , we pumped in 5 transfers BUT only 3 will have been processed
    assert len(transfers_list["transfers"]) == int(
        spam_max_user_transfers_per_epoch), f"Expected {spam_max_user_transfers_per_epoch} transfers but found {len(transfers_list['transfers'])}"

    # Check that the transfers are the ones that we submitted just above
    for i in range(len(transfers_list["transfers"])):
        assert transfers_list["transfers"][i]["amount"] == str(transfer_amount)
        assert transfers_list["transfers"][i]["reference"] == "TestTransfer"
        assert transfers_list["transfers"][i]["to"] == transfer_to_account

    # Reset back the network param
    if reset_network_param:
        governMod.param_change(context, "spam.protection.maxUserTransfersPerEpoch",
                               np_spam_max_user_transfers_per_epoch)


@pytest.mark.full
@pytest.mark.transfers
def test_transfer_oneoff_delayed_cancelled(context):
    """
    0057-TRAN-010
    A delayed one-off transfer cannot be cancelled once set-up.
    """
    # Set up the users

    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    logging.info(f"Transfer To Acc is {transfer_to_account}")
    # Check balance before making the transfer
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=0)
    transfers = bankingMod.transfers(context=context, transfer_to_account=transfer_to_account, transfer_amount="900")
    deliver_on = calendar.timegm(time.gmtime()) + 100
    # Submit the request for the delayed transfer
    transfers.transfer_oneoff(transfer_deliver_on=deliver_on)

    # Retrieve and check the status of the transfer request
    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False, expected_no_of_transfers=1)
    logging.info(f"Transfer is {transfers_list}")
    transfer_id = transfers_list["transfers"][0]["id"]
    # Although the transfer is a delayed transfer , the money is taken from the from account as soon as the transfer request
    # is submitted and hence the status of the transfer is DONE
    assert transfers_list["transfers"][0]["status"] == "STATUS_DONE"

    # Now try and Cancel this transfer request - should not go thru as per requirement
    # Now cancel the transfer
    cancel_resp = transfers.transfer_cancel(transfer_id=transfer_id)
    txn_hash = cancel_resp["txHash"]

    # Check for the Tx Error Events for the failed Transfer
    assert "recurring transfer does not exists" in str(
        utils.scan_events(busEventTypeDict.get("TxErrEvent")["Name"], search_list=[txn_hash],
                          tmout=time.time() + 10)), f"Transfer error not found in TX_ERROR event"
    # Check Tx Error Events

    # Retrieve and check the status of the transfer request
    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False)
    logging.info(f"Transfer is {transfers_list}")
    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_DONE"


@pytest.mark.full
@pytest.mark.transfers
def test_transfer_recurring(context):
    """
    0057-TRAN-050
    As a user I can create a recurring transfer which expires after a specified epoch
    """
    # Set up the users

    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    logging.info(f"Transfer To Acc is {transfer_to_account}")
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1000)
    # Check balance before making the transfer
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=0)
    transfers = bankingMod.transfers(context=context, transfer_to_account=transfer_to_account,
                                     transfer_amount=str(transfer_amount))
    epoch = apiMod.getEpochData()
    logging.info(f"Current Epoch is {epoch.epoch.seq}")
    start_epoch = epoch.epoch.seq + 2
    transfers.transfer_recurring(transfer_start_epoch=start_epoch, transfer_number_of_recurrences=5)

    # Transfer request submitted , wait for 1 epoch and make sure the transfers haven't started yet
    # The account balance should be the same
    utils.pause_until_new_epoch(no_epochs=1)
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=0)

    # Wait for 1 more epoch and the transfers should start happening
    utils.pause_until_new_epoch(no_epochs=1)
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=transfer_amount)

    # Retrieve the transfer and asert the data
    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False)
    logging.info(f"Transfer is {transfers_list}")
    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"

    # Wait for the remaining epochs for all of the recurring transfers to complete
    utils.pause_until_new_epoch(no_epochs=5)

    exp_bal = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=6000)
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=exp_bal)

    # Once again wait for the next epoch and then check if balance is the same
    utils.pause_until_new_epoch()
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=exp_bal)

    # Retrieve the transfer and asert the data
    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False)
    logging.info(f"Transfer is {transfers_list}")
    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_DONE"


@pytest.mark.full
def test_transfer_recurring_decreasing_amount(context):
    """
    0057-TRAN-051, 0057-TRAN-007
    As a user I can create a recurring transfer that decreases over time
    """
    # Set up the users

    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    logging.info(f"Transfer To Acc is {transfer_to_account}")
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=2000)
    transfer_factor = 0.7
    transfer_number_of_recurrences = 5


    # Retrieve the Network Params of Interest and store
    np_transfer_fee_factor = float(apiMod.return_network_param("transfer.fee.factor"))

    # Check balance before making the transfer
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=0)

    transfers = bankingMod.transfers(context=context, transfer_to_account=transfer_to_account,
                                     transfer_amount=str(transfer_amount))
    epoch = apiMod.getEpochData()
    logging.info(f"Current Epoch is {epoch.epoch.seq}")

    start_epoch = epoch.epoch.seq + 2
    transfers.transfer_recurring(transfer_start_epoch=start_epoch,
                                 transfer_number_of_recurrences=transfer_number_of_recurrences,
                                 transfer_factor=str(transfer_factor))

    # Transfer request submitted , wait for 1 epoch and make sure the transfers haven't started yet
    # The account balance should be the same
    utils.pause_until_new_epoch(no_epochs=1)
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=0)

    # Retrieve and store the Infra account balance of the asser - this is the starting / initial balance
    initial_asset_infra_account_balance = accountsMod.GetInfraAccountBal(assetId=context["AssetID"])
    logging.info(f"Starting Infra Acc Balance is {initial_asset_infra_account_balance}")

    # Wait for 1 more epoch and the transfers should start happening
    utils.pause_until_new_epoch(no_epochs=1)
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=transfer_amount)
    # Calculate the expected fees based on the starting amount
    expected_fees = int(np_transfer_fee_factor * transfer_amount)

    # Check if the Infra account of the asset is credited with the above fees
    asset_infra_account_balance = accountsMod.GetInfraAccountBal(assetId=context["AssetID"])
    assert round(expected_fees,2) == round(asset_infra_account_balance - initial_asset_infra_account_balance,2)

    # Wait for the next epoch and the transfer amount should start decreasing
    utils.pause_until_new_epoch(no_epochs=1)
    expected_balance_to_account = transfer_amount + (transfer_amount * transfer_factor)
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=expected_balance_to_account)

    # Calculate and assert the transfer fees for this epoch
    expected_fees = (np_transfer_fee_factor * transfer_factor) * transfer_amount
    updated_asset_infra_account_balance = accountsMod.GetInfraAccountBal(assetId=context["AssetID"])
    logging.info(f"Difference between Infra fees {updated_asset_infra_account_balance} and expected value {expected_fees} is {updated_asset_infra_account_balance - expected_fees}")
    assert updated_asset_infra_account_balance == expected_fees
    # Retrieve the transfer and asert the data
    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False)
    logging.info(f"Transfer is {transfers_list}")
    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"

    # Wait for the remaining epochs for all of the recurring transfers to complete
    utils.pause_until_new_epoch(no_epochs=5)
    expected_total_transfer_amount = calculate_total_expected_transfer_amount(start_amount=transfer_amount,
                                                                              transfer_factor=transfer_factor,
                                                                              start_epoch=start_epoch,
                                                                              no_of_transfers=transfer_number_of_recurrences)

    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=expected_total_transfer_amount)

    # Once again wait for the next epoch and then check if balance is the same
    utils.pause_until_new_epoch()
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=expected_total_transfer_amount)

    # Retrieve the transfer and asert the data
    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False)
    logging.info(f"Transfer is {transfers_list}")
    assert transfers_list["transfers"][0]["status"] == "STATUS_DONE"


@pytest.mark.full
@pytest.mark.transfers
def test_transfer_recurring_indefinite(context):
    """
    0057-TRAN-052
    As a user I can create a recurring transfer that recurs forever, with the same balance transferred each time
    """
    # Set up the users

    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    logging.info(f"Transfer To Acc is {transfer_to_account}")
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1000)
    # Check balance before making the transfer
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=0)
    transfers = bankingMod.transfers(context=context, transfer_to_account=transfer_to_account,
                                     transfer_amount=str(transfer_amount))
    epoch = apiMod.getEpochData()
    logging.info(f"Current Epoch is {epoch.epoch.seq}")
    start_epoch = epoch.epoch.seq + 2
    transfers.transfer_recurring(transfer_start_epoch=start_epoch)

    # Transfer request submitted , wait for 1 epoch and make sure the transfers haven't started yet
    # The account balance should be the same
    utils.pause_until_new_epoch(no_epochs=1)
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=0)

    # Wait for 1 more epoch and the transfers should start happening
    utils.pause_until_new_epoch(no_epochs=1)
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=transfer_amount)

    # Retrieve the transfer and asert the data
    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False)
    logging.info(f"Transfer is {transfers_list}")
    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"

    # Assert that the transfer does not have the endEpoch element , meaning the transfers will go on indefinitely
    # Until the from account runs out of money OR the transfer is cancelled
    assert "endEpoch" not in transfers_list, f"Element endEpoch NOT expected in this transfer {transfers_list}"

    # Wait for the remaining epochs for all of the recurring transfers to complete
    utils.pause_until_new_epoch(no_epochs=3)

    exp_bal = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=4000)
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=exp_bal)

    # Wait for a couple of epochs and check that the transfer is still ongoing
    utils.pause_until_new_epoch(no_epochs=4)

    # Retrieve the transfer and asert the data
    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False)
    logging.info(f"Transfer is {transfers_list}")
    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"

    # This transfer will keep ON going until the from account runs ot of money OR
    # Until the transfer is Cancelled


@pytest.mark.full
@pytest.mark.transfers
def test_cancel_recurring_transfer_due_to_amount_falling_below_min_transfer_quantum_multiple_times_quantum(context):
    """
    0057-TRAN-053
    As a user I can create a recurring transfer that recurs as long as the amount is greater than
    transfer.minTransferQuantumMultiple x quantum, with the amount transfer decreasing.
    """
    # Set up the users

    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    logging.info(f"Transfer To Acc is {transfer_to_account}")

    # Retrieve the network param
    reset_network_param = False
    np_min_transfer_quantum_multiple = apiMod.return_network_param("transfer.minTransferQuantumMultiple")
    if np_min_transfer_quantum_multiple != add_aprec(context["AssetID"], "100"):
        reset_network_param = True
        governMod.param_change(context, "transfer.minTransferQuantumMultiple", add_aprec(context["AssetID"], "100"))

    # Set the transfer amount
    # After a couple of transfers the transfer amount will drop below the transfer.minTransferQuantumMultiple x quantum
    # And the recurring transfer will be cancelled by the system
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=500)
    transfer_factor = 0.5

    # Check balance before making the transfer

    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(context=context,
                                                                  trader=transfer_from_account,
                                                                  accType="General",
                                                                  asset=context["AssetID"])

    bal_before_transfer_to_acc = accountsMod.GetPartyAccountBal(context=context,
                                                                trader=context["no_balance_trader"][0],
                                                                accType="General",
                                                                asset=context["AssetID"])

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()
    # Get the Epoch number and set the starting epoch for the recurring transfer
    epoch = apiMod.getEpochData()
    logging.info(f"Current Epoch is {epoch.epoch.seq}")
    start_epoch = epoch.epoch.seq + 1

    # Submit the recurring transfer
    transfers = bankingMod.transfers(context=context, transfer_to_account=transfer_to_account,
                                     transfer_amount=str(transfer_amount))
    transfers.transfer_recurring(transfer_start_epoch=start_epoch,
                                 transfer_factor=str(transfer_factor),
                                 transfer_number_of_recurrences=100)

    # Wait for one epoch and make sure the transfer has started
    utils.pause_until_new_epoch()

    # Now in the new epoch, transfers should be starting , so check the to account and make sure the balance has increased
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=transfer_amount)

    # Now retrieve the transfer and assert the data
    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False, expected_no_of_transfers=1)

    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"
    assert transfers_list["transfers"][0]["amount"] == str(transfer_amount)

    # The recurring transfer should get cancelled after 3 more epochs - the transfer factor has been set to 0.5
    # Transfer amount at end of 1st epoch = 500, next 250, then 125 and then 62 which is less than the
    # transfer.minTransferQuantumMultiple (100) x quantum amount (1)
    # So now wait for 3 epochs and then check the status of the transfer
    utils.pause_until_new_epoch(no_epochs=3)

    # Get the list of transfers and check that the transfer has been STOPPED
    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False)

    logging.info(
        f"Transfer status after transfer amount drops below transfer.minTransferQuantumMultiple x quantum  is {transfers_list}")
    assert transfers_list["transfers"][0]["id"] == transfer_id
    assert transfers_list["transfers"][0]["status"] == "STATUS_STOPPED"

    # Reset back the network param
    if reset_network_param:
        governMod.param_change(context, "transfer.minTransferQuantumMultiple", np_min_transfer_quantum_multiple)


@pytest.mark.full
@pytest.mark.transfers
def test_cancel_recurring_transfer(context):
    """
    0057-TRAN-054
    As a user I can cancel a recurring transfer
    """
    # Set up the users

    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    logging.info(f"Transfer To Acc is {transfer_to_account}")
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1000)
    # Check balance before making the transfer
    # accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
    #                                       assetId=context["AssetID"], expbal=0)

    bal_before_transfer_to_acc = accountsMod.GetPartyAccountBal(context=context,
                                                                trader=context["no_balance_trader"][0],
                                                                accType="General",
                                                                asset=context["AssetID"])

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()
    # Get the Epoch number and set the starting epoch for the recurring transfer
    epoch = apiMod.getEpochData()
    logging.info(f"Current Epoch is {epoch.epoch.seq}")
    start_epoch = epoch.epoch.seq + 1

    # Submit the recurring transfer
    transfers = bankingMod.transfers(context=context, transfer_to_account=transfer_to_account,
                                     transfer_amount=str(transfer_amount))
    transfers.transfer_recurring(transfer_start_epoch=start_epoch, transfer_number_of_recurrences=100)

    # Wait for one epoch and make sure the transfer has started
    utils.pause_until_new_epoch()

    # Now in the new epoch, transfers should be starting , so check the to account and make sure the balance has increased
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=transfer_amount)

    # Now retrieve the transfer and assert the data
    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False)

    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"
    assert transfers_list["transfers"][0]["amount"] == str(transfer_amount)

    # Now cancel the transfer
    cancel_resp = transfers.transfer_cancel(transfer_id=transfer_id)

    # Get the acc balance of the to account
    bal_transfer_to_acc = accountsMod.GetPartyAccountBal(context=context,
                                                         trader=context["no_balance_trader"][0],
                                                         accType="General",
                                                         asset=context["AssetID"])

    # Wait for another epoch and then check that the account balance has NOT increased
    # Confirming that the recurring transfer has been cancelled
    utils.pause_until_new_epoch()
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=bal_transfer_to_acc)

    # Once again , get the list of transfers and check that the transfer has been cancelled
    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False)

    logging.info(f"Transfer List after Cancellation is {transfers_list}")
    assert transfers_list["transfers"][0]["id"] == transfer_id
    assert transfers_list["transfers"][0]["status"] == "STATUS_CANCELLED"


@pytest.mark.full
@pytest.mark.transfers
def test_cancel_recurring_transfer_before_start_epoch(context):
    """
    0057-TRAN-055
    As a user I can cancel a recurring transfer before any transfers have executed
    """
    # Set up the users

    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    logging.info(f"Transfer To Acc is {transfer_to_account}")
    # Check balance before making the transfer
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=0)
    transfers = bankingMod.transfers(context=context, transfer_to_account=transfer_to_account, transfer_amount="1000")
    epoch = apiMod.getEpochData()
    logging.info(f"Current Epoch is {epoch.epoch.seq}")
    start_epoch = epoch.epoch.seq + 10
    transfers.transfer_recurring(transfer_start_epoch=start_epoch, transfer_number_of_recurrences=100)
    utils.pause_until_new_epoch()

    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False, expected_no_of_transfers=1)
    logging.info(f"Transfer is {transfers_list}")
    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"

    # Now cancel the transfer
    cancel_resp = transfers.transfer_cancel(transfer_id=transfer_id)

    # Once again , get the list of transfers and check that the transfer has been cancelled
    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False,
                                                                expected_status="STATUS_CANCELLED")
    logging.info(f"Transfer List after Cancellation is {transfers_list}")
    assert transfers_list["transfers"][0]["id"] == transfer_id
    assert transfers_list["transfers"][0]["status"] == "STATUS_CANCELLED"


@pytest.mark.full
@pytest.mark.transfers
def test_cancel_recurring_transfer_due_to_insufficient_funds(context):
    """
    0057-TRAN-056
    A user's recurring transfer is cancelled if any transfer fails due to insufficient funds
    """
    # Set up the users

    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    logging.info(f"Transfer To Acc is {transfer_to_account}")

    # Check balance before making the transfer

    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(context=context,
                                                                  trader=transfer_from_account,
                                                                  accType="General",
                                                                  asset=context["AssetID"])

    # Set the transfer amount to half the starting balance
    # This means the first transfer will go through and the next transfer will fail due to insufficient funds
    transfer_amount = Decimal(bal_before_transfer_from_acc) / 2

    bal_before_transfer_to_acc = accountsMod.GetPartyAccountBal(context=context,
                                                                trader=context["no_balance_trader"][0],
                                                                accType="General",
                                                                asset=context["AssetID"])

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()
    # Get the Epoch number and set the starting epoch for the recurring transfer
    epoch = apiMod.getEpochData()
    logging.info(f"Current Epoch is {epoch.epoch.seq}")
    start_epoch = epoch.epoch.seq + 1

    # Submit the recurring transfer
    transfers = bankingMod.transfers(context=context, transfer_to_account=transfer_to_account,
                                     transfer_amount=str(transfer_amount))
    transfers.transfer_recurring(transfer_start_epoch=start_epoch, transfer_number_of_recurrences=100)

    # Wait for one epoch and make sure the transfer has started
    utils.pause_until_new_epoch()

    # Now in the new epoch, transfers should be starting , so check the to account and make sure the balance has increased
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=transfer_amount)

    # Now retrieve the transfer and assert the data
    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False, expected_no_of_transfers=1)

    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"
    assert transfers_list["transfers"][0]["amount"] == str(transfer_amount)

    # Now wait for another epoch
    utils.pause_until_new_epoch()

    # Get the acc balance of the to account
    bal_transfer_to_acc = accountsMod.GetPartyAccountBal(context=context,
                                                         trader=context["no_balance_trader"][0],
                                                         accType="General",
                                                         asset=context["AssetID"])

    # Wait for another epoch and then check that the account balance has NOT increased
    # Confirming that the recurring transfer has been cancelled
    utils.pause_until_new_epoch()
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["no_balance_trader"][0], accType="General",
                                          assetId=context["AssetID"], expbal=bal_transfer_to_acc)

    # Once again , get the list of transfers and check that the transfer has been STOPPED
    transfers_list = bankingMod.get_transfer_requests_for_party(context=context,
                                                                party_id=context["pubkeys"][transfer_from_account],
                                                                is_from=True, is_to=False)

    logging.info(f"Transfer List after insufficient funds is {transfers_list}")
    assert transfers_list["transfers"][0]["id"] == transfer_id
    assert transfers_list["transfers"][0]["status"] == "STATUS_STOPPED"


@pytest.mark.parametrize(
    "order_param",
    (
            ["Immediate"]
    ),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.transfers
def test_transfer_general_to_rewards_oneoff_vega(context, order_param):
    """
    0057-TRAN-002
    As a user I can transfer funds from a general account I control to reward account.
    Immediate OR Delayed Transfer
    """
    # Immediate OR Delayed One Off Transfer
    logging.info(f"Type of One Off Transfer - {order_param[0]}")
    transfer_delay_time = 10

    governMod.param_change(context, keyChange='validators.epoch.length', valChange="30s")

    # Identify the accounts for the from and to accounts
    vega_asset_id = contractMod.return_erc20_asset_id()[1]
    transfer_from_account = context["trader"][0][0]
    deposit_vega_tokens = 100000
    contractMod.erc20_deposits(context, context["trader"][0][0], contractMod.get_eth_accounts()[8], deposit_vega_tokens, True, True)
    transfer_to_account = contractMod.return_erc20_asset_id()[1]
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=1200)

    # Check for Balances after Deposit
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["trader"][0][0], accType="General",
                                          assetId=vega_asset_id,
                                          expbal=astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=deposit_vega_tokens))

    # Store the balances before transfer
    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(context=context, trader=transfer_from_account,
                                                                  accType="General",
                                                                  asset=vega_asset_id)

    bal_before_transfer_to_acc = apiMod.get_api_asset_reward_pool(asset=vega_asset_id)

    # Retrieve the Network Params of Interest and store
    np_transfer_fee_factor = float(apiMod.return_network_param("transfer.fee.factor"))

    # Wait for a fresh epoch to start before starting the tests
    utils.pause_until_new_epoch()

    # All set - perform the transfer
    transfers = bankingMod.transfers(context=context,
                                     transfer_to_account=transfer_to_account,
                                     transfer_asset=vega_asset_id,
                                     transfer_to_account_type="Reward",
                                     transfer_amount=str(transfer_amount))
    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None
    transfers.transfer_oneoff(deliver_on)

    if order_param[0] == "Delayed":
        time.sleep(transfer_delay_time)
    # Check for the Transfer Events
    transfer_events = utils.scan_events(busEventTypeDict.get("Txfer")["Name"],
                                        search_list=[]
                                        )

    # Calculate expected Balances after Transfer
    transfer_fees_calculated = int(np_transfer_fee_factor * transfer_amount)
    bal_expected_after_transfer_from_acc = bal_before_transfer_from_acc - (
            transfer_amount + transfer_fees_calculated)
    bal_expected_after_transfer_to_acc = bal_before_transfer_to_acc + transfer_amount

    # Check for Balances after Transfer
    accountsMod.WaitUpdatePartyAccountBal(context=context, party=context["trader"][0][0], accType="General",
                                          assetId=vega_asset_id,
                                          expbal=bal_expected_after_transfer_from_acc)

    # Check the data node for the transfer and assert the balances
    # Check the balance of the from account
    balance = accountsMod.get_balances([context["trader"][0][0]], asset=vega_asset_id)
    assert balance[
               0] == bal_expected_after_transfer_from_acc, f"Balance mismatch in transfer from account - expected {bal_expected_after_transfer_from_acc} found {balance[0]}"

    balance = apiMod.get_api_asset_reward_pool(asset=vega_asset_id, full_precision=True, expected_value=bal_expected_after_transfer_to_acc)
    assert balance == bal_expected_after_transfer_to_acc, f"Balance mismatch in transfer to account - expected {bal_expected_after_transfer_to_acc} found {balance[0]}"


@pytest.mark.parametrize(
    "order_param",
    (
            ["Immediate"]
    ),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.transfers
def test_transfer_general_to_rewards_market_proposer_oneoff(context, order_param):
    """
    0057-TRAN-002
    As a user I can transfer funds from a general account I control to reward account.
    Immediate OR Delayed Transfer
    """
    # Immediate OR Delayed One Off Transfer
    logging.info(f"Type of One Off Transfer - {order_param[0]}")
    transfer_delay_time = 10

    # Set up the market
    utils.pause_until_new_epoch()
    prep_data.market(context=context)

    # Reset network param to something reasonable
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="30s")
    governMod.param_change(context, keyChange='market.liquidityProvision.minLpStakeQuantumMultiple', valChange="100000000000000000")

    # Deposit Vega tokens for the trader to be used for the transfer
    vega_asset_id = contractMod.return_erc20_asset_id()[1]
    deposit_vega_tokens = 100000
    contractMod.erc20_deposits(context, context["trader"][0][0], contractMod.get_eth_accounts()[8], deposit_vega_tokens,
                               True, True)

    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["AssetID"]
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1234)

    # Store the balances before transfer
    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(context=context, trader=transfer_from_account,
                                                                  accType="General",
                                                                  asset=context["AssetID"])

    bal_before_transfer_to_acc = apiMod.get_api_asset_reward_pool(asset=context["AssetID"])

    # Retrieve the Network Params of Interest and store
    np_transfer_fee_factor = float(apiMod.return_network_param("transfer.fee.factor"))

    # All set - perform the transfer
    # The below transfer is from a user's general account to an asset's Reward Market Proposer account
    # The transfer is in the same asset as the actual asset

    transfers = bankingMod.transfers(context=context,
                                     transfer_to_account=transfer_to_account,
                                     transfer_to_account_type="Reward_MarketProposer",
                                     transfer_amount=str(transfer_amount))
    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None
    transfers.transfer_oneoff(deliver_on)

    # All set - perform the transfer for the market
    # The below transfer is from a user's general account to an asset's/market Reward Market Proposer account
    # The transfer is in the same asset as the actual asset

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1432)
    transfers = bankingMod.transfers(context=context,
                                     transfer_to_account=transfer_to_account,
                                     transfer_market=context["MarketID"],
                                     transfer_to_account_type="Reward_MarketProposer",
                                     transfer_amount=str(transfer_amount))
    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None
    transfers.transfer_oneoff(deliver_on)

    # All set - perform the transfer - VEGA tokens
    # The below transfer is a transfer to VEGA tokens from a user's general account to an asset's Reward Market Proposer account
    # The transfer is in VEGA tokens

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=1345)
    transfers = bankingMod.transfers(context=context,
                                     transfer_to_account=transfer_to_account,
                                     transfer_asset=vega_asset_id,
                                     transfer_to_account_type="Reward_MarketProposer",
                                     transfer_amount=str(transfer_amount))
    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None
    transfers.transfer_oneoff(deliver_on)

    # All set - perform the transfer for the market
    # The below transfer is a transfer to VEGA tokens from a user's general account to an asset's/market Reward Market Proposer account
    # The transfer is in VEGA tokens for the asset/market

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=1524)
    transfers = bankingMod.transfers(context=context,
                                     transfer_to_account=transfer_to_account,
                                     transfer_asset=vega_asset_id,
                                     transfer_market=context["MarketID"],
                                     transfer_to_account_type="Reward_MarketProposer",
                                     transfer_amount=str(transfer_amount))
    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None
    transfers.transfer_oneoff(deliver_on)

    if order_param[0] == "Delayed":
        time.sleep(transfer_delay_time)

    # Reset param so the market proposer threshold is exceeded
    governMod.param_change(context, keyChange='market.liquidityProvision.minLpStakeQuantumMultiple',
                           valChange="1")

    # Check for the Transfer Events
    transfer_events = utils.scan_events(busEventTypeDict.get("Txfer")["Name"],
                                        search_list=[]
                                        )
    # Iterate thru the transfer / account events and determine the balances of each reward account
    # Get the Account Events
    time.sleep(60)

    account_balances = utils.scan_events(busEventTypeDict.get("Account")["Name"],
                                         tmout=time.time() + 10,
                                         search_list=["ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS"]
                                         )
    # logging.info(f"Account Events for the Asset is {account_balances}")
    for event in account_balances:
        logging.info(f"Acc Reward Market Proposer {event}")




def calculate_total_expected_transfer_amount(start_amount, transfer_factor, start_epoch, no_of_transfers):
    total_transfer_amount = start_amount
    transfer_amount = start_amount
    for i in range(no_of_transfers):
        transfer_amount = int(transfer_amount * transfer_factor)
        logging.info(f"Transfer amounts is {transfer_amount}")
        total_transfer_amount = total_transfer_amount + transfer_amount
    return total_transfer_amount

from decimal import Decimal
import time
import calendar

import pytest

import settings
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import get_product
from modules.networkMod import networkMod
from modules.oraclesMod import oracleMod
from modules.orderMod import ordersMod
from modules.rewardMod import rewardMod
from modules.transferMod import transferMod
from modules.acctsMod import accountsMod
from modules.govMod import governMod
from modules.utils import utils
from modules.vegacapsule import network
from settings import *


def add_aprec(asset, amount):
    return astsMod.scale_to_asset_decimal_places(asset=asset, amount=amount)


@pytest.fixture(scope="module", autouse=True)
def transfers_asset_setup(context):
    # Create a new Asset for the transfers tests to use
    governMod.param_change(context, keyChange="transfer.minTransferQuantumMultiple", valChange="0.1")
    if "AssetID" in context:
        logging.info(f"AssetID before reset in transfer tests is {context['AssetID']}")
        context.pop("AssetID")
    astsMod.create_asset(context=context)


@pytest.fixture(autouse=True)
def transfers_setup(context):
    marketsTrading.traders(
        context, count=1, deposit=False, deposit_amount=0, new_trader_set=True, trader_type="no_balance_trader"
    )
    networkMod.stakeholders(
        context, force_new=True, stakeholder_type=("trader", 2, governMod.token_threshold(type="NetworkParam"))
    )

    return


@pytest.fixture()
def min_transfer_amount():
    context = settings.get_context()
    settlement_asset_quantum = int(astsMod.get_asset_by_id(asset=context["AssetID"])["details"]["quantum"])
    quantum_multiple = float(networkMod.return_network_param("transfer.minTransferQuantumMultiple"))
    transfer_amount = int(quantum_multiple * settlement_asset_quantum)
    return transfer_amount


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
def test_transfer_general_to_general_oneoff(context, order_param, min_transfer_amount):
    """
    0057-TRAN-001
    As a user I can transfer funds from a general account I control to another party's general account
    Immediate or Delayed Transfer

    The transfers and margin requirements are in asset precision. ( 0070-MKTD-008)
    Only transfer requests move money between accounts. (0013-ACCT-002)
    """

    # Immediate OR Delayed One Off Transfer
    logging.info(f"Type of One Off Transfer - {order_param[0]}")
    transfer_delay_time = 10
    # Set up the users

    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    transfer_amount = min_transfer_amount

    # Store the balances before transfer
    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=transfer_from_account, accType="General", asset=context["AssetID"]
    )
    bal_before_transfer_to_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=context["no_balance_trader"][0], accType="General", asset=context["AssetID"]
    )

    # Retrieve the Network Params of Interest and store
    np_transfer_fee_factor = float(networkMod.return_network_param("transfer.fee.factor"))

    # Set the Delay time if the transfer is a delayed transfer
    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None

    # All set - perform the transfer
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_asset=context["AssetID"],
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )

    transfer_resp = transfers.transfer_oneoff(deliver_on)
    assert "txHash" in transfer_resp, f"Transfer submission error in wallet {transfer_resp}"

    # This is inevitable - as for a delayed transfer we need to wait for that amount of time before the transfer can happen !!!
    if order_param[0] == "Delayed":
        time.sleep(transfer_delay_time)

    # Check for the Transfer Events
    transfer_events = utils.scan_events(busEventTypeDict.get("Txfer")["Name"], search_list=[])
    # TODO: Need to see what meaningful checks can be done here - update in the next commit

    # Calculate expected Balances after Transfer
    transfer_fees_calculated = int(np_transfer_fee_factor * transfer_amount)
    bal_expected_after_transfer_from_acc = bal_before_transfer_from_acc - (transfer_amount + transfer_fees_calculated)
    bal_expected_after_transfer_to_acc = bal_before_transfer_to_acc + transfer_amount

    # Check for Balances after Transfer
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=bal_expected_after_transfer_to_acc,
    )
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["trader"][0][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=bal_expected_after_transfer_from_acc,
    )

    # Check the data node for the transfer and assert the balances
    # Check the balance of the from account
    balance = accountsMod.get_balances([context["trader"][0][0]], asset=context["AssetID"])
    assert (
        balance[0] == bal_expected_after_transfer_from_acc
    ), f"Balance mismatch in transfer from account - expected {bal_expected_after_transfer_from_acc} found {balance[0]}"

    balance = accountsMod.get_balances([context["no_balance_trader"][0]], asset=context["AssetID"])
    assert (
        balance[0] == bal_expected_after_transfer_to_acc
    ), f"Balance mismatch in transfer to account - expected {bal_expected_after_transfer_to_acc} found {balance[0]}"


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
    accountsMod.WaitUpdatePartyAccountBal(
        context=context, party=context["no_balance_trader"][0], accType="General", assetId=context["AssetID"], expbal=0
    )

    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )
    transfers.transfer_oneoff()

    # Check Account Balance of the to account
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=transfer_amount,
    )


@pytest.mark.full
@pytest.mark.transfers
def test_transfer_oneoff_delayed(context, min_transfer_amount):
    """
    0057-TRAN-001
    As a user I can transfer funds from a general account I control to an other party's general account.
    """
    # Set up the users
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    logging.info(f"Transfer To Acc is {transfer_to_account}")
    transfer_amount = min_transfer_amount
    # Check balance before making the transfer
    accountsMod.WaitUpdatePartyAccountBal(
        context=context, party=context["no_balance_trader"][0], accType="General", assetId=context["AssetID"], expbal=0
    )
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )
    deliver_on = calendar.timegm(time.gmtime()) + 20
    transfers.transfer_oneoff(transfer_deliver_on=deliver_on)

    # NO OPTION - Wait for 20 secs for the transfer to happen as this is a delayed transfer
    time.sleep(20)

    # Check account balance to ensure transfer has happened
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=transfer_amount,
    )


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
def test_transfer_general_to_rewards_oneoff(context, order_param, min_transfer_amount):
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
    transfer_to_account = GLOBAL_REWARDS_ACCOUNT_NUMBER
    transfer_amount = min_transfer_amount

    # Store the balances before transfer
    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=transfer_from_account, accType="General", asset=context["AssetID"]
    )

    bal_before_transfer_to_acc = rewardMod.get_api_asset_reward_pool(asset_id=context["AssetID"])

    # Retrieve the Network Params of Interest and store

    np_transfer_fee_factor = float(networkMod.return_network_param("transfer.fee.factor"))

    # All set - perform the transfer
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_to_account_type="Reward",
        transfer_amount=str(transfer_amount),
    )
    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None
    transfers.transfer_oneoff(deliver_on)

    if order_param[0] == "Delayed":
        time.sleep(transfer_delay_time)
    # Check for the Transfer Events
    transfer_events = utils.scan_events(busEventTypeDict.get("Txfer")["Name"], search_list=[])

    # Calculate expected Balances after Transfer
    transfer_fees_calculated = int(np_transfer_fee_factor * transfer_amount)
    bal_expected_after_transfer_from_acc = bal_before_transfer_from_acc - (transfer_amount + transfer_fees_calculated)
    bal_expected_after_transfer_to_acc = bal_before_transfer_to_acc + transfer_amount

    # Check for Balances after Transfer
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["trader"][0][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=bal_expected_after_transfer_from_acc,
    )

    # Check the data node for the transfer and assert the balances
    # Check the balance of the from account
    balance = accountsMod.get_balances([context["trader"][0][0]], asset=context["AssetID"])
    assert (
        balance[0] == bal_expected_after_transfer_from_acc
    ), f"Balance mismatch in transfer from account - expected {bal_expected_after_transfer_from_acc} found {balance[0]}"

    balance = rewardMod.get_api_asset_reward_pool(asset_id=context["AssetID"])
    assert (
        balance == bal_expected_after_transfer_to_acc
    ), f"Balance mismatch in transfer to account - expected {bal_expected_after_transfer_to_acc} found {balance[0]}"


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
def test_transfer_oneoff_immediate_different_keys_for_signing(context, order_param, min_transfer_amount):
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
    transfer_amount = min_transfer_amount

    # Check balance before making the transfer
    accountsMod.WaitUpdatePartyAccountBal(
        context=context, party=context["no_balance_trader"][0], accType="General", assetId=context["AssetID"], expbal=0
    )

    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )
    if order_param[0] == "SameTrader":
        transfer_resp = transfers.transfer_oneoff(different_keys=True)
        expected_bal = transfer_amount
    else:
        transfer_resp = transfers.transfer_oneoff(different_traders=True, confirm=False)
        assert (
            "this public key is not allowed to be used" in transfer_resp
        ), f"Expected error in transfer response but received {transfer_resp}"
        expected_bal = 0

    # Check Account Balance of the to account
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=expected_bal,
    )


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
def test_transfer_margin_to_general_oneoff(context, order_param, min_transfer_amount):
    """
    0057-TRAN-006, 0057-TRAN-008
    As a user I cannot transfer funds from accounts I own but from the type is not supported (e.g. margin, staking).
    Immediate OR Delayed Transfer
    Cannot transfer into or out of a margin account where there's no position / position size = 0 and no active orders. (0013-ACCT-010)
    """
    # Set up the users
    marketsTrading.traders(context, count=1, deposit=True, new_trader_set=True, trader_type="traders")

    # First create a market and make sure there are some trades and margin account for traders
    governMod.market(context, create_new=True)

    ord_ref, id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        price=950,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
        confirm_order=True,
    )

    ord_ref, ord_id = ordersMod.market_order_submit(
        context, market=context["MarketID"], size=2, side="Sell", trader=context["trader"][0][0], tforce="IOC"
    )

    # Immediate OR Delayed One Off Transfer
    logging.info(f"Type of One Off Transfer - {order_param[0]}")
    transfer_delay_time = 10

    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    # transfer_to_account = context["no_balance_trader"][0]
    transfer_amount = min_transfer_amount

    # Wait for a fresh epoch to start the test
    utils.pause_until_new_epoch()

    # Store the balances before transfer

    accountsMod.wait_for_balances_greater(
        traders=[transfer_from_account],
        comparison_balances=[141046997526015645599],
        type="Margin",
        asset=context["AssetID"],
        wait=5,
    )
    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=transfer_from_account, accType="Margin", asset=context["AssetID"]
    )

    bal_before_transfer_to_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=context["no_balance_trader"][0], accType="General", asset=context["AssetID"]
    )

    # All set - perform the transfer
    # From a margin account to a general account - should fail
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_from_account_type="Margin",
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )

    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None

    response = transfers.transfer_oneoff(deliver_on, confirm=False)
    assert "transfer.from_account_type (is not a valid value)" in response

    if order_param[0] == "Delayed":
        time.sleep(transfer_delay_time)

    # Check Account balances to ensure money movement hasn't happened
    # and the account balances are unchanged
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=bal_before_transfer_to_acc,
    )
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["trader"][0][0],
        accType="Margin",
        assetId=context["AssetID"],
        expbal=bal_before_transfer_from_acc,
    )

    # Check the data node for the transfer and assert the balances
    # Check the balance of the from account
    balance = accountsMod.get_balances([context["trader"][0][0]], type="Margin", asset=context["AssetID"])
    assert (
        balance[0] == bal_before_transfer_from_acc
    ), f"Balance mismatch in transfer from account - expected {bal_before_transfer_from_acc} found {balance[0]}"

    balance = accountsMod.get_balances([context["no_balance_trader"][0]], asset=context["AssetID"])
    assert (
        balance[0] == bal_before_transfer_to_acc
    ), f"Balance mismatch in transfer to account - expected {bal_before_transfer_to_acc} found {balance[0]}"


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

    # Retrieve the networkMod param
    reset_network_param = False
    np_min_transfer_quantum_multiple = networkMod.return_network_param("transfer.minTransferQuantumMultiple")

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=50)

    # Store the balances before transfer
    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=transfer_from_account, accType="General", asset=context["AssetID"]
    )

    bal_before_transfer_to_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=context["no_balance_trader"][0], accType="General", asset=context["AssetID"]
    )

    if np_min_transfer_quantum_multiple != add_aprec(context["AssetID"], "100"):
        reset_network_param = True
        governMod.param_change(context, "transfer.minTransferQuantumMultiple", add_aprec(context["AssetID"], "100"))

    # All set - perform the transfer
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_from_account_type="General",
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )

    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None

    response = transfers.transfer_oneoff(deliver_on, confirm=False)
    assert "could not transfer funds, less than minimal amount requested to transfer" in response

    if order_param[0] == "Delayed":
        time.sleep(transfer_delay_time)

    # Check Account balances to ensure money movement hasn't happened
    # and the account balances are unchanged
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=bal_before_transfer_to_acc,
    )
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["trader"][0][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=bal_before_transfer_from_acc,
    )

    # Check the data node for the transfer and assert the balances
    # Check the balance of the from account
    balance = accountsMod.get_balances([context["trader"][0][0]], asset=context["AssetID"])
    assert (
        balance[0] == bal_before_transfer_from_acc
    ), f"Balance mismatch in transfer from account - expected {bal_before_transfer_from_acc} found {balance[0]}"

    balance = accountsMod.get_balances([context["no_balance_trader"][0]], asset=context["AssetID"])
    assert (
        balance[0] == bal_before_transfer_to_acc
    ), f"Balance mismatch in transfer to account - expected {bal_before_transfer_to_acc} found {balance[0]}"

    # Reset back the networkMod param
    if reset_network_param:
        governMod.param_change(context, "transfer.minTransferQuantumMultiple", np_min_transfer_quantum_multiple)


@pytest.mark.parametrize(
    "order_param",
    (["Delayed"],),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.transfers
@pytest.mark.wallet_v1
def test_transfer_spam_protection_oneoff(context, order_param, min_transfer_amount):
    """
    0057-TRAN-009
    The spam protection mechanics prevent me to do more than spam.protection.maxUserTransfersPerEpoch transfers per epoch.
    Immediate OR Delayed Transfer
    """

    # Immediate OR Delayed One Off Transfer
    logging.info(f"Type of One Off Transfer - {order_param[0]}")
    transfer_delay_time = 10

    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]

    # Retrieve the networkMod param
    reset_network_param = False
    spam_max_user_transfers_per_epoch = "3"
    np_spam_max_user_transfers_per_epoch = networkMod.return_network_param("spam.protection.maxUserTransfersPerEpoch")
    if np_spam_max_user_transfers_per_epoch != spam_max_user_transfers_per_epoch:
        reset_network_param = True
        governMod.param_change(context, "spam.protection.maxUserTransfersPerEpoch", spam_max_user_transfers_per_epoch)

    transfer_amount = min_transfer_amount

    # Store the balances before transfer
    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=transfer_from_account, accType="General", asset=context["AssetID"]
    )

    bal_before_transfer_to_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=context["no_balance_trader"][0], accType="General", asset=context["AssetID"]
    )

    # All set - perform the transfer
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_from_account_type="General",
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )

    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None

    # Wait for the start of the new epoch
    utils.pause_until_new_epoch()
    for i in range(5):
        logging.info(f"Transfer Number {i}")
        response = transfers.transfer_oneoff(deliver_on, failure_expected="spam")
    txn_hash = response["txHash"]

    if order_param[0] == "Delayed":
        time.sleep(transfer_delay_time)

    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False
    )
    logging.info(f"List of Transfers is {transfers}")
    # Ensure the total number of transfers returned is equal to the networkMod param for spam protection
    # Meaning although we pumped in more transfers within the epoch , the system accepts / processes only spam.protection.maxUserTransfersPerEpoch
    # In the test above , we pumped in 5 transfers BUT only 3 will have been processed
    assert len(transfers_list["transfers"]) == int(
        spam_max_user_transfers_per_epoch
    ), f"Expected {spam_max_user_transfers_per_epoch} transfers but found {len(transfers_list['transfers'])}"

    # Check that the transfers are the ones that we submitted just above
    for i in range(len(transfers_list["transfers"])):
        assert transfers_list["transfers"][i]["amount"] == str(transfer_amount)
        assert transfers_list["transfers"][i]["reference"] == "TestTransfer"
        assert transfers_list["transfers"][i]["to"] == transfer_to_account

    # Reset back the networkMod param
    if reset_network_param:
        governMod.param_change(
            context, "spam.protection.maxUserTransfersPerEpoch", np_spam_max_user_transfers_per_epoch
        )
    yield
    governMod.param_change(context, "spam.protection.maxUserTransfersPerEpoch", 20)


@pytest.mark.full
@pytest.mark.transfers
def test_oneoff_transfer_with_maxUserTransfersPerEpoch(context, min_transfer_amount):
    """
    0057-TRAN-060
    If the network parameter spam.protection.maxUserTransfersPerEpoch is modified, this modification is applied
    immediately, i.e., transfers are accepted/rejected according to the new parameter. This holds for both increase
    and decrease. In the case of a decrease, existing recurring transfers are not cancelled. (0057-TRAN-060)
    """

    # Set np spam limt high back the networkMod param (genesis default)
    governMod.param_change(context, "spam.protection.maxUserTransfersPerEpoch", "20")
    transfer_amount = min_transfer_amount

    # setup 10 recurring transfer to ensure not affected by maxUserTransfersPerEpoch reduction

    # set up 10 unique accounts to transfer to

    marketsTrading.traders(context, count=10, deposit=True, new_trader_set=True, trader_type="from_accounts_spam_test")

    # get all the recurring trfs in same epoch - same party to submit
    utils.reset_epoch(context, "15s")
    recurring_responses = []
    logging.info("Submitting 10 recurring transfers - max currently allowed is 20")
    for recurr_tr in range(10):
        # select a unique to account for the recurring transfers to not impact next cases
        transfers_recurring = transferMod.Transfers(
            transfer_submitter=context["from_accounts_spam_test"][recurr_tr],
            transfer_to_account=context["pubkeys"][context["no_balance_trader"][0]],
            transfer_amount=str(transfer_amount + recurr_tr),
        )
        epoch = networkMod.getEpochData()
        logging.info(f"Current Epoch is {epoch.epoch.seq}")
        response = transfers_recurring.transfer_recurring(
            transfer_start_epoch=epoch.epoch.seq + 1, transfer_number_of_recurrences=2, confirm_transfer=False
        )
        recurring_responses.append(response)
    # move to next eoch to activate recurrign transfers
    utils.pause_until_new_epoch()

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=18)
    transfers_oneoff = transferMod.Transfers(
        transfer_submitter=context["trader"][0][0],
        transfer_from_account_type="General",
        transfer_to_account=context["pubkeys"][context["no_balance_trader"][0]],
        transfer_amount=str(transfer_amount),
    )

    # reduce NP and ensure newvalue is immediately considered
    governMod.param_change(context, "spam.protection.maxUserTransfersPerEpoch", "1")

    # decreased NP , ensure newvalue is immediately in force
    logging.info("Submitting three one-off transfers - max allowed is 1")
    utils.pause_until_new_epoch()
    responses = [transfers_oneoff.transfer_oneoff(confirm=False) for i in range(3)]
    assert (
        sum(
            "party has already submitted the maximum number of transactions of this type per epoch" in response
            for response in responses
        )
        == 2
    )
    assert sum("transactionHash" in response for response in responses) == 1

    utils.pause_until_new_epoch()
    # increase NP and ensure newvalue is immediately in force
    governMod.param_change(context, "spam.protection.maxUserTransfersPerEpoch", "5")
    utils.pause_until_new_epoch()
    logging.info("Submitting 10 one-off transfers - max allowed is 5")
    responses = [transfers_oneoff.transfer_oneoff(confirm=False) for i in range(10)]
    assert (
        sum(
            "party has already submitted the maximum number of transactions of this type per epoch" in response
            for response in responses
        )
        == 5
    )
    assert sum("transactionHash" in response for response in responses) == 5
    logging.info(f"end {time.time()}")

    # now check recurring transfers to ensure all at STATUS_DONE

    for r in recurring_responses:
        pk = r["transaction"]["From"]["PubKey"]
        transfers_list = transferMod.get_transfer_requests_for_party(
            party_id=pk, is_from=True, is_to=False, expected_no_of_transfers=1
        )
        assert len(transfers_list) > 0, f"No recurring transfer found for {pk}"
        transfer_data = transfers_list["transfers"][0]
        assert (
            transfer_data["status"] == "STATUS_DONE"
        ), f"Recurring transfer not found at STATUS_DONE? {transfer_data=}"

    # reset to default
    governMod.param_change(context, "spam.protection.maxUserTransfersPerEpoch", "20")


@pytest.mark.full
@pytest.mark.transfers
def test_transfer_oneoff_delayed_cancelled(context, min_transfer_amount):
    """
    0057-TRAN-010
    A delayed one-off transfer cannot be cancelled once set-up.
    """
    # Set up the users

    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    logging.info(f"Transfer To Acc is {transfer_to_account}")

    # Check balance before making the transfer
    accountsMod.WaitUpdatePartyAccountBal(
        context=context, party=context["no_balance_trader"][0], accType="General", assetId=context["AssetID"], expbal=0
    )
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_amount=min_transfer_amount,
    )
    deliver_on = calendar.timegm(time.gmtime()) + 100
    # Submit the request for the delayed transfer
    transfers.transfer_oneoff(transfer_deliver_on=deliver_on)

    # Retrieve and check the status of the transfer request
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False, expected_no_of_transfers=1
    )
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
    assert "recurring transfer does not exists" in utils.find_failed_transaction_by_hash(
        txn_hash
    ), f"Transfer error not found in transaction result event"
    # Check Tx Error Events

    # Retrieve and check the status of the transfer request
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False
    )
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
    accountsMod.WaitUpdatePartyAccountBal(
        context=context, party=context["no_balance_trader"][0], accType="General", assetId=context["AssetID"], expbal=0
    )
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )
    epoch = networkMod.getEpochData()
    logging.info(f"Current Epoch is {epoch.epoch.seq}")
    start_epoch = epoch.epoch.seq + 2
    transfers.transfer_recurring(transfer_start_epoch=start_epoch, transfer_number_of_recurrences=5)

    # Transfer request submitted , wait for 1 epoch and make sure the transfers haven't started yet
    # The account balance should be the same
    utils.pause_until_new_epoch(no_epochs=1)
    accountsMod.WaitUpdatePartyAccountBal(
        context=context, party=context["no_balance_trader"][0], accType="General", assetId=context["AssetID"], expbal=0
    )

    # Wait for 1 more epoch and the transfers should start happening
    utils.pause_until_new_epoch(no_epochs=1)
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=transfer_amount,
    )

    # Retrieve the transfer and asert the data
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False
    )
    logging.info(f"Transfer is {transfers_list}")
    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"

    # Wait for the remaining epochs for all of the recurring transfers to complete
    utils.pause_until_new_epoch(no_epochs=5)

    exp_bal = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=6000)
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=exp_bal,
    )

    # Once again wait for the next epoch and then check if balance is the same
    utils.pause_until_new_epoch()
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=exp_bal,
    )

    # Retrieve the transfer and asert the data
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False
    )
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
    np_transfer_fee_factor = float(networkMod.return_network_param("transfer.fee.factor"))

    # Check balance before making the transfer
    accountsMod.WaitUpdatePartyAccountBal(
        context=context, party=context["no_balance_trader"][0], accType="General", assetId=context["AssetID"], expbal=0
    )

    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )
    epoch = networkMod.getEpochData()
    logging.info(f"Current Epoch is {epoch.epoch.seq}")

    start_epoch = epoch.epoch.seq + 2
    transfers.transfer_recurring(
        transfer_start_epoch=start_epoch,
        transfer_number_of_recurrences=transfer_number_of_recurrences,
        transfer_factor=str(transfer_factor),
    )

    # Transfer request submitted , wait for 1 epoch and make sure the transfers haven't started yet
    # The account balance should be the same
    utils.pause_until_new_epoch(no_epochs=1)
    accountsMod.WaitUpdatePartyAccountBal(
        context=context, party=context["no_balance_trader"][0], accType="General", assetId=context["AssetID"], expbal=0
    )

    # Retrieve and store the Infra account balance of the asser - this is the starting / initial balance
    initial_asset_infra_account_balance = accountsMod.GetInfraAccountBal(assetId=context["AssetID"])
    logging.info(f"Starting Infra Acc Balance is {initial_asset_infra_account_balance}")

    # Wait for 1 more epoch and the transfers should start happening
    utils.pause_until_new_epoch(no_epochs=1)
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=transfer_amount,
    )
    # Calculate the expected fees based on the starting amount
    expected_fees = int(np_transfer_fee_factor * transfer_amount)

    # Check if the Infra account of the asset is credited with the above fees
    # Check Infra Account balance for the asset from the events
    # Add the initial infra acc balance to the new expected fees
    search_list = [
        str(expected_fees + initial_asset_infra_account_balance),
        context["AssetID"],
        "ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
    ]
    account_balance = utils.scan_events(
        busEventTypeDict.get("Account")["Name"], tmout=time.time() + max_wait, search_list=search_list
    )
    if len(account_balance) == 0:
        # Increment the expected fees by 1 and check if the event is found
        expected_fees = expected_fees + 1
        search_list = [str(expected_fees), context["AssetID"], "ACCOUNT_TYPE_FEES_INFRASTRUCTURE"]
        account_balance = utils.scan_events(
            busEventTypeDict.get("Account")["Name"], tmout=time.time() + max_wait, search_list=search_list
        )
    assert (
        len(account_balance) == 1
    ), f"Expected 1 event for Infra Account balance for {expected_fees},found {account_balance}"

    # Wait for the next epoch and the transfer amount should start decreasing
    expected_balance_to_account = transfer_amount + (transfer_amount * transfer_factor)
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=expected_balance_to_account,
        timeout=30,
    )

    # Calculate and assert the transfer fees for this epoch
    expected_fees = (np_transfer_fee_factor * transfer_factor) * transfer_amount

    # Check Infra Account balance for the asset from the events
    expected_bal = int(expected_fees) + initial_asset_infra_account_balance
    search_list = [str(expected_bal), context["AssetID"], "ACCOUNT_TYPE_FEES_INFRASTRUCTURE"]
    account_balance = utils.scan_events(
        busEventTypeDict.get("Account")["Name"], tmout=time.time() + max_wait, search_list=search_list
    )
    assert (
        len(account_balance) == 1
    ), f"Expected 1 event for Infra Account balance for {expected_fees},found {account_balance}"

    # Retrieve the transfer and assert the data
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False
    )
    logging.info(f"Transfer is {transfers_list}")
    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"

    # Wait for the remaining epochs for all of the recurring transfers to complete
    utils.pause_until_new_epoch(no_epochs=5)
    expected_total_transfer_amount = calculate_total_expected_transfer_amount(
        start_amount=transfer_amount,
        transfer_factor=transfer_factor,
        start_epoch=start_epoch,
        no_of_transfers=transfer_number_of_recurrences,
    )

    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=expected_total_transfer_amount,
    )

    # Once again wait for the next epoch and then check if balance is the same
    utils.pause_until_new_epoch()
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=expected_total_transfer_amount,
    )

    # Retrieve the transfer and asert the data
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False, expected_status="STATUS_DONE"
    )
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
    accountsMod.WaitUpdatePartyAccountBal(
        context=context, party=context["no_balance_trader"][0], accType="General", assetId=context["AssetID"], expbal=0
    )
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )
    epoch = networkMod.getEpochData()
    logging.info(f"Current Epoch is {epoch.epoch.seq}")
    start_epoch = epoch.epoch.seq + 2
    transfers.transfer_recurring(transfer_start_epoch=start_epoch)

    # Transfer request submitted , wait for 1 epoch and make sure the transfers haven't started yet
    # The account balance should be the same
    utils.pause_until_new_epoch(no_epochs=1)
    accountsMod.WaitUpdatePartyAccountBal(
        context=context, party=context["no_balance_trader"][0], accType="General", assetId=context["AssetID"], expbal=0
    )

    # Wait for 1 more epoch and the transfers should start happening
    utils.pause_until_new_epoch(no_epochs=1)
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=transfer_amount,
    )

    # Retrieve the transfer and asert the data
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False
    )
    logging.info(f"Transfer is {transfers_list}")
    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"

    # Assert that the transfer does not have the endEpoch element , meaning the transfers will go on indefinitely
    # Until the from account runs out of money OR the transfer is cancelled
    assert "endEpoch" not in transfers_list, f"Element endEpoch NOT expected in this transfer {transfers_list}"

    # Wait for the remaining epochs for all of the recurring transfers to complete
    utils.pause_until_new_epoch(no_epochs=3)

    exp_bal = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=4000)
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=exp_bal,
    )

    # Wait for a couple of epochs and check that the transfer is still ongoing
    utils.pause_until_new_epoch(no_epochs=4)

    # Retrieve the transfer and asert the data
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False
    )
    logging.info(f"Transfer is {transfers_list}")
    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"

    # This transfer will keep ON going until the from account runs ot of money OR
    # Until the transfer is Cancelled


@pytest.mark.full
@pytest.mark.transfers
def test_cancel_recurring_transfer_due_to_amount_falling_below_min_transfer_quantum_multiple_times_quantum(
    context, min_transfer_amount
):
    """
    0057-TRAN-053
    As a user I can create a recurring transfer that recurs as long as the amount is greater than
    transfer.minTransferQuantumMultiple x quantum, with the amount transfer decreasing.
    """
    # Set up the users

    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    logging.info(f"Transfer To Acc is {transfer_to_account}")

    # Retrieve the networkMod param
    reset_network_param = False

    # Set the transfer amount
    # After a couple of transfers the transfer amount will drop below the transfer.minTransferQuantumMultiple x quantum
    # And the recurring transfer will be cancelled by the system
    # total_transfer_amount = (min_transfer_amount * 2) * 10
    transfer_factor = 0.5
    transfer_amount = int(min_transfer_amount) * 10

    # Check balance before making the transfer

    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=transfer_from_account, accType="General", asset=context["AssetID"]
    )

    bal_before_transfer_to_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=context["no_balance_trader"][0], accType="General", asset=context["AssetID"]
    )

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()
    # Get the Epoch number and set the starting epoch for the recurring transfer
    epoch = networkMod.getEpochData()
    logging.info(f"Current Epoch is {epoch.epoch.seq}")
    start_epoch = epoch.epoch.seq + 1

    # Submit the recurring transfer
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )
    transfers.transfer_recurring(
        transfer_start_epoch=start_epoch, transfer_factor=str(transfer_factor), transfer_number_of_recurrences=8
    )

    # Wait for one epoch and make sure the transfer has started
    utils.pause_until_new_epoch()

    # Now in the new epoch, transfers should be starting , so check the to account and make sure the balance has increased
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=transfer_amount,
    )

    # Now retrieve the transfer and assert the data
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False
    )

    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"
    assert transfers_list["transfers"][0]["amount"] == str(transfer_amount)

    # The recurring transfer should get cancelled after 3 more epochs - the transfer factor has been set to 0.5
    # Transfer amount at end of 1st epoch = 500, next 250, then 125 and then 62 which is less than the
    # transfer.minTransferQuantumMultiple (100) x quantum amount (1e18)
    # So now wait for 3 epochs and then check the status of the transfer
    utils.pause_until_new_epoch(no_epochs=5)

    # Get the list of transfers and check that the transfer has been STOPPED
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False
    )

    logging.info(
        f"Transfer status after transfer amount drops below transfer.minTransferQuantumMultiple x quantum  is {transfers_list}"
    )
    assert transfers_list["transfers"][0]["id"] == transfer_id
    assert transfers_list["transfers"][0]["status"] == "STATUS_STOPPED"
    assert (
        transfers_list["transfers"][0]["reason"]
        == "could not transfer funds, less than minimal amount requested to transfer"
    )


@pytest.mark.full
@pytest.mark.transfers
def test_oneoff_transfer_with_changed_minTransferQuantumMultiple_value(context):
    """
    0057-TRAN-061
    If the network parameter transfer.minTransferQuantumMultiple is modified, this modification is applied immediately on,
    i.e., transfers are accepted/rejected according to the new parameter. This holds for both increase and decrease.
    """
    np_min_transfer_quantum_multiple = networkMod.return_network_param("transfer.minTransferQuantumMultiple")
    governMod.param_change(context, "transfer.minTransferQuantumMultiple", "0.1")

    # Identify the 'from' and 'to' accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]

    settlement_asset_quantum = int(astsMod.get_asset_by_id(asset=context["AssetID"])["details"]["quantum"])

    # minTransferQuantumMultiple increased / transfer under min- next one off transfer affected
    governMod.param_change(context, "transfer.minTransferQuantumMultiple", "1.0")
    quantum_multiple = float(networkMod.return_network_param("transfer.minTransferQuantumMultiple"))
    transfer_amount = int(quantum_multiple * settlement_asset_quantum) - 1
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
        transfer_asset=context["AssetID"],
    )
    resp = transfers.transfer_oneoff(confirm=False)
    assert (
        "the network could not process the transaction: could not transfer funds, less than minimal amount requested to transfer"
        in resp
    )

    # minTransferQuantumMultiple decreased / transfer under min - next one off transfer affected

    governMod.param_change(context, "transfer.minTransferQuantumMultiple", "0.05")
    quantum_multiple = float(networkMod.return_network_param("transfer.minTransferQuantumMultiple"))
    transfer_amount = int(quantum_multiple * settlement_asset_quantum) - 1
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
        transfer_asset=context["AssetID"],
    )
    resp = transfers.transfer_oneoff(confirm=False)
    assert (
        "the network could not process the transaction: could not transfer funds, less than minimal amount requested to transfer"
        in resp
    )

    # minTransferQuantumMultiple updated during recurring transfers -  recurring transfer is cancelled

    matching_min = int(quantum_multiple * settlement_asset_quantum)
    utils.reset_epoch(context, "15s")
    transfers_recurring = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_amount=str(matching_min),
        transfer_asset=context["AssetID"],
    )
    epoch = networkMod.getEpochData()
    response = transfers_recurring.transfer_recurring(
        transfer_start_epoch=epoch.epoch.seq + 1, transfer_number_of_recurrences=2, confirm_transfer=False
    )
    # move to next eoch to activate recurrign transfers
    utils.pause_until_new_epoch()
    # first transfer should be ok
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False
    )
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"

    governMod.param_change(context, "transfer.minTransferQuantumMultiple", "0.1")
    # future transfer will fail due to quantum
    utils.pause_until_new_epoch()

    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False
    )
    assert transfers_list["transfers"][0]["status"] == "STATUS_STOPPED"
    assert (
        transfers_list["transfers"][0]["reason"]
        == "could not transfer funds, less than minimal amount requested to transfer"
    )

    # Reset back the networkMod param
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

    bal_before_transfer_to_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=context["no_balance_trader"][0], accType="General", asset=context["AssetID"]
    )

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()
    # Get the Epoch number and set the starting epoch for the recurring transfer
    epoch = networkMod.getEpochData()
    logging.info(f"Current Epoch is {epoch.epoch.seq}")
    start_epoch = epoch.epoch.seq + 1

    # Submit the recurring transfer
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )
    transfers.transfer_recurring(transfer_start_epoch=start_epoch, transfer_number_of_recurrences=100)

    # Wait for one epoch and make sure the transfer has started
    utils.pause_until_new_epoch()

    # Now in the new epoch, transfers should be starting , so check the to account and make sure the balance has increased
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=transfer_amount,
    )

    # Now retrieve the transfer and assert the data
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False
    )

    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"
    assert transfers_list["transfers"][0]["amount"] == str(transfer_amount)

    # Now cancel the transfer
    cancel_resp = transfers.transfer_cancel(transfer_id=transfer_id)

    # Get the acc balance of the to account
    bal_transfer_to_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=context["no_balance_trader"][0], accType="General", asset=context["AssetID"]
    )

    # Wait for another epoch and then check that the account balance has NOT increased
    # Confirming that the recurring transfer has been cancelled
    utils.pause_until_new_epoch()
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=bal_transfer_to_acc,
    )

    # Once again , get the list of transfers and check that the transfer has been cancelled
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False
    )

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
    accountsMod.WaitUpdatePartyAccountBal(
        context=context, party=context["no_balance_trader"][0], accType="General", assetId=context["AssetID"], expbal=0
    )
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account, transfer_to_account=transfer_to_account, transfer_amount="1000"
    )
    epoch = networkMod.getEpochData()
    logging.info(f"Current Epoch is {epoch.epoch.seq}")
    start_epoch = epoch.epoch.seq + 10
    transfers.transfer_recurring(
        transfer_start_epoch=start_epoch, transfer_number_of_recurrences=100, add_precision=True
    )
    utils.pause_until_new_epoch()

    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False, expected_no_of_transfers=1
    )
    logging.info(f"Transfer is {transfers_list}")
    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"

    # Now cancel the transfer
    cancel_resp = transfers.transfer_cancel(transfer_id=transfer_id)

    # Once again , get the list of transfers and check that the transfer has been cancelled
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account],
        is_from=True,
        is_to=False,
        expected_status="STATUS_CANCELLED",
    )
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

    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=transfer_from_account, accType="General", asset=context["AssetID"]
    )

    # Set the transfer amount to half the starting balance
    # This means the first transfer will go through and the next transfer will fail due to insufficient funds
    transfer_amount = Decimal(bal_before_transfer_from_acc) / 2

    bal_before_transfer_to_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=context["no_balance_trader"][0], accType="General", asset=context["AssetID"]
    )

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()
    # Get the Epoch number and set the starting epoch for the recurring transfer
    epoch = networkMod.getEpochData()
    logging.info(f"Current Epoch is {epoch.epoch.seq}")
    start_epoch = epoch.epoch.seq + 1

    # Submit the recurring transfer
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )
    transfers.transfer_recurring(transfer_start_epoch=start_epoch, transfer_number_of_recurrences=100)

    # Wait for one epoch and make sure the transfer has started
    utils.pause_until_new_epoch()

    # Now in the new epoch, transfers should be starting , so check the to account and make sure the balance has increased
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=transfer_amount,
    )

    # Now retrieve the transfer and assert the data
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False, expected_no_of_transfers=1
    )

    transfer_id = transfers_list["transfers"][0]["id"]
    assert transfers_list["transfers"][0]["status"] == "STATUS_PENDING"
    assert transfers_list["transfers"][0]["amount"] == str(transfer_amount)

    # Now wait for another epoch
    utils.pause_until_new_epoch()

    # Get the acc balance of the to account
    bal_transfer_to_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=context["no_balance_trader"][0], accType="General", asset=context["AssetID"]
    )

    # Wait for another epoch and then check that the account balance has NOT increased
    # Confirming that the recurring transfer has been cancelled
    utils.pause_until_new_epoch()
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["no_balance_trader"][0],
        accType="General",
        assetId=context["AssetID"],
        expbal=bal_transfer_to_acc,
    )

    # Once again , get the list of transfers and check that the transfer has been STOPPED
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account], is_from=True, is_to=False
    )

    logging.info(f"Transfer List after insufficient funds is {transfers_list}")
    assert transfers_list["transfers"][0]["id"] == transfer_id
    assert transfers_list["transfers"][0]["status"] == "STATUS_STOPPED"


@pytest.mark.parametrize(
    "order_param",
    (["Immediate"]),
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

    governMod.param_change(context, keyChange="validators.epoch.length", valChange="30s")

    # Identify the accounts for the from and to accounts
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    transfer_from_account = context["trader"][0][0]
    deposit_vega_tokens = 1000
    token = network.Token()
    network.ERC20Bridge().erc20_deposits(
        context, token, context["trader"][0][0], networkMod.get_eth_accounts()[8], deposit_vega_tokens, True, True
    )
    transfer_to_account = GLOBAL_REWARDS_ACCOUNT_NUMBER
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=120)

    # Check for Balances after Deposit
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["trader"][0][0],
        accType="General",
        assetId=vega_asset_id,
        expbal=astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=deposit_vega_tokens),
    )

    # Store the balances before transfer
    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=transfer_from_account, accType="General", asset=vega_asset_id
    )

    bal_before_transfer_to_acc = rewardMod.get_api_asset_reward_pool(asset_id=vega_asset_id)

    # Retrieve the Network Params of Interest and store
    np_transfer_fee_factor = float(networkMod.return_network_param("transfer.fee.factor"))

    # Wait for a fresh epoch to start before starting the tests
    utils.pause_until_new_epoch()

    # All set - perform the transfer
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_asset=vega_asset_id,
        transfer_to_account_type="Reward",
        transfer_amount=str(transfer_amount),
    )
    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None
    transfers.transfer_oneoff(deliver_on)

    if order_param[0] == "Delayed":
        time.sleep(transfer_delay_time)
    # Check for the Transfer Events
    transfer_events = utils.scan_events(busEventTypeDict.get("Txfer")["Name"], search_list=[])
    # Calculate expected Balances after Transfer
    transfer_fees_calculated = int(np_transfer_fee_factor * transfer_amount)
    bal_expected_after_transfer_from_acc = bal_before_transfer_from_acc - (transfer_amount + transfer_fees_calculated)
    bal_expected_after_transfer_to_acc = bal_before_transfer_to_acc + transfer_amount

    # Check for Balances after Transfer
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=context["trader"][0][0],
        accType="General",
        assetId=vega_asset_id,
        expbal=bal_expected_after_transfer_from_acc,
    )

    # Check the data node for the transfer and assert the balances
    # Check the balance of the from account
    balance = accountsMod.get_balances([context["trader"][0][0]], asset=vega_asset_id)
    assert (
        balance[0] == bal_expected_after_transfer_from_acc
    ), f"Balance mismatch in transfer from account - expected {bal_expected_after_transfer_from_acc} found {balance[0]}"

    balance = rewardMod.get_api_asset_reward_pool(
        asset_id=vega_asset_id, expected_value=bal_expected_after_transfer_to_acc
    )
    assert (
        balance == bal_expected_after_transfer_to_acc
    ), f"Balance mismatch in transfer to account - expected {bal_expected_after_transfer_to_acc} found {balance[0]}"


def calculate_total_expected_transfer_amount(start_amount, transfer_factor, start_epoch, no_of_transfers):
    total_transfer_amount = start_amount
    transfer_amount = start_amount
    for i in range(no_of_transfers):
        transfer_amount = int(transfer_amount * transfer_factor)
        logging.info(f"Transfer amounts is {transfer_amount}")
        total_transfer_amount = total_transfer_amount + transfer_amount
    return total_transfer_amount


@pytest.mark.parametrize(
    "transfer_from_account_type, transfer_to_account_type, error",
    [
        ("General", "Insurance", "account type is not valid for one off transfer"),
        ("Insurance", "General", "transfer.from_account_type (is not a valid value)"),
    ],
)
@pytest.mark.full
@pytest.mark.transfers
def test_transfer_to_and_from_the_insurance_account(
    context, traders, market, transfer_from_account_type, transfer_to_account_type, error, min_transfer_amount
):
    """
    Only protocol-initiated aka internal transfer requests move money in or out of the insurance account.
    User initiated transfer requests cannot be used to move funds in or out of insurance pool. (0013-ACCT-021)
    """

    market_insurance_accounts_before = accountsMod.get_market_accounts(
        market_id=context["MarketID"], acct_type="Insurance", asset_id=context["AssetID"]
    )

    market_id = market

    assert market_insurance_accounts_before["marketId"] == market_id
    assert market_insurance_accounts_before["asset"] == context["AssetID"]
    assert market_insurance_accounts_before["type"] == "ACCOUNT_TYPE_INSURANCE"

    transfer_from_account = context["traders"][0]
    transfer_to_account = market_insurance_accounts_before["asset"]
    transfer_amount = min_transfer_amount

    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_from_account_type=transfer_from_account_type,
        transfer_to_account=transfer_to_account,
        transfer_to_account_type=transfer_to_account_type,
        transfer_amount=str(transfer_amount),
    )

    transfer_response = transfers.transfer_oneoff(confirm=False)
    assert error in transfer_response


@pytest.mark.full
@pytest.mark.transfers
def test_transfer_to_insurance_account_closed_markets(
    context,
    proposer,
):
    """
    When all markets of a risk universe expire and/or are closed, the insurance pool account has its outstanding funds redistributed
    to the global insurance pool account for the appropriate asset (if it doesn't exist create it) and other insurance pools using
    the same asset. (0013-ACCT-032)
    """

    closed_markets_asset = astsMod.create_asset(context, asset_name="closed_markets_asset")
    market1 = governMod.Market(context, proposer, assetId=closed_markets_asset)
    market2 = governMod.Market(context, proposer, assetId=closed_markets_asset)
    market3 = governMod.Market(context, proposer, assetId=closed_markets_asset)
    market1.propose(proposer)
    market2.propose(proposer)
    market3.propose(proposer)
    ordersMod.reset_market(context, market1.id, asset_to_use="closed_markets_asset")
    ordersMod.reset_market(context, market2.id, asset_to_use="closed_markets_asset")
    ordersMod.reset_market(context, market3.id, asset_to_use="closed_markets_asset")

    pre_restart_insurance_pool_bal1 = accountsMod.fund_insurance_account_by_transfer(
        market1.id, closed_markets_asset, proposer, amount=76
    )
    logging.info(f"{pre_restart_insurance_pool_bal1=}")
    pre_restart_insurance_pool_bal2 = accountsMod.fund_insurance_account_by_transfer(
        market2.id, closed_markets_asset, proposer, amount=12
    )
    logging.info(f"{pre_restart_insurance_pool_bal2=}")
    pre_restart_insurance_pool_bal3 = accountsMod.fund_insurance_account_by_transfer(
        market3.id, closed_markets_asset, proposer, amount=5
    )
    logging.info(f"{pre_restart_insurance_pool_bal3=}")
    utils.pause_until_new_epoch()

    global_insurance_amount_before_termination = accountsMod.get_global_insurance_account_balance(
        asset_id=closed_markets_asset
    )
    market1_ins = accountsMod.get_market_accounts(
        acct_type="Insurance", asset_id=closed_markets_asset, market_id=market1.id
    )["balance"]
    market2_ins = accountsMod.get_market_accounts(
        acct_type="Insurance", asset_id=closed_markets_asset, market_id=market2.id
    )["balance"]
    market3_ins = accountsMod.get_market_accounts(
        acct_type="Insurance", asset_id=closed_markets_asset, market_id=market3.id
    )["balance"]

    # Close the markets via Market Governance
    proposal_state_update = governMod.UpdateMarketStateProposal(market1.id, update_type="Terminate", settle_price=1000)
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_closed(market1.id)

    proposal_state_update = governMod.UpdateMarketStateProposal(market2.id, update_type="Terminate", settle_price=1000)
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_closed(market2.id)

    proposal_state_update = governMod.UpdateMarketStateProposal(market3.id, update_type="Terminate", settle_price=1000)
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_closed(market3.id)

    total_market_insurance_bals = int(market1_ins) + int(market2_ins) + int(market3_ins)
    accountsMod.wait_for_global_insurance_balance(
        expected=global_insurance_amount_before_termination + total_market_insurance_bals,
        asset_id=closed_markets_asset,
        already_scaled=True,
    )


@pytest.mark.full
@pytest.mark.transfers
@pytest.mark.parametrize(
    "invalid_type",
    [
        "Margin",
        "Infra",
        "Liquidity",
        "Maker",
        "Bond",
        "Reward_MakerPaidFees",
        "Reward_MakerReceivedFees",
        "Reward_LPFees",
        "Reward_MarketProposer",
        "Insurance",
        "Settlement",
    ],
)
def test_reject_invalid_transfer(context, invalid_type, min_transfer_amount):
    """
    0057-TRAN-059 party should be unable to transfer funds to any of the below account with a to account of a regular party and a special account type
    """
    transfers = transferMod.Transfers(
        transfer_submitter=context["trader"][0][0],
        transfer_from_account_type="General",
        transfer_to_account=context["pubkeys"][context["no_balance_trader"][0]],
        transfer_to_account_type=invalid_type,
        transfer_amount=str(min_transfer_amount),
    )

    transfer_response = transfers.transfer_oneoff(confirm=False)
    assert "txHash" not in transfer_response
    assert "error" in transfer_response
    assert "account type is not valid for one off transfer" in transfer_response


@pytest.mark.full
@pytest.mark.transfers
def test_oneoff_transfer_with_changed_fee_factor(context):
    """
    0057-TRAN-062
    If the network parameter <transfer.fee.factor> is modified, this modification is applied immediately,
    i.e., transfers are accepted/rejected according to the new parameter. This holds for both increase and decrease.
    """

    # Create from party - no accounts
    marketsTrading.traders(context, count=1, deposit=False, new_trader_set=True, trader_type="fee_balance_trader")

    transfer_from_account = context["fee_balance_trader"][0]
    transfer_from_account_party = context["pubkeys"][transfer_from_account]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]

    # tests will ensure that any increase in the fee factor impacts new transfers immediately
    # if submitter does not have enough funds to cover the chargeable % of the transfer amount then
    # transfer is rejected - applies to recuring and on-off transfers

    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=100)

    # Store the balances before transfer
    bal_before_transfer_from_acc = accountsMod.GetPartyAccountBal(
        context=context, trader=transfer_from_account, accType="General", asset=context["AssetID"]
    )

    # Retrieve the default 'transfer.fee.factor' value and store it
    np_transfer_fee_factor = float(networkMod.return_network_param("transfer.fee.factor"))

    # Increase fee factor and expect to take into force during the current epoch
    governMod.param_change(context, "transfer.fee.factor", "0.003")

    # Perform the transfer - expecting rejection
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )

    transfer_resp = transfers.transfer_oneoff(confirm=False)
    assert (
        "the network could not process the transaction: could not transfer funds, account does not exist"
        in transfer_resp
    )

    # Update from party with an asset balance which we need to transfer - albeit less than needed to pay fee
    marketsTrading.traders(context, update_balance=True, trader_type="fee_balance_trader", deposit_amount=100.2)

    # Perform the transfer - expecting rejection again
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )

    transfer_resp = transfers.transfer_oneoff(confirm=False)
    assert (
        "the network could not process the transaction: could not transfer funds, not enough funds to transfer"
        in transfer_resp
    )

    # Decrease fee factor and expect to take into force during the current epoch
    governMod.param_change(context, "transfer.fee.factor", "0.002")

    # Perform the transfer - expecting success - from party
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )

    transfer_resp = transfers.transfer_oneoff()
    assert "transactionHash" in transfer_resp
    # Check for the Transfer Events
    transfer_events = utils.scan_events(
        busEventTypeDict.get("Transfer")["Name"],
        search_list=[transfer_from_account_party, transfer_to_account, str(transfer_amount)],
    )
    assert "STATUS_DONE" in transfer_events[0]

    # create from party - set balance to allow successful recurring transfers
    fee_factor = 0.002
    no_of_epochs_recurring = 3
    transfer_amount = 100
    transfer_amount_scaled = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=transfer_amount)
    deposit_needed = (transfer_amount + (transfer_amount * fee_factor)) * no_of_epochs_recurring
    marketsTrading.traders(
        context, deposit=True, trader_type="from_accounts_recurr_spam_test", deposit_amount=deposit_needed
    )
    # to party has nothing
    marketsTrading.traders(context, deposit=False, trader_type="to_accounts_recurr_spam_test")

    pre_transfer_bal_to_party = accountsMod.GetPartyAccountBal(
        context=context, trader=context["to_accounts_recurr_spam_test"][0], accType="General", asset=context["AssetID"]
    )
    pre_transfer_bal_from_party = accountsMod.GetPartyAccountBal(
        context=context,
        trader=context["from_accounts_recurr_spam_test"][0],
        accType="General",
        asset=context["AssetID"],
    )

    logging.info(f"{pre_transfer_bal_to_party=}")
    logging.info(f"{pre_transfer_bal_from_party=}")
    utils.reset_epoch(
        context, "15s"
    )  # this allows the mid recurring window np param change (transfer.fee.factor) to complete fully in one epoch
    transfer_from_account = context["from_accounts_recurr_spam_test"][0]
    transfers_recurring = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=context["pubkeys"][context["to_accounts_recurr_spam_test"][0]],
        transfer_amount=str(transfer_amount_scaled),
    )
    epoch = networkMod.getEpochData()
    response = transfers_recurring.transfer_recurring(
        transfer_start_epoch=epoch.epoch.seq + 1,
        transfer_number_of_recurrences=no_of_epochs_recurring,
        confirm_transfer=False,
    )
    # move to next eoch to activate recurring transfers - first set of epoch transfers should reach done
    utils.pause_until_new_epoch(no_epochs=1)  # transfer now starts
    # 1st transfer made
    utils.pause_until_new_epoch(no_epochs=1)
    # 2nd transfer made
    no_of_epochs_successful = 2

    # Increase fee factor and expect to take into force during the current epoch
    # will ensure no more transfers are made/cancelled
    old_fee_factor = 0.002
    fee_factor = 0.003

    utils.pause_until_new_epoch(no_epochs=1)  # next epoch we complete

    governMod.param_change(context, "transfer.fee.factor", str(fee_factor))

    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=context["pubkeys"][transfer_from_account],
        is_from=True,
        is_to=False,
        expected_status="STATUS_STOPPED",
        wait_time=20,
    )
    logging.info(f"Transfers returned {transfers_list=}")
    assert transfers_list["transfers"][0]["status"] == "STATUS_STOPPED"
    assert (
        transfers_list["transfers"][0]["reason"] == "could not pay the fee for transfer: not enough funds to transfer"
    )

    post_transfer_bal_to_party = accountsMod.GetPartyAccountBal(
        context=context, trader=context["to_accounts_recurr_spam_test"][0], accType="General", asset=context["AssetID"]
    )
    logging.info(f"{post_transfer_bal_to_party}=")

    # Calculate expected balances after transfer - during epochs where funds were available
    transfer_fees_calculated = int(old_fee_factor * transfer_amount_scaled)
    per_epoch_amount = transfer_amount_scaled + transfer_fees_calculated

    traders = [context["from_accounts_recurr_spam_test"][0]]
    start_balances = [pre_transfer_bal_from_party]
    diff = [(per_epoch_amount * no_of_epochs_successful) * -1]

    # due to datanode slowness and multi epoch transfers happening lets wait until the transfers are fully settled
    accountsMod.check_account_balances(traders, start_balances, diff=diff, wait=15)

    post_transfer_bal_from_party = accountsMod.GetPartyAccountBal(
        context=context,
        trader=context["from_accounts_recurr_spam_test"][0],
        accType="General",
        asset=context["AssetID"],
    )
    logging.info(f"{post_transfer_bal_from_party=}")

    logging.info(
        f"{transfer_fees_calculated=} {per_epoch_amount=} {no_of_epochs_successful=} {old_fee_factor=} {fee_factor=}"
    )
    assert post_transfer_bal_to_party == pre_transfer_bal_to_party + (transfer_amount_scaled * no_of_epochs_successful)
    assert post_transfer_bal_from_party == pre_transfer_bal_from_party - (per_epoch_amount * no_of_epochs_successful)

    # reset param
    governMod.param_change(context, "transfer.fee.factor", np_transfer_fee_factor)


@pytest.mark.full
@pytest.mark.transfers
def test_transfer_entity_scope_individual_and_team_scope(context):
    """
    If the entity scope is ENTITY_SCOPE_INDIVIDUALS, transfers setting the teams_scope field should be rejected as invalid (0056-REWA-095).
    """
    transfer_from_account = context["trader"][0][0]
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1000)

    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=context["AssetID"],
        transfer_to_account_type="RewardValidatorRanking",
        transfer_amount=str(transfer_amount),
    )
    epoch = networkMod.getEpochData()
    start_epoch = epoch.epoch.seq + 2
    transfer_response = transfers.transfer_recurring(
        transfer_start_epoch=start_epoch,
        transfer_number_of_recurrences=5,
        use_dispatch_strategy=True,
        individual_scope="NotTeam",
        team_scope=["ABCD"],
        metric="ValidatorRanking",
        lock_period=1,
        confirm_transfer=False,
    )

    assert "txHash" not in transfer_response
    assert "error" in transfer_response
    assert (
        "transfer.kind.dispatch_strategy.team_scope (should not be set when entity_scope is set to ENTITY_SCOPE_INDIVIDUALS)"
        in transfer_response
    )


@pytest.mark.full
@pytest.mark.transfers
def test_transfer_entity_scope_individual_and_individual_scope(context):
    """
    If the entity scope is ENTITY_SCOPE_INDIVIDUALS, transfers not setting the individual_scope field should be rejected as invalid (0056-REWA-096).
    """
    transfer_from_account = context["trader"][0][0]
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1000)

    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_to_account=context["AssetID"],
        transfer_to_account_type="RewardValidatorRanking",
        transfer_amount=str(transfer_amount),
        wallet_response="transfer.kind.dispatch_strategy.individual_scope (is required)",
    )
    epoch = networkMod.getEpochData()
    start_epoch = epoch.epoch.seq + 2
    transfer_response = transfers.transfer_recurring(
        transfer_start_epoch=start_epoch,
        transfer_number_of_recurrences=5,
        use_dispatch_strategy=True,
        individual_scope=None,
        metric="ValidatorRanking",
        lock_period=1,
        confirm_transfer=False,
    )
    assert "txHash" not in transfer_response
    assert "error" in transfer_response
    assert "transfer.kind.dispatch_strategy.individual_scope (is required)" in transfer_response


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
def test_oneoff_transfer_general_to_network_treasury_account(context, order_param):
    """
    0013-ACCT-026 - It is possible to transfer funds from a Vega general account to the network treasury account
    by specifying the 0 address and appropriate account type.
    """

    vega_asset_id = astsMod.create_asset(context)
    transfer_from_account_oneoff = context["trader"][0][0]
    transfer_delay_time = 10

    transfer_to_account = "0000000000000000000000000000000000000000000000000000000000000000"
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=vega_asset_id, amount=120)

    # Store the balances before transfer
    bal_before_transfer_from_acc_oneoff = accountsMod.GetPartyAccountBal(
        context=context, trader=transfer_from_account_oneoff, accType="General", asset=vega_asset_id
    )

    bal_before_transfer_to_acc = accountsMod.get_network_treasury(vega_asset_id)

    # Retrieve the Network Params of Interest and store
    np_transfer_fee_factor = float(networkMod.return_network_param("transfer.fee.factor"))

    if order_param[0] == "Delayed":
        deliver_on = calendar.timegm(time.gmtime()) + transfer_delay_time
    else:
        deliver_on = None

    # Perform the transfers
    t0 = transferMod.Transfers(
        transfer_submitter=transfer_from_account_oneoff,
        transfer_to_account=transfer_to_account,
        transfer_asset=vega_asset_id,
        transfer_to_account_type="Network_Treasury",
        transfer_amount=str(transfer_amount),
    )

    t_oneoff = t0.transfer_oneoff(deliver_on)
    assert "txHash" in t_oneoff, f"Transfer submission error in wallet {t_oneoff}"

    if order_param[0] == "Delayed":
        time.sleep(transfer_delay_time)

    utils.pause_until_new_epoch(no_epochs=1)

    # Calculate expected Balances after Transfer
    transfer_fees_calculated = int(np_transfer_fee_factor * transfer_amount)
    bal_expected_after_transfer_from_acc_oneoff = bal_before_transfer_from_acc_oneoff - (
        transfer_amount + transfer_fees_calculated
    )
    bal_expected_after_transfer_to_acc = bal_before_transfer_to_acc + transfer_amount

    # Check for Balances after Transfer
    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=transfer_from_account_oneoff,
        accType="General",
        assetId=vega_asset_id,
        expbal=bal_expected_after_transfer_from_acc_oneoff,
    )

    # Check the balance of the from account
    balance = accountsMod.get_balances([transfer_from_account_oneoff], asset=vega_asset_id)
    assert (
        balance[0] == bal_expected_after_transfer_from_acc_oneoff
    ), f"Balance mismatch in transfer from account - expected {bal_expected_after_transfer_from_acc_oneoff} found {balance[0]}"

    balance = accountsMod.get_network_treasury(vega_asset_id)

    utils.pause_until_new_epoch()
    assert (
        balance == bal_expected_after_transfer_to_acc
    ), f"Balance mismatch in transfer to account - expected {bal_expected_after_transfer_to_acc} found {balance}"


@pytest.mark.full
@pytest.mark.transfers
def test_recurring_transfer_general_to_network_treasury_account(context, min_transfer_amount):
    """
    0013-ACCT-026 - It is possible to transfer funds from a Vega general account to the network treasury account
    by specifying the 0 address and appropriate account type.
    """

    vega_asset_id = astsMod.create_asset(context)
    transfer_amount = min_transfer_amount
    transfer_from_account_recurring = context["trader"][0][0]

    transfer_to_account = "0000000000000000000000000000000000000000000000000000000000000000"

    # Store the balances before transfer
    bal_before_transfer_from_acc_recurring = accountsMod.GetPartyAccountBal(
        context=context, trader=transfer_from_account_recurring, accType="General", asset=vega_asset_id
    )

    bal_before_transfer_to_acc = accountsMod.get_network_treasury(vega_asset_id)

    # Retrieve the Network Params of Interest and store
    np_transfer_fee_factor = float(networkMod.return_network_param("transfer.fee.factor"))

    epoch = networkMod.getEpochData()
    start_epoch = epoch.epoch.seq + 1

    t1 = transferMod.Transfers(
        transfer_submitter=transfer_from_account_recurring,
        transfer_to_account=transfer_to_account,
        transfer_asset=vega_asset_id,
        transfer_to_account_type="Network_Treasury",
        transfer_amount=str(transfer_amount),
    )

    t_recurring = t1.transfer_recurring(
        transfer_start_epoch=start_epoch, transfer_end_epoch=start_epoch, transfer_number_of_recurrences=1
    )
    assert "txHash" in t_recurring, f"Transfer submission error in wallet {t_recurring}"

    utils.pause_until_new_epoch(no_epochs=2)

    # Calculate expected Balances after Transfer
    transfer_fees_calculated = int(np_transfer_fee_factor * transfer_amount)
    bal_expected_after_transfer_from_acc_recurring = bal_before_transfer_from_acc_recurring - (
        transfer_amount + transfer_fees_calculated
    )
    bal_expected_after_transfer_to_acc = bal_before_transfer_to_acc + transfer_amount

    accountsMod.WaitUpdatePartyAccountBal(
        context=context,
        party=transfer_from_account_recurring,
        accType="General",
        assetId=vega_asset_id,
        expbal=bal_expected_after_transfer_from_acc_recurring,
    )

    # Check the balance of the from account
    balance = accountsMod.get_balances([transfer_from_account_recurring], asset=vega_asset_id)
    assert (
        balance[0] == bal_expected_after_transfer_from_acc_recurring
    ), f"Balance mismatch in transfer from account - expected {bal_expected_after_transfer_from_acc_recurring} found {balance[0]}"

    balance = accountsMod.get_network_treasury(vega_asset_id)

    utils.pause_until_new_epoch()
    assert (
        balance == bal_expected_after_transfer_to_acc
    ), f"Balance mismatch in transfer to account - expected {bal_expected_after_transfer_to_acc} found {balance}"

import pytest
import time
import json
from modules.utils import utils
from modules.networkMod import networkMod
from modules.vegacapsule import network
from settings import busEventTypeDict
from modules.assetsMod import astsMod


@pytest.mark.full
def test_deposit_collateral(context):
    """
    0005-COLL-001 - Collateral engine emits an event on each transfer with source account, destination account and amount
    Mints an ERC20 token if needed and deposits using bridge contact to a vega wallet
    Checks that LedgerMovement events are emitted and are correct
    """
    bridge = network.ERC20Bridge()
    token = network.Token("VEGA")
    decimals = token.instance.functions.decimals().call()

    trader, pubkey = utils.setup_quick_user(context)
    trader_eth = networkMod.get_eth_accounts()[8]
    amount_to_mint = 42
    deposit_logs, _ = bridge.erc20_deposits(
        context, token, trader, trader_eth, amount_to_mint, True, True
    )
    assert isinstance(
        deposit_logs["txn_hash"], str
    ), f"ERC20 Deposit to Vega failed - no hash {deposit_logs=}"

    now = time.time()
    raw_events = utils.scan_events(
        busEventTypeDict.get("Txfer")["Name"],
        search_list=[pubkey],
        tmout=now + 120,
        rows_reqd=1,
    )
    # Should have one event
    assert len(raw_events) == 1
    event = json.loads(raw_events[0])

    # With a single ledger movement
    assert "ledgerMovements" in event
    assert len(event["ledgerMovements"]["ledgerMovements"]) == 1
    ledger_movement = event["ledgerMovements"]["ledgerMovements"][0]

    # With a single ledger entry
    assert len(ledger_movement["entries"]) == 1
    ledger_entry = ledger_movement["entries"][0]

    # With an amount equal to our deposit
    expected_amount_str = str(amount_to_mint * pow(10, decimals))
    assert ledger_entry["amount"] == expected_amount_str

    # Should be from an external account
    assert ledger_entry["fromAccount"]["type"] == "ACCOUNT_TYPE_EXTERNAL"

    # Into our general account
    assert ledger_entry["toAccount"]["type"] == "ACCOUNT_TYPE_GENERAL"
    assert ledger_entry["toAccount"]["owner"] == pubkey

    # Ledger movement should also tell us our balances (currently only reports 'toAccount', this is a bug)
    our_balance = next(
        bal for bal in ledger_movement["balances"] if bal["account"]["owner"] == pubkey
    )
    assert our_balance["balance"] == expected_amount_str

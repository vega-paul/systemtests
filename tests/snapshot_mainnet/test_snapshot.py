import logging
import pytest
import pathlib
import json

from modules.lnlMod.lnlMod import json_compare


current_dir = pathlib.Path(__file__).parent
original_mainnet_snapshot_path = pathlib.Path(f"{current_dir}/snapshot-before.json")
new_produced_snapshot_path = pathlib.Path(f"{current_dir}/snapshot-after.json")


def normalize_snapshot_from_file(file_path: str):
    snapshot_json = {}
    with open(file_path, "r") as checkpoint_file:
        snapshot_json = json.load(checkpoint_file)

    assert "data" in snapshot_json

    # convert snapshot from list of dicts to the single dictionary
    snapshot_dict = {}
    for snapshot_part in snapshot_json["data"]:
        snapshot_dict.update(snapshot_part)

    required_keys = [
        "appState",
        "activeAssets",
        "pendingAssets",
        "pendingAssetUpdates",
        "bankingAssetActions",
        "bankingBridgeState",
        "bankingDeposits",
        "bankingRecurringTransfers",
        "bankingScheduledTransfers",
    ]
    for k in required_keys:
        assert k in snapshot_dict, f"Missing '{k}' in the loaded snapshot from the {file_path}"

    return snapshot_dict


def test_snapshot_loaded():
    original_mainnet_snapshot = normalize_snapshot_from_file(original_mainnet_snapshot_path)
    new_produced_snapshot = normalize_snapshot_from_file(new_produced_snapshot_path)

    # The definition of the types for the belowing tests can be found:
    # on the GitHub: https://github.com/vegaprotocol/vega/blob/develop/core/types/snapshot_nodes.go

    check_app_state(original_mainnet_snapshot["appState"], new_produced_snapshot["appState"])
    check_assets("active", original_mainnet_snapshot["activeAssets"], new_produced_snapshot["activeAssets"])
    check_assets("pending", original_mainnet_snapshot["pendingAssets"], new_produced_snapshot["pendingAssets"])
    check_assets(
        "pending updates for",
        original_mainnet_snapshot["pendingAssetUpdates"],
        new_produced_snapshot["pendingAssetUpdates"],
    )
    check_baking_asset_actions(
        original_mainnet_snapshot["bankingAssetActions"], new_produced_snapshot["bankingAssetActions"]
    )
    check_banking_bridge_state(
        original_mainnet_snapshot["bankingBridgeState"], new_produced_snapshot["bankingBridgeState"]
    )
    check_banking_deposits(original_mainnet_snapshot["bankingDeposits"], new_produced_snapshot["bankingDeposits"])
    check_banking_recurring_transfers(
        original_mainnet_snapshot["bankingRecurringTransfers"], new_produced_snapshot["bankingRecurringTransfers"]
    )
    check_banking_scheduled_transfers(
        original_mainnet_snapshot["bankingScheduledTransfers"], new_produced_snapshot["bankingScheduledTransfers"]
    )


def check_banking_scheduled_transfers(original: dict, new: dict):
    logging.info("Comparing banking scheduled transfers")

    # empty list of transfers
    if not original:
        assert not new
        return

    assert "bankingScheduledTransfers" in original
    assert "bankingScheduledTransfers" in new
    assert len(original["bankingScheduledTransfers"]) == len(new["bankingScheduledTransfers"])

    original_transfers = sorted(
        original["bankingScheduledTransfers"],
        key=lambda set: set["deliverOn"] + ("-".join([t["reference"] for t in set["transfers"]])),
    )
    new_transfers = sorted(
        new["bankingScheduledTransfers"],
        key=lambda set: set["deliverOn"] + ("-".join([t["reference"] for t in set["transfers"]])),
    )

    assert not json_compare(original_transfers, new_transfers)


def check_banking_recurring_transfers(original: dict, new: dict):
    logging.info("Comparing banking recurring transfers")

    # empty list of transfers
    if not original:
        assert not new
        return

    assert "recurringTransfers" in original and "recurringTransfers" in original["recurringTransfers"]
    assert "recurringTransfers" in new and "recurringTransfers" in new["recurringTransfers"]
    assert len(original["recurringTransfers"]["recurringTransfers"]) == len(
        new["recurringTransfers"]["recurringTransfers"]
    )

    original_transfers = sorted(original["recurringTransfers"]["recurringTransfers"], key=lambda set: set["id"])
    new_transfers = sorted(new["recurringTransfers"]["recurringTransfers"], key=lambda set: set["id"])

    assert not json_compare(original_transfers, new_transfers)


def check_banking_deposits(original: dict, new: dict):
    logging.info("Comparing banking deposits")

    # empty list of the deposits
    if not original:
        assert not new
        return

    assert "deposit" in original
    assert "deposit" in new
    assert len(original["deposit"]) == len(new["deposit"])

    original_deposits = sorted(original["deposit"], key=lambda set: set["id"])
    new_deposits = sorted(new["deposit"], key=lambda set: set["id"])

    assert not json_compare(original_deposits, new_deposits)


def check_banking_bridge_state(original: dict, new: dict):
    logging.info("Comparing banking bridge state")
    assert "bridgeState" in original
    assert "bridgeState" in new

    assert original["bridgeState"]["active"] == new["bridgeState"]["active"]
    assert original["bridgeState"]["blockHeight"] == new["bridgeState"]["blockHeight"]
    assert original["bridgeState"]["logIndex"] == new["bridgeState"]["logIndex"]


def check_baking_asset_actions(original: dict, new: dict):
    logging.info("Comparing banking asset actions")

    # empty list of the actions
    if not original:
        assert not new
        return

    assert "assetAction" in original
    assert "assetAction" in new
    assert len(original["assetAction"]) == len(new["assetAction"])

    original_actions = sorted(original["assetAction"], key=lambda set: set["id"])
    new_actions = sorted(new["assetAction"], key=lambda set: set["id"])

    assert not json_compare(original_actions, new_actions)


def check_assets(testType: str, original: dict, new: dict):
    logging.info(f"Comparing {testType} assets for snapshots")

    # empty list of the assets
    if not original:
        assert not new
        return

    assert "assets" in original
    assert "assets" in new
    assert len(original["assets"]) == len(new["assets"])

    original_assets = sorted(original["assets"], key=lambda set: set["id"])
    new_assets = sorted(new["assets"], key=lambda set: set["id"])

    assert not json_compare(original_assets, new_assets)


def check_app_state(original: dict, new: dict):
    logging.info("Comparing app state for snapshots")
    assert "height" in original
    assert "height" in new
    assert "chainId" in original
    assert "chainId" in new

    assert int(original["height"]) < int(
        new["height"]
    ), "New snapshot must be on the higher block than the original one"
    assert original["chainId"] == new["chainId"]

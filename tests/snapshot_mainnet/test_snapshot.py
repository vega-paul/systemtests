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
        "bankingSeen",
        "bankingWithdrawals",
        "collateralAccounts",
        "collateralAssets",
        "delegationActive",
        "delegationAuto",
        "delegationLastReconciliationTime",
        "delegationPending",
        "epoch",
        "erc20MultisigTopologyPending",
    ]
    for k in required_keys:
        assert (
            k in snapshot_dict
        ), f"Not complete snapshot found. Missing '{k}' in the loaded snapshot from the {file_path}"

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
    check_banking_seen(original_mainnet_snapshot["bankingSeen"], new_produced_snapshot["bankingSeen"])
    check_banking_withdrawals(
        original_mainnet_snapshot["bankingWithdrawals"], new_produced_snapshot["bankingWithdrawals"]
    )
    check_collateral_accounts(
        original_mainnet_snapshot["collateralAccounts"], new_produced_snapshot["collateralAccounts"]
    )
    check_assets("collateral", original_mainnet_snapshot["collateralAssets"], new_produced_snapshot["collateralAssets"])
    check_delegations(
        "active", original_mainnet_snapshot["delegationActive"], new_produced_snapshot["delegationActive"]
    )
    check_delegations_auto(original_mainnet_snapshot["delegationAuto"], new_produced_snapshot["delegationAuto"])
    check_delegations_last_reconcilation_time(
        original_mainnet_snapshot["delegationLastReconciliationTime"],
        new_produced_snapshot["delegationLastReconciliationTime"],
    )
    check_delegations(
        "pending", original_mainnet_snapshot["delegationPending"], new_produced_snapshot["delegationPending"]
    )
    check_epoch(original_mainnet_snapshot["epoch"], new_produced_snapshot["epoch"])
    check_multisig_topology_pending(
        original_mainnet_snapshot["erc20MultisigTopologyPending"], new_produced_snapshot["erc20MultisigTopologyPending"]
    )


# Todos:
# - move network until new epoch is produced
# - move network until new checkpoint is produced


def check_multisig_topology_pending(original: dict, new: dict):
    logging.info("Comparing multisig pending topology")
    # no pending changes
    if not original:
        assert not new
        return

    assert (
        "pending_signers" in original
        or "pending_threshold_set" in original
        or "witnessed_signers" in original
        or "witnessed_threshold_sets" in original
    )

    if "pending_signers" in original:
        logging.info("Comparing pending signers for multisig")
        assert "pending_signers" in new
        assert len(original["pending_signers"]) == len(new["pending_signers"])

        original_pending_signers = sorted(original["pending_signers"], key=lambda set: set["id"])
        new_pending_signers = sorted(new["pending_signers"], key=lambda set: set["id"])

        assert not json_compare(original_pending_signers, new_pending_signers)

    if "pending_threshold_set" in original:
        logging.info("Comparing pending threshold set for multisig")
        assert "pending_threshold_set" in new
        assert len(original["pending_threshold_set"]) == len(new["pending_threshold_set"])

        original_pending_threshold_set = sorted(original["pending_threshold_set"], key=lambda set: set["id"])
        new_pending_threshold_set = sorted(new["pending_threshold_set"], key=lambda set: set["id"])

        assert not json_compare(original_pending_threshold_set, new_pending_threshold_set)

    if "witnessed_signers" in original:
        logging.info("Comparing pending witnessed signers for multisig")
        assert "witnessed_signers" in new
        assert len(original["witnessed_signers"]) == len(new["witnessed_signers"])

        original_witnessed_signers = sorted(original["witnessed_signers"], key=lambda val: val)
        new_witnessed_signers = sorted(new["witnessed_signers"], key=lambda val: val)

        assert original_witnessed_signers == new_witnessed_signers

    if "witnessed_threshold_sets" in original:
        logging.info("Comparing pending witnessed threshold set for multisig")
        assert "witnessed_threshold_sets" in new
        assert len(original["witnessed_threshold_sets"]) == len(new["witnessed_threshold_sets"])

        original_witnessed_threshold_set = sorted(original["witnessed_threshold_sets"], key=lambda val: val)
        new_witnessed_threshold_set = sorted(new["witnessed_threshold_sets"], key=lambda val: val)

        assert original_witnessed_threshold_set == new_witnessed_threshold_set


def check_epoch(original: dict, new: dict):
    logging.info("Comparing epoch")

    assert "seq" in original
    assert "startTime" in original
    assert "expireTime" in original
    assert "seq" in new
    assert "startTime" in new
    assert "expireTime" in new

    assert int(original["seq"]) <= int(new["seq"]), "New epoch seq is lower than the prevoius one"
    assert int(original["startTime"]) <= int(new["startTime"]), "New start time is lower than the prevoius one"
    assert int(original["expireTime"]) <= int(new["expireTime"]), "New start time is lower than the prevoius one"


def check_delegations_last_reconcilation_time(original: dict, new: dict):
    logging.info("Comparing last reconcilation time for delegations")

    assert "lastReconciliationTime" in original
    assert "lastReconciliationTime" in new

    assert int(original["lastReconciliationTime"]) < int(
        new["lastReconciliationTime"]
    ), "Last reconcilation time must be higher for a new snapshot"


def check_delegations_auto(original: dict, new: dict):
    logging.info("Comparing auto delegations")

    assert "parties" in original
    assert "parties" in new
    assert len(original["parties"]) > 0, "No one auto delegation?"
    assert len(original["parties"]) == len(new["parties"])

    original_delegations = sorted(original["parties"], key=lambda val: val)
    new_delegations = sorted(new["parties"], key=lambda val: val)

    assert original_delegations == new_delegations


def check_delegations(testType: str, original: dict, new: dict):
    logging.info(f"Comparing {testType} delegations")

    assert "delegations" in original
    assert "delegations" in new
    assert len(original["delegations"]) > 0, "No one delegation?"
    assert len(original["delegations"]) == len(new["delegations"])

    original_delegations = sorted(
        original["delegations"], key=lambda set: set["party"] + set["nodeId"] + set["amount"] + set["epochSeq"]
    )
    new_delegations = sorted(
        new["delegations"], key=lambda set: set["party"] + set["nodeId"] + set["amount"] + set["epochSeq"]
    )

    assert not json_compare(original_delegations, new_delegations)


def check_collateral_accounts(original: dict, new: dict):
    logging.info("Comparing collateral accounts")

    assert "accounts" in original
    assert "accounts" in new
    assert len(original["accounts"]) > 0, "No one account?"
    assert len(original["accounts"]) == len(new["accounts"])

    original_accounts = sorted(
        original["accounts"],
        key=lambda set: set["owner"] + set["marketId"] + set["asset"] + set["type"] + set["balance"],
    )
    new_accounts = sorted(
        new["accounts"], key=lambda set: set["owner"] + set["marketId"] + set["asset"] + set["type"] + set["balance"]
    )

    assert not json_compare(original_accounts, new_accounts)


def check_banking_withdrawals(original: dict, new: dict):
    logging.info("Comparing banking withdrawals")

    assert "withdrawals" in original
    assert "withdrawals" in new
    assert len(original["withdrawals"]) > 0, "No one withdrawal?"
    assert len(original["withdrawals"]) == len(new["withdrawals"])

    original_withdrawals = sorted(original["withdrawals"], key=lambda set: set["ref"])
    new_withdrawals = sorted(new["withdrawals"], key=lambda set: set["ref"])

    assert not json_compare(original_withdrawals, new_withdrawals)


def check_banking_seen(original: dict, new: dict):
    logging.info("Comparing banking seen")

    assert "refs" in original
    assert "refs" in new
    assert len(original["refs"]) > 0, "No one banking seen?"
    assert len(original["refs"]) == len(new["refs"])

    original_refs = sorted(original["refs"], key=lambda val: val)
    new_refs = sorted(new["refs"], key=lambda val: val)

    assert original_refs == new_refs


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

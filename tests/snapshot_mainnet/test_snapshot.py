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
    ]
    for k in required_keys:
        assert k in snapshot_dict, f"Missing '{k}' in the loaded snapshot from the {file_path}"

    return snapshot_dict
    

def test_snapshot_loaded():
    original_mainnet_snapshot = normalize_snapshot_from_file(original_mainnet_snapshot_path)
    new_produced_snapshot = normalize_snapshot_from_file(new_produced_snapshot_path)

    check_app_state(original_mainnet_snapshot["appState"], new_produced_snapshot["appState"])
    check_assets("active",  original_mainnet_snapshot["activeAssets"], new_produced_snapshot["activeAssets"])
    check_assets("pending", original_mainnet_snapshot["pendingAssets"], new_produced_snapshot["pendingAssets"])
    check_assets("pending updates for", original_mainnet_snapshot["pendingAssetUpdates"], new_produced_snapshot["pendingAssetUpdates"])
    check_baking_asset_actions(original_mainnet_snapshot["bankingAssetActions"], new_produced_snapshot["bankingAssetActions"])
    check_banking_bridge_state(original_mainnet_snapshot["bankingBridgeState"], new_produced_snapshot["bankingBridgeState"])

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

    assert int(original["height"]) < int(new["height"]), "New snapshot must be on the higher block than the original one"
    assert original["chainId"] == new["chainId"]

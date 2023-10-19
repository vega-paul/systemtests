import logging
import pathlib
import json

from typing import Optional
from modules.networkMod import networkMod
from modules.lnlMod.lnlMod import json_compare


current_dir = pathlib.Path(__file__).parent
original_mainnet_snapshot_path = pathlib.Path(f"{current_dir}/snapshot-before.json")
new_produced_snapshot_path = pathlib.Path(f"{current_dir}/snapshot-after.json")

allowed_lost_network_params = [
    "market.liquidity.providers.fee.distributionTimeStep",
    "market.liquidityV2.bondPenaltyParameter",
    "market.liquidityV2.earlyExitPenalty",
    "market.liquidityV2.maximumLiquidityFeeFactorLevel",
    "market.liquidityV2.sla.nonPerformanceBondPenaltyMax",
    "market.liquidityV2.sla.nonPerformanceBondPenaltySlope",
    "market.liquidityV2.stakeToCcyVolume",
    "spot.market.trading.enabled",
]

verified_snapshot_keys = [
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
    "checkpoint",
    "collateralAccounts",
    "collateralAssets",
    "delegationActive",
    "delegationAuto",
    "delegationLastReconciliationTime",
    "delegationPending",
    "epoch",
    "erc20MultisigTopologyPending",
    "erc20MultisigTopologyVerified",
    "eventForwarder",
    "executionMarkets",
    "floatingPointConsensus",
    "governanceActive",
    "governanceEnacted",
    "governanceNode",
    "limitState",
    "liquidityScores",
    "liquiditySupplied",
    "liquidityParameters",
    "liquidityPendingProvisions",
    "liquidityProvisions",
    "liquidityTarget",
    "marketTracker",
    "matchingBook",
    "networkParameters",
    "notary",
    "marketPositions",
    "proofOfWork",
    "settlementState",
    "simpleSpamPolicy",
    "stakingAccounts",
    "stakeVerifierDeposited",
    "stakeVerifierRemoved",
    "topology",
]

verified_snapshot_keys_for_new_snapshot = ["liquidityV2Scores", "liquidityV2Supplied", "liquidityV2Provisions"]

# Keys added in a newer version of vega or intentionally untested
known_snapshot_keys = [
    "bankingRecurringGovernanceTransfers",
    "bankingScheduledGovernanceTransfers",
    "ethContractCallResults",
    "ethOracleVerifierLastBlock",
    "vesting",  # https://github.com/vegaprotocol/vega/pull/9008
    # TODOs: Implement tests in future:
    "protocolUpgradeProposals",
    "voteSpamPolicy",
    "witness",
]


def normalize_by_key(snapshot_result: dict, snapshot_part: dict, leaf_name: str, identifier_field: str):
    assert (
        leaf_name in snapshot_part
    ), f"Failed to normalize by market id for {leaf_name}, snapshot part of a different type"
    assert (
        identifier_field in snapshot_part[leaf_name]
    ), f"Failed to normalize by market id for {leaf_name}, missing market id field"

    if not leaf_name in snapshot_result:
        snapshot_result[leaf_name] = dict()
    identifier = snapshot_part[leaf_name][identifier_field]

    snapshot_result[leaf_name][identifier] = snapshot_part[leaf_name]


def normalize_snapshot_from_file(file_path: str, new_snapshot=False):
    snapshot_json = {}
    with open(file_path, "r") as checkpoint_file:
        snapshot_json = json.load(checkpoint_file)

    assert "data" in snapshot_json

    # convert snapshot from list of dicts to the single dictionary
    snapshot_dict = {}
    for snapshot_part in snapshot_json["data"]:
        # there may be more than one node for liquidityScores - one per market
        if "liquidityScores" in snapshot_part:
            normalize_by_key(snapshot_dict, snapshot_part, "liquidityScores", "marketId")
            continue
        if "liquiditySupplied" in snapshot_part:
            normalize_by_key(snapshot_dict, snapshot_part, "liquiditySupplied", "marketId")
            continue
        if "liquidityParameters" in snapshot_part:
            normalize_by_key(snapshot_dict, snapshot_part, "liquidityParameters", "marketId")
            continue
        if "liquidityPendingProvisions" in snapshot_part:
            normalize_by_key(snapshot_dict, snapshot_part, "liquidityPendingProvisions", "marketId")
            continue
        if "liquidityProvisions" in snapshot_part:
            normalize_by_key(snapshot_dict, snapshot_part, "liquidityProvisions", "marketId")
            continue
        if "liquidityTarget" in snapshot_part:
            normalize_by_key(snapshot_dict, snapshot_part, "liquidityTarget", "marketId")
            continue
        if "matchingBook" in snapshot_part:
            normalize_by_key(snapshot_dict, snapshot_part, "matchingBook", "marketId")
            continue
        if "marketPositions" in snapshot_part:
            normalize_by_key(snapshot_dict, snapshot_part, "marketPositions", "marketId")
            continue
        if "settlementState" in snapshot_part:
            normalize_by_key(snapshot_dict, snapshot_part, "settlementState", "marketId")
            continue
        if "simpleSpamPolicy" in snapshot_part:
            normalize_by_key(snapshot_dict, snapshot_part, "simpleSpamPolicy", "policyName")
            continue
        if "liquidityV2Scores" in snapshot_part:
            normalize_by_key(snapshot_dict, snapshot_part, "liquidityV2Scores", "marketId")
            continue
        if "liquidityV2Supplied" in snapshot_part:
            normalize_by_key(snapshot_dict, snapshot_part, "liquidityV2Supplied", "marketId")
            continue
        if "liquidityV2Provisions" in snapshot_part:
            normalize_by_key(snapshot_dict, snapshot_part, "liquidityV2Provisions", "marketId")
            continue

        snapshot_dict.update(snapshot_part)

    # TODO: Add test for unknown snapshot leafs
    for k in verified_snapshot_keys:
        assert (
            k in snapshot_dict
        ), f"Not complete snapshot found. Missing '{k}' in the loaded snapshot from the {file_path}"

    if new_snapshot:
        for k in verified_snapshot_keys_for_new_snapshot:
            assert (
                k in snapshot_dict
            ), f"Not complete new produced snapshot found. Missing '{k}' in the loaded snapshot from the {file_path}"

    return snapshot_dict


def test_compare_snapshots():
    original_mainnet_snapshot = normalize_snapshot_from_file(original_mainnet_snapshot_path)
    new_produced_snapshot = normalize_snapshot_from_file(new_produced_snapshot_path, new_snapshot=True)

    # The definition of the types for the belowing tests can be found:
    # on the GitHub: https://github.com/vegaprotocol/vega/blob/develop/core/types/snapshot_nodes.go

    network_parameters = networkMod.core_network_parameters()
    is_new_epoch_between_snapshots = is_new_epoch(original_mainnet_snapshot["epoch"], new_produced_snapshot["epoch"])

    check_known_snapshot_parts(original_mainnet_snapshot, verified_snapshot_keys, known_snapshot_keys)
    # check_known_snapshot_parts(new_produced_snapshot, verified_snapshot_keys, known_snapshot_keys, ignore_new_leafs=True)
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
    check_checkpoint(
        original_mainnet_snapshot["checkpoint"],
        new_produced_snapshot["checkpoint"],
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
    check_multisig_topology_verified(
        original_mainnet_snapshot["erc20MultisigTopologyVerified"],
        new_produced_snapshot["erc20MultisigTopologyVerified"],
    )
    check_event_forwarder(original_mainnet_snapshot["eventForwarder"], new_produced_snapshot["eventForwarder"])
    continuous_new_markets = check_execution_markets(
        original_mainnet_snapshot["executionMarkets"], new_produced_snapshot["executionMarkets"]
    )
    check_floating_point_consensus(
        original_mainnet_snapshot["floatingPointConsensus"], new_produced_snapshot["floatingPointConsensus"]
    )
    check_proposal_data(
        "active governance", original_mainnet_snapshot["governanceActive"], new_produced_snapshot["governanceActive"]
    )
    check_proposal_data(
        "enacted governance", original_mainnet_snapshot["governanceEnacted"], new_produced_snapshot["governanceEnacted"]
    )
    check_governance_node(original_mainnet_snapshot["governanceNode"], new_produced_snapshot["governanceNode"])
    check_limit_state(original_mainnet_snapshot["limitState"], new_produced_snapshot["limitState"])

    # TODO All liquidity tests are strictly related to markets, and when there is no market, no data for liquidity is in the
    # snapshot, so test may fail, but we assume there is at least one market on Vega network all the time.
    check_liquidity_score(
        original_mainnet_snapshot["liquidityScores"],
        new_produced_snapshot["liquidityScores"],
        new_produced_snapshot["liquidityV2Scores"] if "liquidityV2Scores" in new_produced_snapshot else None,
    )
    check_liquidity_supplied(
        original_mainnet_snapshot["liquiditySupplied"],
        new_produced_snapshot["liquiditySupplied"],
        new_produced_snapshot["liquidityV2Supplied"] if "liquidityV2Supplied" in new_produced_snapshot else None,
    )

    if not "liquidityV2Supplied" in new_produced_snapshot:
        check_liquidity_parameters(
            original_mainnet_snapshot["liquidityParameters"], new_produced_snapshot["liquidityParameters"]
        )
    check_liquidity_pending_provisions(
        original_mainnet_snapshot["liquidityPendingProvisions"], new_produced_snapshot["liquidityPendingProvisions"]
    )
    check_liquidity_provisions(
        original_mainnet_snapshot["liquidityProvisions"],
        new_produced_snapshot["liquidityProvisions"],
        new_produced_snapshot["liquidityV2Provisions"] if "liquidityV2Provisions" in new_produced_snapshot else None,
    )
    check_liquidity_target(original_mainnet_snapshot["liquidityTarget"], new_produced_snapshot["liquidityTarget"])
    check_market_activity(
        original_mainnet_snapshot["marketTracker"],
        new_produced_snapshot["marketTracker"],
        "liquidityV2Provisions" in new_produced_snapshot,
    )
    check_matching_book(
        original_mainnet_snapshot["matchingBook"], new_produced_snapshot["matchingBook"], continuous_new_markets
    )
    check_network_parameters(original_mainnet_snapshot["networkParameters"], new_produced_snapshot["networkParameters"])
    check_network_parameters_with_api(new_produced_snapshot["networkParameters"], network_parameters)
    check_notary(original_mainnet_snapshot["notary"], new_produced_snapshot["notary"])
    check_market_position(
        original_mainnet_snapshot["marketPositions"], new_produced_snapshot["marketPositions"], continuous_new_markets
    )
    check_settlement_state(
        original_mainnet_snapshot["settlementState"], new_produced_snapshot["settlementState"], continuous_new_markets
    )
    check_simple_spam_policy(
        original_mainnet_snapshot["simpleSpamPolicy"],
        new_produced_snapshot["simpleSpamPolicy"],
        is_new_epoch_between_snapshots,
    )
    check_stake_verifier_pending(
        original_mainnet_snapshot["stakeVerifierDeposited"],
        new_produced_snapshot["stakeVerifierDeposited"],
        "pendingDeposited",
        is_new_epoch_between_snapshots,
    )

    if (
        "stakeVerifierRemoved" in original_mainnet_snapshot["stakeVerifierRemoved"]
        or "stakeVerifierRemoved" in new_produced_snapshot["stakeVerifierRemoved"]
    ):
        check_stake_verifier_pending(
            original_mainnet_snapshot["stakeVerifierRemoved"],
            new_produced_snapshot["stakeVerifierRemoved"],
            "stakeVerifierRemoved",
            is_new_epoch_between_snapshots,
        )

    if (
        "pendingRemoved" in original_mainnet_snapshot["stakeVerifierRemoved"]
        or "pendingRemoved" in new_produced_snapshot["stakeVerifierRemoved"]
    ):
        check_stake_verifier_pending(
            original_mainnet_snapshot["stakeVerifierRemoved"],
            new_produced_snapshot["stakeVerifierRemoved"],
            "pendingRemoved",
            is_new_epoch_between_snapshots,
        )
    check_staking_account(
        original_mainnet_snapshot["stakingAccounts"],
        new_produced_snapshot["stakingAccounts"],
        is_new_epoch_between_snapshots,
    )
    check_topology(original_mainnet_snapshot["topology"], new_produced_snapshot["topology"])
    check_pow(original_mainnet_snapshot["proofOfWork"], new_produced_snapshot["proofOfWork"], network_parameters)


def check_checkpoint(original: dict, new: dict):
    logging.info("Checking checkpoint")

    assert "nextCp" in original
    assert "nextCp" in new

    assert int(original["nextCp"]) < int(new["nextCp"]), "Next checkpoint cannot be created in the past"


def check_known_snapshot_parts(
    full_snapshot: dict, verified_snapshot_keys: dict, known_snapshot_keys, ignore_new_leafs=False
):
    logging.info("Cheking known snapshot_parts")

    unknown_snapshot_keys = [
        snapshot_key
        for snapshot_key in full_snapshot
        if snapshot_key not in verified_snapshot_keys + known_snapshot_keys
    ]
    assert not unknown_snapshot_keys, f"Snapshot contains unknown snapshot keys {unknown_snapshot_keys}"


def check_network_parameters_with_api(snapshot_network_params: dict, api_network_params: dict):
    logging.info("Comparint the snapshot network parameters with API")
    assert "params" in snapshot_network_params
    kv_snapshot_network_params = {k["key"]: k["value"] for k in snapshot_network_params["params"]}

    # They must exactly match
    logging.info(f"Snapshot network params: {kv_snapshot_network_params}")
    logging.info(f"API network params: {api_network_params}")

    unexplained_params = [param for param in api_network_params if param not in kv_snapshot_network_params]
    lost_params = [param for param in kv_snapshot_network_params if param not in api_network_params]
    different_params = [
        {
            "name": param,
            "snapshot value": kv_snapshot_network_params[param],
            "api value": api_network_params[param],
        }
        for param in api_network_params
        if param in kv_snapshot_network_params and api_network_params[param] != kv_snapshot_network_params[param]
    ]

    logging.info(f"Unexplained params: {unexplained_params}")
    logging.info(f"Lost parameters: {lost_params}")
    logging.info(f"Different params: {different_params}")

    assert not unexplained_params and not different_params  # and not lost_params # do we want to report lost params?


def check_topology(original: dict, new: dict):
    logging.info("Comparing topology")
    assert "validatorData" in original
    assert "validatorData" in new
    assert "validatorPerformance" in original
    assert "validatorPerformance" in new
    assert "signatures" in original
    assert "signatures" in new

    logging.info("Comparing topology: validator data")
    original_validator_data = sorted(original["validatorData"], key=lambda set: set["validatorUpdate"]["nodeId"])
    new_validator_data = sorted(new["validatorData"], key=lambda set: set["validatorUpdate"]["nodeId"])

    assert not json_compare(
        original_validator_data,
        new_validator_data,
        exclude=["expectedNextHashSince", "expectedNextHash", "blockIndex", "blockSigs"],
    )

    logging.info("Comparing topology: validator perf")
    # for new snapshot we have one more validator (the null chain one)
    assert len(original["validatorPerformance"]["validatorPerfStats"]) + 1 == len(
        new["validatorPerformance"]["validatorPerfStats"]
    )

    original_validator_performance_stats = sorted(
        original["validatorPerformance"]["validatorPerfStats"], key=lambda set: set["validatorAddress"]
    )
    new_validator_performance_stats = sorted(
        [v for v in new["validatorPerformance"]["validatorPerfStats"] if "validatorAddress" in v],
        key=lambda set: set["validatorAddress"],
    )
    assert not json_compare(original_validator_performance_stats, new_validator_performance_stats)

    logging.info("Comparing topology: signatures")
    assert not json_compare(original["signatures"], new["signatures"])


def check_staking_account(original: dict, new: dict, epoch_changed: bool):
    logging.info("Comparing staking accounts")
    assert "accounts" in original
    assert "accounts" in new
    assert "stakingAssetTotalSupply" in original
    assert "stakingAssetTotalSupply" in new

    assert original["stakingAssetTotalSupply"] == new["stakingAssetTotalSupply"]

    # TODO: add support for new epoch in that test
    new_staking_by_party = {v["party"]: v for v in new["accounts"]}

    ignored_linkings = [
        "6fb63c814ffe23b706decf5aeb0be88727b19618970655d5257c189454b4520f",  # https://github.com/vegaprotocol/vega/pull/8662
    ]

    for original_account in original["accounts"]:
        party_id = original_account["party"]
        logging.info(f"Comparing staking accounts: {party_id}")

        assert party_id in new_staking_by_party

        # do not check the linkings here
        assert not json_compare(original_account, new_staking_by_party[party_id], exclude=["events"])

        original_linkings = sorted(original_account["events"], key=lambda set: set["id"])
        original_linkings = [linking for linking in original_linkings if linking["id"] not in ignored_linkings]
        new_linkings = sorted(new_staking_by_party[party_id]["events"], key=lambda set: set["id"])

        logging.info(f"Comparing staking linkings: {party_id}")

        assert not json_compare(original_linkings, new_linkings, exclude=["logIndex", "blockTime", "blockHeight"])


def check_stake_verifier_pending(original: dict, new: dict, leaf_type: str, epoch_changed: bool):
    logging.info(f"Comparing stake verifier pending for {leaf_type}")

    # no pending stake
    if not original:
        assert not new
        return

    assert leaf_type in original
    assert leaf_type in new

    # epoch changed when producing snapshot
    if epoch_changed:
        assert not new[leaf_type], "Epoch changed between checkpoints but stake pending not cleared"
        return

    original_stake_pending = sorted(original[leaf_type], key=lambda set: set["id"])
    new_stake_pending = sorted(new[leaf_type], key=lambda set: set["id"])

    assert not json_compare(original_stake_pending, new_stake_pending)


def is_new_epoch(original: dict, new: dict) -> bool:
    return int(original["seq"]) < int(new["seq"])


def check_simple_spam_policy(original: dict, new: dict, epoch_changed: bool):
    logging.info("Comparing simple spam policy")
    # TODO: When there is a new epoch some values may be reset. Add check for a new epoch

    allowed_unknown_policies = [
        # START: https://github.com/vegaprotocol/vega/pull/9604
        "applyReferralCode",
        "createReferralSet",
        "updateReferralSet",
        # END: https://github.com/vegaprotocol/vega/pull/9604
    ]

    for policy_name in original:
        logging.info(f"Comparing simple spam policy: {policy_name}")

        assert policy_name in new, f"Simple spam policy lost: {policy_name}"

        original_policy = original[policy_name]
        new_policy = new[policy_name]
        if not "partyToCount" in original_policy:
            assert not "partyToCount" in new_policy
            original_policy["partyToCount"] = []
            new_policy["partyToCount"] = []

        if not "bannedParty" in original_policy:
            assert not "bannedParty" in new_policy
            original_policy["bannedParty"] = []
            new_policy["bannedParty"] = []

        if not "tokenBalance" in original_policy:
            assert not "tokenBalance" in new_policy
            original_policy["tokenBalance"] = []
            new_policy["tokenBalance"] = []

        original_policy["partyToCount"] = sorted(original_policy["partyToCount"], key=lambda set: set["party"])
        new_policy["partyToCount"] = sorted(original_policy["partyToCount"], key=lambda set: set["party"])
        original_policy["bannedParty"] = sorted(original_policy["bannedParty"], key=lambda set: set["party"])
        new_policy["bannedParty"] = sorted(original_policy["bannedParty"], key=lambda set: set["party"])
        original_policy["tokenBalance"] = sorted(original_policy["tokenBalance"], key=lambda set: set["party"])
        new_policy["tokenBalance"] = sorted(original_policy["tokenBalance"], key=lambda set: set["party"])

        # No epoch changed, policies should match
        if not epoch_changed:
            assert not json_compare(
                original_policy, new_policy
            ), f"Simple spam policy changed between checkpoints for rule {policy_name}"
        else:
            assert len(new_policy["partyToCount"]) == 0
            assert len(new_policy["bannedParty"]) == 0
            assert len(new_policy["tokenBalance"]) == 0

    unknown_policies = [
        policy_name
        for policy_name in new
        if policy_name not in original and policy_name not in allowed_unknown_policies
    ]

    assert not unknown_policies, f"Unknown simple spam policies: {unknown_policies}"


def check_settlement_state(original: dict, new: dict, skip: Optional[list] = None):
    logging.info("Comparing settlement state")

    for market_id in original:
        logging.info(f"Comparing settlement state: {market_id}")
        assert market_id in new

        if market_id in skip:
            logging.info(f"Skipping settlement state for {market_id} as trading mode has changed")
        elif "lastSettledPositions" in original[market_id]:
            original_settlement_state = sorted(
                original[market_id]["lastSettledPositions"], key=lambda set: set["party"]
            )
            new_settlement_state = sorted(new[market_id]["lastSettledPositions"], key=lambda set: set["party"])

            assert not json_compare(original_settlement_state, new_settlement_state, exclude=["settledPosition"])


def check_pow(original: dict, new: dict, network_parameters: dict):
    logging.info("Comparing proof of work")

    assert (
        "spam.pow.numberOfPastBlocks" in network_parameters
    ), "Missing spam.pow.numberOfPastBlocks parameter in network parameters"

    number_of_past_blocks = int(network_parameters["spam.pow.numberOfPastBlocks"])

    assert "blockHeight" in original
    assert "blockHeight" in new
    assert "blockHash" in original
    assert "blockHash" in new
    assert "powParams" in original
    assert "powParams" in new

    # if there were not transaction in last 100 blocks We have nothing in the snapshot
    if not "txAtHeight" in original:
        original["txAtHeight"] = []
    if not "txAtHeight" in new:
        new["txAtHeight"] = []
    if not "tidAtHeight" in original:
        original["tidAtHeight"] = []
    if not "tidAtHeight" in new:
        new["tidAtHeight"] = []

    assert len(original["blockHeight"]) > 0
    assert len(new["blockHeight"]) > 0

    original_pow = sorted(original["blockHeight"])
    new_pow = sorted(new["blockHeight"])

    # Because we produced new blocks, the higher block should be inserted to the pow
    assert original_pow[0] < new_pow[0]

    # 500 is hardcoded in the core/pow/engine.go as a ringSize variable
    assert len(original["blockHeight"]) == 500
    assert len(new["blockHeight"]) == 500

    # Ensure each of blocks height has a block hash
    assert len(original["blockHash"]) == len(original_pow)
    assert len(new["blockHash"]) == len(new_pow)

    # TODO: Uncomment it when mainnet is released above v0.71.6
    # ref: https://github.com/vegaprotocol/vega/issues/8827
    # assert (
    #     len(original["txAtHeight"]) < number_of_past_blocks
    # ), "Too many transactions at proof of work on the original snapshot"
    # assert (
    #     len(new["txAtHeight"]) <= number_of_past_blocks
    # ), "Too many transactions at proof of work on the new snapshot"

    # TODO: Uncomment it when mainnet is released above v0.71.6
    # ref: https://github.com/vegaprotocol/vega/issues/8827
    # assert len(new["txAtHeight"]) == len(new["tidAtHeight"])
    # assert len(original["txAtHeight"]) == len(original["tidAtHeight"])

    # check if any block in pow has no transaction
    original_empty_txs_heights = [
        height["height"] for height in original["txAtHeight"] if len(height["transactions"]) < 1
    ]
    new_empty_txs_heights = [height["height"] for height in new["txAtHeight"] if len(height["transactions"]) < 1]

    assert (
        len(original_empty_txs_heights) == 0
    ), f"Some blocks for txs height in the proof of work does not contain any transaction for the original snapshot: {original_empty_txs_heights}"
    assert (
        len(new_empty_txs_heights) == 0
    ), f"Some blocks for txs height in the proof of work does not contain any transaction for the new snapshot: {new_empty_txs_heights}"

    original_empty_tid_heights = [
        height["height"] for height in original["tidAtHeight"] if len(height["transactions"]) < 1
    ]
    new_empty_tid_heights = [height["height"] for height in new["tidAtHeight"] if len(height["transactions"]) < 1]

    assert (
        len(original_empty_tid_heights) == 0
    ), f"Some blocks for transaction ids height in the proof of work does not contain any transaction for the original snapshot: {original_empty_tid_heights}"
    assert (
        len(new_empty_tid_heights) == 0
    ), f"Some blocks for transaction ids in the proof of work does not contain any transaction for the new snapshot: {new_empty_tid_heights}"

    # We expect 100 transactions at max
    # TODO: What about other keys in the pow?


def check_market_position(original: dict, new: dict, skip: Optional[list] = None):
    CHANGE_PERCENT_THRESHOLD = 50

    logging.info("Comparing market positions")

    for market_id in original:
        logging.info(f"Comparing market positions: {market_id}")

        assert market_id in new

        # no positions on the market
        if "positions" not in original[market_id]:
            assert "positions" not in new[market_id]
            continue
        if market_id in skip:
            logging.info(f"Skipping positions for {market_id} as the trading mode has changed")
            continue

        original_positions = sorted(
            original[market_id]["positions"],
            key=lambda set: set["partyId"] + set["buySumProduct"] + set["sellSumProduct"],
        )
        new_positions = sorted(
            new[market_id]["positions"], key=lambda set: set["partyId"] + set["buySumProduct"] + set["sellSumProduct"]
        )

        original_positions_num = len(original_positions)
        new_positions_num = len(new_positions)

        positions_diff = abs(original_positions_num - new_positions_num)

        positions_diff_percent = 100 * (positions_diff / original_positions_num)

        logging.info(
            f"{positions_diff}/{original_positions_num} changed for market {market_id} - {positions_diff_percent:.2f}%, allowed {CHANGE_PERCENT_THRESHOLD:.2f}%"
        )
        assert (
            positions_diff < CHANGE_PERCENT_THRESHOLD
        ), f"Too many positions changed for market {market_id}. This may be fine, but requires investigation"


def check_notary(original: dict, new: dict):
    logging.info("Comparing notary")

    assert "notarySigs" in original
    assert "notarySigs" in new

    original_notary = sorted(original["notarySigs"], key=lambda set: set["sig"])
    new_notary = sorted(new["notarySigs"], key=lambda set: set["sig"])

    assert not json_compare(original_notary, new_notary)


def check_network_parameters(original: dict, new: dict):
    logging.info("Comparing network parameters")
    assert "params" in original
    assert "params" in new
    assert len(original["params"]) <= len(
        new["params"]
    ), "Original snapshot reports more network parameters than the new one"

    original_network_parameters = {param["key"]: param["value"] for param in original["params"]}
    new_network_parameters = {param["key"]: param["value"] for param in new["params"]}

    lost_params = [
        param
        for param in original_network_parameters
        if param not in new_network_parameters and param not in allowed_lost_network_params
    ]
    unknown_params = [param for param in new_network_parameters if param not in original_network_parameters]
    unmatched_params = [
        {
            "key": param,
            "original_value": original_network_parameters[param],
            "new_value": new_network_parameters[param],
        }
        for param in original_network_parameters
        if param in new_network_parameters and original_network_parameters[param] != new_network_parameters[param]
    ]

    assert not lost_params, "Some of the network parameters has been lost between snapshots"
    assert not unmatched_params, "Some of the network parameters does not match between snapshots"
    # TODO: Should we report unknown params? Probably not because we add new parameters all the time


def check_matching_book(original: dict, new: dict, skip: Optional[list] = None):
    logging.info("Comparing matching book")

    for market_id in original:
        logging.info(f"Comparing matching book: {market_id}")
        assert market_id in new
        if market_id in skip:
            logging.info(f"Skipping matching book for {market_id} as the trading mode differs")
            continue

        original_matching_book = original[market_id]
        new_matching_book = new[market_id]

        if "sell" not in original_matching_book:
            assert "sell" not in new_matching_book
            original_matching_book["sell"] = []
            new_matching_book["sell"] = []
        else:
            filtered_original = []
            for order in original_matching_book["sell"]:
                if "liquidityProvisionId" not in order or order["liquidityProvisionId"] == "":
                    filtered_original.append(order)
            original_matching_book["sell"] = filtered_original
            if len(filtered_original) == 0:
                assert "sell" not in new_matching_book
                new_matching_book["sell"] = []
        if "buy" not in original_matching_book:
            assert "buy" not in new_matching_book
            original_matching_book["buy"] = []
            new_matching_book["buy"] = []
        else:
            filtered_original = []
            for order in original_matching_book["buy"]:
                if "liquidityProvisionId" not in order or order["liquidityProvisionId"] == "":
                    filtered_original.append(order)
            original_matching_book["buy"] = filtered_original
            if len(filtered_original) == 0:
                assert "buy" not in new_matching_book
                new_matching_book["buy"] = []

        if "sell" not in new_matching_book:
            new_matching_book["sell"] = []
        if "buy" not in new_matching_book:
            new_matching_book["buy"] = []

        original_matching_book["sell"] = sorted(original_matching_book["sell"], key=lambda set: set["id"])
        new_matching_book["sell"] = sorted(new_matching_book["sell"], key=lambda set: set["id"])
        original_matching_book["buy"] = sorted(original_matching_book["buy"], key=lambda set: set["id"])
        new_matching_book["buy"] = sorted(new_matching_book["buy"], key=lambda set: set["id"])

        # We cannot expect there is even one order in new snapshot even if there were some orders in
        # the mainnet snapshot because a lot of things may happen on the network
        #
        # After v0.73.0 is released to mainnet We need to revisit this issue:
        #       https://github.com/vegaprotocol/devops-infra/issues/2067
        #
        # price, size, remaining, updatedAt differs
        # There are some buy orders
        # if len(original_matching_book["buy"]) > 1:
        #     assert (
        #         len(new_matching_book["buy"]) > 1
        #     ), f"All of the buy orders dissapeared from the snapshot for market {market_id}"

        # if len(original_matching_book["sell"]) > 1:
        #     assert (
        #         len(new_matching_book["sell"]) > 1
        #     ), f"All of the buy orders dissapeared from the snapshot for market {market_id}"


def check_market_activity(original: dict, new: dict, liquidity_v2: bool):
    logging.info("Comparing market activity")
    assert "marketActivity" in original
    assert "marketActivity" in new
    assert len(original["marketActivity"]) > 0, "No one market?"

    original_markets = sorted(original["marketActivity"], key=lambda set: set["market"])
    new_markets = sorted(new["marketActivity"], key=lambda set: set["market"])

    # TODO: fix after lp v2 is on mainnet
    exclude_liq_v2 = [
        "fee",
        "lpFees",
        "makerFeesReceived",
        "makerFeesPaid",
        "makerFeesReceivedHistory",
        "makerFeesPaidHistory",
        "totalMakerFeesReceived",
        "totalMakerFeesPaid",
        "totalLpFees",
    ]

    assert not json_compare(original_markets, new_markets, exclude=["fee"] if not liquidity_v2 else exclude_liq_v2)


def check_liquidity_target(original: dict, new: dict):
    logging.info("Comparing liquidity targets")

    for market_id in original:
        logging.info(f"Comparing liquidity targets: {market_id}")
        assert market_id in new

        original_target = original[market_id]
        new_target = original[market_id]

        if not "previousOpenInterests" in original_target:
            original_target["previousOpenInterests"] = []
            new_target["previousOpenInterests"] = []

        assert not json_compare(new_target, new_target)


def check_liquidity_provisions(original: dict, new: dict, new_liquidity_v2: Optional[dict]):
    logging.info("Comparing liquidity provisions")

    if new_liquidity_v2 is not None:
        new = new_liquidity_v2

    for market_id in original:
        logging.info(f"Comparing liquidity provisions: {market_id}")
        assert market_id in new

        if "liquidityProvisions" in original[market_id]:
            original_provisions_for_market = sorted(
                original[market_id]["liquidityProvisions"], key=lambda set: set["id"]
            )
            new_provisions_for_market = sorted(new[market_id]["liquidityProvisions"], key=lambda set: set["id"])

            assert not json_compare(
                original_provisions_for_market,
                new_provisions_for_market,
                exclude=["buys", "sells"] if new_liquidity_v2 is not None else None,
            )


def check_liquidity_pending_provisions(original: dict, new: dict):
    logging.info("Comparing liquidity pending provisions")

    for market_id in original:
        logging.info(f"Comparing liquidity pending provisions: {market_id}")
        assert market_id in new

        # no pending provisions at the mmoemnt
        if not "pendingProvisions" in original[market_id]:
            continue

        original_pending_provisions = sorted(original[market_id]["pendingProvisions"], key=lambda val: val)
        new_bid_pending_provisions = sorted(new[market_id]["pendingProvisions"], key=lambda set: val)

        assert original_pending_provisions == new_bid_pending_provisions


def check_liquidity_parameters(original: dict, new: dict):
    logging.info("Comparing liquidity parameters")

    for market_id in original:
        logging.info(f"Comparing liquidity parameters: {market_id}")
        assert market_id in new
        assert not json_compare(original[market_id], new[market_id])


def check_liquidity_supplied(original: dict, new: dict, new_liquidity_v2: Optional[dict]):
    logging.info("Comparing liquidity suplied")

    if new_liquidity_v2 is not None:
        new = new_liquidity_v2

    for market_id in original:
        logging.info(f"Comparing liquidity suplied: {market_id}")
        assert market_id in new

        if "consensusReached" in original[market_id]:
            logging.info(f"Comparing liquidity suplied: {market_id}: consensus reached")
            assert original[market_id]["consensusReached"] == new[market_id]["consensusReached"]

        if "bidCache" in original[market_id]:
            logging.info(f"Comparing liquidity suplied: {market_id}: bid cache")
            original_bid_cache = sorted(original[market_id]["bidCache"], key=lambda set: set["probability"])
            new_bid_cache = sorted(new[market_id]["bidCache"], key=lambda set: set["probability"])

            assert not json_compare(original_bid_cache, new_bid_cache)

        if "askCache" in original[market_id]:
            logging.info(f"Comparing liquidity suplied: {market_id}: ask cache")
            original_ask_cache = sorted(original[market_id]["askCache"], key=lambda set: set["probability"])
            new_ask_cache = sorted(new[market_id]["askCache"], key=lambda set: set["probability"])

            assert not json_compare(original_ask_cache, new_ask_cache)


def check_liquidity_score(original: dict, new: dict, new_liquidity_v2=Optional[dict]):
    logging.info("Comparing liquidity score")
    # Liquidity score is in the following format:
    # {
    #     marketId1: {...},
    #     marketId2: {...},
    # }

    for market_id in original:
        logging.info(f"Comparing liquidity score: {market_id}")
        assert market_id in new

        assert "runningAverageCounter" in original[market_id]

        # TODO: Check how to test this value
        # assert original[market_id]["runningAverageCounter"] == new[market_id]["runningAverageCounter"]

        if "scores" in original[market_id]:
            original_scores = sorted(original[market_id]["scores"], key=lambda set: set["partyId"])
            new_scores = []
            if new_liquidity_v2 is not None and "scores" in new_liquidity_v2[market_id]:
                new_scores = sorted(new_liquidity_v2[market_id]["scores"], key=lambda set: set["partyId"])
            elif new_liquidity_v2 is None:
                new_scores = sorted(new[market_id]["scores"], key=lambda set: set["partyId"])

            # some liquidity can be invalid when moved 600 blocks
            assert len(original_scores) >= len(new_scores)
            for i, v in enumerate(new_scores):
                assert v["partyId"] == original_scores[i]["partyId"]


def check_limit_state(original: dict, new: dict):
    logging.info("Comparing governance nodes")

    assert not json_compare(original, new)


def check_governance_node(original: dict, new: dict):
    logging.info("Comparing govenrance nodes")

    # no pending changes
    if not original:
        assert not new
        return

    assert "proposals" in original
    assert "proposals" in new

    original_proposals = sorted(original["proposals"], key=lambda set: set["id"])
    new_proposals = sorted(new["proposals"], key=lambda set: set["id"])

    assert not json_compare(original_proposals, new_proposals)


def check_proposal_data(testType: str, original: dict, new: dict):
    logging.info(f"Comparing proposal data for {testType}")

    # no pending changes
    if not original:
        assert not new
        return

    assert "proposals" in original
    assert "proposals" in new

    original_proposal_data_by_proposal_id = {v["proposal"]["id"]: v for v in original["proposals"]}
    new_proposal_data_by_proposal_id = {v["proposal"]["id"]: v for v in new["proposals"]}

    for proposal_id in original_proposal_data_by_proposal_id:
        assert proposal_id in new_proposal_data_by_proposal_id

        logging.info(f"Comparing proposal data for {testType}: checking proposal {proposal_id}")

        assert not json_compare(
            original_proposal_data_by_proposal_id[proposal_id]["proposal"],
            new_proposal_data_by_proposal_id[proposal_id]["proposal"],
            exclude=["lpPriceRange", "liquiditySlaParams"],
        )

        if "yes" in original_proposal_data_by_proposal_id[proposal_id]:
            logging.info(f"Comparing proposal data for {testType}: checking proposal {proposal_id}: checking votes for")
            logging.info(original_proposal_data_by_proposal_id[proposal_id])
            original_votes_yes = sorted(
                original_proposal_data_by_proposal_id[proposal_id]["yes"],
                key=lambda set: set["proposalId"] + set["partyId"],
            )
            new_votes_yes = sorted(
                new_proposal_data_by_proposal_id[proposal_id]["yes"], key=lambda set: set["proposalId"] + set["partyId"]
            )
            assert not json_compare(original_votes_yes, new_votes_yes)

        if "no" in original_proposal_data_by_proposal_id[proposal_id]:
            logging.info(
                f"Comparing proposal data for {testType}: checking proposal {proposal_id}: checking votes against"
            )
            original_votes_no = sorted(
                original_proposal_data_by_proposal_id[proposal_id]["no"],
                key=lambda set: set["proposalId"] + set["partyId"],
            )
            new_votes_no = sorted(
                new_proposal_data_by_proposal_id[proposal_id]["no"], key=lambda set: set["proposalId"] + set["partyId"]
            )
            assert not json_compare(original_votes_no, new_votes_no)

        if "invalid" in original_proposal_data_by_proposal_id[proposal_id]:
            logging.info(
                f"Comparing proposal data for {testType}: checking proposal {proposal_id}: checking invalid votes"
            )
            original_votes_invalid = sorted(
                original_proposal_data_by_proposal_id[proposal_id]["invalid"],
                key=lambda set: set["proposalId"] + set["partyId"],
            )
            new_votes_invalid = sorted(
                new_proposal_data_by_proposal_id[proposal_id]["invalid"],
                key=lambda set: set["proposalId"] + set["partyId"],
            )
            assert not json_compare(original_votes_invalid, new_votes_invalid)


def check_floating_point_consensus(original: dict, new: dict):
    logging.info("Comparing floating point consensus")

    assert "nextTimeTrigger" in original
    assert "nextTimeTrigger" in new

    logging.info("Comparing floating point consensus: checking next time trigger")
    assert len(original["nextTimeTrigger"]) == len(new["nextTimeTrigger"])

    original_next_time_trigger = {v["id"]: v for v in original["nextTimeTrigger"]}
    new_next_time_trigger = {v["id"]: v for v in new["nextTimeTrigger"]}

    for ntt_id in original_next_time_trigger:
        assert ntt_id in new_next_time_trigger

        assert original_next_time_trigger[ntt_id]["asset"] == new_next_time_trigger[ntt_id]["asset"]
        assert original_next_time_trigger[ntt_id]["market"] == new_next_time_trigger[ntt_id]["market"]
        assert int(original_next_time_trigger[ntt_id]["nextTrigger"]) < int(
            new_next_time_trigger[ntt_id]["nextTrigger"]
        ), f"Next time trigger for {ntt_id} should be higher for the new snapshot"

    # TODO: test stateVariables


def check_execution_markets(original: dict, new: dict) -> list:
    logging.info("Comparing execution markets")

    assert "markets" in original
    assert "markets" in new
    assert len(original["markets"]) == len(new["markets"])

    original_markets_by_id = {v["market"]["id"]: v["market"] for v in original["markets"]}
    new_markets_by_id = {v["market"]["id"]: v["market"] for v in new["markets"]}
    auction_modes = ["TRADING_MODE_MONITORING_AUCTION", "TRADING_MODE_OPENING_AUCTION"]
    continuous_new_markets = []

    for market_id in original_markets_by_id:
        assert market_id in new_markets_by_id
        excluded = ["lpPriceRange", "liquiditySlaParams"]
        original_market = original_markets_by_id[market_id]
        new_market = new_markets_by_id[market_id]

        # changes for SLA
        if "lpPriceRange" in original_market and "lpPriceRange" not in new_market:
            assert "liquiditySlaParams" in new_market

        # prerequisites for leaving auctions has changed, if the new market was
        # able to leave auction, adjust the exclusion list
        if original_market["tradingMode"] in auction_modes and new_market["tradingMode"] not in auction_modes:
            excluded.append("tradingMode")
            excluded.append("state")
            continuous_new_markets.append(market_id)
        assert not json_compare(
            original_market,
            new_market,
            exclude=excluded,
        )
    return continuous_new_markets


def check_event_forwarder(original: dict, new: dict):
    logging.info("Comparing event forwarder")

    assert "ackedEvents" in original
    assert "ackedEvents" in new

    original_ack_events = sorted(original["ackedEvents"], key=lambda val: val)
    new_ack_events = sorted(new["ackedEvents"], key=lambda val: val)

    assert original_ack_events == new_ack_events


def check_multisig_topology_verified(original: dict, new: dict):
    logging.info("Comparing multisig verified topology")

    assert "signers" in original
    assert "threshold" in original
    assert "eventsPerAddress" in original
    assert "seenEvents" in original
    assert "signers" in new
    assert "threshold" in new
    assert "eventsPerAddress" in new
    assert "seenEvents" in new

    logging.info("Comparing multisig verified topology: checking signers")
    original_signers = sorted(original["signers"], key=lambda val: val)
    new_signers = sorted(new["signers"], key=lambda val: val)
    assert original_signers == new_signers

    logging.info("Comparing multisig verified topology: checking events per address")
    original_events_per_address = {v["address"]: v["events"] for v in original["eventsPerAddress"]}
    new_events_per_address = {v["address"]: v["events"] for v in new["eventsPerAddress"]}

    for address in original_events_per_address:
        logging.info(f"Checking events for address: {address}")
        assert address in new_events_per_address

        original_events_sorted = sorted(original_events_per_address[address], key=lambda set: set["id"])
        new_events_sorted = sorted(new_events_per_address[address], key=lambda set: set["id"])
        assert not json_compare(original_events_sorted, new_events_sorted)

    logging.info("Comparing multisig verified topology: checking threshold")
    assert not json_compare(original["threshold"], new["threshold"])

    logging.info("Comparing multisig verified topology: checking seen events")
    original_seen_events = sorted(original["seenEvents"], key=lambda val: val)
    new_seen_events = sorted(new["seenEvents"], key=lambda val: val)

    assert original_seen_events == new_seen_events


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
    CHANGED_BALANCES_PERCENT_THRESHOLD = 5.0
    logging.info("Comparing collateral accounts")

    assert "accounts" in original
    assert "accounts" in new
    assert len(original["accounts"]) > 0, "No one account?"
    # There can be new accounts due to some network actions
    assert len(original["accounts"]) <= len(new["accounts"])

    # Verify account dissapeared
    account_hash = (
        lambda set: set["owner"] + set["marketId"] + set["asset"] + set["type"] + set["balance"]
    )  # TODO: Make it proper hash at some point
    account_hash_no_balance = lambda set: set["owner"] + set["marketId"] + set["asset"] + set["type"]

    new_accounts = [account_hash_no_balance(acc) for acc in new["accounts"]]
    logging.info(f"new accounts: {new_accounts}")
    missing_accounts = [
        account_hash_no_balance(acc) for acc in original["accounts"] if account_hash_no_balance(acc) not in new_accounts
    ]

    assert len(missing_accounts) == 0, "Some of the accounts dissapeared between snapshots"

    # Verify how much account changed
    original_accounts = sorted(
        original["accounts"],
        key=account_hash,
    )
    new_accounts = sorted(
        new["accounts"],
        key=account_hash,
    )

    new_accounts_by_id = {v["id"]: v for v in new_accounts}

    # Here we check how much accounts changed their balance and fail if above threshold
    all_accounts_num = len(new_accounts)
    changed_accounts = [True for v in original_accounts if new_accounts_by_id[v["id"]]["balance"] != v["balance"]]
    changed_accounts_num = len(changed_accounts)

    changed_balances_percent = (100 * changed_accounts_num) / all_accounts_num

    logging.info(
        f"Balance changed between snapshots for {changed_accounts_num}/{all_accounts_num} accounts - {changed_balances_percent:.2f}%, allowed {CHANGED_BALANCES_PERCENT_THRESHOLD:.2f}%"
    )
    assert (
        changed_balances_percent < CHANGED_BALANCES_PERCENT_THRESHOLD
    ), "Balance changed for too many accounts. This may be fine but may need investigation"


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

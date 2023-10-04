import time

import settings
from modules.marketTrad.marketsTrading import *
from modules.acctsMod import accountsMod
from modules.genMod import genesis
from modules.lnlMod.lnlMod import json_compare, check_duplicated_accounts
import logging
import pytest


from modules.networkMod import networkMod
from modules.rewardMod import rewardMod
from modules.vegacapsule import network

current_dir = pathlib.Path(__file__).parent
mainnet_checkpoint_path = pathlib.Path(f"{current_dir}/checkpoint-resume.json")
new_checkpoint_path = pathlib.Path(f"{current_dir}/after_checkpoint_load.json")
mnnt_genesis = genesis.Genesis(genesis_path=settings.MAINNET_GENESIS_FILE)

# Running these tests:
# Make sure there is a mainnet private networkMod available
# Set the following environment variables:
#  SYSTEM_TESTS_ENV, SYSTEM_TESTS_PORTBASE, NON_VALIDATOR_NODE_COUNT, VALIDATOR_NODE_COUNT
# (Otherwise tests will fail to connect to data-node.)
# Ensure checkpoint-resume.json is available alongside this script.
# Ensure after_checkpoint_load.json is available alongside this script.
# (Test will wait up to 6 minutes for the first to appear, to allow time for CI to copy the new checkpoint to the correct place.)
# Run the test:
# pytest test_checkpoints.py


@pytest.mark.lnl_extended
def test_checkpoint_loaded():
    logging.info("Running mainnet checkpoint test.")
    with open(mainnet_checkpoint_path, "r") as checkpoint_file:
        checkpoint_json = json.load(checkpoint_file)
    logging.info(f"Checkpoint file contains the following sections: {checkpoint_json.keys()}")

    balances = checkpoint_json["collateral"]["balances"]
    correct_balances_for_issue_5546(balances)

    assets = checkpoint_json["assets"]["assets"]
    network_params = checkpoint_json["network_parameters"]["params"]
    delegates = checkpoint_json["delegation"]
    epoch = checkpoint_json["epoch"]
    stake_linkings = checkpoint_json["staking"]
    validators = checkpoint_json["validators"]["validatorState"]

    check_epoch(epoch)
    check_balances(balances)
    broken_party_totals = check_stake_linkings(stake_linkings)
    check_active_delegates(delegates, broken_party_totals)
    check_new_checkpoint(balances, delegates, broken_party_totals)
    check_assets(assets)
    check_validators(validators)
    # auto/pending delegates can only be checked by inspecting the new checkpoint, plus we can do some other checks.
    # Check networkMod params last, since it's quite common to fail if there are new, *unexpected* parameters...
    # Later, might choose to change behaviour, but for now it seems useful to force us to consider these...
    # Can always remove the failures by adding into the checkpoint file, or adding to genesis and coding
    # the tests to ignore the genesis
    check_network_params(network_params)


def check_balances(balances):
    logging.info("Checking balances.")

    for party in balances:
        party_id = party["party"]
        balance = party["balance"]
        asset = party["asset"]
        logging.info(f"Expect party {party_id} has balance {balance}")

        # mapping reference: https://github.com/vegaprotocol/vega/blob/2a257d8dd0da1d784eb7865873091d497b9a5b04/core/collateral/checkpoint.go#L49
        if party_id == "*":
            logging.info(f"party_id: {party_id}, asset: {asset}, balance: {balance}")
            # reward pool
            accounts = accountsMod.list_accounts(asset_id=asset, party_id="network", account_type="Network_Treasury")
            assert len(accounts) == 1
            reward_balance = int(accounts[0].balance)

            assert int(balance) == reward_balance
            continue
        elif party_id == "*ACCOUNT_TYPE_FEES_INFRASTRUCTURE":
            # infra pool
            infra_balance = accountsMod.GetInfraAccountBal(asset)
            assert int(balance) == infra_balance
            continue
        elif "*ACCOUNT_TYPE_REWARD_MAKER_PAID_FEES" in party_id:
            market_id = party_id.split("___")[1]

            account_changes = accountsMod.list_balance_changes(
                account_type="Reward_MakerPaidFees", asset_id=asset, market_id=market_id
            )
            found = False
            for change in account_changes:
                if "balance" in change and change["balance"] == balance:
                    found = True
                    break
            assert found, f"Missing expected paid reward for maker {party_id=} {balance=} {market_id}"
            continue
        elif "*ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES" in party_id:
            market_id = party_id.split("___")[1]

            account_changes = accountsMod.list_balance_changes(
                account_type="Reward_MakerReceivedFees", asset_id=asset, market_id=market_id
            )
            found = False
            for change in account_changes:
                if "balance" in change and change["balance"] == balance:
                    found = True
                    break
            assert found, f"Missing expected received reward for maker {party_id=} {balance=} {market_id}"
            continue
        elif "*ACCOUNT_TYPE_REWARD_LP_RECEIVED_FEES" in party_id:
            market_id = party_id.split("___")[1]

            account_changes = accountsMod.list_balance_changes(
                account_type="Reward_LPFees", asset_id=asset, market_id=market_id
            )
            found = False
            for change in account_changes:
                if "balance" in change and change["balance"] == balance:
                    found = True
                    break
            assert found, f"Missing expected received reward for maker {party_id=} {balance=} {market_id}"
            continue

        account = accountsMod.get_api_accounts(party_id)
        logging.info(account)
        if len(account["accounts"]) < 0:
            assert False, f"No account for party: {party_id} found"
        elif len(account["accounts"]) > 1:
            check_duplicated_accounts(account["accounts"])
        else:
            assert len(account["accounts"]) == 1
            account = account["accounts"][0]
            assert account["owner"] == party_id
            assert account["balance"] == balance
            assert account["asset"] == asset


def check_assets(assets):
    logging.info("Checking assets.")
    live_assets = astsMod.get_api_assets()["assets"]
    logging.info(f"Assets found on networkMod: {live_assets}")

    # The VOTE asset is generated by vegacapsule and we just ignore it here.
    live_assets = [asset for asset in live_assets if not asset["id"] in ["VOTE"]]

    assert len(live_assets) == len(assets)
    # Have a slightly different format
    for i in range(0, len(assets)):
        assets[i]["details"] = assets[i].pop("assetDetails")

        if not "status" in assets[i]:
            assets[i]["status"] = "STATUS_ENABLED"

    live_assets = sorted(live_assets, key=lambda set: set["id"])

    checkpoint_assets = sorted(assets, key=lambda set: set["id"])

    # Returns whether they mismatch
    assert not json_compare(live_assets, checkpoint_assets)


def check_network_params(network_params):
    logging.info("Checking networkMod params.")
    live_params = networkMod.GetNetworkParams()["networkParameters"]
    logging.info(f"Network Params in checkpoint: {len(network_params)}")
    logging.info(f"Network Params found on networkMod: {len(live_params)}")
    # Different networkMod params might be OK, since genesis overrides. For now, just print differences.
    lost_params = []
    differing_params = []
    # Dictionaries are useful... but the list of params is a list of key/value pairs. Convert the live params into a
    # dictionary to make looking up easier for our comparison
    live_params_d = {}
    for param in live_params:
        live_params_d[param["key"]] = param["value"]
    assert len(live_params_d.keys()) == len(
        live_params
    ), "Some networkMod parameters appear to be set twice on the networkMod."

    # We also need to know which checkpoint parameters will have been overridden by genesis:
    overrides = mnnt_genesis.override_params

    allowed_lost_params = {
        # "network parameter": "reason(issue/some comment)"
        # example:
        # "network.checkpoint.networkEndOfLifeDate": "https://github.com/vegaprotocol/vega/issues/6189",
        "market.liquidity.providers.fee.distributionTimeStep": "https://github.com/vegaprotocol/vega/pull/9238",
        "market.liquidityV2.bondPenaltyParameter": "https://github.com/vegaprotocol/vega/pull/9238",
        "market.liquidityV2.earlyExitPenalty": "https://github.com/vegaprotocol/vega/pull/9238",
        "market.liquidityV2.maximumLiquidityFeeFactorLevel": "https://github.com/vegaprotocol/vega/pull/9238",
        "market.liquidityV2.sla.nonPerformanceBondPenaltyMax": "https://github.com/vegaprotocol/vega/pull/9238",
        "market.liquidityV2.sla.nonPerformanceBondPenaltySlope": "https://github.com/vegaprotocol/vega/pull/9238",
        "market.liquidityV2.stakeToCcyVolume": "https://github.com/vegaprotocol/vega/pull/9238",
        "spot.market.trading.enabled": "https://github.com/vegaprotocol/vega/pull/9238",
    }

    allow_unexplained_params = [
        # Those parameters have not been added to genesis so they have default value
        "network.liquidity.successorLaunchWindowLength",  # https://github.com/vegaprotocol/vega/pull/8300
        "spot.market.trading.enabled",  # https://github.com/vegaprotocol/vega/pull/8327
        "market.liquidity.successorLaunchWindowLength",  # https://github.com/vegaprotocol/vega/pull/8406
        # START: https://github.com/vegaprotocol/vega/pull/8566
        "market.liquidity.bondPenaltyParameter",
        "market.liquidity.earlyExitPenalty",
        "market.liquidity.maximumLiquidityFeeFactorLevel",
        "market.liquidity.sla.nonPerformanceBondPenaltyMax",
        "market.liquidity.sla.nonPerformanceBondPenaltySlope",
        "market.liquidity.stakeToCcyVolume",
        # END: https://github.com/vegaprotocol/vega/pull/8566
        "spam.protection.max.stopOrdersPerMarket",  # https://github.com/vegaprotocol/vega/pull/8537
        "limits.markets.proposeSpotEnabled",  # https://github.com/vegaprotocol/vega/pull/8416
        "ethereum.oracles.enabled",  # https://github.com/vegaprotocol/vega/pull/8742
        "limits.markets.proposePerpetualEnabled",  # https://github.com/vegaprotocol/vega/pull/8958
        # START: https://github.com/vegaprotocol/vega/pull/9006
        "referralProgram.maxBenefitTiers",
        "referralProgram.maxReferralRewardFactor",
        "referralProgram.maxReferralDiscountFactor",
        "referralProgram.maxPartyNotionalVolumeByQuantumPerEpoch",
        "referralProgram.minStakedVegaTokens",
        # END: https://github.com/vegaprotocol/vega/pull/9006
        # START: https://github.com/vegaprotocol/vega/pull/9008
        "rewards.vesting.baseRate",
        "rewards.vesting.minimumTransfer",
        # END: https://github.com/vegaprotocol/vega/pull/9008
        # START: https://github.com/vegaprotocol/vega/pull/9015
        "governance.proposal.referralProgram.minClose",
        "governance.proposal.referralProgram.maxClose",
        "governance.proposal.referralProgram.minEnact",
        "governance.proposal.referralProgram.maxEnact",
        "governance.proposal.referralProgram.requiredParticipation",
        "governance.proposal.referralProgram.requiredMajority",
        "governance.proposal.referralProgram.minProposerBalance",
        "governance.proposal.referralProgram.minVoterBalance",
        # END: https://github.com/vegaprotocol/vega/pull/9015
        # START: https://github.com/vegaprotocol/vega/pull/9312
        "governance.proposal.VolumeDiscountProgram.maxClose",
        "governance.proposal.VolumeDiscountProgram.maxEnact",
        "governance.proposal.VolumeDiscountProgram.minClose",
        "governance.proposal.VolumeDiscountProgram.minEnact",
        "governance.proposal.VolumeDiscountProgram.minProposerBalance",
        "governance.proposal.VolumeDiscountProgram.minVoterBalance",
        "governance.proposal.VolumeDiscountProgram.requiredMajority",
        "governance.proposal.VolumeDiscountProgram.requiredParticipation",
        "volumeDiscountProgram.maxBenefitTiers",
        "volumeDiscountProgram.maxVolumeDiscountFactor",
        # END: https://github.com/vegaprotocol/vega/pull/9312
        "referralProgram.maxReferralRewardProportion",  # https://github.com/vegaprotocol/vega/pull/9268
        "referralProgram.maxReferralTiers",  # https://github.com/vegaprotocol/vega/pull/9199
        "rewards.activityStreak.benefitTiers",  # https://github.com/vegaprotocol/vega/pull/9503
        "rewards.activityStreak.inactivityLimit",  # https://github.com/vegaprotocol/vega/pull/9490
        # START: https://github.com/vegaprotocol/vega/pull/9033
        "rewards.activityStreak.minQuantumOpenVolume",
        "rewards.activityStreak.minQuantumTradeVolume",
        # END: https://github.com/vegaprotocol/vega/pull/9033
        "rewards.team.minEpochsInTeam",  # https://github.com/vegaprotocol/vega/pull/9145
        "rewards.vesting.benefitTiers",  # https://github.com/vegaprotocol/vega/pull/9503
        # START: https://github.com/vegaprotocol/vega/pull/9604
        "spam.protection.applyReferral.min.funds",
        "spam.protection.balanceSnapshotFrequency",
        "spam.protection.max.applyReferralCode",
        "spam.protection.max.createReferralSet",
        "spam.protection.max.updateReferralSet",
        # END: https://github.com/vegaprotocol/vega/pull/9604
    ]

    # With that done, we can compare, and keep a list of the different params
    for param in network_params:
        key = param["key"]
        value = param["value"]
        # First, update expectations based on gensis overrides.
        if key in overrides:
            value = overrides[key]
            logging.info(f"Param {key} in genesis overrides. Expecting {value}")
        # Now check.
        if key not in live_params_d:
            if key not in allowed_lost_params:
                logging.info("Didn't find {param} : {key} in live networkMod params")
                lost_params.append(param)
            else:
                ignore_reason = allowed_lost_params[key]
                logging.info(f"Parameter {key} lost, but it is expected. Reason: {ignore_reason}")
            continue
        if value != live_params_d[key]:
            logging.info(f"{key} did not match. Storing.")
            differing_params.append((key, value, live_params_d[key]))
        else:
            # We found it, and it's the same. Pop it so that we can see if anything was left in the end...
            logging.info(f"{key} Matched")
            live_params_d.pop(key)
    # For any remaining new params, check if they were set in the genesis.
    unexplained_params = {}
    for key, value in live_params_d.items():
        genesis_value = None
        try:
            genesis_value = mnnt_genesis[key]
            if genesis_value == value:
                logging.info(f"{key} is  new, and found in genesis: {value}")
                continue
        except KeyError:
            pass

        additional_info = ""
        if key not in allow_unexplained_params:
            unexplained_params[key] = value
        else:
            additional_info = "This parameter is expected to be missing."

        logging.info(
            f"{key} is new, but not taken from genesis. Currently set to: {value}. Genesis value: {genesis_value}. {additional_info}"
        )

    lost_params_str = "\n".join([f"{param['key']}: {param['value']}" for param in lost_params])
    logging.info(
        f"Didn't find the following networkMod parameters from the checkpoint active in the networkMod: \n{lost_params_str}"
    )
    logging.info(
        "The following networkMod parameters were different between checkpoint and live networkMod: (key, checkpoint_val, live_val)\n%s"
        % "\n".join([str(i) for i in differing_params])
    )
    logging.info(
        "The following networkMod parameters are set despite not featuring in the checkpoint or genesis:\n%s"
        % "\n".join([str(i) for i in unexplained_params.items()])
    )
    assert not any(
        [lost_params, differing_params, unexplained_params]
    ), "Found networkMod param mismatches. Please check above!"


def check_active_delegates(delegates, broken_party_totals):
    epoch_num = delegates["active"][0]["epochSeq"]
    active_delegates = delegates["active"]
    logging.info("Checking delegates.")
    # Request only the data for this epoch.
    live_delegates = networkMod.get_api_delegations_with_pagination(epoch_seq=epoch_num)["delegations"]

    # Log how many we found. Assert that was correct later, since the logging about what we did find might be helpful.
    logging.info(f"Delegates found on networkMod: {len(live_delegates)}")
    logging.info(f"Expected to find: {len(active_delegates)}")

    broken = []
    # For each delegate in the checkpoint file, make a request to the API and check we find it.
    for delegation in active_delegates:
        logging.info(f"Checking {delegation}")
        # For each delegation, make a direct request to check it matches exactly.
        found = networkMod.get_api_delegations_with_pagination(
            party=delegation["party"], node_id=delegation["node"], epoch_seq=epoch_num
        )["delegations"]
        assert len(found) == 1, "Should only find one delegation per node, per epoch"
        found = found[0]
        try:
            assert delegation["node"] == found["nodeId"]
            assert delegation["amount"] == found["amount"]
            assert delegation["epochSeq"] == found["epochSeq"]
            assert len(delegation.keys()) == len(found.keys())
        except AssertionError:
            broken.append((delegation, found))

    if broken:
        really_broken = []
        for delegation, found in broken:
            logging.info(f"Failed comparing: {delegation} with {found}")
            party = delegation["party"]
            if party in broken_party_totals:
                logging.info("Party delegation affected by staking duplication.")
                stake_available = broken_party_totals[party]
                delegations = networkMod.get_api_delegations_with_pagination(party=party, epoch_seq=epoch_num)[
                    "delegations"
                ]
                total_delegated = sum([int(d["amount"]) for d in delegations])
                if total_delegated == stake_available:
                    logging.info(
                        f"Party {party} corrected for duplicate events. Total delegated matches available stake: {total_delegated}"
                    )
                else:
                    really_broken.append(delegation, found)

        assert not really_broken, f"Failed comparing {len(broken)} delegations."

    # Check the number last, since *what* we found might help
    assert len(active_delegates) == len(live_delegates), "Did not find the expected number of delegates."


def check_pending_and_auto_delegates(delegates, broken_party_totals):
    logging.info("Comparing pending and auto delegations from before and after checkpoint load.")
    with open(new_checkpoint_path, "r") as checkpoint_file:
        after_checkpoint_load_json = json.load(checkpoint_file)
    # Workaround bug in old vega where we saved the wrong epoch number for pending delegations.
    current_epoch = delegates["active"][0]["epochSeq"]
    if "pending" in delegates:
        for pending in delegates["pending"]:
            if pending["epochSeq"] == current_epoch:
                pending["epochSeq"] = str(int(current_epoch) + 1)

    # Now compare the lists.
    if "pending" in delegates:
        delegates_before_load = sorted(
            delegates["pending"], key=lambda set: (set["party"] + set["node"] + set["amount"])
        )

        delegates_after_load = sorted(
            after_checkpoint_load_json["delegation"]["pending"],
            key=lambda set: (set["party"] + set["node"] + set["amount"]),
        )
        assert not json_compare(delegates_before_load, delegates_after_load)

    difference = set(delegates["autoDelegation"]).difference(
        set(after_checkpoint_load_json["delegation"]["autoDelegation"])
    )
    logging.info(f"Found differences in expected/resultant autodelegation.")
    while len(difference) > 0:
        party = difference.pop()
        if party in broken_party_totals:
            logging.info(f"Party {party} was in adjusted stake/delegation list, so no autodelegation is fine.")
            continue
        raise AssertionError(f"Issue with party autodelegation: {party}")


def check_epoch(epoch):
    live_epoch = networkMod.getEpochData().epoch

    assert int(epoch["seq"]) == live_epoch.seq

    # We should use microsecond accuracy as data node does not offer nanoseconds timing
    # We cannot use int(val / 1000) * 1000 because of rounding accuracy and sometimes
    # there is issue that int is rounded in up instead of down
    uSecStartTime = int("".join(str(epoch["startTime"]).split())[:-3]) * 1000
    uSecExpireTime = int("".join(str(epoch["expireTime"]).split())[:-3]) * 1000
    assert uSecStartTime == live_epoch.timestamps.start_time
    assert uSecExpireTime == live_epoch.timestamps.expiry_time


def check_new_checkpoint(balances, delegates, broken_party_totals):
    # Checkpoints should be taken every 5 minutes. Wait up to 6 for the file to appear...
    timeout = 60 * 6
    start = time.time()
    while not new_checkpoint_path.exists() and time.time() < start + timeout:
        logging.info(
            f"Waiting for checkpoint file at {new_checkpoint_path.absolute}. Waiting up to {int((start + timeout) - time.time())} seconds."
        )
        time.sleep(5)
    assert new_checkpoint_path.exists(), "Could not complete test. No file found for checkpoint after resume."

    check_pending_and_auto_delegates(delegates, broken_party_totals)

    # Also, for belt and braces, we can check that in the new checkpoint file everything matches exactly.
    with open(new_checkpoint_path, "r") as checkpoint_file:
        after_checkpoint_load_json = json.load(checkpoint_file)

    balance1 = sorted(balances, key=lambda set: (set["party"] + set["asset"]))
    balance2 = sorted(
        after_checkpoint_load_json["collateral"]["balances"], key=lambda set: (set["party"] + set["asset"])
    )
    assert balance1 == balance2


def check_stake_linkings(stake_linkings):
    known_broken_parties = {
        # https://github.com/vegaprotocol/vega/pull/8662/files
        "fc11eb9935f013380d3880cd6eb2a3d92018acea08164c2b963b04001e92cc6b": "-600000000000000000000",
    }
    staking_totals = {}
    party_events = {}

    def is_dupe_event(event):
        party = event["party"]
        if party in party_events:
            for e in party_events[party]:
                if (
                    event["amount"] == e["amount"]
                    and event["blockHeight"] == e["blockHeight"]
                    and event["txHash"] == e["txHash"]
                ):
                    return True
        return False

    dupe_events = []
    for sl in stake_linkings["accepted"]:
        # Vega ignores dupe events
        # TODO: Assert that there are no dupe events after 0.50.4
        if is_dupe_event(sl):
            logging.info(f"Detected duplicate stake linking event: {sl}.")
            dupe_events.append(sl)
            continue

        # Record the event for each party, so that we can log useful errors later if there are discrepancies
        party = sl["party"]
        if party in party_events:
            party_events[party].append(sl)
        else:
            party_events[party] = [sl]

        # Now work keep track of the running total.
        if sl["type"] == "TYPE_LINK":
            if party not in staking_totals:
                staking_totals[party] = int(sl["amount"])
            else:
                staking_totals[party] += int(sl["amount"])
        elif sl["type"] == "TYPE_UNLINK":
            if party not in staking_totals:
                staking_totals[party] = -int(sl["amount"])
            else:
                staking_totals[party] -= int(sl["amount"])

    # Now that we have the expected totals, compare to the API.
    broken_parties = []
    for party, expected_total in staking_totals.items():
        party_api_total = int(networkMod.get_parties_stake(partyId=party)["currentStakeAvailable"])
        if party in known_broken_parties and known_broken_parties[party] == str(expected_total):
            logging.info(
                f"Known broken party {party} expected api total {expected_total} does not match api total: {party_api_total}"
            )
        elif expected_total != party_api_total:
            logging.info(
                f"Party {party} expected api total {expected_total} does not match api total: {party_api_total}"
            )
            broken_parties.append(party)
        else:
            logging.info(f"Party {party} has expected stake")
    if broken_parties:
        for party in broken_parties:
            logging.error(
                f"Did not find expected stake total for party: {party}. Staking events: {party_events[party]}"
            )
    assert not broken_parties, "Some parties did not have expected totals. See logs."
    dupe_parties = set(e["party"] for e in dupe_events)
    dupe_party_totals = {party: total for party, total in staking_totals.items() if party in dupe_parties}
    # Return these totals, since it will affect the amount delegated.
    return dupe_party_totals


def correct_balances_for_issue_5546(balances):
    # Have to correct the balances to account for:
    # https://github.com/vegaprotocol/vega/issues/5546
    # (We briefly stored some reward vega in another account. If found, it should be transferred to the other account)
    lost_amount = 0
    for i in range(len(balances)):
        party = balances[i]
        party_id = party["party"]
        balance = int(party["balance"])
        if party_id == "*ACCOUNT_TYPE_GLOBAL_REWARD":
            logging.info("Found lost vega from https://github.com/vegaprotocol/vega/issues/5546")
            lost_amount = balance
            balances.pop(i)
            break
    # Now add it to the correct account
    if lost_amount == 0:
        return
    for i in range(len(balances)):
        party = balances[i]
        party_id = party["party"]
        balance = int(party["balance"])
        if party_id == "*":
            new_balance = str(balance + lost_amount)
            logging.info(f"Now expecting {new_balance} in account: {party_id}")
            balances[i]["balance"] = new_balance
            break


def check_validators(validators_in_checkpoint):
    # TODO: Update this to take account of the network parameter, instead of hard-coded to current mainnet default
    tmint_val_in_cp = [
        v for v in validators_in_checkpoint if v["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_TENDERMINT"
    ]
    assert len(tmint_val_in_cp) == 14, f"Did not find 14 tendermint validators."
    tmint_names_in_cp = [v["validatorUpdate"]["name"] for v in tmint_val_in_cp]
    logging.info(f"Found the following tendermint validators in checkpoint: {tmint_names_in_cp}")
    current_epoch = networkMod.getEpochData().epoch.seq
    nodes_in_network = networkMod.get_node_details(epoch=current_epoch)
    tmint_val_in_net = [
        v for v in nodes_in_network if v["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_TENDERMINT"
    ]
    tmint_names_in_net = [v["name"] for v in tmint_val_in_net]
    assert sorted(tmint_names_in_net) == sorted(
        tmint_names_in_cp
    ), f"Different tendermint validators in checkpoint and restarted network"
    assert sorted([n["name"] for n in nodes_in_network]) == sorted(
        [n["validatorUpdate"]["name"] for n in validators_in_checkpoint]
    )

    # Check that corresponds to what we're doing with vegacapsule
    vc_nodes = network.Network.list_nodes(mode="validator")
    validating_node_ids = [v["id"] for v in tmint_val_in_net]
    for node in vc_nodes:
        node_id = node.get_node_id()
        assert node_id in validating_node_ids
        logging.info(f"Found {node_id} in active tendermint nodes")
        validating_node_ids.remove(node_id)
    assert len(validating_node_ids) == 0, f"Did not find all validating nodes."

    # Now check that all these validators are still producing blocks
    node_heights = [int(node.statistics().block_height) for node in vc_nodes]
    # These calls might take a few seconds, so let's just insist they're all within 5 blocks of each other, then repeat
    # and check that they've all gone beyond the previous max.
    assert max(node_heights) - min(node_heights) < 5, f"Not sure all nodes are producing blocks."
    start = time.time()
    new_node_heights = node_heights
    while time.time() - start < 5:
        new_node_heights = [int(node.statistics().block_height) for node in vc_nodes]
        assert max(new_node_heights) - min(new_node_heights) < 5, f"Not sure all nodes are producing blocks."
        if min(new_node_heights) > max(node_heights):
            logging.info(f"All validators appear to be generating blocks")
            break
        time.sleep(0.2)
        logging.info(f"Waiting for all nodes to report block heights higher than {max(node_heights)}")
    assert min(new_node_heights) > max(node_heights)

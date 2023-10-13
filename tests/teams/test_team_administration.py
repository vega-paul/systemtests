"""
Test set for a core node's teams functionality
"""
import logging
import time
import json
import copy

import pytest

from modules.assetsMod import astsMod
from modules.orderMod import ordersMod
import settings

from modules.vegacapsule import network
from modules.marketTrad import marketsTrading
from modules.teamsMod import teamsMod
from modules.networkMod import networkMod
from modules.govMod import governMod
from modules.utils import utils

referer_min_stake = 10000000000000000000


@pytest.fixture(autouse=True, scope="module")
def setup():
    astsMod.create_asset(settings.context, "teams_asset", quantum=1)


@pytest.fixture()
def teams_traders(context):
    traders = marketsTrading.traders(
        context, count=2, new_trader_set=True, deposit=True, asset_to_deposit="teams_asset"
    )
    teamsMod.wait_for_referral_balance_snapshot()
    return traders


@pytest.fixture()
def referees_with_deposit(context):
    referree_type = f"referee_apply_code_twice_" + utils.stringRand(10)
    referees = marketsTrading.traders(
        settings.context, count=5, trader_type=referree_type, deposit=True, asset_to_deposit="teams_asset"
    )
    teamsMod.wait_for_referral_balance_snapshot()
    return referees


@pytest.fixture()
def market(context):
    return governMod.market(context, reset=True, asset_to_use="teams_asset")


@pytest.fixture()
def setup_referral_set():
    context = settings.get_context()
    # First set the network param to 10 tokens
    global referer_min_stake
    governMod.param_change(context, keyChange="referralProgram.minStakedVegaTokens", valChange=referer_min_stake)

    referrer = f"referrer_{utils.stringRand(10)}"
    # Then create the list of stakeholders for the test based on the min tokens required for creating a referral set
    stake_holder_profiles = [(referrer, 1, referer_min_stake)]

    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles, asset_to_deposit="teams_asset")
    context[context[referrer][0][0]] = [context[referrer][0][1], context[referrer][0][2]]

    # New referrer
    # Should be able to create a referral code
    referral_set = teamsMod.ReferralSet(referer=context[referrer][0][0])
    return referral_set


@pytest.fixture(scope="function")
def setup_referral_set_with_team(setup_referral_set):
    referral_set: teamsMod.ReferralSet = setup_referral_set

    # Create team
    team_name = f"team_{utils.stringRand(10)}"
    referral_set.team_name = team_name
    referral_set.team_url = "http://new-team.io"
    referral_set.team_avatar_url = "http://created-new.io/avatar.png"
    referral_set.is_team = True

    referral_set.create_referral_code()
    # check team created
    team_by_referrer = referral_set.get_team_by_referrer()
    assert len(team_by_referrer["edges"]) == 1

    return referral_set


@pytest.fixture()
def setup_two_referral_set():
    context = settings.get_context()
    # First set the network param to 10 tokens
    global referer_min_stake
    governMod.param_change(context, keyChange="referralProgram.minStakedVegaTokens", valChange=referer_min_stake)

    stakeholder_count = 2
    referrer = f"referrer_{utils.stringRand(10)}"
    # Then create the list of stakeholders for the test based on the min tokens required for creating a referral set
    stake_holder_profiles = [(referrer, stakeholder_count, referer_min_stake)]
    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles, asset_to_deposit="teams_asset")
    context[referrer] = [x[0] for x in context[referrer]]

    referral_set_list = []
    for i in range(stakeholder_count):
        # New referrer
        # Should be able to create a referral code
        referral_set = teamsMod.ReferralSet(referer=context[referrer][i])
        referral_set.create_referral_code()
        referral_set_list.append(referral_set)

    return referral_set_list


@pytest.fixture(scope="module")
def referral_program_benefit_tiers_two():
    return [
        {
            "minimum_running_notional_taker_volume": "11000",
            "minimum_epochs": "1",
            "referral_reward_factor": "0.001",
            "referral_discount_factor": "0.002",
        },
        {
            "minimum_running_notional_taker_volume": "22000",
            "minimum_epochs": "5",
            "referral_reward_factor": "0.002",
            "referral_discount_factor": "0.003",
        },
    ]


@pytest.fixture(scope="module")
def referral_program_staking_tiers_two():
    return [
        {
            "minimum_staked_tokens": "100",
            "referral_reward_multiplier": "1",
        },
        {
            "minimum_staked_tokens": "1000",
            "referral_reward_multiplier": "2",
        },
    ]


@pytest.fixture(scope="module")
def referral_program_benefit_tiers_two_assertion():
    return [
        {
            "minimumRunningNotionalTakerVolume": "11000",
            "minimumEpochs": "1",
            "referralRewardFactor": "0.001",
            "referralDiscountFactor": "0.002",
        },
        {
            "minimumRunningNotionalTakerVolume": "22000",
            "minimumEpochs": "5",
            "referralRewardFactor": "0.002",
            "referralDiscountFactor": "0.003",
        },
    ]


@pytest.fixture()
def referral_program(proposer):
    # update net params
    batch = utils.BatchProposals()
    batch.add_np("referralProgram.maxReferralTiers", "3", state="Enacted", proposal_exception_expected=False)
    batch.add_np("referralProgram.maxReferralRewardFactor", "0.005", state="Enacted", proposal_exception_expected=False)
    batch.add_np(
        "referralProgram.maxReferralDiscountFactor", "0.006", state="Enacted", proposal_exception_expected=False
    )
    batch.create_proposers(3)
    batch.submit()

    # create a program with default values
    referral_program_proposal = governMod.CreateReferralProgram()
    referral_program_proposal.propose(proposer)

    referral_program_details = teamsMod.get_current_referral_program()
    assert len(referral_program_details) == 1, f"no referral programs {referral_program_details}"
    program_end = int(referral_program_details["currentReferralProgram"]["endOfProgramTimestamp"])
    logging.info(f"program details - {referral_program_details}")

    assert program_end > time.time(), f"program ended too soon {program_end=}, actual {time.time()}"

    return referral_program_proposal


def test_create_new_update_referral_program(context, proposer):
    update_referral_program = governMod.CreateReferralProgram()
    update_referral_program.propose(proposer)
    teamsMod.assert_current_referral_program_details(update_referral_program=update_referral_program)


def test_update_referral_program_proposal_rejections(context, proposer):
    """
    If an UpdateReferralProgram proposal does not fulfil one or more of the following conditions,
    the proposal should be STATUS_REJECTED:
        the end_of_program_timestamp must be less than or equal to the proposals enactment_time (0083-RFPR-001).
        the number of tiers in benefit_tiers must be less than or equal to the network parameter referralProgram.maxReferralTiers (0083-RFPR-002).
        all minimum_epochs_in_team values must be an integer strictly greater than 0 (0083-RFPR-003).
        all referral_reward_factor values must be greater than or equal to 0 and less than or equal to the network parameter referralProgram.maxReferralRewardFactor (0083-RFPR-004).
        all referral_discount_factor values must be greater than or equal to 0 and be less than or equal to the network parameter referralProgram.maxReferralDiscountFactor (0083-RFPR-005).
        the window_length must be an integer strictly greater than zero (0083-RFPR-006).
    """
    # Set the program_end_time_offset to be less than the enactment_time_offset and the proposal should fail
    update_referral_program = governMod.CreateReferralProgram()
    update_referral_program.program_end_time_offset = -10
    update_referral_program.propose(proposer, wallet_exception_expected=True)
    expected_error_message = "proposal_submission.terms.change.update_referral_program.changes.end_of_program_timestamp (must be greater than proposal_submission.terms.enactment_timestamp)"
    assert expected_error_message in update_referral_program.wallet_exception

    # Set the program_end_time_offset to be equal to the enactment_time_offset and the proposal should pass
    update_referral_program = governMod.CreateReferralProgram(
        closeTimeOffSec=6, enactTimeOffSec=7, program_end_time_offset=7
    )
    update_referral_program.propose(proposer)
    teamsMod.assert_current_referral_program_details(update_referral_program=update_referral_program)

    # Benefir Tiers
    # Send in benefit tiers in the proposal where the number of benefit tiers is equal to the network param referralProgram.maxReferralTiers
    # The proposal should pass
    max_referral_tiers = int(networkMod.return_network_param("referralProgram.maxReferralTiers"))
    sample_benefit_tier = {
        "minimum_running_notional_taker_volume": "10000",
        "minimum_epochs": "1",
        "referral_reward_factor": "0.001",
        "referral_discount_factor": "0.002",
    }

    benefit_tiers = []
    for i in range(max_referral_tiers):
        benefit_tiers.append(sample_benefit_tier)

    logging.info(f"Len of benefit tiers is {len(benefit_tiers)}")

    update_referral_program = governMod.CreateReferralProgram(benefit_tiers=benefit_tiers)
    update_referral_program.propose(proposer)
    teamsMod.assert_current_referral_program_details(update_referral_program=update_referral_program)

    # Send in benefit tiers in the proposal where the number of benefit tiers is greather than the network param referralProgram.maxReferralTiers
    # Proposal should fail
    benefit_tiers.append(sample_benefit_tier)
    update_referral_program = governMod.CreateReferralProgram(benefit_tiers=benefit_tiers)
    update_referral_program.propose(proposer, state="Rejected", proposal_exception_expected=True)
    expected_error_message = f'the number of benefit tiers in the proposal is higher than the maximum allowed by the network parameter "referralProgram.maxReferralTiers": maximum is {max_referral_tiers}, but got {len(benefit_tiers)}'
    assert update_referral_program.error_details == expected_error_message

    # Staking Tiers
    # Send in staking tiers in the proposal where the number of staking tiers is equal to the network param referralProgram.maxReferralTiers
    # The proposal should pass
    sample_staking_tier = {
        "minimum_staked_tokens": "100",
        "referral_reward_multiplier": "1",
    }

    staking_tiers = []
    for i in range(max_referral_tiers):
        staking_tiers.append(sample_staking_tier)

    logging.info(f"Len of staking tiers is {len(staking_tiers)}")

    update_referral_program = governMod.CreateReferralProgram(staking_tiers=staking_tiers)
    update_referral_program.propose(proposer)
    teamsMod.assert_current_referral_program_details(update_referral_program=update_referral_program)

    # Send in staking tiers in the proposal where the number of staking tiers is greather than the network param referralProgram.maxReferralTiers
    # Proposal should fail
    staking_tiers.append(sample_staking_tier)
    update_referral_program = governMod.CreateReferralProgram(staking_tiers=staking_tiers)
    update_referral_program.propose(proposer, state="Rejected", proposal_exception_expected=True)
    expected_error_message = f'the number of staking tiers in the proposal is higher than the maximum allowed by the network parameter "referralProgram.maxReferralTiers": maximum is {max_referral_tiers}, but got {len(benefit_tiers)}'
    assert update_referral_program.error_details == expected_error_message

    # Send in a value of 0 for minimum_epochs and the proposal should fail
    benefit_tiers = copy.deepcopy(settings.referral_program_default_benefit_tiers)
    benefit_tiers[0]["minimum_epochs"] = str(0)
    update_referral_program = governMod.CreateReferralProgram(benefit_tiers=benefit_tiers)
    update_referral_program.propose(proposer, wallet_exception_expected=True)
    expected_error_message = f"proposal_submission.terms.change.update_referral_program.changes.benefit_tiers.0.minimum_epochs (must be positive)"
    assert expected_error_message in update_referral_program.wallet_exception

    # Send in a value of -1 for referral_reward_factor and the proposal should fail
    benefit_tiers = copy.deepcopy(settings.referral_program_default_benefit_tiers)
    benefit_tiers[0]["referral_reward_factor"] = str(-1)
    update_referral_program = governMod.CreateReferralProgram(benefit_tiers=benefit_tiers)
    update_referral_program.propose(proposer, wallet_exception_expected=True)
    expected_error_message = f"proposal_submission.terms.change.update_referral_program.changes.benefit_tiers.0.referral_reward_factor (must be positive or zero)"
    assert expected_error_message in update_referral_program.wallet_exception

    # Send in a value of 0 for referral_reward_factor and the proposal should pass
    benefit_tiers = copy.deepcopy(settings.referral_program_default_benefit_tiers)
    benefit_tiers[0]["referral_reward_factor"] = str(0)
    update_referral_program = governMod.CreateReferralProgram(benefit_tiers=benefit_tiers)
    update_referral_program.propose(proposer)
    teamsMod.assert_current_referral_program_details(update_referral_program=update_referral_program)

    # Send in a value for referral_reward_factor greather than network param referralProgram.maxReferralRewardFactor and the proposal should fail
    benefit_tiers = copy.deepcopy(settings.referral_program_default_benefit_tiers)
    max_reward_factor = int(networkMod.return_network_param("referralProgram.maxReferralRewardFactor"))
    benefit_tiers[0]["referral_reward_factor"] = str(float(max_reward_factor + 1.5))
    update_referral_program = governMod.CreateReferralProgram(benefit_tiers=benefit_tiers)
    update_referral_program.propose(proposer, state="Rejected", proposal_exception_expected=True)
    expected_error_message = f'tier 1 defines a referral reward factor higher than the maximum allowed by the network parameter "referralProgram.maxReferralRewardFactor": maximum is {max_reward_factor}, but got {str(float(max_reward_factor + 1.5))}'
    assert update_referral_program.error_details == expected_error_message

    # Send in a value of -1 for referral_discount_factor and the proposal should fail
    benefit_tiers = copy.deepcopy(settings.referral_program_default_benefit_tiers)
    benefit_tiers[0]["referral_discount_factor"] = str(-1)
    update_referral_program = governMod.CreateReferralProgram(benefit_tiers=benefit_tiers)
    update_referral_program.propose(proposer, wallet_exception_expected=True)
    expected_error_message = f"proposal_submission.terms.change.update_referral_program.changes.benefit_tiers.0.referral_discount_factor (must be positive or zero)"
    assert expected_error_message in update_referral_program.wallet_exception

    # Send in a value of 0 for referral_discount_factor and the proposal should fail
    benefit_tiers = copy.deepcopy(settings.referral_program_default_benefit_tiers)
    benefit_tiers[0]["referral_discount_factor"] = str(0)
    update_referral_program = governMod.CreateReferralProgram(benefit_tiers=benefit_tiers)
    update_referral_program.propose(proposer)
    teamsMod.assert_current_referral_program_details(update_referral_program=update_referral_program)

    # Send in a value for referral_discount_factor greather than network param referralProgram.maxReferralDiscountFactor and the proposal should fail
    benefit_tiers = copy.deepcopy(settings.referral_program_default_benefit_tiers)
    max_discount_factor = int(networkMod.return_network_param("referralProgram.maxReferralDiscountFactor"))
    benefit_tiers[0]["referral_discount_factor"] = str(float(max_discount_factor + 1.7))
    update_referral_program = governMod.CreateReferralProgram(benefit_tiers=benefit_tiers)
    update_referral_program.propose(proposer, state="Rejected", proposal_exception_expected=True)
    expected_error_message = f'tier 1 defines a referral discount factor higher than the maximum allowed by the network parameter "referralProgram.maxReferralDiscountFactor": maximum is {max_discount_factor}, but got {str(float(max_discount_factor + 1.7))}'
    assert update_referral_program.error_details == expected_error_message

    # Send in a value of -1 for program_window_length and the proposal should fail
    update_referral_program = governMod.CreateReferralProgram()
    update_referral_program.program_window_length = -1
    with pytest.raises(ValueError, match="Value out of range: -1"):
        update_referral_program.propose(proposer, proposal_exception_expected=True)


def test_referral_program_start_and_end(proposer):
    """
    A referral program should be started the first epoch change after the enactment_datetime is reached (0083-RFPR-007).
    A referral program should be closed the first epoch change after the end_of_program_timestamp is reached (0083-RFPR-008).
    """
    # First create a referral program and let it be active
    update_referral_program = governMod.CreateReferralProgram()
    update_referral_program.propose(proposer)

    # Reset the epoch to 5 seconds
    utils.reset_epoch(settings.context, epoch_len="5s")
    # Retrieve and store the epoch length for calculations
    epoch_len = int(networkMod.return_network_param("validators.epoch.length")[:-1])

    # Wait for a fresh epoch to begin the test
    utils.pause_until_new_epoch()
    # Update the referral program so that the referral program ends 1 epoch len and 1 secs after that
    close_time_offset = epoch_len + 1
    enact_time_offset = epoch_len + 2
    program_end_time_offset = enact_time_offset + epoch_len + 2
    update_referral_program = governMod.CreateReferralProgram(
        closeTimeOffSec=close_time_offset,
        enactTimeOffSec=enact_time_offset,
        program_end_time_offset=program_end_time_offset,
    )
    update_referral_program.propose(proposer)

    # Need to get 3 events
    # First get the proposal enactment event and retrieve the epoch number
    proposal_enact_event = utils.scan_events(
        settings.busEventTypeDict.get("Proposal")["Name"],
        state="STATE_ENACTED",
        prop=update_referral_program.id,
        ref=update_referral_program.ref,
    )
    assert len(proposal_enact_event) == 1
    proposal_enact_epoch = utils.get_epoch_for_event(proposal_enact_event[0])

    # Then get the referral program updated event and retrieve the epoch number
    referral_program_updated_event = utils.scan_events(
        settings.busEventTypeDict.get("ReferralProgramUpdated")["Name"],
        prop=update_referral_program.id,
    )
    assert len(referral_program_updated_event) == 1
    referral_program_updated_epoch = utils.get_epoch_for_event(referral_program_updated_event[0])

    # Check and ensure that the referral program is started in the epoch after the proposal enactment event
    assert (
        referral_program_updated_epoch == proposal_enact_epoch + 1
    ), f"Proposal enact epoch {proposal_enact_epoch} vs referral program update epoch {referral_program_updated_epoch}"

    # Wait for the referral program to end
    teamsMod.wait_for_current_referral_program_to_end(
        update_referral_program=update_referral_program, max_wait=program_end_time_offset + 5
    )

    referral_program_ended_event = utils.scan_events(
        settings.busEventTypeDict.get("ReferralProgramEnded")["Name"],
        prop=update_referral_program.id,
    )
    assert len(referral_program_ended_event) == 1
    referral_program_ended_epoch = utils.get_epoch_for_event(referral_program_ended_event[0])

    # Check and ensure that the referral program is ended in the epoch after the referral program update epoch
    assert referral_program_ended_epoch == referral_program_updated_epoch + 1


@pytest.mark.full
@pytest.mark.teams
def test_referral_program_updates(context, proposer):
    """
    If a referral program is already active and a proposal enactment_datetime is reached, the referral program is updated at the next epoch change.
        1. Propose program A with enactment_timestamp 1st Jan and end_of_program_timestamp 31st Dec (0083-RFPR-009).
        2. Proposal for program A accepted and begins first epoch after 1st Jan (0083-RFPR-010).
        3. Propose program B with enactment_timestamp 1st June and end_of_program_timestamp 31st Aug (0083-RFPR-011).
        4. Proposal for program B accepted and overrides program A the first epoch after 1st June (0083-RFPR-012).
        5. Program is closed first epoch after 31st Aug, there should be no active proposals (0083-RFPR-013).
    """
    # First check and make sure there aren't any active referral programs
    teamsMod.check_and_close_existing_referral_program(proposer=proposer)

    # Then create a new referral program and let it be active
    new_referral_program = governMod.CreateReferralProgram()
    new_referral_program.propose(proposer)

    new_referral_program_enactment_epoch = teamsMod.get_referral_program_enactment_epoch(
        referral_program_id=new_referral_program.id, referral_program_ref=new_referral_program.ref
    )

    # Check and make sure the referral program has started and is on going
    referral_program_started_epoch = teamsMod.get_epoch_for_referral_program_event(
        referral_program_id=new_referral_program.id
    )

    assert referral_program_started_epoch == new_referral_program_enactment_epoch + 1

    # Check and make sure that the referral program is active
    is_new_referral_program_active = teamsMod.check_if_referral_program_is_active(
        referral_program_id=new_referral_program.id
    )
    assert is_new_referral_program_active, f"Referral program {new_referral_program.id} is not active"

    # Now that a referral program is active
    # Create another referral program to update current one
    benefit_tiers = copy.deepcopy(settings.referral_program_default_benefit_tiers)
    staking_tiers = copy.deepcopy(settings.referral_program_default_staking_tiers)

    # Make some changes to the default to benefit and staking tiers
    benefit_tiers[0]["minimum_running_notional_taker_volume"] = "15000"
    benefit_tiers[1]["minimum_epochs"] = "6"
    benefit_tiers[2]["referral_reward_factor"] = "0.004"

    staking_tiers[0]["minimum_staked_tokens"] = "101"
    staking_tiers[1]["referral_reward_multiplier"] = "1.5"

    # Reset the epoch to 5s
    utils.reset_epoch(settings.context, epoch_len="5s")
    # Retrieve and store the epoch length for calculations
    epoch_len = int(networkMod.return_network_param("validators.epoch.length")[:-1])

    # Wait for a new epoch for the referral program start and end epochs to be predictable
    utils.pause_until_new_epoch()

    # Update the referral program so that the referral program ends in the epoch after the enactment epoch
    close_time_offset = epoch_len + 1
    enact_time_offset = epoch_len + 2
    program_end_time_offset = enact_time_offset + epoch_len + 2

    # Now update the referral program with the above values
    update_referral_program = governMod.CreateReferralProgram(
        benefit_tiers=benefit_tiers,
        staking_tiers=staking_tiers,
        closeTimeOffSec=close_time_offset,
        enactTimeOffSec=enact_time_offset,
        program_end_time_offset=program_end_time_offset,
    )
    update_referral_program.propose(proposer)

    # Make sure the updated referral program is active
    teamsMod.wait_for_referral_program_status_update()

    # Now that the updated referral program is active , assert and make sure the benefit and staking tiers are updated
    teamsMod.assert_current_referral_program_details(update_referral_program=update_referral_program)

    # Retrieve and store the referral program enacted event
    update_referral_program_enactment_epoch = teamsMod.get_referral_program_enactment_epoch(
        referral_program_id=update_referral_program.id, referral_program_ref=update_referral_program.ref
    )

    # Ensure there is an event for the Referral Program Update
    updated_referral_program_updated_epoch = teamsMod.get_epoch_for_referral_program_event(
        event_type="ReferralProgramUpdated", referral_program_id=update_referral_program.id
    )

    assert updated_referral_program_updated_epoch == update_referral_program_enactment_epoch + 1
    # Make sure the updated referral program is ended
    teamsMod.wait_for_referral_program_status_update(expected_status="Ended")

    # Retrieve and store the updated referral program end epoch
    updated_referral_program_ended_epoch = teamsMod.get_epoch_for_referral_program_event(
        event_type="ReferralProgramEnded", referral_program_id=update_referral_program.id
    )

    assert updated_referral_program_ended_epoch == updated_referral_program_updated_epoch + 1

    # Then make sure there isn't any active referral programs in play
    is_updated_referral_program_active = teamsMod.check_if_referral_program_is_active(
        referral_program_id=update_referral_program.id
    )

    assert not is_updated_referral_program_active, f"Expect no referral program to be active"


@pytest.mark.full
@pytest.mark.teams
def test_create_referral_set_without_team(context):
    """
    If a party is not currently a referrer, the party can create a referral set, by submitting a signed
    CreateReferralSet transaction (0083-RFPR-014).
    If one or more of the following conditions are not met, any CreateReferralCode transaction should be rejected.
        party must not currently be a referrer.CreateReferralSet (0083-RFPR-015).
        party must not currently be a referee (0083-RFPR-016).
        party must be staking at least referralProgram.minStakedVegaTokens tokens (0083-RFPR-017).
    """
    # First set the network param to 10 tokens
    referer_min_stake = 10000000000000000000
    governMod.param_change(
        context,
        keyChange="referralProgram.minStakedVegaTokens",
        valChange=referer_min_stake,
    )

    # Then create the list of stakeholders for the test based on the min tokens required for creating a referral set
    stake_holder_profiles = [
        ("threshold_referer", 1, referer_min_stake),
        ("less_stake_referer", 1, referer_min_stake - (1 * (10**18))),
        ("threshold_referee", 1, referer_min_stake),
    ]

    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles, asset_to_deposit="teams_asset")
    context["threshold_referer"] = [x[0] for x in context["threshold_referer"]]
    context["less_stake_referer"] = [x[0] for x in context["less_stake_referer"]]
    context["threshold_referee"] = [x[0] for x in context["threshold_referee"]]

    # Then create a set of referees - these are normal traders
    referees = marketsTrading.traders(
        context, count=2, trader_type="referee", deposit=True, asset_to_deposit="teams_asset"
    )

    # Once the referees are created , their balances are checked against snapshots of account balances taken
    # at a frequency determined by the network parameter spam.protection.balanceSnapshotFrequency
    # So wait for that period of time for the balance snapshot to be taken
    teamsMod.wait_for_referral_balance_snapshot()

    #  New referrer and referee
    # Should be able to create a referral code and the referee should be able to apply the created referral code
    referral_set = teamsMod.ReferralSet(referer=context["threshold_referer"][0], referee=referees[0])
    referral_set.create_referral_code()

    # Apply the referral code for a new referee
    referral_set.apply_referral_code()

    # Apply the referral code for a new referee with enough stake to be a referer
    referral_set.referee = context["threshold_referee"][0]
    referral_set.apply_referral_code()

    # Existing referer should not be able to create a new referral code
    referral_set.referer = context["threshold_referer"][0]
    referral_set.expected_error_message = "is already a referrer"
    referral_set.create_referral_code()

    # Existing referee should not be able to create a new referral code
    referral_set.referer = context["threshold_referee"][0]
    referral_set.expected_error_message = "has already been referred"
    referral_set.create_referral_code()

    # Min staking requirements for creating a new referral code - referralProgram.minStakedVegaTokens
    # A party with stake less than network param referralProgram.minStakedVegaTokens can not create a referral code
    referral_set.referer = context["less_stake_referer"][0]
    referral_set.expected_error_message = f"the network blocked the transaction through the spam protection: party has insufficient associated governance tokens in their staking account to submit createReferralSet request"
    referral_set.create_referral_code()


@pytest.mark.full
@pytest.mark.teams
def test_update_referral_set(context):
    """
    If a party is currently the referrer of a referral set from which a team has not yet been created, the party can create a
        team by submitting a signed UpdateReferralSet transaction and setting is_team=True (0083-RFPR-022).
    If a party is currently the referrer of a referral set from which a team has already been created, the party can update a
        team by submitting a signed UpdateReferralSet transaction specifying the fields they want to update (0083-RFPR-023).
    If a party submits an UpdateReferralSet transaction for a referral set they are not the referrer off, the transaction
        should be rejected (0083-RFPR-024).
    """
    # First set the network param to 10 tokens
    referer_min_stake = 10000000000000000000
    governMod.param_change(
        context,
        keyChange="referralProgram.minStakedVegaTokens",
        valChange=referer_min_stake,
    )

    # Then create the list of stakeholders for the test based on the min tokens required for creating a referral set
    stake_holder_profiles = [("referer", 1, referer_min_stake)]
    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles, asset_to_deposit="teams_asset")
    context["referer"] = [x[0] for x in context["referer"]]

    # Then create a set of referees - these are normal traders
    referees = marketsTrading.traders(context, count=1, trader_type="referee", deposit=False)

    # New referrer and referee
    # Should be able to create a referral code and the referee should be able to apply the created referral code
    referral_set = teamsMod.ReferralSet(referer=context["referer"][0], referee=referees[0])
    referral_set.create_referral_code()

    # Create team by submitting UpdateReferralSet
    referral_set.team_name = "created team"
    referral_set.team_url = "http://created-team.io"
    referral_set.team_avatar_url = "http://created-team.io/avatar.png"
    referral_set.is_team = True
    referral_set.update_team(expect_event="TeamCreated")

    # Update team by submitting UpdateReferralSet
    referral_set.team_name = "updated team"
    referral_set.team_url = "http://updated-team.io"
    referral_set.team_avatar_url = "http://updated-team.io/avatar.png"
    referral_set.update_team()

    # A non referer who tries to update is rejected
    referral_set.referer = referees[0]
    referral_set.expected_error_message = "only the referrer can update the team properties"
    referral_set.update_team()


@pytest.mark.full
@pytest.mark.teams
def test_referee_submit_signed_referral_code_with_open_team(setup_referral_set_with_team, referees_with_deposit):
    """
    0083-RFPR-025
    If a party is not currently a referee, if they submit a signed ApplyReferralCode transaction then:
        1 the party will be added to the associated referral set.
        2 the party will be added to the associated team (if one exists and the team is not closed).
    This test is for first and second part (open team only)
    """
    referral_set: teamsMod.ReferralSet = setup_referral_set_with_team

    # Then create a referee
    referral_set.referee = referees_with_deposit[0]

    # referee will not exist yet
    referee_does_not_exist = referral_set.get_referees_by_referrer()
    assert "edges" not in referee_does_not_exist, f"referee not expected, {referee_does_not_exist=}"
    # referee not in team yet
    team_by_referree_does_not_exist = referral_set.get_team_by_referee()
    assert (
        "edges" not in team_by_referree_does_not_exist
    ), f"Referee in a team not expected, {team_by_referree_does_not_exist=}"

    # referee applies referral code
    epoch = networkMod.getEpochData().epoch.seq
    referral_set.apply_referral_code()

    # referee is now part of the referral set
    expected_referees_party_id = [settings.context["pubkeys"][referral_set.referee]]
    all_referee_by_referrer = referral_set.check_referee_by_referrer(expected_referees_party_id)
    joined_epoch = int(all_referee_by_referrer["edges"][0]["node"]["atEpoch"])
    assert joined_epoch >= int(epoch), f"referee not added in this test - {all_referee_by_referrer=}"

    # referee added to the referrer's team
    check_referee_in_team(referral_set)


@pytest.mark.full
@pytest.mark.teams
def test_referee_submit_signed_referral_code_with_closed_team(setup_referral_set_with_team, referees_with_deposit):
    """
    0083-RFPR-025
    If a party is not currently a referee, if they submit a signed ApplyReferralCode transaction then:
        1 the party will be added to the associated referral set.
        2 the party will be added to the associated team (if one exists and the team is not closed).
    This test is for second part closed team only

    0083-RFPR-030
    An ApplyReferralCode transaction should be rejected if the id in the ApplyReferralCode transaction
    is for a referral set which is designated as a team and has set the team to be closed.
    """
    referral_set: teamsMod.ReferralSet = setup_referral_set_with_team

    team_by_referrer = referral_set.get_team_by_referrer()
    team_id = team_by_referrer["edges"][0]["node"]["teamId"]

    # close the team
    referral_set.team_is_closed = True
    referral_set.update_team()

    # Then create a referee
    referral_set.referee = referees_with_deposit[0]
    referral_set.expected_error_message = '"couldn\'t join team: team ID \\"%s\\" is closed"' % team_id
    referral_set.apply_referral_code()


@pytest.mark.full
@pytest.mark.teams
def test_reject_referral_code_for_party_referrer(context, setup_referral_set):
    """
    0083-RFPR-029
    An ApplyReferralCode transaction should be rejected if the party is a referrer
    """
    referral_set: teamsMod.ReferralSet = setup_referral_set
    referral_set.create_referral_code()

    # set referrer as the referee
    referral_set.referee = referral_set.referer

    referrer_partyId = context["pubkeys"][referral_set.referer]
    referral_set.expected_error_message = (
        'could not apply the referral code: party \\"%s\\" is already a referrer' % referrer_partyId
    )
    referral_set.apply_referral_code()

    tx_failed = utils.find_failed_transaction_by_hash(referral_set.wallet_response["txHash"].lower())
    assert referral_set.expected_error_message in tx_failed


@pytest.mark.full
@pytest.mark.teams
@pytest.mark.parametrize(
    "referrer_has_min_stake",
    [
        True,
    ],
)
def test_referee_in_referral_set_apply_referral_code(
    referrer_has_min_stake,
    setup_two_referral_set,
    setup_referral_set_with_team,
    referees_with_deposit,
):
    """
    0083-RFPR-026
    If a party is currently a referee (and the referrer is meeting the staking requirement),
    if they submit a signed ApplyReferralCode transaction then:
       1 the party will not be added to the associated referral set.
       2 the party will be added to the associated team (if one exists and the team is not closed).
    """
    global referer_min_stake
    referee1 = referees_with_deposit[0]

    # create 3 referral set objects with same referee
    # but dont apply referral code just yet
    referral_set1: teamsMod.ReferralSet = setup_two_referral_set[0]
    referral_set1.referee = referee1
    referral_set1_has_min_stake = referrer_has_min_stake

    referral_set2: teamsMod.ReferralSet = setup_two_referral_set[1]
    referral_set2.referee = referee1

    referral_set_with_team: teamsMod.ReferralSet = setup_referral_set_with_team
    referral_set_with_team.referee = referee1

    # referee1 applies code for referral_set1
    referral_set1.apply_referral_code()
    referral_set1_details = referral_set1.get_referral_set_by_referee()
    assert referral_set1_details["edges"][0]["node"]["id"] == referral_set1.referral_set_id

    # referee1 tries to apply referral code for referral_set2
    # should we expect an error from transaction result / wallet?
    referral_set2.apply_referral_code()
    failed_tx = utils.find_failed_transaction_by_hash(referral_set1.wallet_response["txHash"])

    referral_set2_details = referral_set2.get_referral_set_by_referee()
    assert (
        len(referral_set2_details["edges"]) == 1
    ), f"there should be only one referral set for a referee {referral_set2_details}"

    if referral_set1_has_min_stake:
        # referee has not moved to referral_set2
        assert referral_set2_details["edges"][0]["node"]["id"] == referral_set1.referral_set_id
        # should this show failed txn?
        logging.info(f"Failed tx is - {failed_tx}")
        # comment this assert until vega ticket is resolved
        # https://github.com/vegaprotocol/vega/issues/9523
        # assert len(failed_tx) > 0
    else:
        assert referral_set2_details["edges"][0]["node"]["id"] == referral_set2.referral_set_id

    # Create team
    # check team created
    team_by_referrer = referral_set_with_team.get_team_by_referrer()
    assert len(team_by_referrer["edges"]) == 1
    team_id = team_by_referrer["edges"][0]["node"]["teamId"]

    # referee1 should still be part of the team but not the new referral set
    referral_set_with_team.apply_referral_code()
    referee1_partyId = settings.context["pubkeys"][referee1]
    referees_in_team = teamsMod.ReferralSet.get_referees_in_team(team_id)
    assert len(referees_in_team["edges"]) == 1, f"only added one referee {referee1} - {referees_in_team}"
    assert (
        referee1_partyId == referees_in_team["edges"][0]["node"]["referee"]
    ), f"not the referee we should expect - {referee1} for this team {referees_in_team}"

    # add referee2 to referral_set1
    referee2 = referees_with_deposit[1]
    referral_set1.referee = referee2
    referral_set1.apply_referral_code()

    # update referral_set_with_team set team to closed
    referral_set_with_team.team_is_closed = True
    referral_set_with_team.update_team()

    # referee2 apply referral code to referral_set_with_team
    referral_set_with_team.referee = referee2
    referral_set_with_team.expected_error_message = '"couldn\'t join team: team ID \\"%s\\" is closed"' % team_id
    referral_set_with_team.apply_referral_code()


def create_team(referral_set, event="TeamCreated"):
    team_name = f"team_{utils.stringRand(10)}"
    referral_set.team_name = team_name
    referral_set.team_url = "http://new-team.io"
    referral_set.team_avatar_url = "http://created-new.io/avatar.png"
    referral_set.is_team = True
    referral_set.update_team(event)

    # check team created
    team_by_referrer = referral_set.get_team_by_referrer()
    assert len(team_by_referrer["edges"]) == 1
    team_id = team_by_referrer["edges"][0]["node"]["teamId"]
    return team_id


def check_referee_in_team(referral_set: teamsMod.ReferralSet):
    team_by_referree = referral_set.get_team_by_referee()
    assert len(team_by_referree["edges"]) == 1
    referrer_party_id = settings.context["pubkeys"][referral_set.referer]
    assert (
        referrer_party_id == team_by_referree["edges"][0]["node"]["referrer"]
    ), f"referee added to wrong referrer team {team_by_referree=}"
    assert (
        referral_set.team_name == team_by_referree["edges"][0]["node"]["name"]
    ), f"referee added to wrong team {team_by_referree=}"


@pytest.mark.full
@pytest.mark.teams
@pytest.mark.parametrize(
    "net_param, param_value, error_details",
    [
        (
            "referralProgram.maxReferralTiers",
            2,
            'the number of benefit tiers in the proposal is higher than the maximum allowed by the network parameter "referralProgram.maxReferralTiers": maximum is 2, but got 3',
        ),
        (
            "referralProgram.maxReferralRewardFactor",
            0.002,
            'tier 3 defines a referral reward factor higher than the maximum allowed by the network parameter "referralProgram.maxReferralRewardFactor": maximum is 0.002, but got 0.003',
        ),
        (
            "referralProgram.maxReferralDiscountFactor",
            0.003,
            'tier 3 defines a referral discount factor higher than the maximum allowed by the network parameter "referralProgram.maxReferralDiscountFactor": maximum is 0.003, but got 0.004',
        ),
    ],
)
def test_update_netparam_with_active_program(
    proposer,
    referral_program,
    net_param,
    param_value,
    error_details,
    referral_program_benefit_tiers_two,
    referral_program_benefit_tiers_two_assertion,
    referral_program_staking_tiers_two,
):
    """
    Updating any of the following network parameters whilst there is an active referral program will not modify or cancel the active program in any way.
    The updated parameters will however be used to validate future referral program proposals.
        - referralProgram.maxReferralTiers (0083-RFPR-041)
        - referralProgram.maxReferralRewardFactor (0083-RFPR-042)
        - referralProgram.maxReferralDiscountFactor (0083-RFPR-043)
    """
    # update  net param
    governMod.param_change(settings.context, net_param, param_value)

    # check existing program is still active
    referral_program_details = teamsMod.get_current_referral_program(referral_program.id)
    assert len(referral_program_details) == 1, f"no referral programs {referral_program_details}"
    assert (
        referral_program_details["currentReferralProgram"]["benefitTiers"]
        == settings.referral_program_default_benefit_tiers_assertion
    )

    # propose new program proposal with value above net param boundary is rejected
    benefits_tier_proposal_reject = governMod.CreateReferralProgram(
        benefit_tiers=settings.referral_program_default_benefit_tiers
    )
    benefits_tier_proposal_reject.propose(proposer, proposal_exception_expected=True)

    assert (
        error_details == benefits_tier_proposal_reject.error_details
    ), f"actual proposal response is {benefits_tier_proposal_reject.error_details}"
    assert benefits_tier_proposal_reject.rejection_reason == "PROPOSAL_ERROR_INVALID_REFERRAL_PROGRAM"

    if net_param == "referralProgram.maxReferralTiers":
        logging.info("Check staking tier")
        staking_error_details = 'the number of staking tiers in the proposal is higher than the maximum allowed by the network parameter "referralProgram.maxReferralTiers": maximum is 2, but got 3'
        # propose new program proposal with value above net param boundary is rejected
        # expect default staking tier to be 3 tier
        staking_tier_proposal_reject = governMod.CreateReferralProgram(benefit_tiers=referral_program_benefit_tiers_two)
        staking_tier_proposal_reject.propose(proposer, proposal_exception_expected=True)

        assert (
            staking_error_details == staking_tier_proposal_reject.error_details
        ), f"actual proposal response is {staking_tier_proposal_reject.error_details}"
        assert staking_tier_proposal_reject.rejection_reason == "PROPOSAL_ERROR_INVALID_REFERRAL_PROGRAM"

    # check existing program is still active
    referral_program_details = teamsMod.get_current_referral_program()
    assert len(referral_program_details) == 1, f"no referral programs {referral_program_details}"
    assert (
        referral_program_details["currentReferralProgram"]["benefitTiers"]
        == settings.referral_program_default_benefit_tiers_assertion
    )

    # check new program proposal with values in range of net param is enacted
    benefits_tier_proposal_success = governMod.CreateReferralProgram(
        benefit_tiers=referral_program_benefit_tiers_two, staking_tiers=referral_program_staking_tiers_two
    )
    benefits_tier_proposal_success.propose(proposer)
    enactment_time = benefits_tier_proposal_success.enactment_time
    # nano seconds to seconds
    wait_time = time.time() - (enactment_time / 1000000000) + 1

    # wait for proposal enact time
    if wait_time > 0:
        time.sleep(wait_time)

    new_referral_program_details = teamsMod.get_current_referral_program(benefits_tier_proposal_success.id)
    assert len(new_referral_program_details) == 1, f"no referral programs {new_referral_program_details}"
    assert (
        new_referral_program_details["currentReferralProgram"]["benefitTiers"]
        == referral_program_benefit_tiers_two_assertion
    )


@pytest.mark.full
@pytest.mark.teams
@pytest.mark.parametrize(
    "name,url,avatar,error_details",
    [
        (
            None,
            "http://new-team1.io",
            "http://new-team1.io/avatar.png",
            "Cannot set vega.commands.v1.CreateReferralSet.Team.name to None",
        ),
        (
            "team2",
            None,
            "http://new-team2.io/avatar.png",
            "Cannot set vega.commands.v1.CreateReferralSet.Team.avatar_url to None",
        ),
        (
            "Team3",
            "http://new-team3.io",
            None,
            "Cannot set vega.commands.v1.CreateReferralSet.Team.team_url to None",
        ),
    ],
)
def test_validate_team_details(setup_referral_set: teamsMod.ReferralSet, name, url, avatar, error_details):
    """
    0083-RFPR-021
    When creating a referral set a party should be able to designate it as a team.
    If they do, team_details and all nested fields are mandatory
    """
    # providing a random suffix will make the test repeatable
    suffix = f"_{utils.stringRand(10)}"
    name = name + suffix if name != None else name
    url = url + suffix if url != None else url
    avatar = avatar + suffix if avatar != None else avatar

    setup_referral_set.is_team = True
    setup_referral_set.team_is_closed = False

    setup_referral_set.team_name = name
    setup_referral_set.team_avatar_url = url
    setup_referral_set.team_url = avatar
    setup_referral_set.expected_error_message = error_details

    with pytest.raises(TypeError, match=error_details):
        setup_referral_set.create_referral_code()


@pytest.mark.full
@pytest.mark.teams
def test_referral_set_referrer_bug(market, teams_traders, setup_referral_set: teamsMod.ReferralSet, proposer):
    """
    If a referrer removes sufficient stake to not meet the required tokens, the referral set should not be eligible for the following referral benefits:
        - the referrer should not be rewarded for any referee taker fees (0083-RFPR-018).
        - all referees should not receive any discount on their taker fees (0083-RFPR-019).


    """
    #
    #  Build notional taker volume
    #

    # need to ensure consecutive epochs for trades
    utils.reset_epoch(settings.context, "20s")

    benefit_tier = [
        {
            "minimum_running_notional_taker_volume": "10",
            "minimum_epochs": "1",
            "referral_reward_factor": "0.001",
            "referral_discount_factor": "0.002",
        },
    ]
    staking_tier = [
        {
            "minimum_staked_tokens": "1",
            "referral_reward_multiplier": "2",
        },
    ]
    referral_program_proposal = governMod.CreateReferralProgram(
        benefit_tiers=benefit_tier, staking_tiers=staking_tier, program_window_length=1
    )
    referral_program_proposal.propose(proposer)

    # create referral set with one referee
    setup_referral_set.create_referral_code()
    setup_referral_set.referee = teams_traders[0]
    setup_referral_set.apply_referral_code()

    # remove referrer stake so that its below min
    partyId = settings.context["pubkeys"][setup_referral_set.referer]
    networkMod.remove_stake_from_bridge(settings.context, partyId, settings.context[setup_referral_set.referer][1])

    utils.pause_until_new_epoch()
    balance = network.StakingBridge().stakingBridgeBalance(settings.context[setup_referral_set.referer][1], partyId)
    assert balance == 0, f"expected 0 balance got {balance} for {settings.context[setup_referral_set.referer][1]}"
    teamsMod.wait_for_referral_balance_snapshot()

    # enter trades referee is the taker
    # to create a benchmark for volume notional
    ordersMod.create_a_trade(market, teams_traders[1], setup_referral_set.referee, 500)
    utils.pause_until_new_epoch()

    # enter trades to check for discount/rewards
    # cross orders referee is the taker
    ord_id3, ord_id4 = ordersMod.create_a_trade(market, teams_traders[1], setup_referral_set.referee, 50)

    # check ledger for no reward payout for referrer in current epoch
    utils.pause_until_new_epoch()
    # check trades api for referee no discount applied
    discount_applied_on_trade(ord_id3, ord_id4, False)

    # check for referrer reward payout
    referrer_reward_payout_search_list = [
        market,
        settings.txferTypeDict["ReferralRewardReceived"]["Name"],
        settings.get_context()["pubkeys"][setup_referral_set.referer],
        settings.accTypeDict["PendingFeeReferralReward"]["Name"],
        settings.accTypeDict["General"]["Name"],
    ]
    referrer_reward_payout = utils.scan_events(
        evts=settings.busEventTypeDict["Txfer"]["Name"], search_list=referrer_reward_payout_search_list
    )

    assert (
        len(referrer_reward_payout) == 0
    ), f"Expecting one previous reward payout for referrer {referrer_reward_payout=}"

    # add stake for referrer
    partyId = settings.context["pubkeys"][setup_referral_set.referer]
    networkMod.set_stake_holder(
        context=settings.context,
        no_tokens=1000,
        pub_wallet=partyId,
        already_scaled=False,
    )

    # clean slate
    utils.pause_until_new_epoch()

    # build notional volume
    # cross orders referee is the taker
    ordersMod.create_a_trade(market, teams_traders[1], setup_referral_set.referee, 200)
    epoch4 = networkMod.getEpochData().epoch.seq

    utils.pause_until_new_epoch()
    # enter trades to check for discount/rewards
    # cross orders referee is the taker
    ord_id5, ord_id6 = ordersMod.create_a_trade(market, teams_traders[1], setup_referral_set.referee, 100)

    epoch5 = networkMod.getEpochData().epoch.seq
    assert epoch5 == epoch4 + 1, "test pre-requisite epochs need to be consecutive"

    # check trades api for referee discount applied
    discount_applied_on_trade(ord_id5, ord_id6)

    # check for referrer reward payout
    referrer_reward_payout_search_list = [
        market,
        settings.txferTypeDict["ReferralRewardReceived"]["Name"],
        settings.get_context()["pubkeys"][setup_referral_set.referer],
        settings.accTypeDict["PendingFeeReferralReward"]["Name"],
        settings.accTypeDict["General"]["Name"],
    ]
    referrer_reward_payout = utils.scan_events(
        evts=settings.busEventTypeDict["Txfer"]["Name"], search_list=referrer_reward_payout_search_list
    )
    assert len(referrer_reward_payout) == 2, f"Expecting two reward payout for referrer {referrer_reward_payout=}"

    payout_epoch_1 = utils.get_epoch_for_event(referrer_reward_payout[0])
    payout_epoch_2 = utils.get_epoch_for_event(referrer_reward_payout[1])

    # did we get a reward in current epoch
    assert epoch5 in [
        payout_epoch_1,
        payout_epoch_2,
    ], f"reward payout not in current epoch {referrer_reward_payout=}"

    #
    #  Prove that restaking, rewards and discounts are applied again
    #

    # add stake for referrer
    partyId = settings.context["pubkeys"][setup_referral_set.referer]
    networkMod.set_stake_holder(
        context=settings.context,
        no_tokens=1000,
        pub_wallet=partyId,
        already_scaled=False,
    )

    # clean slate
    utils.pause_until_new_epoch()

    # build notional volume
    # cross orders referee is the taker
    ordersMod.create_a_trade(market, teams_traders[1], setup_referral_set.referee, 200)
    epoch1 = networkMod.getEpochData().epoch.seq

    utils.pause_until_new_epoch()
    # enter trades to check for discount/rewards
    # cross orders referee is the taker
    ord_id5, ord_id6 = ordersMod.create_a_trade(market, teams_traders[1], setup_referral_set.referee, 100)

    epoch2 = networkMod.getEpochData().epoch.seq
    assert epoch2 == epoch1 + 1, "test pre-requisite epochs need to be consecutive"

    # check trades api for referee discount applied
    discount_applied_on_trade(ord_id5, ord_id6)

    # check for referrer reward payout
    referrer_reward_payout_search_list = [
        market,
        settings.txferTypeDict["ReferralRewardReceived"]["Name"],
        settings.get_context()["pubkeys"][setup_referral_set.referer],
        settings.accTypeDict["PendingFeeReferralReward"]["Name"],
        settings.accTypeDict["General"]["Name"],
    ]
    referrer_reward_payout = utils.scan_events(
        evts=settings.busEventTypeDict["Txfer"]["Name"], search_list=referrer_reward_payout_search_list
    )
    assert len(referrer_reward_payout) == 1, f"Expecting two reward payout for referrer {referrer_reward_payout=}"

    payout_epoch_2 = utils.get_epoch_for_event(referrer_reward_payout[0])

    # did we get a reward in current epoch
    assert epoch2 in payout_epoch_2, f"reward payout not in current epoch {referrer_reward_payout=}"


@pytest.mark.full
@pytest.mark.teams
def test_referral_set_referrer_below_min_stake(
    market, teams_traders, setup_referral_set: teamsMod.ReferralSet, proposer
):
    """
    If a referrer removes sufficient stake to not meet the required tokens, the referral set should not be eligible for the following referral benefits:
        - the referrer should not be rewarded for any referee taker fees (0083-RFPR-018).
        - all referees should not receive any discount on their taker fees (0083-RFPR-019).

    If the referrer of a referral set currently not eligible for benefits re-stakes enough tokens,
    their team will become eligible for benefits from the start of the next epoch (0083-RFPR-020).
    """
    #
    #  Build notional taker volume
    #

    # need to ensure consecutive epochs for trades
    utils.reset_epoch(settings.context, "20s")

    benefit_tier = [
        {
            "minimum_running_notional_taker_volume": "10",
            "minimum_epochs": "1",
            "referral_reward_factor": "0.001",
            "referral_discount_factor": "0.002",
        },
    ]
    staking_tier = [
        {
            "minimum_staked_tokens": "1",
            "referral_reward_multiplier": "2",
        },
    ]
    referral_program_proposal = governMod.CreateReferralProgram(
        benefit_tiers=benefit_tier, staking_tiers=staking_tier, program_window_length=1
    )
    referral_program_proposal.propose(proposer)

    # create referral set with one referee
    setup_referral_set.create_referral_code()
    setup_referral_set.referee = teams_traders[0]
    setup_referral_set.apply_referral_code()
    utils.pause_until_new_epoch()

    # enter trades referee is the taker
    # to create a benchmark for volume notional
    ordersMod.create_a_trade(market, teams_traders[1], setup_referral_set.referee, 500)
    epoch1 = networkMod.getEpochData().epoch.seq

    utils.pause_until_new_epoch()

    #
    # Prove discounts and rewards are applied
    #

    # enter trades to check for discount/rewards
    # cross orders referee is the taker
    ord_id1, ord_id2 = ordersMod.create_a_trade(market, teams_traders[1], setup_referral_set.referee, 400)

    # check trades api for referee discount applied
    discount_applied_on_trade(ord_id1, ord_id2)

    # check for referrer reward payout
    referrer_reward_payout_search_list = [
        market,
        settings.txferTypeDict["ReferralRewardReceived"]["Name"],
        settings.get_context()["pubkeys"][setup_referral_set.referer],
        settings.accTypeDict["PendingFeeReferralReward"]["Name"],
        settings.accTypeDict["General"]["Name"],
    ]
    referrer_reward_payout = utils.scan_events(
        evts=settings.busEventTypeDict["Txfer"]["Name"], search_list=referrer_reward_payout_search_list
    )
    assert len(referrer_reward_payout) == 1, f"Expecting one reward payout for referrer {referrer_reward_payout=}"

    utils.pause_until_new_epoch()

    #
    # Now prove by removing stake, no rewards and discounts are applied
    #

    # remove referrer stake so that its below min
    partyId = settings.context["pubkeys"][setup_referral_set.referer]
    networkMod.remove_stake_from_bridge(settings.context, partyId)
    teamsMod.wait_for_referral_balance_snapshot()

    # enter trades to check for discount/rewards
    # cross orders referee is the taker
    ord_id3, ord_id4 = ordersMod.create_a_trade(market, teams_traders[1], setup_referral_set.referee, 50)

    epoch3 = networkMod.getEpochData().epoch.seq
    assert epoch3 == epoch2 + 1, "test pre-requisite epochs need to be consecutive"

    # check trades api for referee no discount applied
    discount_applied_on_trade(ord_id3, ord_id4, False)

    # check ledger for no reward payout for referrer in current epoch
    curr_epoch1 = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()
    referrer_reward_payout = utils.scan_events(
        evts=settings.busEventTypeDict["Txfer"]["Name"], search_list=referrer_reward_payout_search_list
    )

    assert (
        len(referrer_reward_payout) >= 1
    ), f"Expecting one previous reward payout for referrer {referrer_reward_payout=}"
    for reward_payout in referrer_reward_payout:
        payout_epoch = utils.get_epoch_for_event(reward_payout)
        assert epoch3 >= payout_epoch, f"didnt expect payout in current epoch {referrer_reward_payout=}"

    #
    #  Prove that restaking, rewards and discounts are applied again
    #

    # add stake for referrer
    partyId = settings.context["pubkeys"][setup_referral_set.referer]
    networkMod.set_stake_holder(
        context=settings.context,
        no_tokens=1000,
        pub_wallet=partyId,
        already_scaled=False,
    )

    # clean slate
    utils.pause_until_new_epoch()

    # build notional volume
    # cross orders referee is the taker
    ordersMod.create_a_trade(market, teams_traders[1], setup_referral_set.referee, 200)
    epoch4 = networkMod.getEpochData().epoch.seq

    utils.pause_until_new_epoch()
    # enter trades to check for discount/rewards
    # cross orders referee is the taker
    ord_id5, ord_id6 = ordersMod.create_a_trade(market, teams_traders[1], setup_referral_set.referee, 100)

    epoch5 = networkMod.getEpochData().epoch.seq
    assert epoch5 == epoch4 + 1, "test pre-requisite epochs need to be consecutive"

    # check trades api for referee discount applied
    discount_applied_on_trade(ord_id5, ord_id6)

    # check for referrer reward payout
    referrer_reward_payout_search_list = [
        market,
        settings.txferTypeDict["ReferralRewardReceived"]["Name"],
        settings.get_context()["pubkeys"][setup_referral_set.referer],
        settings.accTypeDict["PendingFeeReferralReward"]["Name"],
        settings.accTypeDict["General"]["Name"],
    ]
    referrer_reward_payout = utils.scan_events(
        evts=settings.busEventTypeDict["Txfer"]["Name"], search_list=referrer_reward_payout_search_list
    )
    assert len(referrer_reward_payout) == 2, f"Expecting two reward payout for referrer {referrer_reward_payout=}"

    payout_epoch_1 = utils.get_epoch_for_event(referrer_reward_payout[0])
    payout_epoch_2 = utils.get_epoch_for_event(referrer_reward_payout[1])

    # did we get a reward in current epoch
    assert epoch5 in [
        payout_epoch_1,
        payout_epoch_2,
    ], f"reward payout not in current epoch {referrer_reward_payout=}"


@pytest.mark.full
@pytest.mark.referral
def test_referral_program_discount_and_rewards(
    market, teams_traders, setup_referral_set: teamsMod.ReferralSet, proposer
):
    """
    Referee discounts are correctly calculated and applied for each taker fee component during continuous trading. (0029-FEES-023)
        - infrastructure_referral_fee_discount
        - liquidity_fee_referral_discount
        - maker_fee_referral_discount

    Referrer rewards are correctly calculated and transferred for each fee component during continuous trading. (0029-FEES-025)
        - infrastructure_fee_referral_reward
        - liquidity_fee_referral_reward
        - maker_fee_referral_reward
    """
    discount_factor = 0.002
    reward_factor = 0.004
    referral_reward_multiplier = 2
    # reward factor decimal place
    dp = 3
    benefit_tier = [
        {
            "minimum_running_notional_taker_volume": "100",
            "minimum_epochs": "1",
            "referral_reward_factor": str(reward_factor),
            "referral_discount_factor": str(discount_factor),
        },
    ]
    staking_tier = [
        {
            "minimum_staked_tokens": "1",
            "referral_reward_multiplier": str(referral_reward_multiplier),
        },
    ]
    referral_program_proposal = governMod.CreateReferralProgram(
        benefit_tiers=benefit_tier, staking_tiers=staking_tier, program_window_length=1
    )
    referral_program_proposal.propose(proposer)
    # make sure the program is the currently active program
    teamsMod.get_current_referral_program(referral_program_proposal.id)

    # create referral set with one referee
    setup_referral_set.create_referral_code()
    setup_referral_set.referee = teams_traders[0]
    setup_referral_set.apply_referral_code()

    # enter trades referee is the taker
    # to create a benchmark for volume notional
    ordersMod.create_a_trade(market, teams_traders[1], setup_referral_set.referee, 500)

    utils.pause_until_new_epoch()

    #
    # REFEREE IS TAKER - discount and rewards applied
    #

    # enter trades to check for discount/rewards
    # cross orders referee is the taker
    ord_id1, ord_id2 = ordersMod.create_a_trade(market, teams_traders[1], setup_referral_set.referee, 400)

    # check trades api for referee discount applied
    # calculate the discount 0029-FEES-023
    trade_details = discount_applied_on_trade(ord_id1, ord_id2, discount_factor=discount_factor)

    # check for referrer reward payout
    referrer_reward_payout_search_list = [
        market,
        settings.txferTypeDict["ReferralRewardReceived"]["Name"],
        settings.get_context()["pubkeys"][setup_referral_set.referer],
        settings.accTypeDict["PendingFeeReferralReward"]["Name"],
        settings.accTypeDict["General"]["Name"],
    ]
    referrer_reward_payout = utils.scan_events(
        evts=settings.busEventTypeDict["Txfer"]["Name"], search_list=referrer_reward_payout_search_list
    )
    assert len(referrer_reward_payout) == 1, f"Expecting one reward payout for referrer {referrer_reward_payout=}"

    payout_entry = utils.get_entry_from_ledger_event(
        referrer_reward_payout,
        transfer_type="TRANSFER_TYPE_FEE_REFERRER_REWARD_DISTRIBUTE",
        from_account_type="ACCOUNT_TYPE_PENDING_FEE_REFERRAL_REWARD",
        to_account_type="ACCOUNT_TYPE_GENERAL",
    )

    # Calculate referrer reward factor
    payout_amount = int(payout_entry["amount"])
    maker_fee = int(trade_details["sellerFee"]["makerFee"])
    infra_fee = int(trade_details["sellerFee"]["infrastructureFee"])
    lp_fee = int(trade_details["sellerFee"]["liquidityFee"])
    total_fee = maker_fee + infra_fee + lp_fee
    assert round(payout_amount / total_fee, dp) == (
        reward_factor * referral_reward_multiplier
    ), f"reward factor does not match {payout_entry=} - {trade_details}"

    #
    # REFERRER IS THE TAKER - No reward or discount applied
    #
    utils.pause_until_new_epoch()

    # enter trades to check for discount/rewards
    # cross orders referer is the taker
    ord_id3, ord_id4 = ordersMod.create_a_trade(market, teams_traders[1], setup_referral_set.referer, 300)

    curr_epoch = networkMod.getEpochData().epoch.seq

    discount_applied_on_trade(ord_id3, ord_id4, False)

    referrer_reward_payout_search_list = [
        market,
        settings.txferTypeDict["ReferralRewardReceived"]["Name"],
        settings.get_context()["pubkeys"][setup_referral_set.referer],
        settings.accTypeDict["PendingFeeReferralReward"]["Name"],
        settings.accTypeDict["General"]["Name"],
    ]
    referrer_reward_payout = utils.scan_events(
        evts=settings.busEventTypeDict["Txfer"]["Name"], search_list=referrer_reward_payout_search_list
    )

    # check referrer is not rewarded for the trade
    for reward_payout in referrer_reward_payout:
        payout_epoch = utils.get_epoch_for_event(reward_payout)
        assert (
            curr_epoch > payout_epoch
        ), f"referrer is not expected to get a rewarded for his own trade {reward_payout=}"


def discount_applied_on_trade(ord_id1, ord_id2, discount_expected=True, discount_factor=0.0):
    trade_details = marketsTrading.wait_for_trade_with_orders(ord_id1=ord_id1, ord_id2=ord_id2)

    maker_fee_discount = int(trade_details["sellerFee"]["makerFeeReferrerDiscount"])
    infra_fee_discount = int(trade_details["sellerFee"]["infrastructureFeeReferrerDiscount"])
    lp_fee_discount = int(trade_details["sellerFee"]["liquidityFeeReferrerDiscount"])

    if discount_expected:
        maker_fee = int(trade_details["sellerFee"]["makerFee"])
        infra_fee = int(trade_details["sellerFee"]["infrastructureFee"])
        lp_fee = int(trade_details["sellerFee"]["liquidityFee"])
        dp = str(discount_factor)[::-1].find(".")

        assert maker_fee_discount > 0, f"expecting maker fee discount applied {trade_details=}"
        assert infra_fee_discount > 0, f"expecting infrastructure fee discount applied {trade_details=}"
        assert lp_fee_discount > 0, f"expecting liquidity fee discount applied {trade_details=}"

        if discount_factor > 0.0:
            assert (
                round(maker_fee_discount / maker_fee, dp) == discount_factor
            ), f"maker fee discount differs {trade_details=}"
            assert (
                round(infra_fee_discount / infra_fee, dp) == discount_factor
            ), f"infra fee discount differs {trade_details=}"
            assert (
                round(lp_fee_discount / lp_fee, dp) == discount_factor
            ), f"liquidity provider fee discount differs {trade_details=}"
    else:
        assert maker_fee_discount == 0, f"expecting no maker fee discount applied {trade_details=}"
        assert infra_fee_discount == 0, f"expecting no infrastructure fee discount applied {trade_details=}"
        assert lp_fee_discount == 0, f"expecting no liquidity fee discount applied {trade_details=}"

    return trade_details

"""
Test set for a core node's teams functionality
"""
import logging
import time
import json

import pytest
import settings

from modules.marketTrad import marketsTrading
from modules.teamsMod import teamsMod
from modules.networkMod import networkMod
from modules.govMod import governMod
from modules.utils import utils
import settings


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

    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context["threshold_referer"] = [x[0] for x in context["threshold_referer"]]
    context["less_stake_referer"] = [x[0] for x in context["less_stake_referer"]]
    context["threshold_referee"] = [x[0] for x in context["threshold_referee"]]

    # Then create a set of referees - these are normal traders
    referees = marketsTrading.traders(context, count=2, trader_type="referee", deposit=False)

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
    referral_set.expected_error_message = (
        f"not eligible for referral rewards, staking balance required of {referer_min_stake}"
    )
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
    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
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


@pytest.fixture()
def setup_referral_set():
    context = settings.get_context()
    # First set the network param to 10 tokens
    referer_min_stake = 10000000000000000000
    governMod.param_change(context, keyChange="referralProgram.minStakedVegaTokens", valChange=referer_min_stake)

    referrer = f"referrer_{utils.stringRand(10)}"
    # Then create the list of stakeholders for the test based on the min tokens required for creating a referral set
    stake_holder_profiles = [(referrer, 1, referer_min_stake)]

    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context[referrer] = [x[0] for x in context[referrer]]

    # New referrer and referee
    # Should be able to create a referral code and the referee should be able to apply the created referral code
    referral_set = teamsMod.ReferralSet(referer=context[referrer][0])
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
    # team created
    team_by_referrer = referral_set.get_team_by_referrer()
    assert len(team_by_referrer["edges"]) == 1

    return referral_set


@pytest.mark.full
@pytest.mark.teams
def test_referee_submit_signed_referral_code_with_open_team(setup_referral_set_with_team, referees_no_deposit):
    """
    0083-RFPR-025
    If a party is not currently a referee, if they submit a signed ApplyReferralCode transaction then:
        1 the party will be added to the associated referral set.
        2 the party will be added to the associated team (if one exists and the team is not closed).
    This test is for first and second part (open team only)
    """
    referral_set: teamsMod.ReferralSet = setup_referral_set_with_team

    # Then create a referee
    referral_set.referee = referees_no_deposit[0]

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
    assert int(epoch) == joined_epoch, f"referee not added in this test - {all_referee_by_referrer=}"

    # referee added to the referrer's team
    check_referee_in_team(referral_set)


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
def test_referee_submit_signed_referral_code_with_closed_team(setup_referral_set_with_team, referees_no_deposit):
    """
    0083-RFPR-025
    If a party is not currently a referee, if they submit a signed ApplyReferralCode transaction then:
        1 the party will be added to the associated referral set.
        2 the party will be added to the associated team (if one exists and the team is not closed).
    This test is for second part closed team only
    """
    referral_set: teamsMod.ReferralSet = setup_referral_set_with_team

    team_by_referrer = referral_set.get_team_by_referrer()
    team_id = team_by_referrer["edges"][0]["node"]["teamId"]

    # close the team
    referral_set.team_is_closed = True
    referral_set.update_team()

    # Then create a referee
    referral_set.referee = referees_no_deposit[0]
    referral_set.expected_error_message = '"couldn\'t join team: team ID \\"%s\\" is closed"' % team_id
    referral_set.apply_referral_code()


@pytest.mark.full
@pytest.mark.teams
def test_referee_in_referral_set_apply_referral_code(setup_referral_set, referees_no_deposit):
    """
    0083-RFPR-026
    If a party is currently a referee (and the referrer is meeting the staking requirement),
    if they submit a signed ApplyReferralCode transaction then:
       1 the party will not be added to the associated referral set.
       2 the party will be added to the associated team (if one exists and the team is not closed).
    """
    referral_set: teamsMod.ReferralSet = setup_referral_set
    referral_set.create_referral_code()

    # set referee1
    referral_set.referee = referees_no_deposit[0]

    # referee will not exist in referral set just yet
    referee_does_not_exist = referral_set.get_referees_by_referrer()
    assert "edges" not in referee_does_not_exist, f"referee not expected, {referee_does_not_exist=}"

    # referee not in team yet
    team_by_referree_does_not_exist = referral_set.get_team_by_referee()
    assert (
        "edges" not in team_by_referree_does_not_exist
    ), f"Referee in a team not expected, {team_by_referree_does_not_exist=}"

    # referee1 applies referral code
    epoch_before_referee = networkMod.getEpochData().epoch.seq
    referral_set.apply_referral_code()
    referee1_referral_set = referral_set.get_referral_set_by_referee()
    assert len(referee1_referral_set["edges"]) == 1, f"was the referee added to referral set {referee1_referral_set=}"
    assert referee1_referral_set["edges"][0]["node"]["id"] == referral_set.referral_set_id

    # referee2 applies referral code
    referral_set.referee = referees_no_deposit[1]
    referral_set.apply_referral_code()
    referee2_referral_set = referral_set.get_referral_set_by_referee()
    assert len(referee2_referral_set["edges"]) == 1
    assert referee2_referral_set["edges"][0]["node"]["id"] == referral_set.referral_set_id

    # check we have 2 referees for our referrer
    expected_referees_party_id = [
        settings.context["pubkeys"][referees_no_deposit[0]],
        settings.context["pubkeys"][referees_no_deposit[1]],
    ]
    all_referee_by_referrer = referral_set.check_referee_by_referrer(expected_referees_party_id, 2)

    for referee in all_referee_by_referrer["edges"]:
        assert int(referee["node"]["atEpoch"]) >= int(
            epoch_before_referee
        ), f"referee not added in this test - {referee=}"

    # referee1 applies referral code again
    utils.pause_until_new_epoch()
    referral_set.referee = referees_no_deposit[0]
    referral_set.apply_referral_code()
    epoch_after_referee = networkMod.getEpochData().epoch.seq

    # we will still only have 2 referee in the referral set
    all_referee_by_referrer2 = referral_set.check_referee_by_referrer(expected_referees_party_id, 2)

    # check referee has not been overwritten
    returned_referees = []
    for referee in all_referee_by_referrer2["edges"]:
        assert int(referee["node"]["atEpoch"]) < int(
            epoch_after_referee
        ), f"referee not added in this test - {referee=}"
        returned_referees.append(referee["node"]["referee"])

    # Create team
    team_name = f"team_{utils.stringRand(10)}"
    referral_set.team_name = team_name
    referral_set.team_url = "http://new-team.io"
    referral_set.team_avatar_url = "http://created-new.io/avatar.png"
    referral_set.is_team = True
    referral_set.update_team("TeamCreated")

    # check team created
    team_by_referrer = referral_set.get_team_by_referrer()
    assert len(team_by_referrer["edges"]) == 1
    team_id = team_by_referrer["edges"][0]["node"]["teamId"]

    # check referee1 not added to team just yet
    team_by_referree = referral_set.get_team_by_referee()
    assert "edges" not in team_by_referree, f"not expecting referee to be in team - {team_by_referree}"

    # apply referral code again for referee1
    referral_set.apply_referral_code()

    # referee1 added to team
    check_referee_in_team(referral_set)

    # close team
    referral_set.team_is_closed = True
    referral_set.update_team()

    # apply code for referee2 again
    referral_set.referee = referees_no_deposit[1]
    referral_set.expected_error_message = '"couldn\'t join team: team ID \\"%s\\" is closed"' % team_id
    referral_set.apply_referral_code()

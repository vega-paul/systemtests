"""
Test set for a core node's teams functionality
"""
import logging
import time

import pytest

from modules.marketTrad import marketsTrading
from modules.teamsMod import teamsMod
from modules.networkMod import networkMod
from modules.govMod import governMod
import settings


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/9386")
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
    governMod.param_change(context, keyChange="referralProgram.minStakedVegaTokens", valChange=referer_min_stake)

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


@pytest.fixture()
def setup_referral_set():
    context = settings.get_context()
    # First set the network param to 10 tokens
    referer_min_stake = 10000000000000000000
    governMod.param_change(context, keyChange="referralProgram.minStakedVegaTokens", valChange=referer_min_stake)

    # Then create the list of stakeholders for the test based on the min tokens required for creating a referral set
    stake_holder_profiles = [("referrer", 1, referer_min_stake)]

    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context["referrer"] = [x[0] for x in context["referrer"]]

    # Then create a set of referees - these are normal traders
    referees = marketsTrading.traders(context, count=2, trader_type="referee", deposit=False)

    # New referrer and referee
    # Should be able to create a referral code and the referee should be able to apply the created referral code
    referral_set = teamsMod.ReferralSet(referer=context["referrer"][0], referee=referees[0])
    referral_set.create_referral_code()
    return referral_set


@pytest.mark.full
@pytest.mark.teams
def test_referee_submit_signed_referral_code(setup_referral_set):
    """
    0083-RFPR-025
    If a party is not currently a referee, if they submit a signed ApplyReferralCode transaction then:
        1 the party will be added to the associated referral set.
        2 the party will be added to the associated team (if one exists and the team is not closed).
    This test is for first part only
    """
    referral_set = setup_referral_set()

    # referee will not exist yet
    referral_set_by_referee1 = referral_set.get_referral_set_by_referee()
    assert "edges" not in referral_set_by_referee1, f"referee not expected, {referral_set_by_referee1=}"

    # referee applies referral code
    referral_set.apply_referral_code()
    referral_set_by_referee2 = referral_set.get_referral_set_by_referee()

    assert len(referral_set_by_referee2) == 1, f"expected one referee, {referral_set_by_referee2=}"
    assert (
        referral_set.referral_set_id == referral_set_by_referee2["edges"][0]["id"]
    ), f"referee not added to the correct referer set id {referral_set_by_referee2=}"

    referrer = settings.context["pubkeys"][referral_set.referer]
    assert referrer == referral_set_by_referee2["edges"][0]["referrer"]



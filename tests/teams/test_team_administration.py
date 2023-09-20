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


@pytest.mark.full
@pytest.mark.teams
def test_reject_referral_code_for_party_referrer(context):
    """
    0083-RFPR-029
    An ApplyReferralCode transaction should be rejected if the party is a referrer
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

    # New referrer and referee
    # Should be able to create a referral code and the referee should be able to apply the created referral code
    referral_set = teamsMod.ReferralSet(referer=context["referer"][0], referee=context["referer"][0])
    referral_set.create_referral_code()
    # referral_set.expected_error_message = "get error message"
    referrer_partyId = context["pubkeys"][referral_set.referer]
    referee_partyId = context["pubkeys"][referral_set.referee]
    logging.info(f"Referrer party id f{referrer_partyId=}")
    logging.info(f"Referrer party id f{referee_partyId=}")
    # test should fail
    referral_set.apply_referral_code()
    tx_result = utils.get_transaction_result_by_hash(referral_set.wallet_response["txHash"].lower())
    tx_failed = utils.find_failed_transaction_by_hash(referral_set.wallet_response["txHash"].lower())

    # expecting failed txhash
    assert tx_failed, f"did not find a failed tx {tx_failed=}, did it pass? {tx_result=}"

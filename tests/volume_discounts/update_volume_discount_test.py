"""
Test set for a core node's teams functionality
"""
import logging
from datetime import datetime, timedelta
import calendar

import pytest

from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.govMod import governMod
from settings import PROPOSAL_BASE_TIME


@pytest.mark.full
@pytest.mark.teams
def test_update_volume_discount_proposal_validation(context, proposer):
    """
    If an UpdateVolumeDiscount proposal does not fulfil one or more of the following conditions, the proposal
    should be STATUS_REJECTED:
        - the closing_timestamp must be less than or equal to the proposals enactment_time (0084-VDPR-001).
        - the number of tiers in benefit_tiers must be less than or equal to the network parameter
          volumeDiscountProgram.maxBenefitTiers (0084-VDPR-002).
        - all volume_discount_factor values must be greater than or equal to 0 and less than or equal to the network parameter
          volumeDiscountProgram.maxReferralRewardFactor (0084-VDPR-003).
        - the window_length must be an integer strictly greater than zero (0084-VDPR-004).
    """

    # failed because end_of_program_timestamp < to enactment_time
    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=context,
        window_length=3,
        benefit_tiers=[("1000", "0.001"), ("2000", "0.002"), ("3000", "0.003")],
        closeTimeOffSec=PROPOSAL_BASE_TIME + 48 * 60 * 60,
        # current time + 2 hours
        enactTimeOffSec=PROPOSAL_BASE_TIME + 49 * 60 * 60,
        # current time + 1 hour
        end_of_program_timestamp=calendar.timegm((datetime.utcnow() + timedelta(hours=48)).utctimetuple()),
    )
    reason = update_volume_discount_program.propose(proposer, wallet_exception_expected=True)
    assert "end_of_program_timestamp (must be greater than proposal_submission.terms.enactment_timestamp)" in reason

    governMod.param_change(
        context,
        "volumeDiscountProgram.maxBenefitTiers",
        2,
    )

    # failed because len(benefit_tier) > volumeDiscountProgram.maxBenefitTiers
    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=context,
        window_length=3,
        benefit_tiers=[("1000", "0.001"), ("2000", "0.002"), ("3000", "0.003")],
        closeTimeOffSec=PROPOSAL_BASE_TIME + 48 * 60 * 60,
        enactTimeOffSec=PROPOSAL_BASE_TIME + 49 * 60 * 60,
        end_of_program_timestamp=calendar.timegm((datetime.utcnow() + timedelta(hours=50)).utctimetuple()),
    )
    update_volume_discount_program.propose(proposer, proposal_exception_expected=True, state="Rejected")

    assert (
        'the number of tiers in the proposal is higher than the maximum allowed by the network parameter "volumeDiscountProgram.maxBenefitTiers"'
        in update_volume_discount_program.error_details
    )

    # volume discount_factor < maxVolumeDiscountFactor
    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=context,
        window_length=1,
        benefit_tiers=[("1000", "-1"), ("2000", "-20")],
        closeTimeOffSec=PROPOSAL_BASE_TIME + 48 * 60 * 60,
        enactTimeOffSec=PROPOSAL_BASE_TIME + 49 * 60 * 60,
        end_of_program_timestamp=calendar.timegm((datetime.utcnow() + timedelta(hours=50)).utctimetuple()),
    )
    reason = update_volume_discount_program.propose(proposer, wallet_exception_expected=True, state="Rejected")
    assert "benefit_tiers.0.volume_discount_factor (must be positive or zero)" in reason
    assert "benefit_tiers.1.volume_discount_factor (must be positive or zero)" in reason

    maxVolumeDiscountFactor = int(
        networkMod.get_network_param("volumeDiscountProgram.maxVolumeDiscountFactor").network_parameter.value
    )

    # volume discount_factor > maxVolumeDiscountFactor
    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=context,
        window_length=1,
        benefit_tiers=[
            ("1000", str(maxVolumeDiscountFactor + 2)),
            ("2000", str(maxVolumeDiscountFactor + 5)),
        ],
        closeTimeOffSec=PROPOSAL_BASE_TIME + 48 * 60 * 60,
        enactTimeOffSec=PROPOSAL_BASE_TIME + 49 * 60 * 60,
        end_of_program_timestamp=calendar.timegm((datetime.utcnow() + timedelta(hours=50)).utctimetuple()),
    )
    update_volume_discount_program.propose(proposer, proposal_exception_expected=True, state="Rejected")

    assert (
        'tier 1 defines a volume discount factor higher than the maximum allowed by the network parameter "volumeDiscountProgram.maxVolumeDiscountFactor": maximum is 1, but got 3'
        in update_volume_discount_program.error_details
    )

    # window_length == 0
    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=context,
        window_length=0,
        benefit_tiers=[("1000", "0.1"), ("2000", "0.2")],
        closeTimeOffSec=PROPOSAL_BASE_TIME + 48 * 60 * 60,
        enactTimeOffSec=PROPOSAL_BASE_TIME + 49 * 60 * 60,
        end_of_program_timestamp=calendar.timegm((datetime.utcnow() + timedelta(hours=50)).utctimetuple()),
    )
    reason = update_volume_discount_program.propose(proposer, wallet_exception_expected=True, state="Rejected")
    assert "window_length (is required)" in reason


@pytest.mark.full
@pytest.mark.teams
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/9460")
def test_active_update_volume_discounts_not_affected_byt_net_params_changes(context, proposer):
    """
    Updating any of the following network parameters whilst there is an active volume discount
    program will not modify or cancel the active program in any way. The updated parameters will
    however be used to validate future volume discount program proposals.
        - volumeDiscountProgram.maxBenefitTiers (0084-VDPR-015).
        - volumeDiscountProgram.maxVolumeDiscountFactor (0084-VDPR-016).
    """

    governMod.param_change(
        context,
        "governance.proposal.VolumeDiscountProgram.minClose",
        "10s",
    )
    governMod.param_change(
        context,
        "governance.proposal.VolumeDiscountProgram.minEnact",
        "10s",
    )

    min_proposal_token = governMod.token_threshold(type="UpdateVolumeDiscountProgram")

    stake_holder_profiles = [
        ("proposer", 3, min_proposal_token),
    ]
    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context["proposer"] = [x[0] for x in context["proposer"]]

    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=context,
        window_length=1,
        benefit_tiers=[("1000", "0.1"), ("2000", "0.2")],
        closeTimeOffSec=PROPOSAL_BASE_TIME + 20,
        enactTimeOffSec=PROPOSAL_BASE_TIME + 20,
        end_of_program_timestamp=calendar.timegm((datetime.utcnow() + timedelta(hours=24)).utctimetuple()),
    )

    update_volume_discount_program.propose(
        context["proposer"][0],
        state="Enacted",
    )

    print(update_volume_discount_program.enacted)

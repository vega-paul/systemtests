"""
Test set for a core node's teams functionality
"""
import logging
from datetime import datetime, timedelta
import calendar
import json
import time

import pytest
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.utils import utils
from settings import PROPOSAL_BASE_TIME
from modules.voldiscMod import voldiscMod
import settings


@pytest.fixture(autouse=True)
def setup(proposer):
    governMod.param_change(
        context=settings.context,
        proposer=proposer,
        keyChange="volumeDiscountProgram.maxBenefitTiers",
        valChange="10",
    )
    governMod.param_change(
        context=settings.context,
        proposer=proposer,
        keyChange="volumeDiscountProgram.maxVolumeDiscountFactor",
        valChange="1",
    )


@pytest.mark.full
@pytest.mark.volumediscount
def test_update_volume_discount_proposal_validation(proposer):
    """
    If an UpdateVolumeDiscount proposal does not fulfil one or more of the following conditions, the proposal
    should be STATUS_REJECTED:
        - the closing_timestamp must be less than or equal to the proposals enactment_time (0084-VDPR-001).
        - the number of tiers in benefit_tiers must be less than or equal to the network parameter
          volumeDiscountProgram.maxBenefitTiers (0084-VDPR-002).
        - all minimum_party_running_notional_taker_volume values must be an integer strictly greater than 0 (0084-VDPR-017).
        - all volume_discount_factor values must be greater than or equal to 0 and less than or equal to the network parameter
          volumeDiscountProgram.maxReferralRewardFactor (0084-VDPR-003).
        - the window_length must be an integer strictly greater than zero (0084-VDPR-004).
    """

    # failed because end_of_program_timestamp < to enactment_time
    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=settings.context,
        # current time + 2 seconds
        enactTimeOffSec=PROPOSAL_BASE_TIME + 2,
        # current time + 1 second
        end_of_program_offset=PROPOSAL_BASE_TIME + 1,
    )
    reason = update_volume_discount_program.propose(proposer, wallet_exception_expected=True)
    assert "end_of_program_timestamp (must be greater than proposal_submission.terms.enactment_timestamp)" in reason

    governMod.param_change(
        settings.context,
        "volumeDiscountProgram.maxBenefitTiers",
        2,
    )

    # failed because len(benefit_tier) > volumeDiscountProgram.maxBenefitTiers
    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=settings.context,
        window_length=3,
    )
    update_volume_discount_program.propose(proposer, proposal_exception_expected=True, state="Rejected")

    assert (
        'the number of tiers in the proposal is higher than the maximum allowed by the network parameter "volumeDiscountProgram.maxBenefitTiers"'
        in update_volume_discount_program.error_details
    )

    # volume discount_factor < maxVolumeDiscountFactor
    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=settings.context,
        benefit_tiers=[("1000", "-1"), ("2000", "-20")],
    )
    reason = update_volume_discount_program.propose(proposer, wallet_exception_expected=True, state="Rejected")
    assert "benefit_tiers.0.volume_discount_factor (must be positive or zero)" in reason
    assert "benefit_tiers.1.volume_discount_factor (must be positive or zero)" in reason

    # minimum_party_running_notional_taker_volume > 0
    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=settings.context,
        benefit_tiers=[("0", "1"), ("-1", "2")],
    )
    reason = update_volume_discount_program.propose(proposer, wallet_exception_expected=True, state="Rejected")
    assert (
        "proposal_submission.terms.change.update_volume_discount_program.changes.benefit_tiers.0.minimum_running_notional_taker_volume (must be positive)"
        in reason
    )
    assert (
        "proposal_submission.terms.change.update_volume_discount_program.changes.benefit_tiers.1.minimum_running_notional_taker_volume (must be positive)"
        in reason
    )

    # minimum_party_running_notional_taker_volume == 1.1 - Decimal value
    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=settings.context,
        benefit_tiers=[("1000", "1"), ("1.1", "2")],
    )
    reason = update_volume_discount_program.propose(proposer, wallet_exception_expected=True, state="Rejected")
    assert (
        "proposal_submission.terms.change.update_volume_discount_program.changes.benefit_tiers.1.minimum_running_notional_taker_volume (is not a valid number)"
        in reason
    )

    maxVolumeDiscountFactor = int(
        networkMod.get_network_param("volumeDiscountProgram.maxVolumeDiscountFactor").network_parameter.value
    )

    # volume discount_factor > maxVolumeDiscountFactor
    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=settings.context,
        benefit_tiers=[
            ("1000", str(maxVolumeDiscountFactor + 2)),
            ("2000", str(maxVolumeDiscountFactor + 5)),
        ],
    )
    update_volume_discount_program.propose(proposer, proposal_exception_expected=True, state="Rejected")

    assert (
        'tier 1 defines a volume discount factor higher than the maximum allowed by the network parameter "volumeDiscountProgram.maxVolumeDiscountFactor": maximum is 1, but got 3'
        in update_volume_discount_program.error_details
    )

    # window_length == 0
    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=settings.context,
        window_length=0,
    )
    reason = update_volume_discount_program.propose(proposer, wallet_exception_expected=True, state="Rejected")
    assert "window_length (is required)" in reason


@pytest.fixture()
def create_volume_proposer():
    min_proposal_token = governMod.token_threshold(type="UpdateVolumeDiscountProgram")
    stake_holder_profiles = [
        ("UpdateVolumeDiscountProgram", 3, min_proposal_token),
    ]
    networkMod.stakeholders(settings.context, stakeholder_type=stake_holder_profiles, force_new=True)
    # ensure the proposal passes
    return networkMod.stakeholders(settings.context, stakeholder_type=stake_holder_profiles)[0][0]


@pytest.mark.full
@pytest.mark.volumediscount
def test_active_update_volume_discounts_not_affected_by_net_params_changes(proposer, create_volume_proposer):
    """
    Updating any of the following network parameters whilst there is an active volume discount
    program will not modify or cancel the active program in any way. The updated parameters will
    however be used to validate future volume discount program proposals.
        - volumeDiscountProgram.maxBenefitTiers (0084-VDPR-015).
        - volumeDiscountProgram.maxVolumeDiscountFactor (0084-VDPR-016).
    """

    # generate volume discount program - set end_of_program_offset wide to allow for long active running program
    utils.reset_epoch(settings.context, "30s")
    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=settings.context,
        end_of_program_offset=25,  # active for x's
        window_length=1,
        benefit_tiers=[("1000", "0.1"), ("2000", "0.2"), ("3000", "0.3")],
    )
    update_volume_discount_program.propose(
        create_volume_proposer,
        state="Enacted",
    )

    utils.pause_until_new_epoch()
    assert update_volume_discount_program.found_active_vdp
    update_volume_discount_program.wait_for_started()
    original_vdp = voldiscMod.get_current_volume_discounts()

    governMod.param_change(
        context=settings.context,
        proposer=proposer,
        keyChange="volumeDiscountProgram.maxBenefitTiers",
        valChange="2",
    )
    # after update to max benefit tiers

    max_benefit_tiers = voldiscMod.get_current_volume_discounts()
    assert original_vdp == max_benefit_tiers

    governMod.param_change(
        context=settings.context,
        proposer=proposer,
        keyChange="volumeDiscountProgram.maxVolumeDiscountFactor",
        valChange="0.25",
    )
    # After updating volume discount factor

    discount_factor = voldiscMod.get_current_volume_discounts()
    assert original_vdp == discount_factor

    update_volume_discount_program.wait_for_ended(timeout=25)

    # propose new VDP to ensure uses updated params

    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=settings.context,
        end_of_program_offset=30,  # active for x's
        window_length=1,
        benefit_tiers=[("1000", "0.1"), ("2000", "0.2"), ("3000", "0.3")],
    )
    update_volume_discount_program.propose(create_volume_proposer, state="Rejected", proposal_exception_expected=True)
    assert (
        update_volume_discount_program.error_details
        == 'the number of tiers in the proposal is higher than the maximum allowed by the network parameter "volumeDiscountProgram.maxBenefitTiers": maximum is 2, but got 3'
    )


@pytest.mark.full
@pytest.mark.volumediscount
def test_active_update_volume_discounts_enactment_time():
    """
    If a volume discount program is already active and a proposal enactment_datetime is reached, the volume discount
    program is updated at the next epoch change.
        - Propose program A with enactment_timestamp ET1 and end_of_program_timestamp CT1 (0084-VDPR-007).
        - Proposal for program A accepted and begins first epoch after ET1 (0084-VDPR-008).
        - Propose program B with enactment_timestamp ET2 (ET2 > ET1 && ET2 < CT1) and end_of_program_timestamp CT1 (CT1 < CT2) (0084-VDPR-009).
        - Proposal for program B accepted and overrides program A the first epoch after ET2 (0084-VDPR-010).
        - Program is closed first epoch after CT2, there should be no active proposals (0084-VDPR-011).
    """

    min_proposal_token = governMod.token_threshold(type="UpdateVolumeDiscountProgram")

    stake_holder_profiles = [
        ("proposer", 1, min_proposal_token),
    ]

    volume_proposer = networkMod.stakeholders(settings.context, stakeholder_type=stake_holder_profiles)[0][0]

    utils.reset_epoch(settings.context, epoch_len="20s")

    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=settings.context,
        enactTimeOffSec=PROPOSAL_BASE_TIME + 6,
        end_of_program_offset=PROPOSAL_BASE_TIME + 40,
    )

    update_volume_discount_program.propose(volume_proposer, state="Enacted")

    # newly enacted program should not be applied yet
    discount_program = voldiscMod.get_current_volume_discounts(max_wait=5, expect_not_found=True)
    if discount_program is not None:
        assert str(update_volume_discount_program.end_of_program_timestamp) != discount_program["endOfProgramTimestamp"]

    utils.pause_until_new_epoch()
    volume_discount_started_event = voldiscMod.get_volume_discount_program_event(
        event_name="VolumeDiscountProgramStarted"
    )
    assert (
        str(update_volume_discount_program.end_of_program_timestamp)
        == volume_discount_started_event["program"]["endOfProgramTimestamp"]
    )

    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=settings.context,
        end_of_program_offset=PROPOSAL_BASE_TIME + 15,
    )

    update_volume_discount_program.propose(volume_proposer, state="Enacted")

    discount_program = voldiscMod.get_current_volume_discounts(max_wait=5)
    assert str(update_volume_discount_program.end_of_program_timestamp) != discount_program["endOfProgramTimestamp"]

    utils.pause_until_new_epoch()
    # program should be updated at a epoch boundary
    volume_discount_updated_event = voldiscMod.get_volume_discount_program_event(
        event_name="VolumeDiscountProgramUpdated",
    )
    assert (
        str(update_volume_discount_program.end_of_program_timestamp)
        == volume_discount_updated_event["program"]["endOfProgramTimestamp"]
    )

    utils.pause_until_new_epoch()
    voldiscMod.get_volume_discount_program_event(event_name="VolumeDiscountProgramEnded")


@pytest.mark.full
@pytest.mark.volumediscount
def test_volume_discount_fees(market, new_traders):
    """
    Volume discount rewards are correctly calculated and transferred for each taker fee component during continuous trading. (0029-FEES-027)
        - infrastructure_fee_volume_discount
        - liquidity_fee_volume_discount
        - maker_fee_volume_discount
    """
    min_proposal_token = governMod.token_threshold(type="UpdateVolumeDiscountProgram")

    stake_holder_profiles = [
        ("proposer", 1, min_proposal_token),
    ]

    volume_proposer = networkMod.stakeholders(settings.context, stakeholder_type=stake_holder_profiles)[0][0]

    utils.reset_epoch(settings.context, epoch_len="30s")

    # default benefits tier max discount
    volume_discount = 0.003
    # volume discount is to 3 dp
    dp = 3
    update_volume_discount_program = governMod.UpdateVolumeDiscountProgram(
        context=settings.context,
        enactTimeOffSec=settings.PROPOSAL_BASE_TIME + 6,
        end_of_program_offset=settings.PROPOSAL_BASE_TIME + 1000,
    )
    update_volume_discount_program.propose(volume_proposer)

    utils.pause_until_new_epoch()

    ordersMod.create_a_trade(market, new_traders[1], new_traders[0], 3000)
    utils.pause_until_new_epoch()

    ord_id1, ord_id2 = ordersMod.create_a_trade(market, new_traders[1], new_traders[0], 2000)

    trade_details = marketsTrading.wait_for_trade_with_orders(ord_id1=ord_id1, ord_id2=ord_id2)

    maker_fee_discount = int(trade_details["sellerFee"]["makerFeeVolumeDiscount"])
    infra_fee_discount = int(trade_details["sellerFee"]["infrastructureFeeVolumeDiscount"])
    lp_fee_discount = int(trade_details["sellerFee"]["liquidityFeeVolumeDiscount"])

    maker_fee = int(trade_details["sellerFee"]["makerFee"])
    infra_fee = int(trade_details["sellerFee"]["infrastructureFee"])
    lp_fee = int(trade_details["sellerFee"]["liquidityFee"])

    assert (
        round(maker_fee_discount / maker_fee, dp) == volume_discount
    ), f"volume discount for maker fee does not match {trade_details}"
    assert (
        round(infra_fee_discount / infra_fee, dp) == volume_discount
    ), f"volume discount for infra fee does not match {trade_details}"
    assert (
        round(lp_fee_discount / lp_fee, dp) == volume_discount
    ), f"volume discount for lp fee does not match {trade_details}"

import pytest

import settings
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.nullchain import nullchain
from decimal import Decimal

from modules.teamsMod.teamsMod import get_referral_code_from_event
from modules.transMod.transactionMod import Transaction
from modules.utils import utils

"""
A party staking less than referralProgram.minStakedVegaTokens should have any CreateReferralSet transactions pre-block rejected (0062-SPAM-026).
A party staking less than referralProgram.minStakedVegaTokens should have any UpdateReferral transactions pre-block rejected (0062-SPAM-027).
Given longer than spam.protection.balanceSnapshotFrequency has elapsed since a party deposited or transferred funds, a party who has less then spam.protection.applyReferral.min.funds in their accounts should have any ApplyReferralCode transactions pre-block rejected. All assets count towards this threshold and balances should be scaled appropriately by the assets quantum. (0062-SPAM-028).
A party who has submitted strictly more than spam.protection.max.CreateReferralSet CreateReferralSet transactions in an epoch should have any future CreateReferralSet transactions in that epoch pre-block rejected (0062-SPAM-029).
A party who has submitted more than spam.protection.max.CreateReferralSet transactions in the current epoch plus in the current block, should have their transactions submitted in the current block post-block rejected (0062-SPAM-032).
A party who has more than 50% of their CreateReferralSet transactions post-block rejected should be banned for 1/48th of an epoch or un till the end of the current epoch (whichever comes first). When banned for the above reason, CreateReferralSet transactions should be pre-block rejected (0062-SPAM-033).
A party who has submitted strictly more than spam.protection.max.updateReferralSet UpdateReferralSet transactions in an epoch should have any future UpdateReferralSet transactions in that epoch pre-block rejected (0062-SPAM-030).
A party who has submitted more than spam.protection.max.updateReferralSet transactions in the current epoch plus in the current block, should have their transactions submitted in the current block post-block rejected (0062-SPAM-034).
A party who has more than 50% of their UpdateReferralSet transactions post-block rejected should be banned for 1/48th of an epoch or un till the end of the current epoch (whichever comes first). When banned for the above reason, UpdateReferralSet transactions should be pre-block rejected (0062-SPAM-035).
A party who has submitted strictly more than spam.protection.max.applyReferralCode ApplyReferralCode transactions in an epoch should have any future ApplyReferralCode transactions in that epoch pre-block rejected (0062-SPAM-031).
A party who has submitted more than spam.protection.max.applyReferralCode transactions in the current epoch plus in the current block, should have their transactions submitted in the current block post-block rejected (0062-SPAM-036).
A party who has more than 50% of their ApplyReferralCode transactions post-block rejected should be banned for 1/48th of an epoch or un till the end of the current epoch (whichever comes first). When banned for the above reason, ApplyReferralCode transactions should be pre-block rejected (0062-SPAM-037).
"""


def get_referralProgram_minStakedVegaTokens():
    return int(networkMod.return_network_param("referralProgram.minStakedVegaTokens"))




@pytest.fixture(autouse=True)
def setup():
    stake_holder_profiles = [
        ("spam_referrals_less_minStakedVegaTokens", 1, get_referralProgram_minStakedVegaTokens() - 1),
        ("spam_referrals", 1, get_referralProgram_minStakedVegaTokens()),
    ]
    networkMod.stakeholders(settings.context, stakeholder_type=stake_holder_profiles, deposit=False)
    fund = get_spam_protection_applyReferral_min_funds()
    marketsTrading.traders(
        settings.context, trader_type="party_less_min_referral_funds", deposit_amount=fund - 1, new_trader_set=True
    )

def get_spam_protection_max_CreateReferralSet():
    return int(networkMod.return_network_param("spam.protection.max.CreateReferralSet"))

def get_spam_protection_balanceSnapshotFrequency():
    return networkMod.return_network_param("spam.protection.balanceSnapshotFrequency")


def get_spam_protection_applyReferral_min_funds():
    return int(networkMod.return_network_param("spam.protection.applyReferral.min.funds"))


def set_spam_protection_balanceSnapshotFrequency(val):
    governMod.param_change(settings.context, keyChange="spam.protection.balanceSnapshotFrequency", valChange=val)


@pytest.mark.full
@pytest.mark.spam
@pytest.mark.referrals
def test_reject_create_referral_set_pre_block():
    """
    A party staking less than referralProgram.minStakedTokens should have any CreateReferralSet transactions pre-block rejected (0062-SPAM-026).
    """
    wallet = settings.context["spam_referrals_less_minStakedVegaTokens"][0][0]
    transaction = Transaction(wallet, txn_type_to_prepare="REFERRAL_SET")
    transaction.build_submit_to_core()
    assert (
        transaction.resp.data
        == "party has insufficient associated governance tokens in their staking account to submit createReferralSet request"
    )


@pytest.mark.full
@pytest.mark.spam
@pytest.mark.referrals
def test_reject_update_referral_set_pre_block():
    """
    A party staking less than referralProgram.minStakedVegaTokens should have any UpdateReferral transactions pre-block rejected (0062-SPAM-027).
    """
    wallet = settings.context["spam_referrals"][0][0]
    transaction = Transaction(wallet, txn_type_to_prepare="CREATE_REFERRAL_SET")
    transaction.build_submit_to_core()

    set_id = get_referral_code_from_event(transaction.resp.tx_hash)

    wallet = settings.context["spam_referrals_less_minStakedVegaTokens"][0][0]
    transaction = Transaction(wallet, txn_type_to_prepare="UPDATE_REFERRAL_SET", id=set_id)
    transaction.build_submit_to_core()
    assert (
        transaction.resp.data
        == "party has insufficient associated governance tokens in their staking account to submit updateReferralSet request"
    )


@pytest.mark.full
@pytest.mark.spam
@pytest.mark.referrals
@pytest.mark.parametrize("spam_protection_balanceSnapshotFrequency", ["1s", "30s"])
def test_reject_apply_referral_codes(spam_protection_balanceSnapshotFrequency):
    """
    Given longer than spam.protection.balanceSnapshotFrequency has elapsed since a party deposited or transferred funds,
     a party who has less then spam.protection.applyReferral.min.funds in their accounts should have any
     ApplyReferralCode transactions pre-block rejected. All assets count towards this threshold and balances should be
      scaled appropriately by the assets quantum. (0062-SPAM-028).
    """
    stake_holder_profiles = [("spam_referrals_below_apply_referral", 1, get_referralProgram_minStakedVegaTokens())]

    networkMod.stakeholders(
        settings.context,
        force_new=True,
        stakeholder_type=stake_holder_profiles,
        deposit=True,
        add_deposit_precision=False,
        deposit_amount=get_spam_protection_applyReferral_min_funds() - 1,
    )
    governMod.param_change(
        settings.context,
        keyChange="spam.protection.balanceSnapshotFrequency",
        valChange=spam_protection_balanceSnapshotFrequency,
    )
    wallet = settings.context["spam_referrals_below_apply_referral"][0][0]
    party_less_min = settings.context["spam_referrals_below_apply_referral"][0][1]

    transaction = Transaction(wallet, txn_type_to_prepare="CREATE_REFERRAL_SET")
    transaction.build_submit_to_core()
    set_id = get_referral_code_from_event(transaction.resp.tx_hash)

    transaction = Transaction(wallet, txn_type_to_prepare="APPLY_REFERRAL_CODE", id=set_id)
    transaction.build_submit_to_core()
    avail = (
        0 if spam_protection_balanceSnapshotFrequency == "1s" else get_spam_protection_applyReferral_min_funds() - 1
    )
    assert (
        transaction.resp.data
        == f'party "{party_less_min}" does not have sufficient balance to apply referral code, required balance 1000000000000000000 available balance {avail}'
    )


@pytest.mark.full
@pytest.mark.spam
@pytest.mark.referrals
def test_exceed_max_CreateReferralSet_pre_block_reject():
    """
    A party who has submitted strictly more than spam.protection.max.CreateReferralSet CreateReferralSet transactions
    in an epoch should have any future CreateReferralSet transactions in that epoch pre-block rejected (0062-SPAM-029).
    """
    max = get_spam_protection_max_CreateReferralSet()
    wallet = settings.context["spam_referrals"][0][0]
    transaction = Transaction(wallet, txn_type_to_prepare="CREATE_REFERRAL_SET")
    transaction.build_submit_to_core()

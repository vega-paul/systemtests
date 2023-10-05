import logging
import time
import pytest
import settings
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.teamsMod import teamsMod
from modules.teamsMod.teamsMod import get_referral_code_from_event
from modules.transMod import transactionMod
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


def generate_referee(asset_threshold="equal", stake_threshold="equal", new=False):
    if stake_threshold == "equal":
        stake = get_referralProgram_minStakedVegaTokens()
    elif stake_threshold == "low":
        stake = get_referralProgram_minStakedVegaTokens() - 1
    stake_holder_profiles = [
        (f"{stake_threshold}_{asset_threshold}_referee", 1, stake),
    ]

    if asset_threshold == "equal":
        tokens = get_spam_protection_applyReferral_min_funds()
    elif asset_threshold == "low":
        tokens = get_spam_protection_applyReferral_min_funds() - 1

    return networkMod.stakeholders(
        settings.context,
        stakeholder_type=stake_holder_profiles,
        asset_to_deposit="spam_asset",
        deposit_amount=tokens,
        add_deposit_precision=False,
        force_new=new,
    )[0][0]


def generate_referer(stake_threshold="equal", new=False):
    if stake_threshold == "equal":
        stake = get_referralProgram_minStakedVegaTokens()
    elif stake_threshold == "low":
        stake = get_referralProgram_minStakedVegaTokens() - 1
    stake_holder_profiles = [
        (f"{stake_threshold}_referer", 1, get_referralProgram_minStakedVegaTokens()),
    ]
    return networkMod.stakeholders(
        settings.context, stakeholder_type=stake_holder_profiles, asset_to_deposit="spam_asset", force_new=new
    )[0][0]


@pytest.fixture(autouse=True, scope="module")
def setup():
    astsMod.create_asset(settings.context, "spam_asset", quantum=1)


def get_spam_protection_max_applyReferralCode():
    return int(networkMod.return_network_param("spam.protection.max.applyReferralCode"))


def get_spam_protection_max_CreateReferralSet():
    return int(networkMod.return_network_param("spam.protection.max.createReferralSet"))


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
    referer = generate_referer(stake_threshold="low")
    transaction = Transaction(referer, txn_type_to_prepare="REFERRAL_SET")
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
    transaction = Transaction(generate_referee(), txn_type_to_prepare="CREATE_REFERRAL_SET")
    transaction.build_submit_to_core()

    set_id = get_referral_code_from_event(transaction.resp.tx_hash)

    referer = generate_referer(stake_threshold="low")
    transaction = Transaction(referer, txn_type_to_prepare="UPDATE_REFERRAL_SET", id=set_id)
    transaction.build_submit_to_core()
    assert (
        transaction.resp.data
        == "party has insufficient associated governance tokens in their staking account to submit updateReferralSet request"
    )


@pytest.mark.full
@pytest.mark.spam
@pytest.mark.referrals
@pytest.mark.parametrize("spam_protection_balanceSnapshotFrequency", ["0s", "60s"])
def test_reject_apply_referral_codes(spam_protection_balanceSnapshotFrequency):
    """
    Given longer than spam.protection.balanceSnapshotFrequency has elapsed since a party deposited or transferred funds,
     a party who has less then spam.protection.applyReferral.min.funds in their accounts should have any
     ApplyReferralCode transactions pre-block rejected. All assets count towards this threshold and balances should be
      scaled appropriately by the assets quantum. (0062-SPAM-028).
    """

    referee = generate_referee(asset_threshold="low", new=True)
    referer = generate_referer(new=True)
    referee_pk = utils.trader_lookup(referee)
    governMod.param_change(
        settings.context,
        keyChange="spam.protection.balanceSnapshotFrequency",
        valChange=spam_protection_balanceSnapshotFrequency,
    )
    referral_code_trx = Transaction(referer, txn_type_to_prepare="CREATE_REFERRAL_SET")
    referral_code_trx.build_submit_to_core()

    referral_set_id = referral_code_trx.deterministic_id()
    transaction_apply = Transaction(referee, txn_type_to_prepare="APPLY_REFERRAL_CODE", id=referral_set_id)
    transaction_apply.build_submit_to_core()

    # before or after spam.protection.balanceSnapshotFrequency referees whose asset balance which are less will be rejected
    avail_balance = accountsMod.get_balances([referee], asset=settings.context["spam_asset"])[0]
    assert (
        transaction_apply.resp.data
        == f'party "{referee_pk}" does not have sufficient balance to apply referral code, required balance 1000000000000000000 available balance {avail_balance}'
    )

    # add another asset to meet asset threshold and apply referral code should not be rejected
    astsMod.deposit_asset(
        settings.context, trader_id=referee, amount=1, add_precision=False, asset_name="spam_asset_2", quantum=1
    )

    accountsMod.wait_for_balances_to_equal([referee], [get_spam_protection_applyReferral_min_funds()])
    transaction_apply.build_submit_to_core()

    if spam_protection_balanceSnapshotFrequency == "0s":
        assert len(transaction_apply.resp.data) == 0
    else:
        # balance updated for new asset before snapshot freq renewed so does not count
        assert (
            transaction_apply.resp.data
            == f'party "{referee_pk}" does not have sufficient balance to apply referral code, required balance 1000000000000000000 available balance 999999999999999999'
        )


@pytest.mark.full
@pytest.mark.spam
@pytest.mark.referrals
def test_CreateReferralSet_single_block_epoch():
    """
    A party who has submitted more than spam.protection.max.CreateReferralSet transactions in the current epoch plus in
    the current block, should have their transactions submitted in the current block post-block rejected (0062-SPAM-032).
    """

    max = get_spam_protection_max_CreateReferralSet()
    wallet = generate_referee()
    transaction = Transaction(wallet, txn_type_to_prepare="CREATE_REFERRAL_SET")
    pool = utils.return_pool(workers=max + 1)
    succeeded = False
    max_retries = 5
    retry = 1
    while not succeeded and retry <= max_retries:
        utils.pause_until_new_epoch()
        logging.info(f"test_CreateReferralSet_single_block_epoch try # {retry}")
        start_seq = networkMod.getEpochData().epoch.seq
        results = [(pool.apply_async(transaction.build_submit_to_core, ())) for _ in range(max + 1)]
        trx_results = [w.get() for w in results]

        assert len(trx_results) == max + 1
        blocks = transactionMod.get_transaction_event_blocks([t.tx_hash for t in trx_results])
        if len(set(blocks)) == 1:
            if len(blocks) == max:  # if only three blocks found then max+1 was pre-blocked rejected
                # check 4th trx rejected in same epoch
                if networkMod.getEpochData().epoch.seq == start_seq:
                    succeeded = True

        retry += 1
    assert succeeded, f"Failed to meet block scenario"
    pool.close()
    pool.join()


@pytest.mark.full
@pytest.mark.spam
@pytest.mark.referrals
def test_ApplyReferralCode_single_block_epoch():
    """
    A party who has submitted more than spam.protection.max.applyReferralCode transactions in the current epoch plus
     in the current block, should have their transactions submitted in the current block post-block rejected
     (0062-SPAM-036).
    """
    utils.reset_epoch(settings.context, "10s")
    max = get_spam_protection_max_applyReferralCode()
    referee = generate_referee(new=True)
    referer = generate_referer(new=True)
    set_spam_protection_balanceSnapshotFrequency("1s")
    teamsMod.wait_for_referral_balance_snapshot()

    referral_code_trx = Transaction(referer, txn_type_to_prepare="CREATE_REFERRAL_SET")
    referral_code_trx.build_submit_to_core()

    referral_set_id = referral_code_trx.deterministic_id()
    transaction_apply = Transaction(referee, txn_type_to_prepare="APPLY_REFERRAL_CODE", id=referral_set_id)

    pool = utils.return_pool(workers=max + 1)
    succeeded = False
    max_retries = 5
    retry = 1
    while not succeeded and retry <= max_retries:
        utils.pause_until_new_epoch()
        logging.info(f"test_CreateReferralSet_single_block_epoch try # {retry}")
        start_seq = networkMod.getEpochData().epoch.seq
        results = [(pool.apply_async(transaction_apply.build_submit_to_core, ())) for _ in range(max + 1)]
        trx_results = [w.get() for w in results]

        assert len(trx_results) == max + 1
        blocks = transactionMod.get_transaction_event_blocks([t.tx_hash for t in trx_results])
        if len(set(blocks)) == 1:
            if len(blocks) == max:  # if only three blocks found then max+1 was pre-blocked rejected
                # check max+1 trx rejected in same epoch
                if networkMod.getEpochData().epoch.seq == start_seq:
                    succeeded = True

        retry += 1
    assert succeeded, f"Failed to meet block scenario"
    pool.close()
    pool.join()


@pytest.mark.full
@pytest.mark.spam
@pytest.mark.referrals
def test_CreateReferralSet_multi_block_epoch():
    """
    A party who has submitted strictly more than spam.protection.max.CreateReferralSet CreateReferralSet transactions in
     an epoch should have any future CreateReferralSet transactions in that epoch pre-block rejected (0062-SPAM-029).
    """
    utils.reset_epoch(settings.context, "10s")
    max = get_spam_protection_max_CreateReferralSet()
    wallet = generate_referee()
    transaction = Transaction(wallet, txn_type_to_prepare="CREATE_REFERRAL_SET")
    pool = utils.return_pool(workers=max + 1)
    succeeded = False
    max_retries = 5
    retry = 1
    while not succeeded and retry <= max_retries:
        utils.pause_until_new_epoch()
        logging.info(f"test_CreateReferralSet_multi_block_epoch try # {retry}")
        start_seq = networkMod.getEpochData().epoch.seq

        trx_results = []
        for t in range(max + 1):
            trx_results.append(transaction.build_submit_to_core())
            utils.pause_for_n_blocks(n_blocks=1)  # ensure next trx in new block

        assert len(trx_results) == max + 1
        blocks = transactionMod.get_transaction_event_blocks([t.tx_hash for t in trx_results])
        if len(blocks) == max:  # if only max blocks found then max+1 was pre-blocked rejected
            # check 4th trx rejected in same epoch
            if networkMod.getEpochData().epoch.seq == start_seq:
                succeeded = True

        retry += 1
    assert succeeded, f"Failed to meet block scenario"
    pool.close()
    pool.join()


@pytest.mark.full
@pytest.mark.spam
@pytest.mark.referrals
def test_UpdateReferralSet_multi_block_epoch():
    """
    A party who has submitted strictly more than spam.protection.max.updateReferralSet UpdateReferralSet transactions
    in an epoch should have any future UpdateReferralSet transactions in that epoch pre-block rejected (0062-SPAM-030).
    """
    utils.reset_epoch(settings.context, "10s")
    max = get_spam_protection_max_CreateReferralSet()
    wallet = generate_referee()
    transaction = Transaction(wallet, txn_type_to_prepare="CREATE_REFERRAL_SET")
    transaction.build_submit_to_core()
    set_id = get_referral_code_from_event(transaction.resp.tx_hash)
    transaction_update = Transaction(wallet, txn_type_to_prepare="UPDATE_REFERRAL_SET", id=set_id)

    pool = utils.return_pool(workers=max + 1)
    succeeded = False
    max_retries = 5
    retry = 1
    while not succeeded and retry <= max_retries:
        utils.pause_until_new_epoch()
        logging.info(f"test_UpdateReferralSet_multi_block_epoch try # {retry}")
        start_seq = networkMod.getEpochData().epoch.seq
        s = time.time()
        trx_results = []
        for t in range(max + 1):
            trx_results.append(transaction_update.build_submit_to_core())
            utils.pause_for_n_blocks(n_blocks=1)  # ensure next trx in new block

        assert len(trx_results) == max + 1
        blocks = transactionMod.get_transaction_event_blocks([t.tx_hash for t in trx_results])
        if len(blocks) == max:  # if only max blocks found then max+1 was pre-blocked rejected
            # check 4th trx rejected in same epoch
            if networkMod.getEpochData().epoch.seq == start_seq:
                succeeded = True
                e = time.time()
                print(e - s)

        retry += 1
    assert succeeded, f"Failed to meet block scenario"
    pool.close()
    pool.join()


@pytest.mark.full
@pytest.mark.spam
@pytest.mark.referrals
def test_ApplyReferralCode_multi_block_epoch():
    """
    A party who has submitted strictly more than spam.protection.max.applyReferralCode ApplyReferralCode transactions
     in an epoch should have any future ApplyReferralCode transactions in that epoch pre-block rejected (0062-SPAM-031).
    """
    utils.reset_epoch(settings.context, "10s")
    max = get_spam_protection_max_applyReferralCode()
    referee = generate_referee()
    referer = generate_referer()
    set_spam_protection_balanceSnapshotFrequency("1s")
    teamsMod.wait_for_referral_balance_snapshot()

    referral_code_trx = Transaction(referer, txn_type_to_prepare="CREATE_REFERRAL_SET")
    referral_code_trx.build_submit_to_core()

    referral_set_id = referral_code_trx.deterministic_id()
    transaction_apply = Transaction(referee, txn_type_to_prepare="APPLY_REFERRAL_CODE", id=referral_set_id)

    pool = utils.return_pool(workers=max + 1)
    succeeded = False
    max_retries = 5
    retry = 1
    while not succeeded and retry <= max_retries:
        utils.pause_until_new_epoch()
        logging.info(f"test_ApplyReferralCode_multi_block_epoch try # {retry}")
        start_seq = networkMod.getEpochData().epoch.seq
        s = time.time()
        trx_results = []
        for t in range(max + 1):
            trx_results.append(transaction_apply.build_submit_to_core())
            utils.pause_for_n_blocks(n_blocks=1)  # ensure next trx in new block

        assert len(trx_results) == max + 1
        blocks = transactionMod.get_transaction_event_blocks([t.tx_hash for t in trx_results])
        if len(blocks) == max:  # if only max blocks found then max+1 was pre-blocked rejected
            # check max+1 trx rejected in same epoch
            if networkMod.getEpochData().epoch.seq == start_seq:
                succeeded = True
                e = time.time()
                print(e - s)

        retry += 1
    assert succeeded, f"Failed to meet block scenario"
    pool.close()
    pool.join()

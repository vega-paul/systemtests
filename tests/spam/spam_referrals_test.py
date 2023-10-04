from modules.nullchain import nullchain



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


def return_referralProgram_minStakedVegaTokens

def check_pre_block_rejected():
    submission =

def test_reject_lt_referralProgram_minStakedTokens():
    """
    A party staking less than referralProgram.minStakedTokens should have any CreateReferralSet transactions pre-block rejected (0062-SPAM-026).
    """




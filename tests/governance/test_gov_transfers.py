import pytest

from modules.acctsMod import accountsMod
from modules.govMod.governMod import GovernanceTransfer
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.rewardMod import rewardMod
from modules.transferMod import transferMod
from settings import accTypeDict



# @pytest.fixture(autouse=True)
# def setup_new_reward_asset(context):
#     """
#     avoid paying out treasury balances as rewards by setting the reward asset to something else
#     """
#     new_reward_asset = astsMod.create_asset(context, asset_name="reward_asset")
#     governMod.param_change(context, keyChange="reward.asset", valChange=new_reward_asset)

def get_account_balance(type, asset_id, account_id=None, trader=None):
    if type == "Reward":
        return int(rewardMod.get_api_asset_reward_pool(asset_id=asset_id))
    elif type == "Insurance":
        return int(accountsMod.get_market_accounts(market_id=account_id, acct_type="Insurance", asset_id=asset_id)[
            "balance"
        ])
    elif type == "General":
        return int(accountsMod.get_balances([trader], "General", asset_id))
    else:
        raise AssertionError(f"Invalid type {type}")



def test_gov_transfer_proposer_min_reqs(context):
    """
    The transfer proposer must have at a staking balance which matches or exceeds minProposerBalance network parameter
    for this proposal type (0028-GOVE-073)
    """
    minProposerBalance = int(networkMod.return_network_param(key="governance.proposal.transfer.minProposerBalance"))-1
    stake_holder_profiles = ("below_min_proposer", 1, minProposerBalance)
    less_min_balance_proposer = networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)[0][0]
    _transfer = GovernanceTransfer(
        context,
        less_min_balance_proposer,
        source_type=accTypeDict.get("Reward")["Name"],
        amount=1,
        destination_type=accTypeDict.get("Insurance")["Name"],
    )
    _transfer.propose(less_min_balance_proposer, proposal_exception_expected=True)
    assert not _transfer.success
    assert "proposer have insufficient governance token" in _transfer.error_details


@pytest.mark.parametrize(
    "source, destination",
    [
        ("Reward", "General"),
        ("Reward", "Insurance"),
        ("Insurance", "General"),
        ("Insurance", "Reward"),
        ("Insurance", "Insurance"),
    ],
)
def test_gov_transfer_one_off(context, proposer, source, destination):
    """
    Proposals are either permitted or rejected according to the following source/destination combinations.
    (0028-GOVE-075)
    """

    source_type = accTypeDict.get(source)["Name"]
    destination_type = accTypeDict.get(destination)["Name"]
    _transfer = GovernanceTransfer(
        context,
        proposer,
        source_type=source_type,
        destination_type=destination_type,
    )
    pre_source_balance = _transfer.get_account_balance(source_type, _transfer.source)
    pre_destination_balance = _transfer.get_account_balance(destination_type, _transfer.destination)

    _transfer.propose(proposer)
    assert _transfer.success
    transferMod.confirm_transfer(search_id=_transfer.id)

    # confirm balances received
    post_source_balance = _transfer.get_account_balance(source_type)
    post_destination_balance = _transfer.get_account_balance(destination_type)
    assert post_source_balance == pre_source_balance - _transfer.amount
    assert post_destination_balance == pre_destination_balance + _transfer.amount

def test_gov_transfer_one_off_reward_general(context, proposer):
    """
    Proposals are either permitted or rejected according to the following source/destination combinations.
    (0028-GOVE-075)
    """


    source_type = accTypeDict.get("Reward")["Name"]
    destination_type = accTypeDict.get("General")["Name"]
    _transfer = GovernanceTransfer(
        context,
        proposer,
        source_type=source_type,
        destination_type=destination_type,
        destination=proposer
    )
    pre_source_balance = _transfer.get_source_account_balance(source_type, _transfer.source)
    pre_destination_balance = _transfer.get_destination_account_balance(destination_type, _transfer.destination)

    _transfer.propose(proposer)
    assert _transfer.success
    transferMod.confirm_transfer(search_id=_transfer.id)

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance(source_type)
    post_destination_balance = _transfer.get_destination_account_balance(destination_type)
    assert post_source_balance == pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == pre_destination_balance + _transfer.calc_transfer_amount



def test_gov_transfer_one_off_reward_insurance(context, proposer, market):
    """
    Proposals are either permitted or rejected according to the following source/destination combinations.
    (0028-GOVE-075)
    """

    curr_market_details = marketsTrading.get_market(market)
    market_asset_id = curr_market_details["tradableInstrument"]["instrument"]["future"]["settlementAsset"]


    curr_market_details = marketsTrading.get_market(market)
    asset_id = curr_market_details["tradableInstrument"]["instrument"]["future"]["settlementAsset"]
    source_type = accTypeDict.get("Reward")["Name"]
    destination_type = accTypeDict.get("Insurance")["Name"]
    _transfer = GovernanceTransfer(
        context,
        proposer,
        source_type=source_type,
        destination_type=destination_type,
        destination=market,
        asset_id=market_asset_id,

    )
    pre_source_balance = _transfer.get_source_account_balance(source_type)
    pre_destination_balance = _transfer.get_destination_account_balance(destination_type)

    _transfer.propose(proposer)
    assert _transfer.success
    transferMod.confirm_transfer(search_id=_transfer.id)

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance(source_type)
    post_destination_balance = _transfer.get_destination_account_balance(destination_type)
    assert post_source_balance == pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == pre_destination_balance + _transfer.calc_transfer_amount



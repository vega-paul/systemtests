import logging

import pytest

from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.govMod.governMod import GovernanceTransfer
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.rewardMod import rewardMod
from modules.transferMod import transferMod
from settings import accTypeDict


@pytest.fixture(autouse=True)
def check_nps(context):

    minclose = networkMod.get_network_param("governance.proposal.transfer.minClose").network_parameter.value
    minEnact = networkMod.get_network_param("governance.proposal.transfer.minEnact").network_parameter.value
    logging.info(f"governance.proposal.transfer.min* {minclose=} {minEnact}")

    assetname = "gov_transfer_asset"
    astsMod.create_asset(context, asset_name=assetname)



@pytest.fixture()
def transfer_asset(context):
    assetname = "gov_transfer_asset"
    astsMod.create_asset(context, asset_name=assetname)
    asset_id = context[assetname]
    return asset_id

@pytest.fixture()
def transfer_market(context):
    return governMod.market(context, prefix="gov_transfer_market", asset_to_use="gov_transfer_asset")

@pytest.fixture()
def transfer_market2(context):
    return governMod.market(context, prefix="gov_transfer_market2", asset_to_use="gov_transfer_asset")

@pytest.fixture()
def treasury_funding(context):
    """
    Transfers from global reward will need to run this fuxture to setup an alternative (to VEGA) token for
    treasury transfers
    """
    assetname = "gov_transfer_asset"
    marketsTrading.traders(
        context,
        deposit=True,
        update_balance=True,
        asset_to_deposit=assetname,
        deposit_amount=100_000_000,
        trader_type="treasury_depositor",
    )

    rewardMod.fund_global_reward_account(
        context=context, token_amount=100, asset_id=context[assetname], from_account=context["treasury_depositor"][0]
    )


@pytest.fixture()
def general_funding(context):
    assetname = "gov_transfer_asset"
    marketsTrading.traders(
        context,
        deposit=True,
        update_balance=True,
        asset_to_deposit=assetname,
        deposit_amount=1,
        trader_type="gov_transfer_party",
    )
    return context["gov_transfer_party"][0]



@pytest.mark.gov_transfers
def test_gov_transfer_proposer_min_reqs(context, transfer_market):
    """
    The transfer proposer must have at a staking balance which matches or exceeds minProposerBalance network parameter
    for this proposal type (0028-GOVE-073)
    """
    minProposerBalance = int(networkMod.return_network_param(key="governance.proposal.transfer.minProposerBalance")) - 1
    stake_holder_profiles = ("below_min_proposer", 1, minProposerBalance)
    less_min_balance_proposer = networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)[0][0]
    _transfer = GovernanceTransfer(
        context,
        less_min_balance_proposer,
        source_type="Reward",
        asset_id=context["gov_transfer_asset"],
        amount=1,
        destination_type="Insurance",
        destination=transfer_market
    )
    _transfer.propose(less_min_balance_proposer, proposal_exception_expected=True)
    assert not _transfer.success
    assert "proposer have insufficient governance token" in _transfer.error_details



@pytest.mark.gov_transfers
def test_gov_transfer_one_off_reward_general(context, proposer, general_funding, treasury_funding):
    """
    Proposals are either permitted or rejected according to the following source/destination combinations.
    (0028-GOVE-075)
    Governance transfer proposal and all associated data are returned via the governance APIs (0028-GOVE-074)
    """

    _transfer = GovernanceTransfer(
        context,
        proposer,
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=context["gov_transfer_asset"],
    )
    pre_source_balance = _transfer.get_source_account_balance(_transfer.source_type)
    pre_destination_balance = _transfer.get_destination_account_balance(_transfer.destination_type)

    _transfer.propose(proposer)
    _transfer.confirm_transfer()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance(_transfer.source_type)
    post_destination_balance = _transfer.get_destination_account_balance(_transfer.destination_type)
    assert post_source_balance == pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == pre_destination_balance + _transfer.calc_transfer_amount


@pytest.mark.gov_transfers
def test_gov_transfer_one_off_insurance_general(context, proposer, transfer_market, general_funding):
    """
    Proposals are either permitted or rejected according to the following source/destination combinations.
    (0028-GOVE-075)
    """

    _transfer = GovernanceTransfer(
        context,
        proposer,
        source_type="Insurance",
        source=transfer_market,
        destination_type="General",
        destination=general_funding,
        asset_id=context["gov_transfer_asset"],
    )
    pre_source_balance = _transfer.get_source_account_balance(_transfer.source_type)
    pre_destination_balance = _transfer.get_destination_account_balance(_transfer.destination_type)

    _transfer.propose(proposer)
    _transfer.confirm_transfer()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance(_transfer.source_type)
    post_destination_balance = _transfer.get_destination_account_balance(_transfer.destination_type)
    assert post_source_balance == pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == pre_destination_balance + _transfer.calc_transfer_amount



@pytest.mark.gov_transfers
def test_gov_transfer_one_off_reward_insurance_reward(context, proposer, transfer_market, treasury_funding):
    """
    Proposals are either permitted or rejected according to the following source/destination combinations.
    (0028-GOVE-075)
    """

    # transfer from reward to insurance

    _transfer = GovernanceTransfer(
        context,
        proposer,
        source_type="Reward",
        destination_type="Insurance",
        destination=transfer_market,
        asset_id=context["gov_transfer_asset"],
    )
    pre_source_balance = _transfer.get_source_account_balance(_transfer.source_type)
    pre_destination_balance = _transfer.get_destination_account_balance(_transfer.destination_type)

    _transfer.propose(proposer)
    _transfer.confirm_transfer()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance(_transfer.source_type)
    post_destination_balance = _transfer.get_destination_account_balance(_transfer.destination_type)
    assert post_source_balance == pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == pre_destination_balance + _transfer.calc_transfer_amount

    # now transfer back to insurance

    _transfer = GovernanceTransfer(
        context,
        proposer,
        source_type="Insurance",
        source=transfer_market,
        destination_type="Reward",
        asset_id=context["gov_transfer_asset"],
    )
    pre_source_balance = _transfer.get_source_account_balance(_transfer.source_type)
    pre_destination_balance = _transfer.get_destination_account_balance(_transfer.destination_type)

    _transfer.propose(proposer)
    _transfer.confirm_transfer()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance(_transfer.source_type)
    post_destination_balance = _transfer.get_destination_account_balance(_transfer.destination_type)
    assert post_source_balance == pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == pre_destination_balance + _transfer.calc_transfer_amount

@pytest.mark.gov_transfers
def test_gov_transfer_one_off_reward_insurance_insurance(context, proposer, transfer_market, transfer_market2, treasury_funding):
    """
    Proposals are either permitted or rejected according to the following source/destination combinations.
    (0028-GOVE-075)
    """

    # transfer from reward to insurance

    _transfer = GovernanceTransfer(
        context,
        proposer,
        source_type="Reward",
        destination_type="Insurance",
        destination=transfer_market,
        asset_id=context["gov_transfer_asset"],
    )
    pre_source_balance = _transfer.get_source_account_balance(_transfer.source_type)
    pre_destination_balance = _transfer.get_destination_account_balance(_transfer.destination_type)

    _transfer.propose(proposer)
    _transfer.confirm_transfer()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance(_transfer.source_type)
    post_destination_balance = _transfer.get_destination_account_balance(_transfer.destination_type)
    assert post_source_balance == pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == pre_destination_balance + _transfer.calc_transfer_amount

    # now transfer back to insurance

    _transfer = GovernanceTransfer(
        context,
        proposer,
        source_type="Insurance",
        source=transfer_market,
        destination_type="Insurance",
        destination=transfer_market2,
        asset_id=context["gov_transfer_asset"],

    )
    pre_source_balance = _transfer.get_source_account_balance(_transfer.source_type)
    pre_destination_balance = _transfer.get_destination_account_balance(_transfer.destination_type)

    _transfer.propose(proposer)
    _transfer.confirm_transfer()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance(_transfer.source_type)
    post_destination_balance = _transfer.get_destination_account_balance(_transfer.destination_type)
    assert post_source_balance == pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == pre_destination_balance + _transfer.calc_transfer_amount



@pytest.mark.parametrize("type, source_destination",
                         [("Unspecified", "source"),
                          ("Unspecified", "destination")])
def test_gov_transfer_invalid_source_def(context, proposer, type, source_destination, transfer_market):
    """
    Invalid source and destination account types will cause the proposal to reject (0028-GOVE-077)
    """

    if source_destination == "source":
        source_type = type
        source = transfer_market
        destination_type = "Insurance"
        destination = transfer_market
    else:
        destination_type = type
        destination = transfer_market
        source_type = "Insurance"
        source = transfer_market


    _transfer = GovernanceTransfer(
        context,
        proposer,
        source_type=source_type,
        source=source,
        destination_type=destination_type,
        destination=destination,
        asset_id=context["gov_transfer_asset"],
    )
    _transfer.propose(proposer, wallet_exception_expected=True)




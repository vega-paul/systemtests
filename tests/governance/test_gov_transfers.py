import itertools
import logging
import uuid

import pytest
from google.protobuf.json_format import MessageToJson

import settings
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.govMod.governMod import GovernanceTransfer
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.rewardMod import rewardMod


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
        deposit_amount=10,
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
        destination=transfer_market,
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
    Source can be left blank for a transfer type of Network Treasury (0028-GOVE-079)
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
def test_gov_transfer_one_off_reward_insurance_insurance(
    context, proposer, transfer_market, transfer_market2, treasury_funding
):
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


@pytest.mark.gov_transfers
def test_gov_transfer_invalid_types(context, asset, proposer):
    """
    Invalid source and destination account types will cause the proposal to reject (0028-GOVE-077)
    """

    # first identify all the valid combos
    permitted = [
        ("Reward", "General"),
        ("Insurance", "Insurance"),
        ("Insurance", "General"),
        ("Insurance", "Reward"),
        ("Reward", "Insurance"),
    ]

    # grab all account types
    account_types = [type for type in settings.accTypeDict]

    # now iterate over all available account types and build combos
    all_combos = list(itertools.product(account_types, account_types))
    invalid_combos = set(all_combos) - set(permitted)

    for invalid_combo in invalid_combos:
        source_type = invalid_combo[0]
        destination_type = invalid_combo[1]

        random_uuid = f"{uuid.uuid4()}"

        _transfer = GovernanceTransfer(
            context,
            proposer=proposer,
            asset_id=asset,
            source_type=source_type,
            source=random_uuid,
            destination=random_uuid,
            destination_type=destination_type,
            calc_balances=False,
        )

        # sometimes submission does not contain any invalid type - thats ok
        submission_trx_str = MessageToJson(_transfer.generate_submission(), including_default_value_fields=True)
        logging.info(f"Submitting {source_type=} {destination_type=}")

        # submission contains both types - lets submit
        _transfer.propose(proposer, wallet_exception_expected=True)
        assert any(err in _transfer.wallet_exception for err in ["is required", "is not a valid value"])
        assert any(field in _transfer.wallet_exception for field in ["source_type", "destination_type"])


def test_governance_transfer_invalid_fields(context, proposer, transfer_market):
    """
    For transfer source types of Market Insurance the source must be a valid market ID else is rejected 0028-GOVE-081
    """
    invalid_market_address = context["pubkeys"][proposer]
    _transfer = GovernanceTransfer(
        context,
        proposer,
        source_type="Insurance",
        source=invalid_market_address,
        destination_type="General",
        destination=proposer,
        asset_id=context["gov_transfer_asset"],
        calc_balances=False,
    )
    _transfer.propose(proposer, proposal_exception_expected=True)
    assert f"account does not exist: {invalid_market_address}" in _transfer.error_details

    _transfer = GovernanceTransfer(
        context,
        proposer,
        source_type="Insurance",
        source=transfer_market,
        destination_type="Insurance",
        destination=invalid_market_address,
        asset_id=context["gov_transfer_asset"],
        calc_balances=False,
    )
    _transfer.propose(proposer, proposal_exception_expected=True)
    assert f"account does not exist: {invalid_market_address}" in _transfer.error_details


def test_governance_transfer_amounts(context, asset, proposer, transfer_market, general_funding):
    """
    Transfer amounts will be accepted and processed in asset precision 0028-GOVE-083
    """
    full_precision_amount = 123456789012345678

    _transfer = GovernanceTransfer(
        context,
        proposer,
        amount=full_precision_amount,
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




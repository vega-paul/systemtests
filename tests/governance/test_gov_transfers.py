import calendar
import itertools
import json
import logging
import secrets
import time
import uuid

import math
import pytest

import settings
from decorators import timefunc
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.govMod.governMod import GovernanceTransfer
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.rewardMod import rewardMod
from modules.transferMod import transferMod
from modules.utils import utils

random_key = secrets.token_hex(64)


@pytest.fixture(autouse=True, scope="module")
def setup_governance_asset():
    astsMod.create_asset(settings.context, asset_name="gov_transfer_asset")
    prev_spam = networkMod.get_network_param("spam.protection.max.proposals").network_parameter.value
    governMod.param_change(settings.context, keyChange="spam.protection.max.proposals", valChange="999")
    yield
    governMod.param_change(settings.context, keyChange="spam.protection.max.proposals", valChange=prev_spam)


@pytest.fixture(scope="module")
def transfer_asset():
    assetname = "gov_transfer_asset"
    astsMod.create_asset(settings.context, asset_name=assetname)
    asset_id = settings.context[assetname]
    return asset_id


@timefunc
@pytest.fixture(scope="module")
def transfer_market():
    return governMod.market(settings.context, prefix="gov_transfer_market", asset_to_use="gov_transfer_asset")


@timefunc
@pytest.fixture(scope="module")
def transfer_market2():
    return governMod.market(settings.context, prefix="gov_transfer_market2", asset_to_use="gov_transfer_asset")


@timefunc
@pytest.fixture(scope="module")
def treasury_funding():
    """
    Transfers from global reward will need to run this fuxture to setup an alternative (to VEGA) token for
    treasury transfers
    """
    assetname = "gov_transfer_asset"
    marketsTrading.traders(
        settings.context,
        deposit=True,
        update_balance=True,
        asset_to_deposit=assetname,
        deposit_amount=100_000,
        trader_type="treasury_depositor",
    )

    rewardMod.fund_global_reward_account(
        context=settings.context,
        token_amount=100,
        asset_id=settings.context[assetname],
        from_account=settings.context["treasury_depositor"][0],
    )


@timefunc
@pytest.fixture(scope="module")
def general_funding():
    assetname = "gov_transfer_asset"
    return marketsTrading.traders(
        settings.context,
        deposit=True,
        update_balance=True,
        asset_to_deposit=assetname,
        deposit_amount=0.00055,
        trader_type="gov_transfer_party",
    )[0]


@pytest.mark.full
@pytest.mark.gov_transfers
def test_gov_transfer_proposer_min_reqs(transfer_market):
    """
    The transfer proposer must have at a staking balance which matches or exceeds minProposerBalance network parameter
    for this proposal type (0028-GOVE-073)
    """

    min_proposer_balance = (
        int(networkMod.return_network_param(key="governance.proposal.transfer.minProposerBalance")) - 1
    )
    stake_holder_profiles = ("below_min_proposer", 1, min_proposer_balance)
    less_min_balance_proposer = networkMod.stakeholders(settings.context, stakeholder_type=stake_holder_profiles)[0][0]
    _transfer = GovernanceTransfer(
        source_type="Reward",
        asset_id=settings.context["gov_transfer_asset"],
        amount=1,
        destination_type="Insurance",
        destination=transfer_market,
    )
    _transfer.propose(less_min_balance_proposer, proposal_exception_expected=True)
    assert not _transfer.success
    assert "proposer have insufficient governance token" in _transfer.error_details


@pytest.mark.full
@pytest.mark.gov_transfers
def test_gov_transfer_one_off_reward_general(proposer, general_funding, treasury_funding):
    """
    A proposal to transfer tokens between Network treasury and Party general account(s) is valid (0028-GOVE-128)
    Governance transfer proposal and all associated data are returned via the governance APIs (0028-GOVE-074)
    Source can be left blank for a transfer type of Network Treasury (0028-GOVE-079)

    For enacted proposals a token transfer will occur at the time of enactment between the source and destination
    account if sufficient tokens are held in the source account. A transaction result event will show the successful
    transfer between two accounts (0028-GOVE-094)

    A proposal to transfer tokens between Network treasury and Party general account(s) is valid (0028-GOVE-128)

    """

    _transfer = GovernanceTransfer(
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance()
    post_destination_balance = _transfer.get_destination_account_balance()
    assert post_source_balance == _transfer.pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == _transfer.pre_destination_balance + _transfer.calc_transfer_amount


@pytest.mark.full
@pytest.mark.gov_transfers
def test_gov_transfer_one_off_insurance_general(proposer, transfer_market, general_funding):
    """
    A proposal to transfer tokens between Market insurance pool account and Party account(s) is valid (0028-GOVE-120)

    """

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=transfer_market,
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance()
    post_destination_balance = _transfer.get_destination_account_balance()
    assert post_source_balance == _transfer.pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == _transfer.pre_destination_balance + _transfer.calc_transfer_amount


@pytest.mark.full
@pytest.mark.gov_transfers
def test_gov_transfer_one_off_reward_insurance_reward(proposer, transfer_market, treasury_funding):
    """
    A proposal to transfer tokens between Market insurance pool account and Network treasury is valid 0028-GOVE-132

    """

    # transfer from reward to insurance

    _transfer = GovernanceTransfer(
        source_type="Reward",
        destination_type="Insurance",
        destination=transfer_market,
        asset_id=settings.context["gov_transfer_asset"],
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance()
    post_destination_balance = _transfer.get_destination_account_balance()
    assert post_source_balance == _transfer.pre_source_balance - int(_transfer.calc_transfer_amount)
    assert post_destination_balance == _transfer.pre_destination_balance + int(_transfer.calc_transfer_amount)

    # now transfer back to insurance

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=transfer_market,
        destination_type="Reward",
        asset_id=settings.context["gov_transfer_asset"],
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance()
    post_destination_balance = _transfer.get_destination_account_balance()
    assert post_source_balance == _transfer.pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == _transfer.pre_destination_balance + _transfer.calc_transfer_amount


@pytest.mark.full
@pytest.mark.gov_transfers
def test_gov_transfer_one_off_reward_insurance_insurance(proposer, transfer_market, transfer_market2, treasury_funding):
    """
    A proposal to transfer tokens between Market insurance pool account and Market insurance pool account is valid (0028-GOVE-122)
    A proposal to transfer tokens between Network treasury and market insurance pool account is valid (0028-GOVE-119)
    """

    # transfer from reward to insurance

    _transfer = GovernanceTransfer(
        source_type="Reward",
        destination_type="Insurance",
        destination=transfer_market,
        asset_id=settings.context["gov_transfer_asset"],
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance()
    post_destination_balance = _transfer.get_destination_account_balance()
    assert post_source_balance == _transfer.pre_source_balance - int(_transfer.calc_transfer_amount)
    assert post_destination_balance == _transfer.pre_destination_balance + int(_transfer.calc_transfer_amount)

    # now transfer back to insurance

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=transfer_market,
        destination_type="Insurance",
        destination=transfer_market2,
        asset_id=settings.context["gov_transfer_asset"],
    )
    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance()
    post_destination_balance = _transfer.get_destination_account_balance()
    assert post_source_balance == _transfer.pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == _transfer.pre_destination_balance + _transfer.calc_transfer_amount


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2327")
@pytest.mark.full
@pytest.mark.gov_transfers
def test_gov_transfer_invalid_types(asset, proposer):
    """
    Governance transfer proposals with invalid source or destination account types will get rejected by the blockchain. (0028-GOVE-077)
    Destination Type can be any of the predefined types in the above table (0028-GOVE-086)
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
            asset_id=asset,
            source_type=source_type,
            source=random_uuid,
            destination=random_uuid,
            destination_type=destination_type,
            calc_balances=False,
            get_balances=False,
        )
        # sometimes submission does not contain any invalid type - thats ok
        logging.info(f"Submitting {source_type=} {destination_type=}")

        # submission contains both types - lets submit

        _transfer.propose(proposer, wallet_exception_expected=True)
        assert any(
            err in _transfer.wallet_exception
            for err in ["Insurance not found for market", "is required", "is not a valid value"]
        )
        assert any(field in _transfer.wallet_exception for field in ["source_type", "destination_type"])


@pytest.mark.full
@pytest.mark.future
@pytest.mark.gov_transfers
def test_governance_transfers_market_types(proposer, treasury_funding):
    """
    Transfers can occur for terminated markets (0028-GOVE-096)
    """
    _market = governMod.Market(settings.context, proposer, assetId=settings.context["gov_transfer_asset"])
    _market.propose(proposer)

    # pending market
    _transfer = GovernanceTransfer(
        source_type="Reward",
        destination_type="Insurance",
        destination=_market.id,
        asset_id=settings.context["gov_transfer_asset"],
    )
    _transfer.propose(proposer)
    marketsTrading.wait_for_market_state(_market.id, "STATE_PENDING")
    _transfer.confirm_transfer_persisted()

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=_market.id,
        destination_type="Reward",
        asset_id=settings.context["gov_transfer_asset"],
    )
    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    ordersMod.reset_market(settings.context, _market.id, asset_to_use="gov_transfer_asset")

    # terminated
    _market.data_sources.send_message(
        pubkey=_market.data_sources.term_public_key, message={_market.data_sources.term_key_name: "True"}
    )
    marketsTrading.wait_for_market_terminated(_market.id, 5)

    _transfer = GovernanceTransfer(
        source_type="Reward",
        destination_type="Insurance",
        destination=_market.id,
        asset_id=settings.context["gov_transfer_asset"],
    )
    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=_market.id,
        destination_type="Reward",
        asset_id=settings.context["gov_transfer_asset"],
    )
    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()


@pytest.mark.full
@pytest.mark.gov_transfers
def test_governance_transfer_invalid_market_account(proposer, transfer_market):
    """
    For proposal source/destination types of Market Insurance the source/destination must be a valid marketID else the proposal is rejected by the blockchain. (0028-GOVE-081)
    For transfer source types of Market Insurance the destination must be a valid market ID else is rejected (0028-GOVE-091)
    Destination must be a valid Vega public key for a transfer type of Party else is rejected (0028-GOVE-089)
    Source and destination type cannot be the same value else the proposal will be rejected (0028-GOVE-087)
    Transfers can be proposed between market insurance accounts but source and destination accounts cannot be the same
    value else the proposal will be rejected (0028-GOVE-088)

    """
    invalid_market_address = settings.context["pubkeys"][proposer]

    # 0028-GOVE-088
    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=invalid_market_address,
        destination_type="General",
        destination=proposer,
        asset_id=settings.context["gov_transfer_asset"],
        calc_balances=False,
        get_balances=False,
    )
    _transfer.propose(proposer, proposal_exception_expected=True)

    assert f"account does not exist: {invalid_market_address}" in _transfer.error_details

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=transfer_market,
        destination_type="Insurance",
        destination=invalid_market_address,
        asset_id=settings.context["gov_transfer_asset"],
        calc_balances=False,
        get_balances=False,
    )
    _transfer.propose(proposer)
    _transfer.get_transfer_event("STATUS_REJECTED")
    _transfer.check_transfer_event()
    assert (
        f"account does not exists: {settings.accTypeDict.get('Insurance')['Name']}, {_transfer.asset_id}, {invalid_market_address}"
        in _transfer.transfer_event["reason"]
    )

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=transfer_market,
        destination_type="Insurance",
        destination="",
        asset_id=settings.context["gov_transfer_asset"],
        calc_balances=False,
        get_balances=False,
    )
    _transfer.propose(proposer)
    _transfer.get_transfer_event("STATUS_REJECTED")
    _transfer.check_transfer_event()
    assert (
        f"account does not exists: {settings.accTypeDict.get('Insurance')['Name']}, {settings.context['gov_transfer_asset']}"
        in _transfer.transfer_event["reason"]
    )

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source="",
        destination_type="Insurance",
        destination=transfer_market,
        asset_id=settings.context["gov_transfer_asset"],
        calc_balances=False,
        get_balances=False,
    )
    _transfer.propose(proposer, proposal_exception_expected=True, state="Rejected")
    assert f"account does not exist: !*{_transfer.asset_id}" in _transfer.error_details

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=random_key,
        destination_type="Insurance",
        destination=transfer_market,
        asset_id=settings.context["gov_transfer_asset"],
        calc_balances=False,
        get_balances=False,
    )
    _transfer.propose(proposer, proposal_exception_expected=True, state="Rejected")
    assert f"account does not exist: {random_key}*{_transfer.asset_id}" in _transfer.error_details

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=transfer_market,
        destination_type="Insurance",
        destination=random_key,
        asset_id=settings.context["gov_transfer_asset"],
        calc_balances=False,
        get_balances=False,
    )
    _transfer.propose(proposer)
    _transfer.get_transfer_event("STATUS_REJECTED")
    _transfer.check_transfer_event()
    assert (
        f"account does not exists: {settings.accTypeDict.get('Insurance')['Name']}, {settings.context['gov_transfer_asset']}, {random_key}"
        in _transfer.transfer_event["reason"]
    )

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=transfer_market,
        destination_type="Insurance",
        destination=transfer_market,
        asset_id=settings.context["gov_transfer_asset"],
        calc_balances=False,
        already_scaled=True,
        get_balances=False,
    )

    _transfer.propose(proposer, wallet_exception_expected=True)
    assert (
        f"proposal_submission.terms.change.new_transfer.changes.destination (is not a valid value)"
        in _transfer.wallet_exception
    )


@pytest.mark.full
@pytest.mark.gov_transfers
def test_governance_transfer_invalid_asset(proposer, treasury_funding, transfer_market):
    """
    Asset specified must be a valid asset address else proposal is rejected (0028-GOVE-084)
    """
    invalid_asset_valid_address = settings.context["pubkeys"][proposer]

    _transfer = GovernanceTransfer(
        source_type="Reward",
        destination_type="Insurance",
        destination=transfer_market,
        asset_id=invalid_asset_valid_address,
        calc_balances=False,
        get_balances=False,
        already_scaled=True,
    )

    _transfer.propose(proposer, proposal_exception_expected=True, state="Rejected")
    assert f"account does not exist: !*{invalid_asset_valid_address}" in _transfer.error_details

    _transfer = GovernanceTransfer(
        source_type="Reward",
        destination_type="Insurance",
        destination=transfer_market,
        asset_id=random_key,
        calc_balances=False,
        get_balances=False,
        already_scaled=True,
    )

    _transfer.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert f"account does not exist: !*{random_key}" in _transfer.error_details

    _transfer = GovernanceTransfer(
        source_type="Reward",
        destination_type="Insurance",
        destination=transfer_market,
        asset_id="",
        calc_balances=False,
        get_balances=False,
        already_scaled=True,
    )

    _transfer.propose(proposer, state="Rejected", wallet_exception_expected=True)
    assert "proposal_submission.terms.change.new_transfer.changes.asset (is required)" in _transfer.wallet_exception


@pytest.mark.full
@pytest.mark.gov_transfers
def test_governance_transfer_invalid_party(proposer, transfer_market):
    """
    Destination must be a valid Vega public key for a transfer type of Party else is rejected (0028-GOVE-089)
    Note: A valid vega public key is a hex string with length 64
    """
    # not a party but a valid public key
    valid_party_address = settings.context["gov_transfer_asset"]

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=transfer_market,
        destination_type="General",
        destination=valid_party_address,
        asset_id=settings.context["gov_transfer_asset"],
        calc_balances=False,
        get_balances=False,
        already_scaled=True,
    )

    _transfer.propose(proposer)
    _transfer.get_transfer_event("STATUS_DONE")
    _transfer.check_transfer_event()

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=transfer_market,
        destination_type="General",
        destination=random_key,
        asset_id=settings.context["gov_transfer_asset"],
        calc_balances=False,
        get_balances=False,
        already_scaled=True,
    )

    _transfer.propose(proposer, wallet_exception_expected=True)
    assert (
        f"proposal_submission.terms.change.new_transfer.changes.destination (should be a valid vega public key)"
        in _transfer.wallet_exception
    )

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=transfer_market,
        destination_type="General",
        destination="",
        asset_id=settings.context["gov_transfer_asset"],
        calc_balances=False,
        get_balances=False,
        already_scaled=True,
    )

    _transfer.propose(proposer, wallet_exception_expected=True)
    assert (
        f"proposal_submission.terms.change.new_transfer.changes.destination (should be a valid vega public key, is not a valid value)"
        in _transfer.wallet_exception
    )


@pytest.mark.full
@pytest.mark.gov_transfers
@pytest.mark.parametrize("fraction_of_balance", [1.01, 0, -0.01, "A"])
def test_governance_transfer_fraction_of_balance(proposer, general_funding, treasury_funding, fraction_of_balance):
    """
    Fraction of balance must be submitted as a positive (else will cause the proposal to reject) and will be processed
    as a fraction of the source accounts balance (0028-GOVE-085)
    """
    _transfer = GovernanceTransfer(
        fraction_of_balance=fraction_of_balance,
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
        calc_balances=False,
    )

    _transfer.propose(proposer, wallet_exception_expected=True)
    assert any(
        err in _transfer.wallet_exception
        for err in [
            "proposal_submission.terms.change.new_transfer.changes.fraction_of_balance (must be positive)",
            "proposal_submission.terms.change.new_transfer.changes.fraction_of_balance (is not a valid value)",
            "proposal_submission.terms.change.new_transfer.changes.fraction_of_balance (must be less than or equal to 1)",
        ]
    )


@pytest.mark.full
@pytest.mark.gov_transfers
@pytest.mark.parametrize(
    "amount_source, amount, fraction_of_balance, network_max_amount, network_max_fraction, calc_transfer_amount",
    [
        ("amount", 100, 0.1, 100000000000000000000, 1, 100),
        (
            "fraction_of_source_balance",
            100000000000000000000,
            0.0001,
            100000000000000000000,
            1,
            9999999999999999,
        ),
        ("network_max_amount", 100000000000000000000, 0.23, 500000000000000, 1, 500000000000000),
        (
            "network_fraction_of_source_balance",
            100000000000000000000,
            0.23,
            100000000000000000000,
            0.0005,
            49994749999999999,
        ),
    ],
)
def test_governance_transfer_amounts_best_effort(
    asset,
    proposer,
    treasury_funding,
    general_funding,
    amount_source,
    amount,
    fraction_of_balance,
    network_max_amount,
    network_max_fraction,
    calc_transfer_amount,
):
    """
    Transfer amounts will be accepted and processed in asset precision 0028-GOVE-083

    If the type of transfer is “Best effort” then the transfer amount is derived from the minimum of
    proposal.fraction_of_balance * source.balance, proposal.amount, NETWORK_MAX_AMOUNT, NETWORK_MAX_FRACTION *
    source.balance. The transfer is recorded in Vega ledger movements even if the amount is derived as zero
    (0028-GOVE-100)

    Type value can only hold “all or nothing" or "best effort” (0028-GOVE-082)
    """

    # Network Amount may be reqd to change for calcs so check for that
    actual_network_max_amount = int(
        networkMod.get_network_param("governance.proposal.transfer.maxAmount").network_parameter.value
    )
    if str(network_max_amount) != str(actual_network_max_amount):
        governMod.param_change(
            settings.context, keyChange="governance.proposal.transfer.maxAmount", valChange=network_max_amount
        )

    # Network Fraction may be reqd to change for calcs so check for that
    actual_network_max_fraction = networkMod.get_network_param(
        "governance.proposal.transfer.maxFraction"
    ).network_parameter.value
    if str(network_max_fraction) != str(actual_network_max_fraction):
        governMod.param_change(
            settings.context, keyChange="governance.proposal.transfer.maxFraction", valChange=network_max_fraction
        )

    _transfer = GovernanceTransfer(
        amount=amount,
        transfer_type="Best_Effort",
        fraction_of_balance=fraction_of_balance,
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance()
    post_destination_balance = _transfer.get_destination_account_balance()
    assert math.isclose(post_source_balance, _transfer.pre_source_balance - int(_transfer.calc_transfer_amount))
    assert math.isclose(
        post_destination_balance, _transfer.pre_destination_balance + int(_transfer.calc_transfer_amount)
    )


@pytest.mark.full
@pytest.mark.gov_transfers
@pytest.mark.parametrize(
    "amount_source, amount, fraction_of_balance, network_max_amount, network_max_fraction, calc_transfer_amount",
    [
        ("amount", 100, 0.1, 100000000000000000000, 1, 100),
        (
            "fraction_of_source_balance",
            100000000000000000000,
            0.0001,
            100000000000000000000,
            1,
            9999999999999999,
        ),
    ],
)
def test_governance_transfer_amounts_all_or_nothing(
    asset,
    proposer,
    treasury_funding,
    general_funding,
    amount_source,
    amount,
    fraction_of_balance,
    network_max_amount,
    network_max_fraction,
    calc_transfer_amount,
):
    """
    If the type of transfer is “All or nothing” then the minimum of either fraction_of_balance * source_balance and
    the transfer amount is transfers between accounts. The transfer is recorded in Vega ledger movements even if the
    amount is derived as zero (0028-GOVE-099)

    Type value can only hold “all or nothing" or "best effort” (0028-GOVE-082)
    """

    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=amount,
        fraction_of_balance=fraction_of_balance,
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
        already_scaled=True,
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    # Confirm balances received
    # We do need to wait for expected global balance here as the test iteration speed sometimes does not allow time
    # for the datandoe to refresh the global balance after the previous transfer

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance()
    post_destination_balance = _transfer.get_destination_account_balance()
    assert post_source_balance == _transfer.pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == _transfer.pre_destination_balance + _transfer.calc_transfer_amount


@pytest.mark.full
@pytest.mark.gov_transfers
def test_governance_transfer_one_off_delivery(proposer, treasury_funding, general_funding):
    """
    If the proposal is one off it can define a time for delivery. Whenever the block time is after the delivery
    time, the transfer will execute. If there is no delivery time the one off transfer will execute immediately
    0028-GOVE-129
    """

    delivery_on = int(time.time() + 20)

    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
        transfer_deliver_on=delivery_on,
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_PENDING")

    # confirm balances not received
    post_source_balance = _transfer.get_source_account_balance()
    post_destination_balance = _transfer.get_destination_account_balance()
    assert post_source_balance != _transfer.pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance != _transfer.pre_destination_balance + _transfer.calc_transfer_amount

    _transfer.wait_for_delivery_time()
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_DONE")

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance()
    post_destination_balance = _transfer.get_destination_account_balance()
    assert post_source_balance == _transfer.pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == _transfer.pre_destination_balance + _transfer.calc_transfer_amount

    # deliverOn less than current time - delivery immediate

    delivery_on = time.time() - 1

    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
        transfer_deliver_on=delivery_on,
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_DONE")


@pytest.mark.full
@pytest.mark.gov_transfers
def test_governance_transfer_recurring_negative(proposer, treasury_funding, general_funding):
    """
    For a recurring proposal, the proposal is only active from defined start epoch and optional end epoch, the
    transfer will be executed every epoch while the proposal is active. (0028-GOVE-104)
    """

    # start epoch before current epoch
    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.5,
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
        start_offset=2,
        end_offset=-1,
    )

    _transfer.propose(proposer, wallet_exception_expected=True)
    assert "Invalid params" in _transfer.wallet_exception

    # start epoch too early
    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.5,
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
        start_offset=-5,
        end_offset=0,
    )

    _transfer.propose(proposer, proposal_exception_expected=True)
    assert "start epoch in the past" in _transfer.error_details


@pytest.mark.full
@pytest.mark.gov_transfers
@pytest.mark.parametrize(
    "treasury_account_type",
    [
        "Network_Treasury",
        "Global_Insurance",
        "Reward",
    ],
)
def test_governance_transfer_confirm_recurring_amounts(
    proposer, treasury_funding, general_funding, treasury_account_type
):
    """
    For a recurring proposal, the proposal is only active from defined start epoch and optional end epoch, the
    transfer will be executed every epoch while the proposal is active. (0028-GOVE-104)

    No fees are incurred by the transfer and therefore the number of tokens deducted from the source account
    should always equal the tokens added to the destination account (0028-GOVE-101)

    If a governance proposal for a single periodic transfer from a network treasury account to some other account
    is enacted then the transfers run as individual transfers as specified by the schedule / amounts until
    the schedule ends. (0055-TREA-011)
    """

    # can only top up the non-rewards treasury accounts by governance transfer
    if treasury_account_type != "Reward":
        _transfer = GovernanceTransfer(
            source_type="Reward",
            asset_id=settings.context["gov_transfer_asset"],
            amount=10,
            destination_type=treasury_account_type,
        )
        _transfer.propose(proposer)
        _transfer.confirm_transfer_persisted()

    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.5,
        source_type=treasury_account_type,
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
        start_offset=2,
        end_offset=5,
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_PENDING")

    # When a transfer gets enacted it emits transfer event similar to regular transfer events from regular transfers,
    # however with governance-recurring types. At the time of enactment no amount is attached to the transfer and it
    # will show 0.(0028-GOVE-106)
    assert int(json.loads(_transfer.transfer_events[0])["transfer"]["amount"]) == 0

    _transfer.confirm_recurring_epochs()
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_DONE")

    # new transfer to ensure funds are exhausted in one epoch
    # reward will have 100_000 tokens less 0.5 tokens
    # force 100% of source balance using fraction of 1 and amount is source balance so 100% should be attempted

    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        fraction_of_balance=1,
        source_type=treasury_account_type,
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
        start_offset=2,
        end_offset=2,
        already_scaled=True,
    )
    _transfer.amount = _transfer.get_source_account_balance()
    _transfer.calculated_transfer_amount()
    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_PENDING")
    _transfer.confirm_recurring_epochs(expected_last_epoch=1)
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_DONE")


@pytest.mark.full
@pytest.mark.gov_transfers
def test_governance_transfer_recurring_continues_with_zero_source(proposer, general_funding, transfer_market2):
    """
    A governance approved recurring transfer will continue even if the source account balance is 0.
    In such case the amount transferred will be seen to be 0. (0028-GOVE-095)
    """

    # empty reward account
    _transfer = GovernanceTransfer(
        fraction_of_balance=1,
        transfer_type="All_Or_Nothing",
        source_type="Insurance",
        source=transfer_market2,
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
        start_offset=3,
        end_offset=6,
    )

    _transfer.propose(proposer)

    _transfer.confirm_transfer_persisted(status_to_find="STATUS_PENDING")
    _transfer.confirm_recurring_epochs()
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_DONE")
    assert int(_transfer.get_source_account_balance()) == 0


@pytest.mark.full
@pytest.mark.gov_transfers
def test_governance_transfer_recurring_fund_mid_transfer_window(
    proposer, transfer_market, treasury_funding, general_funding
):
    """
    During a recurring transfer ensure that the correct tokens continue to be distributed when the source account
    is funded 0028-GOVE-154
    """

    cur_epoch = int(networkMod.getEpochData().epoch.seq)
    # initiate future epoch topup from reward to insurance
    _transfer_top_up = GovernanceTransfer(
        source_type="Reward",
        destination_type="Insurance",
        destination=transfer_market,
        asset_id=settings.context["gov_transfer_asset"],
        start_epoch=cur_epoch + 5,
        end_epoch=cur_epoch + 10,
    )
    _transfer_top_up.propose(proposer)

    # wait until recurring transfers starts then fund the reward account with 123456789012345678
    started_recurring = False
    timeout = 60
    events = []
    now = time.time()
    while not started_recurring and now + timeout >= time.time():
        events = transferMod.scan_for_transfers_by_id_status(
            _transfer_top_up.id, "STATUS_PENDING", _transfer_top_up.calc_transfer_amount, rows_reqd=1
        )
        if len(events) > 0:
            started_recurring = True

    assert len(events) == 1
    logging.info(f"Recurring transfer started - now top up source")

    reward_transfer = transferMod.Transfers(
        transfer_submitter=settings.context["treasury_depositor"][0],
        transfer_to_account=settings.GLOBAL_REWARDS_ACCOUNT_NUMBER,
        transfer_asset=settings.context["gov_transfer_asset"],
        transfer_to_account_type="Reward",
        transfer_amount=str(123456789012345678),
        already_scaled=True,
    )
    reward_transfer.transfer_to_reward_account(confirm_transfer=False)
    reward_transfer.transfer_verify(txHash=reward_transfer.txHash)

    _transfer_top_up.confirm_recurring_epochs()
    _transfer_top_up.confirm_transfer_persisted()


@pytest.mark.full
@pytest.mark.gov_transfers
def test_governance_transfer_type_validation(
    proposer,
):
    """
    Type value can only hold “all or nothing" or "best effort” (0028-GOVE-082)
    """
    cur_epoch = int(networkMod.getEpochData().epoch.seq)
    _transfer = GovernanceTransfer(
        transfer_type=0,
        source_type="Reward",
        destination_type="General",
        destination="",
        asset_id=settings.context["gov_transfer_asset"],
        start_epoch=cur_epoch + 5,
        end_epoch=cur_epoch + 6,
        get_balances=False,
    )
    _transfer.propose(proposer, wallet_exception_expected=True)
    assert (
        "proposal_submission.terms.change.new_transfer.changes.transfer_type (is required)"
        in _transfer.wallet_exception
    )


@pytest.mark.full
@pytest.mark.gov_transfers
def test_governance_transfer_cancel_during_recurring(proposer, general_funding, treasury_funding):
    """
    After a transfer is cancelled there will be no more transfers occurring in the block/seq following the cancellation.
     This applies to one off and recurring transfers. 0028-GOVE-123
    """
    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.5,
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
        start_offset=2,
        end_offset=20,
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_PENDING")

    # allow a few epoch to pass before cancelling the transfer
    utils.pause_until_new_epoch(no_epochs=2)
    _cancel_transfer = GovernanceTransfer(transfer_id=_transfer.id)
    _cancel_transfer.propose(proposer)

    # assert no more transfer events after cancellation block during full epoch
    transfer_events = utils.scan_events(settings.busEventTypeDict.get("Transfer")["Name"], search_list=[_transfer.id])

    logging.info(f"Scanning events to ensure no transfer events post cancel block...")

    # only event allowed after proposal block/seq is a cancellation transfer event

    for event in transfer_events:
        json_event = json.loads(event)
        block = int(json_event["id"].split("-", 1)[0])
        seq = int(json_event["id"].split("-", 1)[1])

        if block > _cancel_transfer.state_block or (
            block == _cancel_transfer.state_block and seq > _cancel_transfer.state_seq
        ):
            if json.loads(event)["transfer"]["status"] != "STATUS_CANCELLED":
                raise AssertionError(
                    f"Found transfer in block after cancellation block-seq {_cancel_transfer.state_block}-{_cancel_transfer.state_seq} {event=}"
                )

    logging.info(
        f"Found no transfer events post cancel block {_cancel_transfer.state_block}-{_cancel_transfer.state_seq}..."
    )
    _transfer.calc_transfer_amount = 0
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_CANCELLED")


@pytest.mark.full
@pytest.mark.gov_transfers
def test_governance_transfer_cancel_wrong_transfers(proposer, general_funding, treasury_funding):
    """
    Only recurring governance transfers can be cancelled by proposing a governance transfer cancellation. Trying to
    cancel any other transfer should fail upon validation of the proposal.0028-GOVE-107

    Using a governance proposal to cancel, attempts to cancel an using an invalid transfer ID will result in a proposal
     rejection which states the transfer does not exist 0028-GOVE-125

    When a transfer is cancelled vega will produce an event conveying the cancellation to datanode. This will contain
     a cancellation status and zero transfer amount. No ledger events will be produced.(0028-GOVE-126)

    """

    # Propose a cancellation of a one-off transfer - should be rejected
    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.5,
        transfer_deliver_on=int(time.time() + 10),
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_PENDING")

    _cancel_transfer = GovernanceTransfer(transfer_id=_transfer.id)
    _cancel_transfer.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert "not found" in _cancel_transfer.error_details
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_DONE")

    # Rejected cancel for Wrong transfer ID
    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.5,
        transfer_deliver_on=int(time.time() + 15),
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_PENDING")

    _cancel_transfer = GovernanceTransfer(transfer_id=random_key)
    _cancel_transfer.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert "not found" in _cancel_transfer.error_details

    _cancel_transfer = GovernanceTransfer(transfer_id="")
    _cancel_transfer.propose(proposer, wallet_exception_expected=True)
    assert (
        "proposal_submission.terms.change.cancel_transfer.changes.transferId (is required)"
        in _cancel_transfer.wallet_exception
    )

    _transfer.confirm_transfer_persisted(status_to_find="STATUS_DONE")

    # Rejected cancel for standard transfer
    transfers = transferMod.Transfers(
        transfer_submitter=proposer,
        transfer_asset=settings.context["AssetID"],
        transfer_to_account=settings.context["pubkeys"][general_funding],
        transfer_amount=str(1 * 10**18),
    )

    transfer_resp = transfers.transfer_oneoff(calendar.timegm(time.gmtime()) + 10)
    assert "txHash" in transfer_resp, f"Transfer submission error in wallet {transfer_resp}"
    transfers_list = transferMod.get_transfer_requests_for_party(
        party_id=settings.context["pubkeys"][proposer], is_from=True, is_to=False, expected_no_of_transfers=1
    )
    logging.info(f"Transfer is {transfers_list}")
    transfer_id = transfers_list["transfers"][0]["id"]
    _cancel_transfer = GovernanceTransfer(transfer_id=transfer_id)
    _cancel_transfer.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert "not found" in _cancel_transfer.error_details
    assert transfers_list["transfers"][0]["status"] == "STATUS_DONE"


@pytest.mark.full
@pytest.mark.gov_transfers
def test_governance_transfer_cancel_not_started(proposer, general_funding, treasury_funding):
    """
    Recurring transfers can be cancelled only after the transfer proposal reached an enacted state. Attempts to cancel
    before the recurring transfer proposal has enacted will result in a proposal rejection which states the transfer
    does not exist 0028-GOVE-124
    """

    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.5,
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
        start_offset=6,
        end_offset=6,
        closeTimeOffset=5,
        enactTimeOffset=15,
    )

    _transfer.propose(proposer, state="Passed")
    _cancel_transfer_rejected = GovernanceTransfer(transfer_id=_transfer.id)

    # cancel before proposal enacted - rejected
    _cancel_transfer_rejected.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert "not found" in _cancel_transfer_rejected.error_details
    governMod.wait_for_proposal_state(_transfer.id, state="STATE_ENACTED", wait=15)
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_PENDING")

    # cancel during transfer - enacted/executed
    _cancel_transfer_enacted = GovernanceTransfer(transfer_id=_transfer.id)
    _cancel_transfer_enacted.propose(proposer)
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_CANCELLED")

    # cancel after transfer finished - rejected
    _cancel_transfer_enacted.propose(proposer, state="Rejected", proposal_exception_expected=True)


@pytest.mark.full
@pytest.mark.gov_transfers
def test_governance_transfers_proposal_timings(proposer, treasury_funding, general_funding):
    """
    The proposal will allow standard proposal fields to control timings on closing the voting period and enactment
     time, these will be validated in the same way as other proposals (0028-GOVE-092)
    """

    # starting recurring transfer before enacted prooposal
    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.5,
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
        start_offset=5,
        end_offset=5,
        closeTimeOffset=20,
        enactTimeOffset=19,
    )

    _transfer.propose(proposer, wallet_exception_expected=True)
    assert "cannot be after enactment time" in _transfer.wallet_exception

    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.5,
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
        start_offset=30,
        end_offset=30,
        closeTimeOffset=20,
        enactTimeOffset=19,
    )

    _transfer.propose(proposer, wallet_exception_expected=True)
    assert "cannot be after enactment time" in _transfer.wallet_exception

    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.5,
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
        start_offset=30,
        end_offset=30,
        enactTimeOffset=20,
    )
    _transfer.propose(proposer, state="Passed")
    governMod.wait_for_proposal_state(prop_id=_transfer.id, state="STATE_ENACTED", wait=20)
    _cancel_transfer = GovernanceTransfer(transfer_id=_transfer.id)
    _cancel_transfer.propose(proposer)


@pytest.mark.full
@pytest.mark.gov_transfers
def test_governance_transfers_globals(context, proposer, treasury_funding, general_funding, transfer_market):
    """
    A proposal to transfer tokens between Network treasury and global insurance pool account is valid (0028-GOVE-155)
    A proposal to transfer tokens between global insurance pool account and Party account(s) is valid (0028-GOVE-156)
    A proposal to transfer tokens between global insurance pool account and Network treasury is valid (0028-GOVE-157)
    A proposal to transfer tokens between global insurance pool account and Market insurance pool account is valid (0028-GOVE-158)
    """

    # let first transfer from global rewards into global insurance account
    _transfer = GovernanceTransfer(
        source_type="Reward",
        asset_id=settings.context["gov_transfer_asset"],
        amount=2,
        destination_type="Global_Insurance",
    )
    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    destinations = [
        ("Network_Treasury", ""),
        ("General", general_funding),
        ("Insurance", transfer_market),
    ]
    for desination in destinations:
        logging.info(f"transfering from global insurance to: {desination[0]} {desination[1]}")
        _transfer = GovernanceTransfer(
            source_type="Global_Insurance",
            asset_id=settings.context["gov_transfer_asset"],
            amount=1,
            destination_type=desination[0],
            destination=desination[1],
        )
        _transfer.propose(proposer)
        _transfer.confirm_transfer_persisted()

    # now from network treasury back to global insurance
    _transfer = GovernanceTransfer(
        source_type="Network_Treasury",
        asset_id=settings.context["gov_transfer_asset"],
        amount=1,
        destination_type="Global_Insurance",
    )
    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()


@pytest.mark.full
@pytest.mark.gov_transfers
def test_gov_transfer_from_network_treasury_to_reward_account(proposer):
    """
    It is possible to submit a one off governance transfer proposal from network treasury into any non-metric based
    reward account (including staking rewards) (0028-GOVE-140)
    """

    # Transfer into general reward account, the only non-metric reward account
    destination_accounts, assets = rewardMod.setup_treasury_data(count=1)

    _transfer = GovernanceTransfer(
        source_type="Network_Treasury",
        destination_type="Reward",
        destination=destination_accounts[0],
        asset_id=settings.context["gov_transfer_asset"],
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance()
    post_destination_balance = _transfer.get_destination_account_balance()
    assert post_source_balance == _transfer.pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == _transfer.pre_destination_balance + _transfer.calc_transfer_amount

    # Attempt to transfer into metric based reward accounts and confirm transfer fails
    destinations = [
        "Reward_LPFees",
        "Reward_MakerPaidFees",
        "Reward_MakerReceivedFees",
        "Reward_LPFees",
        "Reward_MarketProposer",
        "Vesting",
        "Vested",
    ]

    for destination in destinations:
        _transfer = GovernanceTransfer(
            source_type="Network_Treasury",
            destination_type=destination,
            destination=destination_accounts[0],
            asset_id=settings.context["gov_transfer_asset"],
        )
        _transfer.propose(proposer, wallet_exception_expected=True)
        assert "destination_type (is not a valid value)" in _transfer.wallet_exception


@pytest.mark.full
@pytest.mark.gov_transfers
def test_gov_transfer_from_market_insurance_pool_to_reward_account(proposer, treasury_funding, transfer_market):
    """
    It is possible to submit a one off governance transfer proposal from market's insurance pool into any non-metric
    based reward account (including staking rewards). (0028-GOVE-141)
    """

    destination_accounts, assets = rewardMod.setup_treasury_data(count=1)

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=transfer_market,
        destination_type="Reward",
        destination=destination_accounts[0],
        asset_id=settings.context["gov_transfer_asset"],
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance()
    post_destination_balance = _transfer.get_destination_account_balance()
    assert post_source_balance == _transfer.pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == _transfer.pre_destination_balance + _transfer.calc_transfer_amount

    # Attempt to transfer into metric based reward accounts and confirm transfer fails
    destinations = [
        "Reward_LPFees",
        "Reward_MakerPaidFees",
        "Reward_MakerReceivedFees",
        "Reward_LPFees",
        "Reward_MarketProposer",
        "Vesting",
        "Vested",
    ]

    for destination in destinations:
        _transfer = GovernanceTransfer(
            source_type="Insurance",
            source=transfer_market,
            destination_type=destination,
            destination=destination_accounts[0],
            asset_id=settings.context["gov_transfer_asset"],
        )
        _transfer.propose(proposer, wallet_exception_expected=True)
        assert "destination_type (is not a valid value)" in _transfer.wallet_exception


@pytest.mark.full
@pytest.mark.gov_transfers
def test_gov_transfer_from_reward_account_fails(proposer, treasury_funding, transfer_market):
    """
    It is NOT possible to submit a governance proposal where the source account is the reward account. (0028-GOVE-144)
    """

    destination_accounts, assets = rewardMod.setup_treasury_data(count=1)

    _transfer = GovernanceTransfer(
        source_type="Reward",
        source=destination_accounts[0],
        destination_type="Network_Treasury",
        asset_id=settings.context["gov_transfer_asset"],
    )

    _transfer.propose(proposer, wallet_exception_expected=True)

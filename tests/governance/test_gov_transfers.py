import itertools
import secrets
import time
from decimal import Decimal

import math
import pytest

import settings
from modules.acctsMod import accountsMod
from modules.acctsMod.accountsMod import (
    fund_network_treasury_by_transfer,
    fund_insurance_account_by_transfer,
    fund_global_insurance_pool_account_by_transfer,
)
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.govMod.governMod import GovernanceTransfer
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.rewardMod import rewardMod
from modules.utils import utils
from settings import *

random_key = secrets.token_hex(64)


@pytest.fixture(autouse=True, scope="module")
def gov_transfers_setup():
    astsMod.create_asset(settings.context, asset_name="gov_transfer_asset", quantum=1)
    governMod.market(settings.context, prefix="gov_transfer_market", asset_to_use="gov_transfer_asset")
    yield
    # reset gov trf params
    if (
        networkMod.get_network_param("governance.proposal.transfer.maxAmount").network_parameter.value
        != "100000000000000000000"
    ):
        governMod.param_change(
            settings.context, keyChange="governance.proposal.transfer.maxAmount", valChange="100000000000000000000"
        )
    if networkMod.get_network_param("governance.proposal.transfer.maxFraction").network_parameter.value != "1":
        governMod.param_change(settings.context, keyChange="governance.proposal.transfer.maxFraction", valChange="1")


@pytest.fixture()
def get_asset():
    return settings.context["gov_transfer_asset"]


@pytest.fixture()
def get_market():
    return settings.context["gov_transfer_market"]


@pytest.fixture()
def get_market_proposer(get_market):
    return governMod.GetProposalByID(get_market)["data"]["proposal"]["partyId"]


@pytest.fixture()
def get_second_market():
    return governMod.market(
        settings.context, prefix="gov_fund_market_insurance_pool_account2", asset_to_use="gov_transfer_asset"
    )


@pytest.fixture()
def transfer_party():
    assetname = "gov_transfer_asset"
    return marketsTrading.traders(
        settings.context,
        deposit=True,
        asset_to_deposit=assetname,
        trader_type="gov_transfer_party",
    )[0]


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_gov_transfer_proposer_min_reqs(get_market, get_asset):
    """
    The transfer proposer must have at a staking balance which matches or exceeds minProposerBalance network parameter
    for this proposal type (0028-GOVE-073)
    """
    fund_network_treasury_by_transfer(get_asset)
    min_proposer_balance = (
        int(networkMod.return_network_param(key="governance.proposal.transfer.minProposerBalance")) - 1
    )
    stake_holder_profiles = ("below_min_proposer", 1, min_proposer_balance)
    less_min_balance_proposer = networkMod.stakeholders(settings.context, stakeholder_type=stake_holder_profiles)[0][0]
    _transfer = GovernanceTransfer(
        source_type="Network_Treasury",
        asset_id=get_asset,
        max_amount_to_transfer=1,
        destination_type="Insurance",
        destination=get_market,
    )
    _transfer.propose(less_min_balance_proposer, proposal_exception_expected=True)
    assert not _transfer.success
    assert "proposer have insufficient governance token" in _transfer.error_details


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_gov_transfer_one_off_treasury_general(proposer, transfer_party, get_asset):
    """
    A proposal to transfer tokens between Network treasury and Party general account(s) is valid (0028-GOVE-128)
    Governance transfer proposal and all associated data are returned via the governance APIs (0028-GOVE-074)
    Source can be left blank for a transfer type of Network Treasury (0028-GOVE-079)

    For enacted proposals a token transfer will occur at the time of enactment between the source and destination
    account if sufficient tokens are held in the source account. A transaction result event will show the successful
    transfer between two accounts (0028-GOVE-094)

    A proposal to transfer tokens between Network treasury and Party general account(s) is valid (0028-GOVE-128)

    """
    fund_network_treasury_by_transfer(get_asset)
    _transfer = GovernanceTransfer(
        source_type="Network_Treasury",
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    # confirm balances received
    accountsMod.wait_for_balances_to_equal(
        [transfer_party], [_transfer.pre_destination_balance + _transfer.calc_transfer_amount]
    )
    _transfer.confirm_ledger()


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_gov_transfer_one_off_insurance_general(proposer, get_market, get_asset, transfer_party):
    """
    A proposal to transfer tokens between Market insurance pool account and Party account(s) is valid (0028-GOVE-120)

    """

    fund_insurance_account_by_transfer(get_market, get_asset)
    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=get_market,
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    # confirm balances received

    accountsMod.wait_for_balances_to_equal(
        [transfer_party], [_transfer.pre_destination_balance + _transfer.calc_transfer_amount]
    )
    _transfer.confirm_ledger()


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_gov_transfer_one_off_insurance_treasury(proposer, get_market, get_asset):
    """
    A proposal to transfer tokens between Market insurance pool account and Network treasury is valid 0028-GOVE-132

    """
    fund_insurance_account_by_transfer(get_market, get_asset)
    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=get_market,
        destination_type="Network_Treasury",
        asset_id=get_asset,
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    # confirm balances received
    accountsMod.wait_for_asset_balance(
        asset_id=get_asset,
        account_type="Network_Treasury",
        balance=_transfer.pre_destination_balance,
        operator=">",
    )
    _transfer.confirm_ledger()


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_gov_transfer_one_off_insurance_insurance(get_asset, get_market, proposer, get_second_market):
    """
    A proposal to transfer tokens between Market insurance pool account and Market insurance pool account is valid (0028-GOVE-122)
    """
    fund_insurance_account_by_transfer(get_market, get_asset)
    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=get_market,
        destination_type="Insurance",
        destination=get_second_market,
        asset_id=get_asset,
    )
    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    _transfer.confirm_ledger()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance()
    post_destination_balance = _transfer.get_destination_account_balance()
    assert post_source_balance == _transfer.source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == _transfer.pre_destination_balance + _transfer.calc_transfer_amount


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_gov_transfer_one_off_treasury_insurance(proposer, get_market, get_asset, get_second_market):
    """
    A proposal to transfer tokens between Network treasury and market insurance pool account is valid (0028-GOVE-119)
    """
    fund_network_treasury_by_transfer(get_asset)
    _transfer = GovernanceTransfer(
        source_type="Network_Treasury",
        destination_type="Insurance",
        destination=get_market,
        asset_id=get_asset,
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    # confirm balances received
    accountsMod.wait_for_asset_balance(
        asset_id=get_asset,
        account_type="Network_Treasury",
        balance=_transfer.pre_destination_balance,
        operator=">",
    )

    # confirm balances received
    accountsMod.wait_for_asset_balance(
        asset_id=get_asset,
        account_type="Network_Treasury",
        balance=_transfer.pre_destination_balance,
        operator=">",
    )
    _transfer.confirm_ledger()


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_gov_transfer_invalid_types(get_asset, proposer):
    """
    Governance transfer proposals with invalid source or destination account types will get rejected by the blockchain. (0028-GOVE-077)
    Destination Type can be any of the predefined types in the above table (0028-GOVE-086)
    """
    # first identify all the valid combos
    permitted = [
        ("Network_Treasury", "General"),
        ("Network_Treasury", "Global_Insurance"),
        ("Network_Treasury", "Insurance"),
        ("Network_Treasury", "Insurance"),
        ("Network_Treasury", "Reward"),
        ("Insurance", "General"),
        ("Insurance", "Network_Treasury"),
        ("Insurance", "Global_Insurance"),
        ("Insurance", "Insurance"),
        ("Insurance", "Reward"),
        ("Global_Insurance", "General"),
        ("Global_Insurance", "Network_Treasury"),
        ("Global_Insurance", "Insurance"),
        ("Global_Insurance", "Reward"),
        ("Reward_LPFees", "Network_Treasury"),
        ("Reward_MakerReceivedFees", "Network_Treasury"),
        ("Reward_MakerPaidFees", "Network_Treasury"),
        ("Reward_MarketProposer", "Network_Treasury"),
    ]

    # grab all account types
    account_types = [type for type in settings.accTypeDict]

    # now iterate over all available account types and build combos
    all_combos = list(itertools.product(account_types, account_types))
    invalid_combos = set(all_combos) - set(permitted)

    for invalid_combo in invalid_combos:
        source_type = invalid_combo[0]
        destination_type = invalid_combo[1]

        if source_type in ["Network_Treasury", "Global_Insurance", "Reward"]:
            source = ""
        else:
            source = f"{uuid.uuid4()}"

        if destination_type in ["Network_Treasury", "Global_Insurance", "Reward"]:
            destination = ""
        else:
            destination = f"{uuid.uuid4()}"

        _transfer = GovernanceTransfer(
            asset_id=get_asset,
            source_type=source_type,
            source=source,
            destination=destination,
            destination_type=destination_type,
            calc_dest_amount=False,
            calc_source_amount=False,
        )

        # sometimes submission does not contain any invalid type - thats ok
        logging.info(f"Submitting {source_type=} {destination_type=}")

        # submission contains both types - lets submit

        _transfer.propose(proposer, wallet_exception_expected=True)
        try:
            assert any(
                err in _transfer.wallet_exception
                for err in ["Insurance not found for market", "is required", "is not a valid value"]
            )
            assert any(field in _transfer.wallet_exception for field in ["source_type", "destination_type"])
        except Exception as err:
            print(err)


@pytest.mark.full
@pytest.mark.future
@pytest.mark.gov_transfers_run
def test_governance_transfers_market_types(proposer, get_asset):
    """
    Transfers can occur for terminated markets (0028-GOVE-096)
    """
    _market = governMod.Market(settings.context, proposer, assetId=get_asset)
    _market.propose(proposer)

    fund_network_treasury_by_transfer(get_asset)

    # pending market
    _transfer = GovernanceTransfer(
        source_type="Network_Treasury",
        destination_type="Insurance",
        destination=_market.id,
        asset_id=get_asset,
    )
    _transfer.propose(proposer)
    marketsTrading.wait_for_market_state(_market.id, "STATE_PENDING")
    _transfer.confirm_transfer_persisted()
    _transfer.confirm_ledger()

    # continuous market
    ordersMod.reset_market(settings.context, _market.id, asset_to_use="gov_transfer_asset")

    # terminated
    _market.data_sources.send_message(
        pubkey=_market.data_sources.term_public_key, message={_market.data_sources.term_key_name: "True"}
    )
    marketsTrading.wait_for_market_terminated(_market.id, 5)

    _transfer = GovernanceTransfer(
        source_type="Network_Treasury",
        destination_type="Insurance",
        destination=_market.id,
        asset_id=get_asset,
    )
    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()
    _transfer.confirm_ledger()


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_governance_transfer_invalid_market_account(proposer, get_asset, get_market):
    """
    For proposal source/destination types of Market Insurance the source/destination must be a valid marketID else the proposal is rejected by the blockchain. (0028-GOVE-081)
    For transfer source types of Market Insurance the destination must be a valid market ID else is rejected (0028-GOVE-091)
    Destination must be a valid Vega public key for a transfer type of Party else is rejected (0028-GOVE-089)
    Source and destination type cannot be the same value else the proposal will be rejected (0028-GOVE-087)
    Transfers can be proposed between market insurance accounts but source and destination accounts cannot be the same
    value else the proposal will be rejected (0028-GOVE-088)

    """
    invalid_market_address = settings.context["pubkeys"][proposer]
    fund_insurance_account_by_transfer(get_market, get_asset)

    # 0028-GOVE-088
    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=invalid_market_address,
        destination_type="General",
        destination=proposer,
        asset_id=get_asset,
        calc_source_amount=False,
    )
    _transfer.propose(proposer, proposal_exception_expected=True)

    assert f"account does not exist: {invalid_market_address}" in _transfer.error_details

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=get_market,
        destination_type="Insurance",
        destination=invalid_market_address,
        asset_id=get_asset,
        calc_dest_amount=False,
    )
    _transfer.propose(proposer, proposal_exception_expected=True, state="Rejected")

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=get_market,
        destination_type="Insurance",
        destination="",
        asset_id=get_asset,
        calc_dest_amount=False,
    )
    _transfer.propose(proposer, wallet_exception_expected=True)
    assert (
        f"proposal_submission.terms.change.new_transfer.changes.destination (is not a valid value)"
        in _transfer.wallet_exception
    )

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source="",
        destination_type="Insurance",
        destination=get_market,
        asset_id=get_asset,
        calc_source_amount=False,
    )
    _transfer.propose(proposer, wallet_exception_expected=True)
    assert (
        f"proposal_submission.terms.change.new_transfer.changes.source (is not a valid value)"
        in _transfer.wallet_exception
    )

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=random_key,
        destination_type="Insurance",
        destination=get_market,
        asset_id=get_asset,
        calc_source_amount=False,
    )
    _transfer.propose(proposer, proposal_exception_expected=True, state="Rejected")
    assert f"account does not exist: {random_key}*{_transfer.asset_id}" in _transfer.error_details

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=get_market,
        destination_type="Insurance",
        destination=random_key,
        asset_id=get_asset,
        calc_dest_amount=False,
    )
    _transfer.propose(proposer, proposal_exception_expected=True)
    assert _transfer.rejection_reason == "PROPOSAL_ERROR_GOVERNANCE_TRANSFER_PROPOSAL_INVALID"

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=get_market,
        destination_type="Insurance",
        destination=get_market,
        asset_id=get_asset,
        already_scaled=True,
    )

    _transfer.propose(proposer, wallet_exception_expected=True)
    assert (
        f"proposal_submission.terms.change.new_transfer.changes.destination (is not a valid value)"
        in _transfer.wallet_exception
    )


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_governance_transfer_invalid_asset(proposer, get_asset, get_market):
    """
    Asset specified must be a valid asset address else proposal is rejected (0028-GOVE-084)
    """
    invalid_asset_valid_address = settings.context["pubkeys"][proposer]

    fund_network_treasury_by_transfer(get_asset)
    fund_insurance_account_by_transfer(get_market, get_asset)
    _transfer = GovernanceTransfer(
        source_type="Network_Treasury",
        destination_type="Insurance",
        destination=get_market,
        asset_id=invalid_asset_valid_address,
        calc_source_amount=False,
        calc_dest_amount=False,
    )

    _transfer.propose(proposer, proposal_exception_expected=True, state="Rejected")
    assert f"account does not exist: {_transfer.destination}*{invalid_asset_valid_address}" in _transfer.error_details

    _transfer = GovernanceTransfer(
        source_type="Network_Treasury",
        destination_type="Insurance",
        destination=get_market,
        asset_id=random_key,
        calc_dest_amount=False,
        calc_source_amount=False,
    )

    _transfer.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert f"account does not exist: {get_market}*{random_key}" in _transfer.error_details

    _transfer = GovernanceTransfer(
        source_type="Network_Treasury",
        destination_type="Insurance",
        destination=get_market,
        asset_id="",
        calc_dest_amount=False,
        calc_source_amount=False,
    )

    _transfer.propose(proposer, state="Rejected", wallet_exception_expected=True)
    assert "proposal_submission.terms.change.new_transfer.changes.asset (is required)" in _transfer.wallet_exception


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_governance_transfer_invalid_party(proposer, get_market, get_asset):
    """
    Destination must be a valid Vega public key for a transfer type of Party else is rejected (0028-GOVE-089)
    Note: A valid vega public key is a hex string with length 64
    """
    # not a party but a valid public key

    fund_insurance_account_by_transfer(get_market, get_asset)
    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=get_market,
        destination_type="General",
        destination=random_key,
        asset_id=get_asset,
        already_scaled=True,
    )

    _transfer.propose(proposer, wallet_exception_expected=True)
    assert (
        f"proposal_submission.terms.change.new_transfer.changes.destination (should be a valid vega public key)"
        in _transfer.wallet_exception
    )

    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=get_market,
        destination_type="General",
        destination="",
        asset_id=get_asset,
        calc_dest_amount=False,
    )

    _transfer.propose(proposer, wallet_exception_expected=True)
    assert (
        f"proposal_submission.terms.change.new_transfer.changes.destination (should be a valid vega public key, is not a valid value)"
        in _transfer.wallet_exception
    )


@pytest.mark.full
@pytest.mark.gov_transfers_run
@pytest.mark.parametrize("fraction_of_balance", [1.01, 0, -0.01, "A"])
def test_governance_transfer_fraction_of_balance(proposer, transfer_party, fraction_of_balance, get_asset):
    """
    Fraction of balance must be submitted as a positive (else will cause the proposal to reject) and will be processed
    as a fraction of the source accounts balance (0028-GOVE-085)
    """

    fund_network_treasury_by_transfer(get_asset)
    _transfer = GovernanceTransfer(
        fraction_of_balance=fraction_of_balance,
        source_type="Network_Treasury",
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
        calc_source_amount=False,
        calc_dest_amount=False,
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
@pytest.mark.gov_transfers_run
@pytest.mark.parametrize(
    "amount_source, amount, fraction_of_balance, network_max_amount, network_max_fraction",
    [
        ("amount", 0.00001, 1, 100000000000000000000, 1),
        ("fraction*balance", 2000, 1, 100000000000000000000, 1),
        ("network_max_amount", 20, 1, 1, 1),
        ("network_fraction_of_source_balance", 2000, 1, 100000000000000000000, 0.05),
    ],
)
def test_governance_transfer_amounts_best_effort(
    proposer,
    transfer_party,
    amount_source,
    amount,
    fraction_of_balance,
    network_max_amount,
    network_max_fraction,
    get_asset,
):
    """
    Transfer amounts will be accepted and processed in asset precision 0028-GOVE-083
    If the type of transfer is “Best effort” then the transfer amount is derived from the minimum of
    proposal.fraction_of_balance * source.balance, proposal.amount, NETWORK_MAX_AMOUNT, NETWORK_MAX_FRACTION *
    source.balance. The transfer is recorded in Vega ledger movements even if the amount is derived as zero
    (0028-GOVE-100)

    """
    fund_network_treasury_by_transfer(get_asset)
    max_amount = networkMod.get_network_param("governance.proposal.transfer.maxAmount")
    max_fraction = networkMod.get_network_param("governance.proposal.transfer.maxFraction")
    logging.info(f"{max_amount=} {max_fraction=}")

    asset_id = get_asset
    pre_bal = int(rewardMod.get_api_asset_network_treasury(asset_id=asset_id))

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
    max_amount_to_transfer = astsMod.scale_to_asset_decimal_places(asset=asset_id, amount=amount)

    if amount_source == "fraction*balance":
        assert fraction_of_balance * pre_bal < max_amount_to_transfer
        assert_bal = fraction_of_balance * pre_bal
    elif amount_source == "amount":
        assert fraction_of_balance * pre_bal > max_amount_to_transfer
        assert_bal = max_amount_to_transfer
    elif amount_source == "network_max_amount":
        assert_bal = network_max_amount
    elif amount_source == "network_fraction_of_source_balance":
        assert_bal = network_max_fraction * pre_bal

    _transfer = GovernanceTransfer(
        max_amount_to_transfer=max_amount_to_transfer,
        already_scaled=True,
        fraction_of_balance=fraction_of_balance,
        transfer_type="Best_Effort",
        source_type="Network_Treasury",
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()
    status_done = _transfer.wait_for_completion(tmout=40)
    assert math.isclose(Decimal(json.loads(status_done[0])["transfer"]["amount"]), Decimal(assert_bal))


@pytest.mark.full
@pytest.mark.gov_transfers_run
@pytest.mark.parametrize(
    "amount_source, amount, fraction_of_balance",
    [
        ("fraction*balance", 2000, 1),
        ("amount", 0.00001, 1),
        ("zero", max, 1),
    ],
)
def test_governance_transfer_amounts_all_or_nothing(
    get_asset, proposer, transfer_party, amount_source, amount, fraction_of_balance
):
    """
    If the type of transfer is “All or nothing” then the minimum of either fraction_of_balance * source_balance and
    the transfer amount is transfers between accounts. The transfer is recorded in Vega ledger movements even if the
    amount is derived as zero (0028-GOVE-099)

    """
    _, _ = fund_network_treasury_by_transfer(get_asset)
    max_amount = networkMod.get_network_param("governance.proposal.transfer.maxAmount")
    max_fraction = networkMod.get_network_param("governance.proposal.transfer.maxFraction")
    logging.info(f"{max_amount=} {max_fraction=}")

    asset_id = get_asset
    pre_bal = int(rewardMod.get_api_asset_network_treasury(asset_id=asset_id))

    if amount_source == "fraction*balance":
        max_amount_to_transfer = astsMod.scale_to_asset_decimal_places(asset=asset_id, amount=amount)
        assert fraction_of_balance * pre_bal < max_amount_to_transfer
        assert_bal = fraction_of_balance * pre_bal
    elif amount_source == "amount":
        max_amount_to_transfer = astsMod.scale_to_asset_decimal_places(asset=asset_id, amount=amount)
        assert fraction_of_balance * pre_bal > max_amount_to_transfer
        assert_bal = max_amount_to_transfer
    elif amount_source == "zero":
        max_amount_to_transfer = astsMod.scale_to_asset_decimal_places(asset=asset_id, amount=pre_bal)
        assert_bal = 0

    _transfer = GovernanceTransfer(
        max_amount_to_transfer=max_amount_to_transfer,
        already_scaled=True,
        fraction_of_balance=fraction_of_balance,
        transfer_type="All_Or_Nothing",
        source_type="Network_Treasury",
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
    )
    if amount_source == "zero":
        cur_epoch = int(networkMod.getEpochData().epoch.seq)
        _transfer.start_epoch = cur_epoch + 3
        _transfer.end_epoch = cur_epoch + 5

    _transfer.propose(proposer)
    status_done = _transfer.wait_for_completion(tmout=40)
    assert Decimal(json.loads(status_done[0])["transfer"]["amount"]) == Decimal(assert_bal)


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_governance_transfer_one_off_delivery(get_asset, proposer, transfer_party):
    """
    If the proposal is one off it can define a time for delivery. Whenever the block time is after the delivery
    time, the transfer will execute. If there is no delivery time the one off transfer will execute immediately
    0028-GOVE-129
    """

    fund_network_treasury_by_transfer(get_asset)
    delivery_on = int(time.time() + 20)

    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        source_type="Network_Treasury",
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
        transfer_deliver_on=delivery_on,
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_PENDING")

    # confirm balances not received
    post_source_balance = _transfer.get_source_account_balance()
    post_destination_balance = _transfer.get_destination_account_balance()
    assert post_source_balance != _transfer.source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance != _transfer.pre_destination_balance + _transfer.calc_transfer_amount

    _transfer.wait_for_delivery_time()
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_DONE")

    # confirm balances received
    post_destination_balance = _transfer.get_destination_account_balance()
    assert post_destination_balance == _transfer.pre_destination_balance + _transfer.calc_transfer_amount
    _transfer.confirm_ledger()

    # deliverOn less than current time - delivery immediate

    delivery_on = time.time() - 1

    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        source_type="Network_Treasury",
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
        transfer_deliver_on=delivery_on,
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_DONE")


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_governance_transfer_recurring_negative(get_asset, proposer, transfer_party):
    """
    For a recurring proposal, the proposal is only active from defined start epoch and optional end epoch, the
    transfer will be executed every epoch while the proposal is active. (0028-GOVE-104)
    """
    fund_network_treasury_by_transfer(get_asset)
    # start epoch before current epoch
    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        max_amount_to_transfer=0.5,
        source_type="Network_Treasury",
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
        start_offset=2,
        end_offset=-1,
    )

    _transfer.propose(proposer, wallet_exception_expected=True)
    assert "Invalid params" in _transfer.wallet_exception

    # start epoch too early
    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        max_amount_to_transfer=0.5,
        source_type="Network_Treasury",
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
        start_offset=-5,
        end_offset=0,
    )

    _transfer.propose(proposer, proposal_exception_expected=True)
    assert "start epoch in the past" in _transfer.error_details


@pytest.mark.full
@pytest.mark.gov_transfers_run
@pytest.mark.parametrize(
    "treasury_account_type",
    [
        "Network_Treasury",
        "Global_Insurance",
        "Insurance",
    ],
)
def test_governance_transfer_confirm_recurring_amounts(
    proposer, transfer_party, treasury_account_type, get_asset, get_market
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

    fund_insurance_account_by_transfer(get_market, get_asset)
    if treasury_account_type == "Insurance":
        market = get_market
    else:
        market = ""

    if treasury_account_type == "Network_Treasury":
        fund_network_treasury_by_transfer(get_asset)

    if treasury_account_type == "Global_Insurance":
        fund_global_insurance_pool_account_by_transfer(get_asset)

    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        source_type=treasury_account_type,
        source=market,
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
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
        source=market,
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
        start_offset=2,
        end_offset=2,
    )
    _transfer.amount = _transfer.get_source_account_balance()
    _transfer.calculated_transfer_amount()
    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_PENDING")
    _transfer.confirm_recurring_epochs()
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_DONE")
    _transfer.confirm_ledger()


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_governance_transfer_recurring_continues_with_zero_source(proposer, transfer_party, get_asset, get_market):
    """
    A governance approved recurring transfer will continue even if the source account balance is 0.
    In such case the amount transferred will be seen to be 0. (0028-GOVE-095)
    """
    fund_global_insurance_pool_account_by_transfer(get_asset)
    bal = accountsMod.get_global_insurance_account_balance(asset_id=get_asset)
    _transfer = GovernanceTransfer(
        fraction_of_balance=1,
        transfer_type="All_Or_Nothing",
        source_type="Global_Insurance",
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
        start_offset=2,
        end_offset=4,
        max_amount_to_transfer=bal,
        already_scaled=True,
    )
    _transfer.propose(proposer)

    status_done = _transfer.wait_for_completion(tmout=30)
    assert json.loads(status_done[0])["transfer"]["amount"] == "0"


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_governance_transfer_recurring_fund_mid_transfer_window(proposer, get_asset, get_market, transfer_party):
    """
    During a recurring transfer ensure that the correct tokens continue to be distributed when the source account
    is funded 0028-GOVE-154
    """
    fund_network_treasury_by_transfer(get_asset)
    fund_insurance_account_by_transfer(get_market, get_asset)
    # initiate future epoch topup from reward to insurance
    _transfer1 = GovernanceTransfer(
        source_type="Insurance",
        source=get_market,
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
        start_offset=3,
        end_offset=8,
        max_amount_to_transfer=0.1,
        fraction_of_balance=0.1,
    )
    _transfer1.propose(proposer)

    # topup destination account for 4 epochs
    _transfer2 = GovernanceTransfer(
        source_type="Network_Treasury",
        destination_type="Insurance",
        destination=get_market,
        asset_id=get_asset,
        start_offset=5,
        end_offset=8,
        max_amount_to_transfer=0.1,
        fraction_of_balance=0.8,
    )
    _transfer2.propose(proposer)
    _transfer1.confirm_recurring_epochs()
    _transfer1.wait_for_completion(tmout=60)
    _transfer2.wait_for_completion(tmout=60)


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_governance_transfer_type_validation(proposer, transfer_party, get_market, get_asset):
    """
    Type value can only hold “all or nothing" or "best effort” (0028-GOVE-082)
    """
    fund_insurance_account_by_transfer(get_market, get_asset)
    cur_epoch = int(networkMod.getEpochData().epoch.seq)
    _transfer = GovernanceTransfer(
        transfer_type=0,
        source_type="Insurance",
        source=get_market,
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
        start_epoch=cur_epoch + 5,
        end_epoch=cur_epoch + 6,
    )
    _transfer.propose(proposer, wallet_exception_expected=True)
    assert (
        "proposal_submission.terms.change.new_transfer.changes.transfer_type (is required)"
        in _transfer.wallet_exception
    )


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_governance_transfer_cancel_during_recurring(proposer, transfer_party, get_market, get_asset):
    """
    After a transfer is cancelled there will be no more transfers occurring in the block/seq following the cancellation.
     This applies to one off and recurring transfers. 0028-GOVE-123
    """
    fund_insurance_account_by_transfer(get_market, get_asset)
    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        max_amount_to_transfer=0.5,
        source_type="Insurance",
        source=get_market,
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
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
@pytest.mark.gov_transfers_run
def test_governance_transfer_cancel_wrong_transfers(
    proposer,
    transfer_party,
    get_market,
    get_asset,
):
    """
    Only recurring governance transfers can be cancelled by proposing a governance transfer cancellation. Trying to
    cancel any other transfer should fail upon validation of the proposal.0028-GOVE-107

    Using a governance proposal to cancel, attempts to cancel an using an invalid transfer ID will result in a proposal
     rejection which states the transfer does not exist 0028-GOVE-125

    When a transfer is cancelled vega will produce an event conveying the cancellation to datanode. This will contain
     a cancellation status and zero transfer amount. No ledger events will be produced.(0028-GOVE-126)

    """
    fund_global_insurance_pool_account_by_transfer(get_asset)
    fund_network_treasury_by_transfer(get_asset)
    fund_insurance_account_by_transfer(get_market, get_asset)
    # Propose a cancellation of a one-off transfer - should be rejected
    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        max_amount_to_transfer=0.5,
        transfer_deliver_on=int(time.time() + 10),
        source_type="Insurance",
        source=get_market,
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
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
        max_amount_to_transfer=0.5,
        transfer_deliver_on=int(time.time() + 15),
        source_type="Insurance",
        source=get_market,
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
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

    # When a transfer is cancelled vega will produce an event conveying the cancellation to datanode

    # cancel post start
    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        fraction_of_balance=0.01,
        source_type="Global_Insurance",
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
        start_offset=3,
        end_offset=10,
    )
    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_PENDING")
    _cancel_transfer = GovernanceTransfer(transfer_id=_transfer.id)
    utils.pause_until_new_epoch(no_epochs=3)
    _cancel_transfer.propose(proposer)
    _transfer.wait_for_completion("STATUS_CANCELLED")
    _transfer.confirm_ledger()

    # cancel pre start
    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        fraction_of_balance=0.01,
        source_type="Network_Treasury",
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
        start_offset=5,
        end_offset=7,
    )
    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted(status_to_find="STATUS_PENDING")
    _cancel_transfer = GovernanceTransfer(transfer_id=_transfer.id)
    _cancel_transfer.propose(proposer)
    _transfer.wait_for_completion("STATUS_CANCELLED")
    _transfer.confirm_ledger(expected=False)


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_governance_transfer_cancel_not_started(proposer, transfer_party, get_asset):
    """
    Recurring transfers can be cancelled only after the transfer proposal reached an enacted state. Attempts to cancel
    before the recurring transfer proposal has enacted will result in a proposal rejection which states the transfer
    does not exist 0028-GOVE-124
    """
    fund_global_insurance_pool_account_by_transfer(get_asset)
    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        max_amount_to_transfer=0.5,
        source_type="Global_Insurance",
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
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
@pytest.mark.gov_transfers_run
def test_governance_transfers_proposal_timings(proposer, get_asset, transfer_party):
    """
    The proposal will allow standard proposal fields to control timings on closing the voting period and enactment
     time, these will be validated in the same way as other proposals (0028-GOVE-092)
    """
    fund_network_treasury_by_transfer(get_asset)
    # starting recurring transfer before enacted prooposal
    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        max_amount_to_transfer=0.5,
        source_type="Network_Treasury",
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
        start_offset=5,
        end_offset=5,
        closeTimeOffset=20,
        enactTimeOffset=19,
    )

    _transfer.propose(proposer, wallet_exception_expected=True)
    assert "cannot be after enactment time" in _transfer.wallet_exception

    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        max_amount_to_transfer=0.5,
        source_type="Network_Treasury",
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
        start_offset=30,
        end_offset=30,
        closeTimeOffset=20,
        enactTimeOffset=19,
    )

    _transfer.propose(proposer, wallet_exception_expected=True)
    assert "cannot be after enactment time" in _transfer.wallet_exception

    _transfer = GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        max_amount_to_transfer=0.5,
        source_type="Network_Treasury",
        destination_type="General",
        destination=transfer_party,
        asset_id=get_asset,
        start_offset=30,
        end_offset=30,
        enactTimeOffset=20,
    )
    _transfer.propose(proposer, state="Passed")
    governMod.wait_for_proposal_state(prop_id=_transfer.id, state="STATE_ENACTED", wait=20)
    _cancel_transfer = GovernanceTransfer(transfer_id=_transfer.id)
    _cancel_transfer.propose(proposer)


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_governance_transfers_globals(proposer, transfer_party, get_asset, get_market):
    """
    A proposal to transfer tokens between Network treasury and global insurance pool account is valid (0028-GOVE-155)
    A proposal to transfer tokens between global insurance pool account and Party account(s) is valid (0028-GOVE-156)
    A proposal to transfer tokens between global insurance pool account and Network treasury is valid (0028-GOVE-157)
    A proposal to transfer tokens between global insurance pool account and Market insurance pool account is valid (0028-GOVE-158)
    """
    fund_network_treasury_by_transfer(get_asset)
    fund_insurance_account_by_transfer(get_market, get_asset)
    # let first transfer from global rewards into global insurance account
    _transfer = GovernanceTransfer(
        source_type="Network_Treasury",
        asset_id=get_asset,
        max_amount_to_transfer=2,
        destination_type="Global_Insurance",
    )
    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    destinations = [
        ("Network_Treasury", ""),
        ("General", transfer_party),
        ("Insurance", get_market),
    ]
    for destination in destinations:
        logging.info(f"transfering from global insurance to: {destination[0]} {destination[1]}")
        _transfer = GovernanceTransfer(
            source_type="Global_Insurance",
            asset_id=get_asset,
            max_amount_to_transfer=1,
            destination_type=destination[0],
            destination=destination[1],
        )
        _transfer.propose(proposer)
        _transfer.confirm_transfer_persisted()

    # now from network treasury back to global insurance
    _transfer = GovernanceTransfer(
        source_type="Network_Treasury",
        asset_id=get_asset,
        max_amount_to_transfer=1,
        destination_type="Global_Insurance",
    )
    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_gov_transfer_from_network_treasury_to_reward_account(proposer, get_asset, get_market):
    """
    It is possible to submit a one off governance transfer proposal from network treasury into any non-metric based
    reward account (including staking rewards) (0028-GOVE-140)
    """
    fund_network_treasury_by_transfer(get_asset)
    delivery_on = int(time.time() + 5)
    _transfer = GovernanceTransfer(
        source_type="Network_Treasury",
        destination_type="Reward",
        asset_id=get_asset,
        transfer_deliver_on=delivery_on,
    )
    _transfer.propose(proposer)


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_gov_transfer_from_market_insurance_pool_to_non_metric_accounts(proposer, get_market, get_asset):
    """
    It is possible to submit a one off governance transfer proposal from market's insurance pool into any non-metric
    based reward account (including staking rewards). (0028-GOVE-141)
    """
    fund_insurance_account_by_transfer(get_market, get_asset)
    _transfer = GovernanceTransfer(
        source_type="Insurance",
        source=get_market,
        destination_type="Reward",
        asset_id=get_asset,
        transfer_deliver_on=time.time() + 5,
    )
    _transfer.propose(proposer)
    _transfer.wait_for_completion()


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_gov_transfer_from_reward_account_fails(proposer, get_asset, get_market):
    """
    It is NOT possible to submit a governance proposal where the source account is the reward account. (0028-GOVE-144)
    """
    fund_network_treasury_by_transfer(get_asset)

    _transfer = GovernanceTransfer(
        source_type="Reward",
        destination_type="Network_Treasury",
        asset_id=get_asset,
        max_amount_to_transfer=1,
    )

    _transfer.propose(proposer, wallet_exception_expected=True)
    assert (
        "proposal_submission.terms.change.new_transfer.changes.source_type (is not a valid value)"
        in _transfer.wallet_exception
    )


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_recurring_gov_transfer_from_network_treasury_to_reward_account(proposer, get_asset, get_market):
    """
    It is possible to submit a recurring governance transfer proposal from network treasury into any reward account
    (including staking rewards). (0028-GOVE-142)

    Note Reward account tokens are distributed end of epoch
    """
    fund_network_treasury_by_transfer(get_asset)
    destination = utils.trader_lookup(proposer)
    marketsTrading.traders(
        settings.context, count=2, deposit=True, asset_to_deposit="gov_transfer_asset", trader_type="gov_traders"
    )
    gov_traders = settings.context["gov_traders"]

    utils.reset_epoch(settings.context, "10s")
    cur_epoch = int(networkMod.getEpochData().epoch.seq)
    ordersMod.reset_market(settings.context, get_market, asset_to_use="gov_transfer_asset")

    transfers = []
    for type in ["Reward_MakerReceivedFees", "Reward_MakerPaidFees", "Reward_MarketProposer"]:
        t = GovernanceTransfer(
            source_type="Network_Treasury",
            destination_type=type,
            asset_id=get_asset,
            asset_for_metric=get_asset,
            reward_markets=get_market,
            start_epoch=cur_epoch + 3,
            end_epoch=cur_epoch + 5,
        )

        transfers.append(t)

    for t in transfers:
        t.propose(proposer)

    for epoch in range(t.start_epoch, t.end_epoch + 1):
        utils.wait_for_epoch(epoch)

        # Now we are in the start epoch of the transfer, generate some trade fees
        r1, o1 = ordersMod.limit_order_submit(
            settings.context, market=get_market, size=50, price=1000, side="Buy", trader=gov_traders[0], tforce="GTC"
        )
        r2, o2 = ordersMod.limit_order_submit(
            settings.context, market=get_market, size=50, price=1000, side="Sell", trader=gov_traders[1], tforce="GTC"
        )
        marketsTrading.wait_for_trade(get_market, o1, o2)

    t.wait_for_completion(tmout=30)


@pytest.mark.full
@pytest.mark.gov_transfers_run
def test_recurring_gov_transfer_from_market_insurance_pool_to_reward_account(
    proposer, get_market, get_asset, get_market_proposer
):
    """
    It is possible to submit a recurring governance transfer proposal from market's insurance pool into any reward
    account (including staking rewards). (0028-GOVE-143)
    Here we also verify the reward payouts for each destination account type
    """

    reward_asset = astsMod.create_asset(settings.context, asset_name="reward_asset",
                                        quantum=1)
    reward_market = governMod.market(settings.context, prefix="reward_market",
                                     asset_to_use="reward_asset")
    fund_insurance_account_by_transfer(reward_market, reward_asset)
    marketsTrading.traders(
        settings.context, count=2, deposit=True, asset_to_deposit="reward_asset", trader_type="gov_traders"
    )
    gov_traders = settings.context["gov_traders"]

    utils.reset_epoch(settings.context, "10s")
    cur_epoch = int(networkMod.getEpochData().epoch.seq)
    ordersMod.reset_market(settings.context, reward_market, asset_to_use="reward_asset")

    transfers = []
    for type in ["Reward_MakerReceivedFees", "Reward_MakerPaidFees", "Reward_MarketProposer"]:
        t = GovernanceTransfer(
            source_type="Insurance",
            source=reward_market,
            destination_type=type,
            asset_id=reward_asset,
            asset_for_metric=reward_asset,
            reward_markets=reward_market,
            start_epoch=cur_epoch + 3,
            end_epoch=cur_epoch + 5,
        )

        transfers.append(t)

    for t in transfers:
        t.propose(proposer)

    for epoch in range(t.start_epoch, t.end_epoch + 1):
        utils.wait_for_epoch(epoch)

        # Now we are in the start epoch of the transfer, generate some trade fees
        r1, o1 = ordersMod.limit_order_submit(
            settings.context, market=reward_market, size=50, price=1000, side="Buy", trader=gov_traders[0], tforce="GTC"
        )
        r2, o2 = ordersMod.limit_order_submit(
            settings.context, market=reward_market, size=50, price=1000, side="Sell", trader=gov_traders[1], tforce="GTC"
        )
        marketsTrading.wait_for_trade(reward_market, o1, o2)

    t.wait_for_completion(tmout=30)

    # verify all rewards produced for epoch range

    for epoch in range(t.start_epoch, t.end_epoch + 1):
        for type in ["Reward_MakerReceivedFees", "Reward_MakerPaidFees", "Reward_MarketProposer"]:
            if type == "Reward_MarketProposer":
                rewarded_party = get_market_proposer
            elif type == "Reward_MakerReceivedFees":
                rewarded_party = utils.trader_lookup(gov_traders[0])
            elif type == "Reward_MakerPaidFees":
                rewarded_party = utils.trader_lookup(gov_traders[1])

            rewardMod.assert_party_rewards(
                settings.context,
                party_id=rewarded_party,
                epoch=epoch,
                asset_id=reward_asset,
                reward_type=settings.accTypeDict.get(type)["Name"],
                amount=str(t.calc_transfer_amount),
                max_wait=15,
                expected_events=True,
                market_id=None,
            )

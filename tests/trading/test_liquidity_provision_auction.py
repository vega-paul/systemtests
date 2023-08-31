from decimal import Decimal
import logging
import pytest
from modules.acctsMod import accountsMod
import settings
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.assetsMod import astsMod


@pytest.mark.liquidityprovider
@pytest.mark.full
@pytest.mark.parametrize(
    "test_auction_market, all_traders",
    [
        ("opening_auction_future_market", "traders"),
    ],
)
def test_open_auction_liquidity_provider_increase_commitment(test_auction_market, all_traders, request):
    """
    For a market that is in opening auction and LP has committed liquidity:
      - LP can increase their commitment and it will take affect immediately (0044-LIME-050)
    """
    _market = request.getfixturevalue(test_auction_market)
    _traders = request.getfixturevalue(all_traders)

    lp = LiquidityProvider(market_id=_market.id)
    lp.new_provision()
    lp.wait_for_lp_state()

    lp_trader = settings.context[settings.sla_party][0]
    trader1 = _traders[1]
    trader2 = _traders[2]
    logging.info(f"{lp_trader=} {trader1=} {trader2=}")
    asset_id = _market.proposal.assetId

    # lp commitment is provided in the fixture
    # we need the lp object to amend/cancel provision
    lp = LiquidityProvider(_market.id, asset_id, lp_trader, 1000, 0.3, already_scaled=True)
    lp_data = lp.get_lps_by_market_trader()
    lp_bond_acct_balance = accountsMod.get_balances([lp_trader], "Bond", asset=asset_id, market=_market.id)
    lp_general_acct_balance = accountsMod.get_balances([lp_trader], "General", asset=asset_id)

    assert len(lp_data) > 0, "pre test condition, expected lp commitment"
    default_lp_commitment = lp_data[0]["node"]["commitmentAmount"]

    delta = astsMod.scale_to_asset_decimal_places(asset_id, 100)
    increase_commitment = Decimal(default_lp_commitment) + delta
    lp.amend_provision(commit_amount=increase_commitment, fee=0.15)

    increased_commitment_lp_data = lp.get_lps_by_market_trader()
    actual_commitment_amount = increased_commitment_lp_data[0]["node"]["commitmentAmount"]
    assert increase_commitment == Decimal(actual_commitment_amount)

    # bond account will match the new commitment
    accountsMod.wait_for_balances_to_equal(
        [lp_trader], [(lp_bond_acct_balance[0] + delta)], "Bond", asset_id, market=_market.id
    )
    # excess funds from bond account are transferred to general account
    # given that the general account has retained its balance after epoch we can assume no fees have been taken
    accountsMod.wait_for_balances_to_equal([lp_trader], [(lp_general_acct_balance[0] - delta)], "General", asset_id)


pytest.mark.liquidityprovider


@pytest.mark.full
@pytest.mark.parametrize(
    "test_auction_market, all_traders",
    [
        ("opening_auction_future_market", "traders"),
    ],
)
def test_open_auction_liquidity_provider_decrease_commitment(test_auction_market, all_traders, request):
    """
    For a market that is in opening auction and LP has committed liquidity:
      - LP can decrease their commitment and it will take affect immediately
        but the transfer out of the bond account is only actioned at the end of the
        current epoch without incurring penalties (0044-LIME-051)
    """
    _market = request.getfixturevalue(test_auction_market)
    _traders = request.getfixturevalue(all_traders)

    lp_trader = settings.context[settings.sla_party][0]
    trader1 = _traders[1]
    trader2 = _traders[2]
    logging.info(f"{lp_trader=} {trader1=} {trader2=}")
    asset_id = _market.proposal.assetId

    # lp commitment is provided in the fixture
    # we need the lp object to amend/cancel provision
    lp = LiquidityProvider(_market.id, asset_id, lp_trader, 1000, 0.3, already_scaled=True)
    lp_data = lp.get_lps_by_market_trader()
    lp_bond_acct_balance = accountsMod.get_balances([lp_trader], "Bond", asset=asset_id, market=_market.id)
    lp_general_acct_balance = accountsMod.get_balances([lp_trader], "General", asset=asset_id)

    assert len(lp_data) > 0, "pre test condition, expect lp commitment"
    default_lp_commitment = Decimal(lp_data[0]["node"]["commitmentAmount"])

    delta = astsMod.scale_to_asset_decimal_places(asset_id, 100)
    decrease_commitment = default_lp_commitment - delta
    lp.amend_provision(commit_amount=decrease_commitment, fee=0.15)

    decreased_commitment_lp_data = lp.get_lps_by_market_trader()
    actual_commitment_amount = decreased_commitment_lp_data[0]["node"]["commitmentAmount"]
    assert decrease_commitment == Decimal(actual_commitment_amount)

    # bond account will match the new commitment
    accountsMod.wait_for_balances_to_equal(
        [lp_trader], [(lp_bond_acct_balance[0] - delta)], "Bond", asset_id, market=_market.id
    )
    # excess funds from bond account are transferred to general account
    # given that the general account has retained its balance after epoch we can assume no fees have been taken
    accountsMod.wait_for_balances_to_equal([lp_trader], [(lp_general_acct_balance[0] + delta)], "General", asset_id)

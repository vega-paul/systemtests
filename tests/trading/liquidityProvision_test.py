import json
import logging
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from decimal import Decimal
import logging
import pytest
from modules.acctsMod import accountsMod
import settings
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.assetsMod import astsMod
from modules.utils import utils


@pytest.mark.liquidity
@pytest.mark.full
def test_reject_zero_commitments(market):
    """
    When an LP creates a new provision with zero commitment, it should be rejected with an error message stating that
    the commitment amount is zero. (0044-LIME-069)
    """
    liq_prov = LiquidityProvider(market_id=market, commit_amount=0)
    liq_prov.new_provision(error_msg="is not a valid number", confirm_status=None)


@pytest.mark.liquidity
@pytest.mark.full
def test_increase_above_general(proposer):
    """
    When LP increases their commitment higher than their account balance are rejected
    and old provision persists (0044-LIME-063)
    """
    new_lp = marketsTrading.traders(
        settings.context, deposit_amount=50000, trader_type="test_increase_above_general", new_trader_set=True
    )[0]
    _market = governMod.Market(settings.context, proposer, sla_provider=new_lp, sla_commitment=50000)
    _market.propose(proposer)

    _market.default_market_lp.amend_provision(commit_amount=60000, error_msg="commitment submission not allowed")
    lp = _market.default_market_lp.get_lps_by_market(expected_count=1)  # check for 1 live LP
    # check the lp commitment amount is still the initial value
    assert lp[0]["node"]["commitmentAmount"] == "50000000000000000000000"


@pytest.mark.liquidity
@pytest.mark.full
def test_liquidity_fee_factor_not_zero(opening_auction_future_market):
    """
    The resulting liquidity-fee-factor is never less than zero (0042-LIQF-003)
    """

    # create LP parties to participate
    lp_parties = marketsTrading.traders(settings.context, count=1, trader_type="test_liquidity_fee_factor_not_zero")

    market = opening_auction_future_market
    lp1 = LiquidityProvider(market_id=market.id, sla_provider=lp_parties[0], fee=-0.1)
    lp1.new_provision(error_msg="liquidity_provision_submission.fee (must be positive)", confirm_status=None)


@pytest.mark.liquidity
@pytest.mark.full
def test_party_cancels_commitments_in_open_auction(proposer):
    """
    For a market that is in opening auction and LP has committed liquidity:
    LP can cancel their commitment without incurring penalties (0044-LIME-053)
    """

    _market = governMod.Market(settings.context, proposer, sla_submit=False)
    _market.propose(proposer)

    liquidity_provision1 = LiquidityProvider(market_id=_market.id, fee=0.3, commit_amount=1)
    liquidity_provision1.new_provision()
    sla_trader = liquidity_provision1.sla_provider
    lp_gen_acct_balance = accountsMod.get_balances(
        [sla_trader], "General", asset=liquidity_provision1.asset_id, market=liquidity_provision1.market_id
    )[0]

    liquidity_provision1.cancel_provision()

    # no fees incurred due to cancel
    post_cancel_lp_bond_acct_balance = accountsMod.get_balances(
        [sla_trader], "Bond", asset=liquidity_provision1.asset_id, market=liquidity_provision1.market_id
    )[0]
    assert post_cancel_lp_bond_acct_balance == 0
    post_lp_gen_acct_balance = accountsMod.get_balances(
        [sla_trader], "General", asset=liquidity_provision1.asset_id, market=liquidity_provision1.market_id
    )[0]
    assert post_lp_gen_acct_balance == lp_gen_acct_balance

    liquidity_provision2 = LiquidityProvider(market_id=_market.id, fee=0.3, commit_amount=2)
    liquidity_provision2.new_provision()

    liquidity_provision3 = LiquidityProvider(
        market_id=_market.id, fee=0.3, sla_provider=liquidity_provision2.sla_provider, commit_amount=3
    )
    liquidity_provision3.new_provision(error_msg="liquidity provision already exists")


@pytest.mark.liquidity
@pytest.mark.full
def test_max_fee_factor(traders):
    """
    Change of market.liquidity.maximumLiquidityFeeFactorLevel will change the maximum liquidity fee factor.
    Any new submission or amendments must respect the new maximum (those that don't get rejected). (0044-LIME-006)
    """
    # trader
    ruser = traders[0]

    # market

    governMod.market(settings.context, prefix="MarketSLA", reset=True, create_new=True)

    market = settings.context["MarketSLA"]
    marketsTrading.CheckMarketData(marketId=market, state="Continuous")

    liq_prov = LiquidityProvider(
        market_id=market,
        sla_provider=ruser,
        commit_amount=100_000,
        fee="0.1",
    )
    # new liquidity provision and confirm active
    liq_prov.new_provision()

    oref1, oid1 = ordersMod.limit_order_submit(
        settings.context, market=market, size=1, price=1000, side="Sell", trader=ruser, tforce="GTC"
    )

    governMod.param_change(
        settings.context, keyChange="market.liquidity.maximumLiquidityFeeFactorLevel", valChange="0.3"
    )

    liq_prov.amend_provision(fee=0.6, error_msg="invalid liquidity provision fee")

    # lp amends using max fee and keep existing commitment - they do not have sufficient collateral in the settlement asset
    liq_prov.amend_provision(fee=0.3, error_msg="commitment submission not allowed")

    liq_prov.amend_provision(fee=0.2, commit_amount=100_000)

    # fill the old order and check the liquidity fee uses the amended max

    oref2, oid2 = ordersMod.limit_order_submit(
        settings.context,
        market=market,
        size=1,
        price=1000,
        side="Buy",
        trader=traders[1],
        tforce="GTC",
        confirm_status="Filled",
    )

    trade = json.loads(marketsTrading.wait_for_trade(oid1, oid2, return_trade=True))["trade"]
    assert int(trade["buyerFee"]["liquidityFee"]) == 200000000000000000000

    # check this max impacts new submissions and they are rejected if exceeding

    liq_prov = LiquidityProvider(
        market_id=market,
        sla_provider=ruser,
        commit_amount=100_000,
        fee="0.4",
    )
    # new liquidity provision and confirm active
    liq_prov.new_provision(error_msg="invalid liquidity provision fee", confirm_status=None)


@pytest.mark.liquidity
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
      - LP can increase their commitment and it will take effect immediately (0044-LIME-050)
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

    lp_data = lp.get_lps_by_market_trader()
    lp_bond_acct_balance = accountsMod.get_balances([lp_trader], "Bond", asset=asset_id, market=_market.id)
    lp_general_acct_balance = accountsMod.get_balances([lp_trader], "General", asset=asset_id)

    assert len(lp_data) > 0, "pre test condition, expected lp commitment"
    default_lp_commitment = lp_data[0]["node"]["commitmentAmount"]

    delta = astsMod.scale_to_asset_decimal_places(asset_id, 100)
    increase_commitment = Decimal(default_lp_commitment) + delta
    lp.amend_provision(commit_amount=increase_commitment, fee=0.15, already_scaled=True)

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


@pytest.mark.full
@pytest.mark.liquidity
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

    lp = LiquidityProvider(market_id=_market.id)
    lp.new_provision()
    lp.wait_for_lp_state()

    lp_trader = settings.context[settings.sla_party][0]
    trader1 = _traders[1]
    trader2 = _traders[2]
    logging.info(f"{lp_trader=} {trader1=} {trader2=}")
    asset_id = _market.proposal.assetId

    lp_data = lp.get_lps_by_market_trader()
    lp_bond_acct_balance = accountsMod.get_balances([lp_trader], "Bond", asset=asset_id, market=_market.id)
    lp_general_acct_balance = accountsMod.get_balances([lp_trader], "General", asset=asset_id)

    assert len(lp_data) > 0, "pre test condition, expect lp commitment"
    default_lp_commitment = Decimal(lp_data[0]["node"]["commitmentAmount"])

    delta = astsMod.scale_to_asset_decimal_places(asset_id, 100)
    decrease_commitment = default_lp_commitment - delta
    lp.amend_provision(commit_amount=decrease_commitment, fee=0.15, already_scaled=True)

    decreased_commitment_lp_data = lp.get_lps_by_market_trader()
    actual_commitment_amount = decreased_commitment_lp_data[0]["node"]["commitmentAmount"]

    assert Decimal(decrease_commitment) == Decimal(actual_commitment_amount)

    # bond account will match the new commitment
    accountsMod.wait_for_balances_to_equal(
        [lp_trader], [(lp_bond_acct_balance[0] - delta)], "Bond", asset_id, market=_market.id
    )
    # excess funds from bond account are transferred to general account
    # given that the general account has retained its balance after epoch we can assume no fees have been taken
    accountsMod.wait_for_balances_to_equal([lp_trader], [(lp_general_acct_balance[0] + delta)], "General", asset_id)


@pytest.mark.full
@pytest.mark.liquidity
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/9307")
def test_GFA_orders_SLA(context, proposer, traders):
    """
    GFA orders during auction from LP count towards LPs liquidity commitment (0044-LIME-079)
    """
    _market = governMod.Market(context, proposer, sla_submit=False, sla_commitment_min_time_fraction=0.1)
    _market.propose(proposer)
    assetId = context["AssetID"]
    marketsTrading.market_check(_market.id, "TRADING_MODE_OPENING_AUCTION")
    _market.submit_sla(submit_orders=False)

    pre_GFA_liq_provider_bond_bal = accountsMod.GetPartyAccountBal(
        context, trader=_market.default_market_lp.sla_provider, accType="Bond", asset=assetId
    )

    size = _market.default_market_lp.raw_commit_amount
    # LP places GFA orders in book in opening auction at size full commitment to meet SLA
    ordersMod.limit_order_submit(
        settings.context,
        market=_market.id,
        size=size,
        price=1,
        side="Sell",
        trader=_market.default_market_lp.sla_provider,
        tforce="GFA",
        already_scaled=False,
    )

    ordersMod.limit_order_submit(
        settings.context,
        market=_market.id,
        size=size,
        price=1.2,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
        already_scaled=False,
    )

    ordersMod.limit_order_submit(
        settings.context,
        market=_market.id,
        size=size,
        price=1,
        side="Buy",
        trader=_market.default_market_lp.sla_provider,
        tforce="GFA",
        already_scaled=False,
    )

    ordersMod.limit_order_submit(
        settings.context,
        market=_market.id,
        size=size,
        price=0.8,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
        already_scaled=False,
    )

    ordersMod.limit_order_submit(
        settings.context,
        market=_market.id,
        size=1,
        price=100,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
        already_scaled=False,
    )

    ordersMod.limit_order_submit(
        settings.context,
        market=_market.id,
        size=1,
        price=100,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
        already_scaled=False,
    )

    marketsTrading.market_check(_market.id)
    utils.pause_until_new_epoch()  # ensure we roll one epoch to slash bond account

    # did we meet SLA?
    # is the BOND account slashed?
    continuous_liq_provider_bond_bal = accountsMod.GetPartyAccountBal(
        context, trader=_market.default_market_lp.sla_provider, accType="Bond", asset=assetId
    )
    assert continuous_liq_provider_bond_bal == pre_GFA_liq_provider_bond_bal

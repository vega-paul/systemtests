import json
import logging
import pytest
import settings
from modules.govMod import governMod
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.orderMod import ordersMod
from modules.acctsMod import accountsMod
from modules.marketTrad import marketsTrading


@pytest.fixture(scope="function", autouse=True)
def setup(context):
    # market
    context["MarketSLA"] = governMod.market(context, prefix="MarketSLA", reset=True, create_new=True)
    # counter party trader
    context["counter_party"] = marketsTrading.traders(context, count=1, deposit=True, trader_type="traders")[0]
    settings.context = context
    yield
    ordersMod.cancel_all_market_orders(context, market=context["MarketSLA"])


@pytest.mark.liquidity
@pytest.mark.full
def test_reject_zero_commitments(context, market):
    """
    When an LP creates a new provision with zero commitment, it should be rejected with an error message stating that
    the commitment amount is zero. (0044-LIME-069)
    """
    liq_prov = LiquidityProvider(market_id=market, commit_amount=0)
    liq_prov.new_provision(error_msg="is not a valid number", confirm_status=None)


@pytest.mark.liquidity
@pytest.mark.full
def test_increase_above_general(context, proposer):
    """
    When LP increases their commitment higher than their account balance are rejected
    and old provision persists (0044-LIME-063)
    """
    new_lp = marketsTrading.traders(
        context, deposit_amount=50000, trader_type="test_increase_above_general", new_trader_set=True
    )[0]
    _market = governMod.Market(context, proposer, sla_provider=new_lp, sla_commitment=50000)
    _market.propose(proposer)

    _market.default_market_lp.amend_provision(commit_amount=60000, error_msg="commitment submission not allowed")
    _market.default_market_lp.get_lps_by_market(expected_count=1)  # check for 1 live LP


@pytest.mark.liquidity
@pytest.mark.full
def test_liquidity_fee_factor_not_zero(context, opening_auction_future_market):
    """
    The resulting liquidity-fee-factor is never less than zero (0042-LIQF-003)
    """

    # create LP parties to participate
    lp_parties = marketsTrading.traders(context, count=1, trader_type="test_liquidity_fee_factor_not_zero")

    market = opening_auction_future_market
    lp1 = LiquidityProvider(market_id=market.id, sla_provider=lp_parties[0], fee=-0.1)
    lp1.new_provision(error_msg="liquidity_provision_submission.fee (must be positive)", confirm_status=None)


@pytest.mark.liquidity
@pytest.mark.full
def test_party_cancels_commitments_in_open_auction(context, proposer):
    """
    For a market that is in opening auction and LP has committed liquidity:
    LP can cancel their commitment without incurring penalties (0044-LIME-053)
    """

    _market = governMod.Market(context, proposer, sla_submit=False)
    _market.propose(proposer)

    sla_trader = settings.context[settings.sla_party][0]

    liquidity_provision1 = LiquidityProvider(market_id=_market.id, sla_provider=sla_trader, fee=0.3, commit_amount=1)
    liquidity_provision1.new_provision()
    lp_bond_acct_balance = accountsMod.get_balances(
        [sla_trader], "Bond", asset=liquidity_provision1.asset_id, market=liquidity_provision1.market_id
    )
    lp_gen_acct_balance = accountsMod.get_balances(
        [sla_trader], "General", asset=liquidity_provision1.asset_id, market=liquidity_provision1.market_id
    )

    liquidity_provision1.cancel_provision()

    # no fees incurred due to cancel
    post_cancel_lp_bond_acct_balance = accountsMod.get_balances(
        [sla_trader], "Bond", asset=liquidity_provision1.asset_id, market=liquidity_provision1.market_id
    )
    assert post_cancel_lp_bond_acct_balance == 0
    post_lp_gen_acct_balance = accountsMod.get_balances(
        [sla_trader], "General", asset=liquidity_provision1.asset_id, market=liquidity_provision1.market_id
    )
    assert post_lp_gen_acct_balance == lp_gen_acct_balance

    liquidity_provision2 = LiquidityProvider(market_id=_market.id, sla_provider=sla_trader, fee=0.3, commit_amount=2)
    liquidity_provision2.new_provision()

    liquidity_provision3 = LiquidityProvider(market_id=_market.id, sla_provider=sla_trader, fee=0.3, commit_amount=3)
    liquidity_provision3.new_provision(error_msg="liquidity provision already exists")


@pytest.mark.liquidity
@pytest.mark.full
def test_max_fee_factor(context, traders):
    """
    Change of market.liquidity.maximumLiquidityFeeFactorLevel will change the maximum liquidity fee factor.
    Any new submission or amendments must respect the new maximum (those that don't get rejected). (0044-LIME-006)
    """
    # trader
    ruser = traders[0]

    # market
    market = context["market_test_liquidity_provision"]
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
        context, market=market, size=1, price=1000, side="Sell", trader=ruser, tforce="GTC"
    )

    governMod.param_change(context, keyChange="market.liquidity.maximumLiquidityFeeFactorLevel", valChange="0.3")

    liq_prov.amend_provision(fee=0.6, error_msg="invalid liquidity provision fee")

    liq_prov.amend_provision(fee=0.3, error_msg="commitment submission not allowed")

    liq_prov.amend_provision(fee=0.2, commit_amount=100_000)

    # fill the old order and check the liquidity fee uses the amended max

    oref2, oid2 = ordersMod.limit_order_submit(
        context,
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
    liq_prov.new_provision(error_msg="invalid liquidity provision fee")

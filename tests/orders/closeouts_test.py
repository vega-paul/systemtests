import pytest

from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.rewardMod import rewardMod
from decimal import Decimal
import logging


@pytest.mark.full
@pytest.mark.insurance_fund
def test_update_market_generate_insurance_balance(context, proposer):
    """
    Execute the closeout scenario on an market with the risk param set updated via a trx to consume enough margin to closeout party
    """
    astsMod.create_asset(context=context, asset_name="closeout_asset1", create_new=True)
    asset = context["closeout_asset1"]
    market = governMod.Market(context, proposer=proposer, assetId=asset)
    market.propose(proposer)
    ordersMod.reset_market(context, market.id, asset_to_use="closeout_asset1")

    # pass existing market into ins generator to force market update with correct risk profile
    ordersMod.fund_insurance_bal_by_closeout(context, proposer, "closeout_asset1", market=market)


@pytest.mark.insurance_fund
@pytest.mark.full
def test_create_market_generate_insurance_balance(context, proposer):
    """
    Execute the closeout scenario on an market with the risk param set to consume enough margin to closeout party
    """
    astsMod.create_asset(context=context, asset_name="closeout_asset2", create_new=True)

    # do not pass existing market into ins generator to force market creation with correct risk profile
    ordersMod.fund_insurance_bal_by_closeout(context, proposer, "closeout_asset2")


@pytest.mark.insurance_fund
@pytest.mark.full
def test_insurance_pool_behaviour_on_market_settlement(context, proposer):
    """
    Create 2 markets, fund insurance pool with 1 market, settle the market, check insurance pool and treasury
    When the market enters transitions from "trading terminated state" to "settled" state (see [market lifecyle](0043-MKTL-market_lifecycle.md)),
    the insurance pool account has its balance[redistributed](./0015-INSR-market_insurance_pool_collateral.md) to the on-chain treasury
    for the settlement asset of the market and other insurance pools using the same asset.
    Insurance pool should be getting shared equally between all markets with the same settlement asset + the on-chain treasury for the asset.
    Covers AC: 0015-INSR-002
    """
    astsMod.create_asset(context=context, asset_name="closeout_asset3", create_new=True)
    asset = context["closeout_asset3"]
    final_balance = rewardMod.get_api_asset_reward_pool(asset)
    oracle = governMod.Oracle(
        context=context,
        public_key=proposer,
        settlement_key_name="oracle.test.settlement",
        settlement_condition="GtThanEqual",
        settlement_value="100",
        termination_key_name="oracle.test.termination",
        termination_value="True",
    )
    # create a market
    market1 = governMod.Market(context, proposer=proposer, oracle=oracle, assetId=asset)
    market1.propose(proposer)
    ordersMod.reset_market(context, market1.id, asset_to_use="closeout_asset3")

    # create another market and fund the insurance pool
    market_id, insurance_balance = ordersMod.fund_insurance_bal_by_closeout(
        context, proposer, "closeout_asset3", oracle
    )
    logging.info(f"insurance Pool balance before market terminated: {insurance_balance}")
    final_balance = rewardMod.get_api_asset_reward_pool(asset)
    logging.info(f"treasury balance before market terminated: {final_balance}")

    # terminate the market with valid oracle message
    oracle.send_message({oracle.termination_key_name: "True"})
    marketsTrading.wait_for_market_terminated(market_id)
    oracle.send_settlement_data(1000)
    marketsTrading.wait_for_market_settled(market_id)
    final_balance = rewardMod.get_api_asset_reward_pool(asset, expected_value=3979822500000000000000)

    logging.info(f"insuranace Pool balance after market terminated: {insurance_balance}")
    logging.info(f"treasury balance after market terminated: {final_balance}")
    assert (
        Decimal(final_balance) == Decimal(insurance_balance) / 2
    ), f"Insurance pool is not getting shared equally between all markets with the same settlement asset + the on-chain treasury for the asset"

import pytest

from modules.acctsMod import accountsMod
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
    astsMod.create_asset(context=context, asset_name="closeout_asset1")
    asset = context["closeout_asset1"]
    ordersMod.fund_insurance_bal_by_closeout(context, proposer, "closeout_asset1", market=None)


@pytest.mark.insurance_fund
@pytest.mark.full
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/8008")
def test_insurance_pool_behaviour_on_market_settlement(context, proposer):
    """
    Create 2 markets, fund insurance pool with 1 market, settle the market, check insurance pool and treasury
    When the market enters transitions from "trading terminated state" to "settled" state (see [market lifecyle](0043-MKTL-market_lifecycle.md)),
    the insurance pool account has its balance[redistributed](./0015-INSR-market_insurance_pool_collateral.md) to the on-chain treasury
    for the settlement asset of the market and other insurance pools using the same asset.
    Insurance pool should be getting shared equally between all markets with the same settlement asset + the on-chain treasury for the asset.
    Covers AC: 0015-INSR-002
    """
    astsMod.create_asset(context=context, asset_name="closeout_asset3")
    asset = context["closeout_asset3"]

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
    ins_market_id, insurance_balance = ordersMod.fund_insurance_bal_by_closeout(
        context, proposer, "closeout_asset3", oracle
    )
    logging.info(f"insurance Pool balance before market terminated: {insurance_balance}")
    final_balance = rewardMod.get_api_asset_reward_pool(asset)
    logging.info(f"treasury balance before market terminated: {final_balance}")

    # terminate the market with valid oracle message
    oracle.send_message({oracle.termination_key_name: "True"})
    marketsTrading.wait_for_market_terminated(ins_market_id)
    oracle.send_settlement_data(1000)
    marketsTrading.wait_for_market_settled(ins_market_id)
    final_balance = rewardMod.get_api_asset_reward_pool(asset, expected_value=432400000000000000000)
    market1_insurance = accountsMod.get_market_accounts(market_id=market1.id, acct_type="Insurance", asset_id=asset)
    market2_insurance = accountsMod.get_market_accounts(market_id=ins_market_id, acct_type="Insurance", asset_id=asset)
    logging.info(
        f"Insurance Pools balance after market terminated: {market1.id} {market1_insurance=} {ins_market_id} {market2_insurance=}"
    )
    logging.info(f"Treasury balance after market terminated: {final_balance}")
    assert (
        Decimal(final_balance) == Decimal(insurance_balance) / 2
    ), f"Insurance pool is not getting shared equally between all markets with the same settlement asset + the on-chain treasury for the asset"

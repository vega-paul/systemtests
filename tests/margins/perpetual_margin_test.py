from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum
import pytest

from modules.acctsMod import accountsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.oraclesMod import oracleMod
from modules.orderMod import ordersMod
from modules.utils import utils

SpotOffset = Enum("SpotOffset", ["HIGHER", "LOWER"])
MarginBalance = Enum("MarginBalance", ["SAME", "HIGHER", "LOWER"])
FundingMargin = Enum("FundingMargin", ["ENABLED", "DISABLED"])


@dataclass
class PlacedOrder:
    context: dict
    trader: str
    market: governMod.Market
    market_depth: marketsTrading.MarketDepth
    side: str
    order_id: str
    order_ref: str
    price: int

    @property
    def asset_id(self) -> str:
        return self.context["AssetID"]

    @property
    def market_id(self) -> str:
        return self.market.id

    @property
    def party_id(self) -> str:
        return self.context["pubkeys"][self.trader]

    def get_margin_balance(self) -> int:
        return accountsMod.GetPartyAccountBal(self.context, self.trader, "Margin", self.asset_id, self.market.id)


@dataclass(eq=True, frozen=True)
class ScenarioSetup:
    margin_funding: FundingMargin
    offset: SpotOffset
    side: str

    @property
    def margin_funding_factor(self) -> str:
        return "1" if self.margin_funding == FundingMargin.ENABLED else "0"

    @property
    def spot_price(self) -> int:
        if self.offset == SpotOffset.HIGHER:
            return 1500
        else:
            return 500


class ScenarioResults(dict[ScenarioSetup, PlacedOrder]):
    def margin_change(self, trade_side: str, spot_offset: SpotOffset) -> MarginBalance:
        margin_without_funding = self[
            ScenarioSetup(FundingMargin.DISABLED, spot_offset, trade_side)
        ].get_margin_balance()
        margin_with_funding = self[ScenarioSetup(FundingMargin.ENABLED, spot_offset, trade_side)].get_margin_balance()

        if margin_with_funding > margin_without_funding:
            return MarginBalance.HIGHER
        elif margin_with_funding < margin_without_funding:
            return MarginBalance.LOWER
        else:
            return MarginBalance.SAME


def trade_aggresively(
    context: dict,
    trader: str,
    market: governMod.Market,
    market_depth: str,
    side: str,
) -> PlacedOrder:
    price = market_depth.best_ask if side == "Buy" else market_depth.best_bid
    ref, id = ordersMod.limit_order_submit(context, market.id, side, price, trader, "GTC")
    ordersMod.wait_for_order_status(ref, "STATUS_FILLED")

    result = PlacedOrder(
        context,
        trader,
        market,
        market_depth,
        side,
        id,
        ref,
        price,
    )

    logging.info(f"Order placed: {result}")
    return result


@pytest.mark.full
@pytest.mark.settlement
@pytest.mark.perpetual
def test_perps_margin(context: dict, proposer: str):
    """
    0053-PERP-015 margin levels of parties with long positions increased when funding payment is positive
    0053-PERP-016 margin levels of parties with short positions increased when funding payment is negative
    0053-PERP-017 events are emitted when funding payment changes
    """
    setups = [
        ScenarioSetup(FundingMargin.ENABLED, SpotOffset.HIGHER, "Buy"),
        ScenarioSetup(FundingMargin.DISABLED, SpotOffset.HIGHER, "Buy"),
        ScenarioSetup(FundingMargin.ENABLED, SpotOffset.LOWER, "Buy"),
        ScenarioSetup(FundingMargin.DISABLED, SpotOffset.LOWER, "Buy"),
        ScenarioSetup(FundingMargin.ENABLED, SpotOffset.HIGHER, "Sell"),
        ScenarioSetup(FundingMargin.DISABLED, SpotOffset.HIGHER, "Sell"),
        ScenarioSetup(FundingMargin.ENABLED, SpotOffset.LOWER, "Sell"),
        ScenarioSetup(FundingMargin.DISABLED, SpotOffset.LOWER, "Sell"),
    ]

    # We need more than the standard 5 traders...
    traders = marketsTrading.traders(context, count=9)

    # A separate trader for each of our scenarios
    traders_iter = iter(traders)

    # An extra one to do all our 'pretrades' to establish internal TWAP
    other_trader = next(traders_iter)

    results = ScenarioResults()
    for setup in setups:
        ds = oracleMod.DataSource()

        # Don't settle for a long time so we can observe margin
        ds.internal_time_trigger_spec(every=50000)
        # Make sure the eth contract is returning our spot price right from the start
        ds.ethereum_settle_spec(settlement_number_decimal_places=0, eth_initial_contract_price=setup.spot_price)

        market_config = governMod.PerpConfig(margin_funding_factor=setup.margin_funding_factor)
        market = governMod.Market(
            context=context,
            product="Perpetual",
            proposer=proposer,
            market_config=market_config,
            data_sources=ds,
        )
        market.propose(proposer, state="Enacted")
        ordersMod.reset_market(context, market.id)

        # Should be getting some data points with our spot price in
        utils.assert_funding_period_data_point_event(market, setup.spot_price, "SOURCE_EXTERNAL")

        # Get the market depth so we know where to put our orders
        depth_dict = marketsTrading.get_market_depth(market.id)
        depth = marketsTrading.MarketDepth.from_dict(market.dec, market.pos_dec, depth_dict)

        # We need to place two trades to establish a twap on the internal price
        preorder1 = trade_aggresively(context, other_trader, market, depth, setup.side)
        preorder2 = trade_aggresively(context, other_trader, market, depth, setup.side)
        utils.assert_funding_period_data_point_event(market, preorder2.price, "SOURCE_INTERNAL", twap=preorder2.price)

        # Finally place the trade for the trader whose margin we will observe
        order = trade_aggresively(context, next(traders_iter), market, depth, setup.side)

        # All should have been at the same price
        assert order.price == preorder1.price
        assert order.price == preorder2.price

        # Sanity Check
        if setup.offset == SpotOffset.HIGHER:
            assert order.price < setup.spot_price
        else:
            assert order.price > setup.spot_price

        results[setup] = order

    assert results.margin_change("Buy", SpotOffset.HIGHER) == MarginBalance.SAME
    assert results.margin_change("Buy", SpotOffset.LOWER) == MarginBalance.HIGHER
    assert results.margin_change("Sell", SpotOffset.HIGHER) == MarginBalance.HIGHER
    assert results.margin_change("Sell", SpotOffset.LOWER) == MarginBalance.SAME

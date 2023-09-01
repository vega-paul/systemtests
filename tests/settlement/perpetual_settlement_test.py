import logging

import pytest
import time

from modules.govMod import governMod
from modules.marketTrad import marketsTrading

from vega import (
    governance_pb2 as gov,
)


def get_perpetual_settlement_interval(market_id):
    """
    Return the settlement schedule interval in seconds
    # TODO might be nicer as a method on a PerpetualMarket object
    """
    instrument = marketsTrading.get_market(marketId=market_id)["tradableInstrument"]["instrument"]
    perp = instrument.get("perpetual")
    assert perp, f"expected market to be a perpetual but it was not"

    logging.info(f"perpetual details: {perp}")
    interval = perp["dataSourceSpecForSettlementSchedule"]["data"]["internal"]["timeTrigger"]["triggers"][0]["every"]
    logging.info(f"found settlement schedule interval: {interval}")
    return int(interval)


@pytest.mark.full
@pytest.mark.settlement
@pytest.mark.perpetual
def test_no_periodic_settlement_in_opening_auction(context, proposer):
    """
    0053-PERP-006
    Receiving an event from the settlement schedule oracle during the opening auction does not cause settlement
    """
    market = governMod.Market(context=context, product="Perpetual", proposer=proposer)
    market.propose(proposer, state="Enacted")

    # get the settlement period
    interval = get_perpetual_settlement_interval(market.id)

    # make sure its in opening auction
    market_details = marketsTrading.get_market(marketId=market.id)
    assert market_details["tradingMode"] == "TRADING_MODE_OPENING_AUCTION"

    # wait twice the internal while checking that the first funding period is never started
    timeout = time.time() + (2 * interval)
    while time.time() < timeout:
        # check the initial period never starts
        resp = marketsTrading.list_market_funding_periods(market.id)
        assert len(resp["fundingPeriods"]["edges"]) == 0, f"expected no funding periods, got {resp}"
        time.sleep(0.2)

    # confirm we are still in an opening auction
    market_details = marketsTrading.get_market(marketId=market.id)
    assert market_details["tradingMode"] == "TRADING_MODE_OPENING_AUCTION"


@pytest.mark.full
@pytest.mark.settlement
@pytest.mark.perpetual
def test_perpetual_cannot_update_settlement_asset():
    """
    0053-PERP-004
    It is not possible to change settlement asset via governance.
    """
    proto = gov.UpdatePerpetualProduct
    assert "settlement_asset" not in dir(proto)

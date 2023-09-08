import logging

import pytest
import time

from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.oraclesMod import oracleMod
from modules.utils import utils

from vega import (
    governance_pb2 as gov,
)


@pytest.mark.full
@pytest.mark.settlement
@pytest.mark.perpetual
def test_perpetual_market_continuous(
    context,
    proposer,
    asset,
):
    """
    0053-PERP-007
    Receiving correctly formatted data from settlement data oracles and settlement schedule oracles during continuous trading results in periodic settlement.
    """

    market = governMod.Market(context=context, product="Perpetual", proposer=proposer)
    market.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, market.id)

    # check that funding periods and data points appear
    resp = marketsTrading.list_market_funding_periods(market.id)
    assert len(resp["fundingPeriods"]["edges"]) > 0, f"funding periods should have started, found none"

    # cause a trade to generate a internal data-point
    traders = marketsTrading.traders(
        context,
        count=2,
        new_trader_set=True,
        deposit=True,
    )
    order_profile_dict = [
        {
            "market": market.id,
            "side": "Buy",
            "price": "950",
            "trader": traders[0],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market.id,
            "side": "Sell",
            "price": "900",
            "trader": traders[1],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
    ]
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    # check that data-points arrive
    wait_for_first_data_point(market.id, "internal")
    wait_for_first_data_point(market.id, "external")

    # now wait for the funding period to end and that we have non-zero funding payment
    funding_period = wait_for_funding_period_end(market.id)
    assert int(funding_period["fundingPayment"]) != 0
    assert funding_period["fundingRate"] != 0

    # check that a funding-rate is seen in the market data
    market_data = marketsTrading.get_market_data(market.id)
    funding_rate = market_data.get("fundingRate")
    assert funding_rate is not {None, "0"}, f"expected a non-zero funding rate in market data, got {funding_rate}"

    # market termination
    proposal = governMod.UpdateMarketStateProposal(market.id, update_type="Terminate", submit_price=True)
    proposal.propose(proposer, state="Enacted")
    marketsTrading.wait_for_market_state(market.id, "STATE_CLOSED")


@pytest.mark.full
@pytest.mark.settlement
@pytest.mark.perpetual
def test_no_periodic_settlement_in_opening_auction(context, proposer):
    """
    0053-PERP-006
    Receiving an event from the settlement schedule oracle during the opening auction does not cause settlement

    0053-PERP-018
    No data relating to funding payment is available until the perpetual futures market leaves the opening auction.
    """
    market = governMod.Market(context=context, product="Perpetual", proposer=proposer)
    market.propose(proposer, state="Enacted")

    # get the settlement period
    interval = marketsTrading.get_perpetual_settlement_interval(market.id)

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

    # check all data is empty
    resp = marketsTrading.list_market_funding_period_data_points(market.id)
    assert len(resp["fundingPeriodDataPoints"]["edges"]) == 0

    market_data = marketsTrading.get_market_data(market.id)
    assert market_data.get("fundingRate") in {None, "0"}, f"expected no funding rate in market data"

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


@pytest.mark.full
@pytest.mark.settlement
@pytest.mark.perpetual
def test_update_perp_market(context, proposer, traders):
    """
    0053-PERP-003
    Any of the data sources used by the product can be changed via governance.
    """
    market = governMod.Market(context=context, product="Perpetual", proposer=proposer)
    market.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, market.id)

    # BONUS: try to update a perpetual into a future
    updated_market = governMod.UpdateMarket(
        context,
        market.id,
        product="Future",
        proposer=proposer,
    )
    updated_market.propose(proposer, state="Rejected", proposal_exception_expected=True)

    # update market to change data-sources
    new_funding_interval = 2 * int(get_perpetual_settlement_interval(market.id))
    new_data_sources = oracleMod.DataSource()
    new_data_sources.internal_time_trigger_spec(every=new_funding_interval)

    # external data source is now signer messages and not ethereum oracles
    public_key = utils.trader_lookup(traders[1])
    new_data_sources.external_settle_spec(
        public_key=public_key,
        filter_value="1000",
        filter_condition="LessThan",
    )

    # check that the key is not in use before the update
    new_data_sources.send_message(
        pubkey=new_data_sources.settle_public_key,
        message={new_data_sources.settle_key_name: "100"},
        error="no one listens to the public keys that signed this oracle data",
    )

    updated_market = governMod.UpdateMarket(
        context,
        market.id,
        product="Perpetual",
        proposer=proposer,
        data_sources=new_data_sources,
    )
    updated_market.propose(proposer)

    logging.info("checking that we can now send settlement data via signed-message")
    new_data_sources.send_message(
        pubkey=new_data_sources.settle_public_key,
        message={new_data_sources.settle_key_name: "100"},
    )

    logging.info("checking that the settlement interval of the perpetual market has changed")
    funding_interval = get_perpetual_settlement_interval(market.id)
    assert funding_interval == new_funding_interval, f"time-trigger did not update in data-node"

    funding_period = wait_for_funding_period_end(market.id)
    logging.info(f"funding period just ended: {funding_period}")
    interval = int(funding_period["end"]) - int(funding_period["start"])

    # note the interval from the data-source is in seconds, but in the funding API gives it in nanoseconds
    assert interval >= (new_funding_interval * 1000000000)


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


def wait_for_first_data_point(market_id, source=None):
    data_points = []
    wait = time.time() + 10
    while time.time() < wait:
        resp = marketsTrading.list_market_funding_period_data_points(market_id, source=source)
        data_points = resp["fundingPeriodDataPoints"]["edges"]
        if len(data_points) > 0:
            return data_points
        time.sleep(0.5)
    assert len(data_points) > 0, f"expected any data-point by now, it did not arrive"


def wait_for_funding_period_end(market_id):
    """
    Wait until the current funding period ends, and returns it
    """
    # current current seq
    seq = 0
    current = marketsTrading.list_market_funding_periods(market_id)
    if len(current["fundingPeriods"]["edges"]) != 0:
        seq = current["fundingPeriods"]["edges"][0]["node"]["seq"]

    # we'll wait the data-source interval plus some tolerance
    now = time.time() + get_perpetual_settlement_interval(market_id) + 10
    while time.time() < now:
        resp = marketsTrading.list_market_funding_periods(market_id)

        if len(resp["fundingPeriods"]["edges"]) != 0:
            if seq < resp["fundingPeriods"]["edges"][0]["node"]["seq"]:
                return resp["fundingPeriods"]["edges"][1]["node"]

        time.sleep(0.5)
    assert False, f"next funding period did not appear"

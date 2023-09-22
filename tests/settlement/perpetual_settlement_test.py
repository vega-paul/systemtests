import logging

import pytest
import time

from modules.utils import utils
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.acctsMod import accountsMod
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
def test_perpetual_market_funding_payments(
    context,
    proposer,
    asset,
):
    """
    0053-PERP-007
    Receiving correctly formatted data from settlement data oracles and settlement schedule oracles during continuous trading results in periodic settlement.

    0053-PERP-008
    Receiving correctly formatted data from the settlement data and settlement schedule oracles during liquidity monitoring auction results in the exchange
    of periodic settlement cashflows.

    0053-PERP-009
    Receiving correctly formatted data from the settlement data and settlement schedule oracles during price monitoring auction results in the exchange
    of periodic settlement cashflows.

    0053-PERP-020
    For each of the fully completed past funding periods the following data is available (subject to data-node's retention settings):
     - funding period start time
     - funding period end time
     - funding rate
     - funding payment
     - external (spot) price TWAP
     - internal (mark) price TWAP
    """

    market = governMod.market(
        context=context,
        product="Perpetual",
        price_monitoring_triggers={"horizon": 1, "probability": "0.99", "auctionExtension": 10},
        reset=True,
        return_proposal_object=True,
        data_sources=oracleMod.DataSource.default_perpetual(),
    )

    # check we are continuous and that we've started a funding period
    marketsTrading.market_check(marketId=market.id, reqd_state="TRADING_MODE_CONTINUOUS")
    wait_for_funding_period_end(market.id)

    # cause a trade to generate a internal data-point and two traders with +/- positions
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
    wait_for_first_data_point(market.id, "external")
    wait_for_first_data_point(market.id, "internal")

    # assert payments for continous
    logging.info("0053-PERP-007 checking periodic settlement in CONTINUOUS trading")
    assert_funding_payments(market.id, context["pubkeys"][traders[0]], context["pubkeys"][traders[1]])

    # kick it into liquidity auction
    logging.info("moving market into a liquidity auction")
    ordersMod.reset_market(context, market.id, state_reqd="TRADING_MODE_MONITORING_AUCTION")
    market_data = marketsTrading.get_market_data(market.id)
    logging.info(f"market_data: {market_data}")
    assert market_data["trigger"] == "AUCTION_TRIGGER_LIQUIDITY_TARGET_NOT_MET"

    # assert more payments
    logging.info("0053-PERP-008 checking periodic settlement in LIQUIDITY AUCTION trading")
    assert_funding_payments(market.id, context["pubkeys"][traders[0]], context["pubkeys"][traders[1]])

    # kick is into continuous -> price auction
    logging.info("moving market into continuous trading, then a price monitoring auction")
    ordersMod.reset_market(context, market.id)
    marketsTrading.market_check(marketId=market.id, reqd_state="TRADING_MODE_CONTINUOUS")
    ordersMod.limit_order_submit(
        context,
        market=market.id,
        size=1,
        price=5000,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    marketsTrading.market_check(marketId=market.id, reqd_state="TRADING_MODE_MONITORING_AUCTION")
    market_data = marketsTrading.get_market_data(market.id)
    assert market_data["trigger"] == "AUCTION_TRIGGER_PRICE"

    logging.info("0053-PERP-009 checking periodic settlement in LIQUIDITY AUCTION trading")
    assert_funding_payments(market.id, context["pubkeys"][traders[0]], context["pubkeys"][traders[1]])

    logging.info("and after all that, terminate the perpetual market")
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
    data_sources = oracleMod.DataSource.default_perpetual()
    market = governMod.Market(context=context, product="Perpetual", proposer=proposer, data_sources=data_sources)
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
    logging.info(f"marketdata: {market_data}")
    assert "productData" not in market_data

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
    data_sources = oracleMod.DataSource.default_perpetual()
    market = governMod.Market(context=context, product="Perpetual", proposer=proposer, data_sources=data_sources)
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
    wait = time.time() + 30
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
    seq = -1
    current = marketsTrading.list_market_funding_periods(market_id)
    if len(current["fundingPeriods"]["edges"]) != 0:
        seq = int(current["fundingPeriods"]["edges"][0]["node"]["seq"])

    # we'll wait the data-source interval plus some tolerance
    now = time.time() + get_perpetual_settlement_interval(market_id) + 10
    while time.time() < now:
        resp = marketsTrading.list_market_funding_periods(market_id)

        if len(resp["fundingPeriods"]["edges"]) != 0:
            if seq < int(resp["fundingPeriods"]["edges"][0]["node"]["seq"]):
                return resp["fundingPeriods"]["edges"][1]["node"]

        time.sleep(0.5)
    assert False, f"next funding period did not appear"


def assert_funding_payments(market_id, win_party, lose_party):
    """
    Check that at the end of the current finding period of the given market, a funding payment value is
    calculated and visible via the APIs, and that the given lose/win parties have win/lose ledger entires
    for the payment when the funding period ends.
    """
    # now wait for the funding period to end and that we have non-zero funding payment
    funding_period = wait_for_funding_period_end(market_id)
    assert str(funding_period["fundingPayment"]) != "0"
    assert str(funding_period["fundingRate"]) != "0"
    assert str(funding_period["internalTwap"]) != "0"
    assert str(funding_period["externalTwap"]) != "0"
    assert str(funding_period["start"]) != "0"
    assert str(funding_period["end"]) != "0"

    # check that a funding-rate is seen in the market data
    market_data = marketsTrading.get_market_data(market_id)
    funding_rate = market_data["productData"]["perpetualData"]["fundingRate"]
    assert str(funding_rate) not in {"", "0"}, f"expected a non-zero funding rate in market data, got {funding_rate}"

    mid_period = (int(funding_period["start"]) + int(funding_period["end"])) / 2
    logging.info(f"checking that {win_party} had a won payment taken in this funding period")
    entries = accountsMod.list_ledger_entries(
        market_id=market_id,
        to_party_id=win_party,
        transfer_type="PerpetualsFundingWin",
        from_timestamp=mid_period,
    )
    assert len(entries) == 1

    logging.info(f"checking that {lose_party} had a loss payment taken in this funding period")
    entries = accountsMod.list_ledger_entries(
        market_id=market_id,
        from_party_id=lose_party,
        transfer_type="PerpetualsFundingLoss",
        from_timestamp=mid_period,
    )
    assert len(entries) == 1

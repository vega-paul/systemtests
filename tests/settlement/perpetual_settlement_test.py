import decimal
from decimal import Decimal, getcontext
import logging

import pytest
import time

from modules.utils import utils
from modules.assetsMod import astsMod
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

    0053-PERP-019
    For the ongoing period the following data is available via the API:
    - funding period start time
    - estimate time
    - funding rate estimate
    - funding payment estimate
    - external (spot) price TWAP to-date
    - internal (mark) price TWAP to-date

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

    # assert payments for continuous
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
def test_perpetual_market_current_funding_period(
    context,
    proposer,
    asset,
):
    """
    0053-PERP-019
    For the ongoing period the following data is available via the API:
    - funding period start time
    - estimate time
    - funding rate estimate
    - funding payment estimate
    - external (spot) price TWAP to-date
    - internal (mark) price TWAP to-date
    """
    # Use a data source with a longer settlement schedule so that we have time to modify things
    data_source = oracleMod.DataSource().default_perpetual()
    data_source.internal_time_trigger_spec(every=10)

    market = governMod.market(
        context=context,
        product="Perpetual",
        reset=True,
        return_proposal_object=True,
        data_sources=data_source,
    )

    # Send in a default price for the data source
    data_source.eth_send_settlement_data(price=1000)

    # check we are continuous and that we've started a funding period
    marketsTrading.market_check(marketId=market.id, reqd_state="TRADING_MODE_CONTINUOUS")

    # cause a trade to generate a internal data-point and two traders with +/- positions
    traders = marketsTrading.traders(
        context,
        count=2,
        new_trader_set=True,
        deposit=True,
    )

    def trade_at(price):
        order_profile_dict = [
            {
                "market": market.id,
                "side": "Buy",
                "price": str(price),
                "trader": traders[0],
                "tforce": "GTC",
                "confirm_datanode": True,
            },
            {
                "market": market.id,
                "side": "Sell",
                "price": str(price),
                "trader": traders[1],
                "tforce": "GTC",
                "confirm_datanode": True,
            },
        ]
        return ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    trade_at(950)
    # check that data-points arrive
    wait_for_funding_period_end(market.id)

    # Confirm starting values
    perp_data = marketsTrading.get_market_data(market.id)["productData"]["perpetualData"]
    assert perp_data["fundingPayment"] == "-50000000000000000000"
    assert perp_data["internalTwap"] == "950000000000000000000"
    assert perp_data["externalTwap"] == "1000000000000000000000"
    assert perp_data["fundingRate"] == "-0.05"

    # Trade at 920, and wait for funding period to stabilise down there.
    trade_at(920)

    wait_for_internal_twap_to_hit(market.id, start_price=950, end_price=920, timeout=15)

    orders = trade_at(920)
    data_source.eth_send_settlement_data(price=970)
    wait_for_internal_twap_to_hit(
        market.id, start_price=1000, end_price=970, timeout=15, changing_attribute="externalTwap"
    )

    logging.info("and after all that, terminate the perpetual market")
    proposal = governMod.UpdateMarketStateProposal(market.id, update_type="Terminate", submit_price=True)
    proposal.propose(proposer, state="Enacted")
    marketsTrading.wait_for_market_state(market.id, "STATE_CLOSED")


def wait_for_internal_twap_to_hit(
    market_id, start_price, end_price, timeout=10, override_asset_precision=18, changing_attribute="internalTwap"
):
    """
    Monitors funding data as a result to a change of internal twap (as a result of a trade).
    """
    start = time.time()
    start_price = astsMod.scale_to_asset_decimal_places(
        amount=start_price, override_asset_precision=override_asset_precision
    )
    end_price = astsMod.scale_to_asset_decimal_places(
        amount=end_price, override_asset_precision=override_asset_precision
    )
    last_price = None
    seq = get_current_funding_period_id(market_id)
    while time.time() < start + timeout:
        perp_data = marketsTrading.get_market_data(market_id)["productData"]["perpetualData"]
        int_twap_price = int(perp_data["internalTwap"])
        ext_twap_price = int(perp_data["externalTwap"])
        funding_rate = Decimal(perp_data["fundingRate"])
        funding_payment = Decimal(perp_data["fundingPayment"])
        assert funding_payment == int_twap_price - ext_twap_price

        if changing_attribute == "internalTwap":
            changing_price = int_twap_price
        elif changing_attribute == "externalTwap":
            changing_price = ext_twap_price
        else:
            raise AssertionError(f"Unrecognised attribute")

        assert changing_price >= min(start_price, end_price)
        assert changing_price <= max(start_price, end_price)
        if last_price:
            # Either we're ascending or we're descending...
            assert (start_price > end_price and changing_price <= last_price) or (
                end_price > start_price and changing_price >= last_price
            ), f"Expect price to ascend/descend consistently until next funding period"

        # TODO: This is actually only 16dp funding rate for some reason. Bug?
        # TODO: Calculate exact value, rather than ignoring rounding errors in calculation. (System tests aren't
        #  really the place for testing these calculations, so realistically we're happy if the two numbers are
        #  extremely close
        assert abs(funding_rate - funding_payment / ext_twap_price) < Decimal("0.0000000000000001")

        if changing_price == end_price:
            assert get_current_funding_period_id(market_id) == seq + 1
            return

        last_price = changing_price
        time.sleep(0.2)

    raise AssertionError(f"Didn't hit expected price: {changing_attribute} in time. Got: {changing_price}")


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
    wait = time.time() + 30
    while time.time() < wait:
        resp = marketsTrading.list_market_funding_period_data_points(market_id, source=source)
        data_points = resp["fundingPeriodDataPoints"]["edges"]
        if len(data_points) > 0:
            return data_points
        time.sleep(0.5)
    assert len(data_points) > 0, f"expected any data-point by now, it did not arrive"


def get_current_funding_period_id(market_id):
    """
    Return the current funding period sequence id. Returns -1 if no funding periods have yet passed.
    """
    seq = -1
    current = marketsTrading.list_market_funding_periods(market_id)
    if len(current["fundingPeriods"]["edges"]) != 0:
        seq = int(current["fundingPeriods"]["edges"][0]["node"]["seq"])
    return seq


def wait_for_funding_period_end(market_id):
    """
    Wait until the current funding period ends, and returns it
    """
    # Get current seq. Record as -1 if none seen yet, so any seq will be higher.
    seq = get_current_funding_period_id(market_id)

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

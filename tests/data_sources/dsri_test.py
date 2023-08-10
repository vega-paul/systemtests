import logging
import time

import pytest

from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import wait_for_market_terminated
from modules.networkMod import networkMod
from modules.oraclesMod import oracleMod
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import WaitOrderFilled

context = None


@pytest.fixture(scope="module")
def dsri_available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return networkMod.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture(scope="module")
def dsri_proposer(
    context,
    dsri_available_stakeholders,
):
    prop = dsri_available_stakeholders[0][0]
    networkMod.top_up_asset_balance(stakeholders=[prop], asset="AssetID")
    return prop


@pytest.fixture(scope="function")
def dsri_traders(context):
    return marketsTrading.traders(context, count=2, deposit=True, trader_type="traders")


@pytest.mark.full
@pytest.mark.oracles
@pytest.mark.parametrize(
    "filter_condition, time_delta",
    [
        pytest.param("GtThan", 60, id="0047-DSRF-020-GtThan"),
        pytest.param("GtThanEqual", 60, id="0047-DSRF-022-GtThanEqual"),
    ],
)
def test_internal_oracle_filters(context, proposer, traders, filter_condition, time_delta):
    """
    0048-COSMICELEVATOR-005
    When trading termination time is set in the future, market settles automatically at timestamp
    0047-DSRF-020
    0047-DSRF-022
    0016-PFUT-001 - trading is terminated by datetime event
    """

    trading_stamp = str(int(time.time()) + time_delta)

    public_key = context["pubkeys"][proposer]
    data_sources = oracleMod.DataSource()
    data_sources.internal_term_spec(filter_value=trading_stamp, filter_condition=filter_condition)
    data_sources.external_settle_spec(
        public_key=public_key,
        filter_value="60",
        filter_condition=filter_condition
    )

    # Create market with internal termination
    _market = governMod.Market(
        context=context,
        proposer=proposer,
        data_sources=data_sources,
    )
    _market.propose(proposer)

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id)

    # open a position on market 1
    ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=100,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context, market=_market.id, size=1, price=100, side="Sell", trader=traders[1], tforce="GTC"
    )
    WaitOrderFilled(order2ref, 20)

    # trading termination happens automatically at specified time. no need for oracle message
    wait_for_market_terminated(_market.id, time_delta + 10)


def test_oracle_updated_with_termination_trigger():
    pass


@pytest.mark.full
@pytest.mark.oracles
def test_update_term_future_trigger(context, dsri_proposer, dsri_traders):
    """
    Change a cash settled futures market so the trading terminated trigger source becomes a time
    triggered blank Value data source (or one with any value, to be discarded) with the trigger
    time being in the future. The market state changes to trading terminated at the time of the trigger.
    0048-DSRI-010
    Also covers
    0016-PFUT-004 - Either data source can be changed via governance
    """

    proposer = dsri_proposer
    # create internal oracle with timestamp for termination far in the future
    trading_stamp = str(int(time.time()) + 500)

    data_sources = oracleMod.DataSource()
    public_key = context["pubkeys"][proposer]
    data_sources.external_term_spec(public_key=public_key,
                                     filter_value=trading_stamp)
    data_sources.external_settle_spec(
        public_key=public_key,
        filter_value="120",
        filter_condition="GtThan"
    )

    _market = governMod.Market(
        context,
        proposer,
        data_sources=data_sources,
    )
    _market.propose(proposer)

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # update market termination trigger to a future time
    updated_trading_stamp = str(int(time.time()) + 20)

    data_sources.external_term_spec(public_key=public_key,
                                     filter_value=updated_trading_stamp)
    data_sources.external_settle_spec(
        public_key=public_key,
        filter_value="120",
        filter_condition="GtThanEqual"
    )

    _update = governMod.UpdateMarket(
        context,
        marketId=_market.id,
        proposer=proposer,
        data_sources=data_sources,
    )
    _update.propose(proposer)
    # wait for termination (include term condition)
    marketsTrading.wait_for_market_terminated(_market.id, 20)


@pytest.mark.full
@pytest.mark.oracles
@pytest.mark.parametrize(
    "time_delta",
    [
        pytest.param(30, id="future_time"),
        pytest.param(-100, id="past_time"),
    ],
)
def test_update_oracle_type_and_check_outdated_oracle_keys_dont_apply(context, dsri_proposer, dsri_traders, time_delta):
    """
    0045-DSRC-008
    Changes in data source references (e.g. via governance vote) must allow changing between any valid data source
    definitions, including to a data source of a different type of data source.
    0048-DSRI-011
    Change a cash settled futures market so the trading terminated trigger source becomes a Vega time changed value data
    source with a greater than or greater than or equal filter against a time in the future. The market state changes to
    trading terminated at the time of the trigger.
    0048-DSRI-012
    Change a cash settled futures market so the trading terminated trigger source becomes a Vega time changed value
    data source with a greater than or greater than or equal filter against a time in the past. The market state changes
    to trading terminated immediately
    0028-GOVE-012
    Verify that an enacted market which uses trading terminated key ktt1 and settlement price key ksp1 which is changed
    via governance proposal to use trading terminated key ktt2 and settlement price key ksp2 can terminate trading using
    ktt2 but cannot terminate trading using ktt1 and ksp2 can submit the settlement price causing market to settle but
    the key ksp1 cannot settle the market.
    """
    proposer = dsri_proposer

    data_sources = oracleMod.DataSource()
    public_key = context["pubkeys"][proposer]
    data_sources.external_term_spec(public_key=public_key)
    data_sources.external_settle_spec(
        public_key=public_key,
        filter_value="120",
        filter_condition="GtThan",
        key_name="price.BTC.value"
    )



    _market = governMod.Market(
        context,
        proposer=proposer,
        data_sources=data_sources,
    )
    _market.propose(proposer)
    # Take market into continuous trading
    ordersMod.reset_market(context, _market.id)

    # update market to internal oracle with a vega time termination trigger
    termination_timestamp = str(int(time.time()) + time_delta)

    data_sources = oracleMod.DataSource()
    data_sources.external_term_spec(public_key=public_key,
                                    filter_key_type="Timestamp",
                                    filter_condition="GtThan",
                                    filter_value=termination_timestamp)
    data_sources.external_settle_spec(
        public_key=public_key,
        filter_value="110",
        filter_condition="Equals",
        key_name="price.BTC.value2"
    )


    # Second filter happens at delta_time seconds in the future
    _update = governMod.UpdateMarket(context, _market.id, proposer, data_sources=data_sources)
    _update.propose(proposer)
    # try and fail to terminate immediately with a boolean
    data_sources.send_message({data_sources.term_key_name: "True"}, exception_expected=True)

    # wait for the first 10/20 seconds to make sure termination failed
    if time_delta > 0:
        with pytest.raises(AssertionError):
            marketsTrading.wait_for_market_terminated(_market.id, timeout=10)

    # now wait the second 10/20 more seconds for termination by vega time of the market
    marketsTrading.wait_for_market_terminated(_market.id, timeout=20)

    # now attempt to settle the market with a price matching the first settlement_filter
    data_sources.send_message({data_sources.settle_key_name: "121"}, exception_expected=True)

    # send the updated filter value and settle the market
    data_sources.send_message({data_sources.settle_key_name: "110"})
    marketsTrading.wait_for_market_settled(_market.id)


@pytest.mark.full
@pytest.mark.oracles
def test_termination_oracle_update_after_market_terminates(context, proposer):
    """
    0048-DSRI-015
    Termination oracle updated after market is terminated
        setup one market with a boolean termination
        terminate the market (but do not settle it)
        update the market to have a time based termination
        update the market to have an earlier time based termination
        wait until the first timer to tick
        send settlement message
        assert the the market settles successfully
    """
    # setup one market with a boolean termination

    data_sources = oracleMod.DataSource()
    public_key = context["pubkeys"][proposer]
    data_sources.external_term_spec(public_key=public_key,
                                    key_name="trading.termination")
    data_sources.external_settle_spec(
        public_key=public_key,
        filter_value="120",
        filter_condition="GtThan",
        key_name="price.BTC.value"
    )


    market = governMod.Market(
        context=context,
        proposer=proposer,
        data_sources=data_sources,
    )
    market.propose(proposer)
    # Take market into continuous trading
    ordersMod.reset_market(context, market.id, keep_orders=True)
    # terminate the market (but do not settle it)
    data_sources.send_message({data_sources.term_key_name: "True"})
    marketsTrading.wait_for_market_terminated(market.id)

    #  update the market to have a time based termination
    termination_timestamp = str(int(time.time() + 60))

    data_sources.internal_term_spec(filter_value=termination_timestamp)

    update = governMod.UpdateMarket(context, marketId=market.id, proposer=proposer, data_sources=data_sources)
    update.propose(proposer)

    # update the market to have an earlier time based termination
    termination_timestamp2 = str(int(time.time() + 30))

    data_sources.internal_term_spec(filter_value=termination_timestamp2)

    update = governMod.UpdateMarket(context, marketId=market.id, proposer=proposer, data_sources=data_sources)
    update.propose(proposer)

    # wait until the first timer to tick and settle the market
    while time.time() < int(termination_timestamp2):
        time.sleep(1)
    data_sources.send_message({data_sources.settle_key_name: "150"})
    marketsTrading.wait_for_market_settled(market.id)

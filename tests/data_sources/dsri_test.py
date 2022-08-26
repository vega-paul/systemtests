import logging
import time

import pytest

from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import wait_for_market_state, get_market, wait_for_market_terminated
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import WaitOrderFilled

context = None


@pytest.fixture(scope='module')
def dsri_available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return networkMod.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture(scope='module')
def dsri_proposer(context,
                  dsri_available_stakeholders,
                  ):
    prop = dsri_available_stakeholders[0][0]
    networkMod.top_up_stakeholders_if_needed(stakeholders=[prop], asset='AssetID')
    return prop


@pytest.fixture(scope='function')
def dsri_traders(context):
    return marketsTrading.traders(context, count=2, deposit=True, trader_type='traders')


@pytest.mark.skip("Value sources are not implemented yet")
@pytest.mark.oracles
def test_settlement_update_when_trading_already_terminated(context,
                                                           market,
                                                           dsri_proposer,
                                                           dsri_traders):
    """
    Change a cash settled futures market that is already in Trading Terminated state
    so that the settlement data source is a Value source. The market settles immediately
    with the value provided as the settlement data. (DSRI-1)
    """
    proposer = dsri_proposer
    trading_stamp = str(int(time.time()) + 1)

    # create internal oracle with timestamp for termination
    oracle = governMod.OracleInternal(context=context,
                                      public_key=proposer,
                                      termination_condition="GtThan",
                                      termination_value=trading_stamp,
                                      settlement_condition='Equals',
                                      settlement_value='500'
                                      )
    _market = governMod.Market(context, proposer=proposer, oracle=oracle)
    _market.propose(proposer)


@pytest.mark.full
@pytest.mark.oracles
@pytest.mark.parametrize("filter_condition, time_delta", [
    pytest.param("GtThan", 60, id="0047-DSRF-020-GtThan"),
    pytest.param("GtThanEqual", 60, id="0047-DSRF-022-GtThanEqual"),
    pytest.param("Equals", 70, id="DSRF-014-Equal",
                 marks=pytest.mark.skip("This is not deterministic because of blocktime")),
    pytest.param("LessThan", -100, id="DSRF-016-LessThan", marks=pytest.mark.skip(
        "This is not actionable anymore for trading termination. Need some other timestamp to filter. https://github.com/vegaprotocol/system-tests/issues/1084")),
    pytest.param("LessThanEqual", -100, id="DSRF-018-LessThanEqual", marks=pytest.mark.skip(
        "This is not actionable anymore for trading termination. Need some other timestamp to filter. https://github.com/vegaprotocol/system-tests/issues/1084"))
])
def test_internal_oracle_filters(context,
                                 market,
                                 dsri_proposer,
                                 dsri_traders,
                                 filter_condition, time_delta):
    """
    0048-COSMICELEVATOR-005
    When trading termination time is set in the future, market settles automatically at timestamp
    0047-DSRF-020
    0047-DSRF-022
    0016-PFUT-001 - trading is terminated by datetime event
    """
    proposer = dsri_proposer
    traders = dsri_traders[:2]
    trading_stamp = str(int(time.time()) + time_delta)

    # create internal oracle with timestamp for termination
    oracle = governMod.OracleInternal(context=context,
                                      public_key=proposer,
                                      termination_condition=filter_condition,
                                      termination_value=trading_stamp
                                      )

    _market = governMod.Market(context, proposer=proposer, oracle=oracle)
    _market.propose(proposer)

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id, keep_orders=True)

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
        context,
        market=_market.id,
        size=1,
        price=100,
        side="Sell",
        trader=traders[1],
        tforce="GTC"
    )
    WaitOrderFilled(order2ref, 20)
    # make sure a market with trading intended before a time in the past is never terminated
    if filter_condition in ["LessThan", "LessThanEqual"]:
        try:
            wait_for_market_terminated(_market.id)
        except:
            market = get_market(_market.id)
            assert market["state"] == "STATE_ACTIVE"
    else:
        # trading termination happens automatically at specified time. no need for oracle message
        wait_for_market_state(_market.id, "STATE_TRADING_TERMINATED", time_delta + 10)


def test_oracle_updated_with_termination_trigger():
    pass


@pytest.mark.full
@pytest.mark.oracles
def test_update_term_future_trigger(context,
                                    dsri_proposer,
                                    dsri_traders):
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
    oracle = governMod.OracleInternal(context=context,
                                      public_key=proposer,
                                      termination_condition='GtThanEqual',
                                      termination_value=trading_stamp
                                      )

    _market = governMod.Market(context, proposer=proposer, oracle=oracle)
    _market.propose(proposer)

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # update market termination trigger to a future time
    updated_trading_stamp = str(int(time.time()) + 20)
    _update = governMod.UpdateMarket(context, marketId=_market.id, proposer=proposer,
                                     oracle_termination_value=updated_trading_stamp,
                                     oracle_termination_condition='GtThanEqual')
    _update.propose(proposer)
    # wait for termination (include term condition)
    marketsTrading.wait_for_market_state(_market.id, 'STATE_TRADING_TERMINATED', 20)


@pytest.mark.last
@pytest.mark.oracles
@pytest.mark.parametrize('time_delta', [
    pytest.param(30, id='future_time'),
    # pytest.param(-15, id='past_time', marks=pytest.mark.xfail(reason='https://github.com/vegaprotocol/vega/issues/5972'))
])
def test_update_oracle_type_and_check_outdated_oracle_keys_dont_apply(context,
                                                                      dsri_proposer,
                                                                      liq_prov,
                                                                      dsri_traders,
                                                                      time_delta):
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
    # create external oracle
    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              termination_key_name="trading.termination",  # first filter reacts to a boolean
                              termination_value="True",
                              settlement_key_name="price.BTC.value",
                              settlement_condition="GtThan",
                              settlement_value="120",
                              )
    _market = governMod.Market(context, proposer=proposer, oracle=oracle)
    _market.propose(proposer)
    # Take market into continuous trading
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # update market to internal oracle with a vega time termination trigger
    termination_timestamp = str(int(time.time()) + time_delta)
    _update = governMod.UpdateMarket(context, marketId=_market.id, proposer=proposer,
                                     oracle_settlement_condition="LessThan",
                                     oracle_settlement_value="100",
                                     oracle_settlement_key_name="price.BTC.value",
                                     oracle_termination_value=termination_timestamp,
                                     oracle_termination_key_type='Timestamp',
                                     oracle_termination_condition='GtThan',
                                     oracle_termination_key_name='vegaprotocol.builtin.timestamp')  # Second filter happens at delta_time seconds in the future
    _update.propose(proposer)
    # try and fail to terminate immediately with a boolean
    oracle.send_message({oracle.termination_key_name: "True"})

    # wait for the first 10/20 seconds to make sure termination failed
    if time_delta > 0:
        with pytest.raises(AssertionError):
             marketsTrading.wait_for_market_terminated(_market.id)

    # now wait the second 10/20 more seconds for termination by vega time of the market
    marketsTrading.wait_for_market_state(_market.id, 'STATE_TRADING_TERMINATED', timeout=20)
    # now attempt to settle the market with a price matching the first settlement_filter
    oracle.send_message({oracle.settlement_key_name: "121"})
    # wait 10 seconds to be sure
    with pytest.raises(AssertionError):
        marketsTrading.wait_for_market_settled(_market.id)

    # send the updated filter value and settle the market
    oracle.send_message({oracle.settlement_key_name: "90"})
    marketsTrading.wait_for_market_settled(_market.id)

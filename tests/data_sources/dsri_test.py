import logging
import time

import pytest

from managers import layer
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import wait_for_market_state, get_market, wait_for_market_terminated
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import WaitOrderFilled

prep_data = layer.Prep_data()

context = None


@pytest.fixture(scope='module')
def dsri_available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return prep_data.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture(scope='module')
def dsri_proposer(context,
                  dsri_available_stakeholders,
                  ):
    prop = dsri_available_stakeholders[0][0]
    prep_data.top_up_stakeholders_if_needed(stakeholders=[prop], asset='AssetID')
    return prop


@pytest.fixture(scope='function')
def dsri_traders(context):
    return prep_data.traders(context, count=2, deposit=True, trader_type='traders')


@pytest.mark.skip("Value sources are not implemented yet")
@pytest.mark.oracles
def test_settlement_update_when_trading_already_terminated(context,
                                                           market,
                                                           dsri_proposer,
                                                           dsri_traders):
    """
    Change a cash settled futures market that is already in Trading Terminated state
    so that the settlement data source is a Value source. The market settles immediately
    with the value provided as the settlement data. (0048-DSRI-001)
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
    marketId, end_state = _market.propose(proposer)


@pytest.mark.full
@pytest.mark.oracles
@pytest.mark.parametrize("filter_condition, time_delta", [
    pytest.param("GtThan", 60, id="0047-DSRF-020-GtThan"),
    pytest.param("GtThanEqual", 60, id="0047-DSRF-022-GtThanEqual"),
    pytest.param("Equals", 70, id="0047-DSRF-014-Equal",marks=pytest.mark.skip("This is not deterministic because of blocktime")),
    pytest.param("LessThan", -100, id="0047-DSRF-016-LessThan"),
    pytest.param("LessThanEqual", -100, id="0047-DSRF-018-LessThanEqual")
])
def test_internal_oracle_filters(context,
                                 market,
                                 dsri_proposer,
                                 dsri_traders,
                                 filter_condition, time_delta):
    """
    0048-DSRI-005
    When trading termination time is set in the future, market settles automatically at timestamp
    0047-DSRF-014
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
    marketId, end_state = _market.propose(proposer)

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, marketId, keep_orders=True)

    # open a position on market 1
    order1 = ordersMod.limit_order_submit(
        context,
        market=marketId,
        size=1,
        price=100,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=marketId,
        size=1,
        price=100,
        side="Sell",
        trader=traders[1],
        tforce="GTC"
    )
    WaitOrderFilled(order2ref)
    # make sure a market with trading intended before a time in the past is never terminated
    if filter_condition in ["LessThan", "LessThanEqual"]:
        try:
            wait_for_market_terminated(marketId)
        except:
            market = get_market(marketId)
            assert market["state"] == "STATE_ACTIVE"
    else:
    # trading termination happens automatically at specified time. no need for oracle message
        wait_for_market_state(marketId, "STATE_TRADING_TERMINATED", time_delta + 10)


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
    0048-DSRI-006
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
    marketId, end_state = _market.propose(proposer)

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, marketId, keep_orders=True)

    # update market termination trigger to a future time
    updated_trading_stamp = str(int(time.time()) + 20)
    _update = governMod.UpdateMarket(context, marketId=marketId, proposer=proposer,
                                     oracle_termination_value=updated_trading_stamp,
                                     oracle_termination_condition='GtThanEqual')
    marketId2, end_state = _update.propose(proposer)
    # wait for termination (include term condition)
    marketsTrading.wait_for_market_state(marketId, 'STATE_TRADING_TERMINATED', 20)


@pytest.mark.full
@pytest.mark.oracles
def test_update_term_past_trigger(context,
                                  dsri_proposer,
                                  liq_prov,
                                  dsri_traders):
    """
    Change a cash settled futures market so the trading terminated trigger source becomes a time triggered blank
    Value data source (or one with any value, to be discarded) with the trigger time being in the past.
    The market state changes to trading terminated immediately.
    0048-DSRI-007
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
    marketId, end_state = _market.propose(proposer)

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, marketId, keep_orders=True)

    market_props1 = get_market(marketId)
    logging.info(f"\nmarket properties BEFORE UPDATE: {market_props1}")

    # update market termination trigger to a future time
    updated_trading_stamp = str(int(time.time()) - 10)
    _update = governMod.UpdateMarket(context, marketId=marketId, proposer=proposer,
                                     oracle_termination_value=updated_trading_stamp,
                                     oracle_termination_condition='GtThanEqual')
    marketId2, end_state = _update.propose(proposer)
    # no need to wait for termination - should be immediate

    marketsTrading.wait_for_market_terminated(marketId)

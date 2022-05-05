import time

import pytest

from managers import layer
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import wait_for_market_state
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import WaitOrderFilled

prep_data = layer.Prep_data()

context = None


@pytest.fixture(scope='module')
def dsri_asset(context):
    new_asset = prep_data.create_asset(context)
    return new_asset


@pytest.fixture(scope='module')
def dsri_available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return prep_data.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture(scope='module')
def dsri_proposer(context,
                  dsri_available_stakeholders,
                  dsri_asset,
                  ):
    prop = dsri_available_stakeholders[0][0]
    # Need to pass asset, but we need the "ID", and asset fixture has pubkey.
    a = list(context.keys())[list(context.values()).index(dsri_asset)]
    prep_data.top_up_stakeholders_if_needed(stakeholders=[prop], asset=a)
    return prop


@pytest.fixture(scope='module')
def liq_prov(dsri_asset):
    return marketsTrading.default_liq_profile(dsri_asset)


@pytest.fixture(scope='function')
def dsri_traders(context):
    return prep_data.traders(context, count=2, deposit=True, trader_type='traders')


@pytest.mark.full
@pytest.mark.oracles
@pytest.mark.parametrize("filter_condition, time_delta", [
    pytest.param("GtThan", 30, id="0047-DSRF-020-GtThan"),
    pytest.param("GtThanEqual", 30, id="0047-DSRF-022-GtThanEqual"),
    pytest.param("Equals", 50, id="0047-DSRF-014-Equal")])
def test_internal_oracle_filters(context,
                                 dsri_proposer,
                                 liq_prov,
                                 dsri_traders,
                                 dsri_asset,
                                 filter_condition, time_delta):
    """
    0048-DSRI-005
    When trading termination time is set in the future, market settles automatically at timestamp
    0047-DSRF-014
    0047-DSRF-020
    0047-DSRF-022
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

    _market = governMod.Market(context, proposer=proposer, assetId=dsri_asset, liqProv=liq_prov, oracle=oracle)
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

    # trading termination happens automatically at specified time. no need for oracle message
    wait_for_market_state(marketId, "STATE_TRADING_TERMINATED", time_delta)


def test_oracle_updated_with_termination_trigger(timestamp):
    pass


@pytest.mark.oracles
def test_update_term_future_trigger(context,
                                 dsri_proposer,
                                 liq_prov,
                                 dsri_traders,
                                 dsri_asset):
    """
    Change a cash settled futures market so the trading terminated trigger source becomes a time
    triggered blank Value data source (or one with any value, to be discarded) with the trigger
    time being in the future. The market state changes to trading terminated at the time of the trigger.
    0048-DSRI-006
    """

    proposer = dsri_proposer
    # create internal oracle with timestamp for termination far in the future
    trading_stamp = str(int(time.time()) + 500)
    oracle = governMod.OracleInternal(context=context,
                                      public_key=proposer,
                                      termination_condition = 'GtThanEqual',
                                      termination_value = trading_stamp
                                      )

    _market = governMod.Market(context, proposer=proposer, assetId=dsri_asset, liqProv=liq_prov, oracle=oracle)
    marketId, end_state = _market.propose(proposer)

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, marketId, keep_orders=True)

    # update market termination trigger to a future time
    updated_trading_stamp = str(int(time.time()) + 10)
    _update = governMod.UpdateMarket(context, marketId=marketId, proposer=proposer,
                                     oracle_termination_value=updated_trading_stamp,
                                     oracle_termination_condition='Equals')
    marketId, end_state = _update.propose(proposer)
    # wait for termination (include term condition)
    marketsTrading.wait_for_market_state(marketId, 'STATE_TRADING_TERMINATED', 20)


@pytest.mark.oracles
def test_update_term_past_trigger(context,
                                    dsri_proposer,
                                    liq_prov,
                                    dsri_traders,
                                    dsri_asset):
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

    _market = governMod.Market(context, proposer=proposer, assetId=dsri_asset, liqProv=liq_prov, oracle=oracle)
    marketId, end_state = _market.propose(proposer)

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, marketId, keep_orders=True)

    # update market termination trigger to a future time
    updated_trading_stamp = str(int(time.time()) - 10)
    _update = governMod.UpdateMarket(context, marketId=marketId, proposer=proposer,
                                     oracle_termination_value=updated_trading_stamp,
                                     oracle_termination_condition='Equals')
    marketId, end_state = _update.propose(proposer)
    # no need to wait for termination - should be immediate
    marketsTrading.wait_for_market_terminated(marketId)

import time
import pytest

from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import wait_for_market_terminated, wait_for_market_settled, wait_for_market_state
from modules.oraclesMod import oracleMod
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import WaitOrderFilled

"""
0047-RECHECK-DSRF-001 - overlap with DSRC-001, DSRI-001
0047-RECHECK-DSRF-003 - AND clause should work without nested filters
0047-RECHECK-DSRF-005 - overlap with DSRF-001
0047-RECHECK-DSRF-006 - overlap with DSRF-001
0047-RECHECK-DSRF-008 - overlap with DSRC-004
0047-RECHECK-DSRF-009 - overlap with DSRC-005
0047-RECHECK-DSRF-011 - overlap with DSRC-004
0047-RECHECK-DSRF-012 - covered in DSRC-009
0047-RECHECK-DSRF-013 - covered in 0045-RECHECK-DSRC-001
0047-RECHECK-DSRF-015 - covered in 0045-RECHECK-DSRC-001
0047-RECHECK-DSRF-016 - covered in 0045-RECHECK-DSRC-005
0047-RECHECK-DSRF-018 - covered in 0045-RECHECK-DSRC-005
0047-RECHECK-DSRF-019 - covered in 0045-RECHECK-DSRC-001
0047-RECHECK-DSRF-021 - covered in 0045-RECHECK-DSRC-001
0047-RECHECK-DSRF-022 - covered in 0045-RECHECK-DSRC-005
"""

context = None


@pytest.fixture(scope="function")
def dsrf_traders(context):
    return marketsTrading.traders(
        context, count=2, deposit=True, trader_type="traders", deposit_amount=2000, new_trader_set=True
    )


@pytest.mark.full
@pytest.mark.oracles
def test_mixed_oracles(context, proposer, traders):
    """
    Create two different oracles (external and internal) and propose two markets with the same filters
    0047-DSRF-001 - make sure both oracles filter out invalid data
    0047-DSRF-002 - settle markets with the same message
    """
    data_sources1 = oracleMod.DataSource()
    public_key = context["pubkeys"][proposer]
    data_sources1.external_term_spec(public_key=public_key,
                                    key_name="oracle.test.termination")
    data_sources1.external_settle_spec(
        public_key=public_key,
        filter_value="130",
        filter_condition="GtThanEqual",
        key_name="test_mixed_oracles"
    )


    # propose market
    _market1 = governMod.Market(
        context=context,
        proposer=proposer,
        data_sources=data_sources1,
        submit_lp=False
    )
    _market1.propose(proposer, state="Enacted")

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market1.id, keep_orders=True)

    # open a position on market 1
    order1 = ordersMod.limit_order_submit(
        context,
        market=_market1.id,
        size=1,
        price=1000,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context, market=_market1.id, size=1, price=1000, side="Sell", trader=traders[1], tforce="GTC"
    )
    WaitOrderFilled(order2ref)

    # create internal oracle with timestamp for termination
    time_delta = 40  # just enough to place a couple of orders and create a trade
    trading_stamp = str(int(time.time()) + time_delta)

    data_sources2 = oracleMod.DataSource()
    public_key = context["pubkeys"][proposer]
    data_sources2.internal_term_spec(filter_value=trading_stamp)
    data_sources2.external_settle_spec(
        public_key=public_key,
        filter_value="130",
        filter_condition="GtThanEqual",
        key_name="test_mixed_oracles"
    )

    # propose market
    _market2 = governMod.Market(
        context=context,
        proposer=proposer,
        data_sources=data_sources2,
    )
    _market2.propose(proposer)

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market2.id)

    # open a position on market 2
    order3 = ordersMod.limit_order_submit(
        context,
        market=_market2.id,
        size=1,
        price=100,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order4ref, order4id = ordersMod.limit_order_submit(
        context, market=_market2.id, size=1, price=100, side="Sell", trader=traders[1], tforce="GTC"
    )
    WaitOrderFilled(order4ref)

    # terminate market1.
    data_sources1.send_message({data_sources1.term_key_name: "True"})
    wait_for_market_terminated(_market1.id)
    # trading termination on market2 happens automatically at specified time. no need for oracle message
    wait_for_market_terminated(_market2.id, time_delta)

    # DSRF-001 - send a value the filter will ignore on both markets
    data_sources1.send_message({data_sources1.settle_key_name: "100"}, exception_expected=True)
    for market in [_market1.id, _market2.id]:
        try:
            wait_for_market_settled(market.id)
        except:
            wait_for_market_state(_market1.id, "STATE_TRADING_TERMINATED")
            wait_for_market_state(_market2.id, "STATE_TRADING_TERMINATED")

    # DSRF-002 settle both markets with a valid value in either oracle message
    data_sources1.send_settlement_data(130)
    wait_for_market_settled(_market1.id)
    wait_for_market_settled(_market2.id)

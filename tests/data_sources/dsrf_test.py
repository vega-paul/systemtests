import logging
import time
import pytest

from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import wait_for_market_terminated, wait_for_market_settled, wait_for_market_state
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import WaitOrderFilled

"""
0047-DSRF-001 - overlap with DSRC-001, DSRI-001
0047-DSRF-003 - AND clause should work without nested filters
0047-DSRF-005 - overlap with DSRF-001
0047-DSRF-006 - overlap with DSRF-001
0047-DSRF-008 - overlap with DSRC-004
0047-DSRF-009 - overlap with DSRC-005
0047-DSRF-011 - overlap with DSRC-004
0047-DSRF-012 - covered in  DSRC-009
0047-DSRF-013 - covered in 0045-DSRC-001
0047-DSRF-015 - covered in 0045-DSRC-001
0047-DSRF-016 - covered in 0045-DSRC-005
0047-DSRF-018 - covered in 0045-DSRC-005
0047-DSRF-019 - covered in 0045-DSRC-001
0047-DSRF-021 - covered in 0045-DSRC-001
0047-DSRF-022 - covered in 0045-DSRC-005
"""

context = None


@pytest.fixture(scope='module')
def dsrf_asset(context):
    new_asset = astsMod.create_asset(context)
    return new_asset


@pytest.fixture(scope='module')
def dsrf_available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return networkMod.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture(scope='module')
def dsrf_proposer(context,
                  dsrf_available_stakeholders,
                  dsrf_asset,
                  ):
    prop = dsrf_available_stakeholders[0][0]
    # Need to pass asset, but we need the "ID", and asset fixture has pubkey.
    a = list(context.keys())[list(context.values()).index(dsrf_asset)]
    networkMod.top_up_stakeholders_if_needed(stakeholders=[prop], asset=a)
    return prop


@pytest.fixture(scope='module')
def liq_prov(dsrf_asset):
    return marketsTrading.default_liq_profile(dsrf_asset)


@pytest.fixture(scope='function')
def dsrf_traders(context):
    return marketsTrading.traders(context, count=2, deposit=True, trader_type='traders', deposit_amount=2000,
                                  new_trader_set=True)


@pytest.mark.full
@pytest.mark.oracles
def test_mixed_oracles(context,
                       dsrf_proposer,
                       liq_prov,
                       dsrf_traders,
                       dsrf_asset):
    """
    Create two different oracles (external and internal) and propose two markets with the same filters
    0047-DSRF-001 - make sure both oracles filter out invalid data
    0047-DSRF-002 - settle markets with the same message
    """
    proposer = dsrf_proposer
    traders = dsrf_traders[:2]
    oracle1 = governMod.Oracle(context=context,
                               public_key=proposer,
                               settlement_key_name="oracle.test.settlement",
                               settlement_condition="GtThanEqual",
                               settlement_value="130",
                               termination_key_name="oracle.test.termination",
                               termination_value="True"
                               )

    _market1 = governMod.Market(context, proposer=proposer, assetId=dsrf_asset, liqProv=liq_prov, oracle=oracle1)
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
        context,
        market=_market1.id,
        size=1,
        price=1000,
        side="Sell",
        trader=traders[1],
        tforce="GTC"
    )
    WaitOrderFilled(order2ref)

    # create internal oracle with timestamp for termination
    time_delta = 30  # just enough to place a couple of orders and create a trade
    trading_stamp = str(int(time.time()) + time_delta)

    oracle2 = governMod.OracleInternal(context=context,
                                       public_key=proposer,
                                       termination_condition="GtThanEqual",
                                       termination_value=trading_stamp,
                                       settlement_condition="GtThanEqual",
                                       settlement_value="130"
                                       )

    _market2 = governMod.Market(context, proposer=proposer, assetId=dsrf_asset, liqProv=liq_prov, oracle=oracle2)
    _market2.propose(proposer)

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market2.id, keep_orders=True)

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
        context,
        market=_market2.id,
        size=1,
        price=100,
        side="Sell",
        trader=traders[1],
        tforce="GTC"
    )
    WaitOrderFilled(order4ref)

    # terminate market1.
    oracle1.send_message({oracle1.termination_key_name: "True"})
    wait_for_market_terminated(_market1.id)
    # trading termination on market2 happens automatically at specified time. no need for oracle message
    wait_for_market_state(_market2.id, "STATE_TRADING_TERMINATED", time_delta)

    # DSRF-001 - send a value the filter will ignore on both markets
    oracle1.send_message({oracle1.settlement_key_name: "100"})
    for market in [_market1.id, _market2.id]:
        try:
            wait_for_market_settled(market.id)
        except:
            wait_for_market_state(_market1.id, "STATE_TRADING_TERMINATED")
            wait_for_market_state(_market2.id, "STATE_TRADING_TERMINATED")

    # DSRF-002 settle both markets with a valid value in either oracle message
    oracle1.send_message({oracle1.settlement_key_name: "130"})
    wait_for_market_settled(_market1.id)
    wait_for_market_settled(_market2.id)


@pytest.mark.hai
@pytest.mark.full
@pytest.mark.oracles
def test_filters_AND_aggregation(context,
                                 dsrf_proposer,
                                 liq_prov,
                                 dsrf_traders,
                                 dsrf_asset):
    proposer = dsrf_proposer
    # create external oracle
    timestamp1 = int(time.time() + 20)
    sttl_spec_filters = [("price.BTC.value", "Integer", "GtThan", "100"),
                         ("prices.BTC.timestamp", "Timestamp", "GtThan", str(timestamp1))]

    oracle = governMod.OracleCoinBase(context=context,
                                      public_key=proposer,
                                      termination_key_name="trading.termination",
                                      termination_value="True",
                                      and_filter=sttl_spec_filters
                                      )
    _market = governMod.Market(context, proposer=proposer, oracle=oracle)
    _market.propose(proposer)
    # Take market into continuous trading
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # terminate market
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)

    # send a bad timestamp but a good price so that the market stays active
    oracle.send_message({oracle.settlement_key_name: "190", "prices.BTC.timestamp": str(timestamp1)})
    with pytest.raises(AssertionError):
        marketsTrading.wait_for_market_settled(_market.id)

    timestamp2 = int(time.time()) + 30

    # send a good timestamp but a bad price so that the market stays active
    oracle.send_message({oracle.settlement_key_name: "90", "prices.BTC.timestamp": str(timestamp2)})
    with pytest.raises(AssertionError):
        marketsTrading.wait_for_market_settled(_market.id)

    # terminate and settle market by sending a message with a qualifying timestamp and price
    oracle.send_message({oracle.settlement_key_name: "190", "prices.BTC.timestamp": str(timestamp2)})
    marketsTrading.wait_for_market_settled(_market.id)


@pytest.mark.skip("COSMIC elevator candidate")
def test_dsrf_004():
    """"Create a "greater than or equal" filter on the "timestamp" field of the signed message (not on the timestamp
    when oracle transaction is submitted) (e.g. greater than or equal "2022-04-01" and on "equal" filter on the "asset"
    field (e.g. equals ETH) of the signed message from Coinbase oracle. Ensure these are applied correctly"""


def test_dsrf_0041():
    """"Nested filters are not currently supported

Make COSMIC if we confirm we will not have nested filtering (or indeed its 100% required for this test)"""


@pytest.mark.skip("Changes by core on OT expected")
def test_dsrf_7():
    """DSRF-7 - When data is filtered out and no event is emitted this is recorded either in logs or on the event
    bus (this may only happen on the receiving node if the event is a transaction that is rejected prior to being sequenced in a block). """


@pytest.mark.skip(reason='AC to be deleted')
@pytest.mark.eventbus
def test_each_oracle_emits_its_own_events(context, dsrf_proposer):
    """
    0047-DSRF-010
    If two data sources originate from the same data point (transaction, event, etc.) and provider
    (SignedMessage signer group, internal market/object, etc.) but have different filters or other properties (i.e.
    they are not exactly the same definition) then any data that is filtered out by both data sources results in a
    separate log/event for each that references the appropriate source in each case.
    """
    proposer = dsrf_proposer
    # create an oracle
    oracle1 = governMod.Oracle(context, public_key=proposer,
                               settlement_condition="GtThan",
                               settlement_value="100"
                               )

    # create a market with above oracle and take it to continuous trading
    market1 = governMod.Market(context, proposer=proposer, oracle=oracle1)
    market1.propose(proposer)
    ordersMod.reset_market(context, market1.id, keep_orders=True)

    # create another oracle with a different settlement price filter
    oracle2 = governMod.Oracle(context, public_key=proposer,
                               settlement_condition="GtThan",
                               settlement_value="90"
                               )
    # create a market with above oracle and take it to continuous trading
    market2 = governMod.Market(context, proposer=proposer, oracle=oracle2)
    market2.propose(proposer)
    ordersMod.reset_market(context, market2.id, keep_orders=True)

    # terminate the markets' trading
    oracle1.send_message({oracle1.termination_key_name: "True"})
    wait_for_market_terminated(market1.id)
    wait_for_market_terminated(market2.id)

    # oracle1.send_settlement_price(80)
    oracle2.send_message({oracle2.settlement_key_name: str(80)})

    # the next will fail as expected
    wait_for_market_settled(market1.id)
    wait_for_market_settled(market2.id)

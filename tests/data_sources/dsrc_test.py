import logging
import time

import pytest

from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.govMod.governMod import UpdateMarket
from modules.marketTrad import marketsTrading
from modules.acctsMod.accountsMod import wait_for_balances_greater, get_balances
from modules.marketTrad.marketsTrading import wait_for_market_terminated, wait_for_market_settled, get_market, \
    wait_for_market_state
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import WaitOrderFilled
from modules.utils import utils
import settings
from modules.acctsMod.accountsMod import CheckAccBalances


@pytest.fixture(scope='module')
def oracle_asset(context):
    new_asset = astsMod.create_asset(context)
    return new_asset


@pytest.fixture(scope='module')
def o_available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return networkMod.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture(scope='module')
def o_proposer(context,
               o_available_stakeholders,
               oracle_asset,
               ):
    prop = o_available_stakeholders[0][0]
    # Need to pass asset, but we need the "ID", and asset fixture has pubkey.
    a = list(context.keys())[list(context.values()).index(oracle_asset)]
    networkMod.top_up_stakeholders_if_needed(stakeholders=[prop], asset=a)
    return prop


@pytest.fixture(scope='module')
def liq_prov(oracle_asset):
    return marketsTrading.default_liq_profile(oracle_asset)


@pytest.fixture(scope='function')
def o_traders(context):
    return marketsTrading.traders(context, count=3, deposit=True, trader_type='traders', deposit_amount=2000,
                                  new_trader_set=True)


@pytest.mark.full
@pytest.mark.oracles
@pytest.mark.parametrize("oracle_set_cond, oracle_set_val, wrong_price, right_price",
                         [pytest.param("GtThan", 100, 100, 101, id="0047-DSRF-019", marks=pytest.mark.smoke),
                          pytest.param("GtThanEqual", 100, 60, 100, id="0045-DSRC-001"),
                          pytest.param("GtThanEqual", 100, 60, 101, id="0047-DSRF-021"),
                          pytest.param("Equals", 100, 99, 100, id="0047-DSRF-013"),
                          pytest.param("LessThan", 100, 100, 99, id="0047-DSRF-015"),
                          pytest.param("LessThanEqual", 100, 101, 100, id="0047-DSRF-017"),
                          pytest.param("LessThanEqual", 100, 200, 99, id="0047-DSRF-017_boundary")]
                         )
def test_oracle_settlement_filters(
        context,
        o_proposer,
        liq_prov,
        o_traders,
        oracle_asset,
        oracle_set_cond,
        oracle_set_val,
        wrong_price,
        right_price
):
    """
    0045-DSRC-001
    Given a combined oracle spec (signed message+filter): transactions coming from the same oracle will be ignored on
    the market if they contain a different filter
    Also covers the following filters for oracle SETTLEMENT:
    0047-DSRF-013 - equality
    0047-DSRF-015 - smaller value
    0047-DSRF-017 - smaller or equal
    0047-DSRF-019 - greater value
    0047-DSRF-021 - greater or equal value
    Also covers:
    0016-PFUT-002 - trading is terminated by external source
    0016-PFUT-003 - csf trading is settled by external source
    """
    proposer = o_proposer
    traders = o_traders[:2]
    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition=oracle_set_cond,  # this will filter any settlement prices under 100
                              settlement_value=str(oracle_set_val),
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    # propose market
    _market = governMod.Market(context, proposer=proposer, assetId=oracle_asset, liqProv=liq_prov, oracle=oracle)
    _market.propose(proposer, state="Enacted")
    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id, keep_orders=True)  # We have no orders to keep, but saves a few seconds.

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
    WaitOrderFilled(order2ref)
    # Check *some* margin has been taken
    wait_for_balances_greater(traders, [0, 0], type="ACCOUNT_TYPE_MARGIN", asset=oracle_asset, market=_market.id)

    # Send oracle message to cause the market to enter Trading Terminated
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)
    # Settle the market:
    # fail first attempt with a price ignored by the oracle filter
    oracle.send_message({oracle.settlement_key_name: str(wrong_price)})
    with pytest.raises(AssertionError):
        wait_for_market_settled(_market.id)
    assert get_market(_market.id)["state"] == "STATE_TRADING_TERMINATED"
    # second attempt with a valid price works
    oracle.send_message({oracle.settlement_key_name: str(right_price)})
    wait_for_market_settled(_market.id)


@pytest.mark.skip(
    "DSRC-3 - we cant cancel/suspend/settle a market without using the shared oracle. this will affect the second market making the AC untestable")
def test_messages_are_received_by_active_oracle_references():
    """DSRC-3"""
    # create two markets using the same Oracle pubkey
    # settle one market
    # create a trade on the second market and terminate trading using the SAME oracle
    # settle second market using the SAME oracle
    # see that the oracle cannot be used anymore


@pytest.mark.full
@pytest.mark.oracles
@pytest.mark.parametrize("AC, oracle_GtThanEqual, oracle_LessThan, settle_price_market1, settle_price_market2",
                         [("0045-DSRC-004", "1000", "1000", "1100", "700"),
                          ("0045-DSRC-005", "500", "1000", "800", None)])
def test_common_roots_with_different_filters(context,
                                             o_proposer,
                                             liq_prov,
                                             o_traders,
                                             oracle_asset,
                                             AC,
                                             oracle_GtThanEqual,
                                             oracle_LessThan,
                                             settle_price_market1,
                                             settle_price_market2):
    """
     Create two oracle specs A and B with the same pubkey, but different filter settings and propose a market with each
     0045-DSRC-004: Create a transaction that matches filter for oracle spec A, but is filtered out on oracle spec B.
     After transaction is made, only oracle spec A acts on it.
     0045-DSRC-005: Create a transaction that matches both oracle specs. After transaction is made, both oracles act on it
     0046-DSRM-006: Multiple products can filter the same data source differently and settle based on different fields from the same SubmitData message
     """
    proposer = o_proposer
    traders = o_traders[:2]
    randomstring = utils.stringRand(5)
    oracle1 = governMod.Oracle(context=context,
                               public_key=proposer,
                               settlement_key_name="oracle.test.settlement" + randomstring,
                               settlement_condition="GtThanEqual",  # this will filter any settlement prices under 100
                               settlement_value=oracle_GtThanEqual,
                               termination_key_name="oracle.test.termination" + randomstring,
                               termination_value="True"
                               )

    _market1 = governMod.Market(context, proposer=proposer, assetId=oracle_asset, liqProv=liq_prov, oracle=oracle1)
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

    # clone the above oracle, but with different filters
    oracle2 = governMod.Oracle(context=context,
                               public_key=proposer,
                               settlement_key_name="oracle.test.settlement" + randomstring,
                               settlement_condition="LessThan",  # this will filter any settlement prices over 100
                               settlement_value=oracle_LessThan,
                               termination_key_name="oracle.test.termination" + randomstring,
                               termination_value="True"
                               )

    _market2 = governMod.Market(context, proposer=proposer, assetId=oracle_asset, liqProv=liq_prov, oracle=oracle2)
    _market2.propose(proposer, state="Enacted")
    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market2.id, keep_orders=True)
    # open a position on market 2
    order3 = ordersMod.limit_order_submit(
        context,
        market=_market2.id,
        size=1,
        price=800,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order4ref, order4id = ordersMod.limit_order_submit(
        context,
        market=_market2.id,
        size=1,
        price=800,
        side="Sell",
        trader=traders[1],
        tforce="GTC"
    )
    WaitOrderFilled(order4ref)

    # Send oracle message to cause both markets to enter Trading Terminated
    oracle1.send_message({oracle1.termination_key_name: "True"})
    wait_for_market_terminated(_market1.id)
    wait_for_market_terminated(_market2.id)
    if AC == "0045-DSRC-004":
        # Settle the markets:
        # first with a price valid for market1 but ignored by market2 oracle filter
        oracle1.send_message({oracle1.settlement_key_name: settle_price_market1})
        wait_for_market_settled(_market1.id)
        # make sure the second market is still intact
        assert get_market(_market2.id)["state"] == "STATE_TRADING_TERMINATED"
        # second with a valid price for market2 filter
        oracle2.send_message({oracle2.settlement_key_name: settle_price_market2})
        wait_for_market_settled(_market2.id)
    if AC == "0045-DSRC-005":
        # Settle both markets with one settlement message matching both filters:
        # first market with a price caught by the oracle filter
        oracle1.send_message({oracle1.settlement_key_name: settle_price_market1})
        wait_for_market_settled(_market1.id)
        wait_for_market_settled(_market2.id)


@pytest.mark.full
@pytest.mark.oracles
def test_oracle_update(context,
                       o_proposer,
                       liq_prov,
                       o_traders,
                       oracle_asset):
    """
    0045-DSRC-006
    0045-DSRC-007
    When oracle is updated on a market to a different key and filter, the old oracle messages are ignored and the new are acted upon
    """
    proposer = o_proposer
    traders = o_traders[:2]
    randomstring = utils.stringRand(5)

    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement" + randomstring,
                              settlement_condition="GtThanEqual",  # this will filter any settlement prices under 100
                              settlement_value="100",
                              termination_key_name="oracle.test.termination" + randomstring,
                              termination_value="True"
                              )

    _market = governMod.Market(context, proposer=proposer, assetId=oracle_asset, liqProv=liq_prov, oracle=oracle)
    _market.propose(proposer, state="Enacted")

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # open a position on market 1
    order1 = ordersMod.limit_order_submit(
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
    WaitOrderFilled(order2ref)

    # create a second stakeholder to change oracle pubkey
    stakeholder2 = networkMod.stakeholders(context)
    proposer2 = stakeholder2[0][0]
    a = list(context.keys())[list(context.values()).index(oracle_asset)]
    networkMod.top_up_stakeholders_if_needed(stakeholders=[proposer2], asset=a)

    # update market with a different key and filter
    updated_market = UpdateMarket(context,
                                  _market.id,
                                  proposer2,
                                  oracle_settlement_condition="LessThan",
                                  oracle_settlement_value="100",
                                  )
    updated_market.propose(proposer2)
    # todo: add waiting for market update
    # terminate trading
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)

    # send the message matching the old filter and attempt settle the market
    oracle.send_message({oracle.settlement_key_name: "180"})
    # make sure no settlement happens
    with pytest.raises(AssertionError):
        wait_for_market_settled(_market.id)
    assert get_market(_market.id)["state"] == "STATE_TRADING_TERMINATED"

    # send the message matching the new filter and settle the market
    oracle.send_message({oracle.settlement_key_name: "80"})
    wait_for_market_settled(_market.id)


@pytest.mark.full
@pytest.mark.oracles
def test_oracle_updates_are_not_applied_retrospectively(context, o_proposer, o_traders, oracle_asset, liq_prov):
    """0045-DSRC-009 - if a previous historic data point or data transaction would have matched a newly created data
    source, it must not be identified and applied retrospectively to it
 """
    proposer = o_proposer
    traders = o_traders[:2]
    randomstring = utils.stringRand(5)

    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement" + randomstring,
                              settlement_condition="GtThanEqual",  # this will filter any settlement prices under 100
                              settlement_value="100",
                              termination_key_name="oracle.test.termination" + randomstring,
                              termination_value="True"
                              )

    _market = governMod.Market(context, proposer=proposer, assetId=oracle_asset, liqProv=liq_prov, oracle=oracle)
    _market.propose(proposer)

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # open a position on market 1
    order1 = ordersMod.limit_order_submit(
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
    WaitOrderFilled(order2ref)

    # terminate trading
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)

    # attempt to settle with a price not matching filter and get rejection
    oracle.send_message({oracle.settlement_key_name: "90"})
    with pytest.raises(AssertionError):
        wait_for_market_settled(_market.id)

    assert get_market(_market.id)["state"] == "STATE_TRADING_TERMINATED"

    # update market with a different filter
    updated_market = UpdateMarket(context,
                                  _market.id,
                                  proposer,
                                  oracle_settlement_condition="LessThan",
                                  oracle_settlement_value="100",
                                  )
    updated_market.propose(proposer)
    # make sure no settlement happens retrospectively
    with pytest.raises(AssertionError):
        wait_for_market_settled(_market.id)
    assert get_market(_market.id)["state"] == "STATE_TRADING_TERMINATED"

    # send the message matching the new filter and settle the market
    oracle.send_message({oracle.settlement_key_name: "90"})
    wait_for_market_settled(_market.id)


@pytest.mark.skip("order not testable currently, as per Valentin")
def test_order_of_oracle_message_reception():
    """0045-DSRC-010 - Two data sources with the same definition that are active at the same time must always select
    and receive exactly the same data, in the same order.

    Not testable by design. The blockchain sequence all transaction, and none is processed in parallel.
    So the first oracle data to arrive will be processed and selected by the markets straight away.
    Deterministic behavior happens in the node and cannot be affected by external messages we can send in testing.
 """


@pytest.mark.full
@pytest.mark.oracles
def test_oracles_available_through_api(context,
                                       o_available_stakeholders,
                                       o_proposer,
                                       liq_prov,
                                       oracle_asset,
                                       o_traders):
    """0045-DSRC-012 - Data sources are retrievable via API """
    proposer = o_proposer
    datasource_trader = o_traders[2]
    randomstring = utils.stringRand(5)

    datasource_pubkey = context['pubkeys'][datasource_trader]
    oracle = governMod.Oracle(context=context,
                              public_key=datasource_trader,
                              settlement_key_name="oracle.test.settlement" + randomstring,
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + randomstring,
                              termination_value="True"
                              )

    _market1 = governMod.Market(context, proposer=proposer, assetId=oracle_asset, liqProv=liq_prov, oracle=oracle)
    _market1.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, _market1.id)
    termination_oracle, settlement_oracle = networkMod.get_data_sources(_market1.id)
    assert termination_oracle["status"] == "STATUS_ACTIVE"
    assert settlement_oracle["status"] == "STATUS_ACTIVE"

    # terminate trading and recheck oracle status
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(_market1.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id)
    # settle and check status again
    oracle.send_message({oracle.settlement_key_name: "90"})
    wait_for_market_settled(_market1.id)

    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id, including_settlement=True)


@pytest.mark.full
@pytest.mark.oracles
@pytest.mark.parametrize("trade_price, settlement_data, oracle_precision, decimals",
                         [
                             (1000.45678, 1100.4568000, 5, 4),
                             (1000.45678, 1100.456800000000, 10, 2),
                         ])
def test_oracle_decimals_conversion(context, o_proposer, o_traders, oracle_asset, liq_prov,
                                    oracle_precision, decimals, trade_price,
                                    settlement_data):
    """
    0045-DSRC-017 - Conversion between market, asset and oracle implied decimals is performed correctly
    """
    proposer = o_proposer
    traders = o_traders[:2]
    randomstring = utils.stringRand(5)
    init_bal_buy, init_bal_sell = get_balances(traders, asset=oracle_asset)
    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement" + randomstring,
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + randomstring,
                              termination_value="True"
                              )
    oracle.market_precision = oracle_precision
    _market = governMod.Market(context, proposer=proposer, assetId=oracle_asset, liqProv=liq_prov, oracle=oracle,
                               dec=decimals)
    _market.propose(proposer)

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # open a position on market 1
    order1 = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=trade_price,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=trade_price,
        side="Sell",
        trader=traders[1],
        tforce="GTC"
    )
    WaitOrderFilled(order2ref)

    # terminate trading
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)

    # attempt to settle with a price not matching filter and get rejection
    oracle.send_settlement_data(settlement_data)
    wait_for_market_settled(_market.id)
    buy_side_final = init_bal_buy + 104  # profit + maker fee
    sell_side_final = init_bal_sell - astsMod.scale_to_asset_decimal_places(asset=oracle_asset,
                                                                            amount=406)  # loss+taker fee
    wait_for_balances_greater(traders, [buy_side_final, sell_side_final], asset=oracle_asset)


@pytest.mark.full
@pytest.mark.oracles
def test_reject_data_source_without_active_references(context,
                                                      o_proposer,
                                                      liq_prov,
                                                      oracle_asset,
                                                      o_traders):
    """
    0045-DSRC-002
    When no reference to a data source remains in any active part of the system (for instance a non-cancelled/settled
    market), data source no longer needs to be tracked and can be discarded. Any transactions that would previously have
    matched and been selected by that data source would be rejected/ignored.
    0045-DSRC-011
    Rejection of data sources either before submission/sequencing as transactions or when/if data is filtered/rejected
    after being sequenced on chain (if this happens - it should be avoided wherever possible to prevent spam attacks and
    reduce network load) must either result in an event queue message, return an error to the client, or enable the
    rejection (or not) to be confirmed by querying a core API (e.g. the filter, selector, or type check that failed)
    0046-DSRM-015
    Ignore any data source tx that is not explicitly required, so this would include a tx:
    For a pubkey only used in data sources referenced by markets (or other things) that are no longer being managed by
    the core (i.e. once a marked is in Closed or Settled or Cancelled state according to the market framework) or before
    the enactment date of the market proposal
    """
    proposer = o_proposer
    datasource_trader = o_traders[1]

    datasource_pubkey = context['pubkeys'][datasource_trader]
    oracle = governMod.Oracle(context=context,
                              public_key=datasource_trader,
                              settlement_key_name="oracle.test.settlement",
                              settlement_condition="GtThanEqual",
                              settlement_value="100",
                              termination_key_name="oracle.test.termination",
                              termination_value="True"
                              )

    _market = governMod.Market(context, proposer=proposer, assetId=oracle_asset, liqProv=liq_prov, oracle=oracle)
    _market.propose(proposer, state="Enacted")

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id, keep_orders=True)
    # terminate and settle market
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market.id)
    # make sure repeated attempts to use the oracle termination spec are rejected
    error = oracle.send_message({oracle.termination_key_name: "True"})
    assert '"error":"there are no subscribes to the oracle data"' in error
    # marketsTrading.wait_for_oracle_spec_deactivation(proposer)
    oracle.send_message({oracle.settlement_key_name: "130"})
    wait_for_market_settled(_market.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market.id, including_settlement=True)


@pytest.mark.full
@pytest.mark.oracles
def test_only_historic_data_passing_filters_is_stored_on_chain(context, o_proposer):
    """
    0045-DSRC-014
    It's possible to listen to events and see all data that is supplied across all data sources or for any specific source.
    0045-DSRC-015
    Data node carries historic data of at least all valid data that was supplied for each data source.
    0047-DSRF-007
    When data is filtered out and no event is emitted this is recorded either in logs or on the event bus (this may only
    happen on the receiving node if the event is a transaction that is rejected prior to being sequenced in a block).
    0047-DSRF-010
    If two data sources originate from the same data point (transaction, event, etc.) and provider (SignedMessage signer
    group, internal market/object, etc.) but have different filters or other properties (i.e. they are not exactly the
    same definition) then any data that is filtered out by both data sources results in a separate log/event for each
    that references the appropriate source in each case.
    """
    proposer = o_proposer
    oracle_signer = marketsTrading.traders(context, count=1, deposit=True, trader_type='traders', deposit_amount=2000,
                                           new_trader_set=True)[0]
    # create external oracle
    oracle = governMod.Oracle(context=context,
                              public_key=oracle_signer,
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

    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)

    # try duplicating termination and see that it gets rejected
    resp = oracle.send_message({oracle.termination_key_name: "True"})
    logging.info(f'RESPONSE TERM\n{resp}')
    assert '"error":"there are no subscribes to the oracle data"' in resp

    # try settling with the wrong filters and see that it gets rejected
    resp2 = oracle.send_message({oracle.settlement_key_name: "11"})
    assert '"error":"there are no subscribes to the oracle data"' in resp2

    # throw in some repetetitive messages to be ignored/rejected
    oracle.send_message({oracle.settlement_key_name: "100"})
    oracle.send_message({oracle.termination_key_name: "True"})
    oracle.send_message({oracle.termination_key_name: "True"})
    oracle.send_message({oracle.settlement_key_name: "120"})

    # settle with a proper value
    oracle.send_message({oracle.settlement_key_name: "121"})
    wait_for_market_settled(_market.id)

    # make sure only valid transactions have appeared in the event bus
    both_specs = utils.scan_events(settings.busEventTypeDict.get("OracleSpec")["Name"],
                                   pubkey=context['pubkeys'][oracle_signer])
    settlement_spec_messages = utils.scan_events(evts=settings.busEventTypeDict.get("OracleSpec")["Name"],
                                                 search_list=['"name":"price.BTC.value"'],
                                                 pubkey=context['pubkeys'][oracle_signer])
    data = utils.scan_events(settings.busEventTypeDict.get("OracleData")["Name"],
                             pubkey=context['pubkeys'][oracle_signer])

    assert len(both_specs) == 4  # (2 activation, 2 deactivation)
    assert len(settlement_spec_messages) == 2  # settlement spec only
    assert len(data) == 2  # every message sent, except filtered out ones


@pytest.mark.full
@pytest.mark.oracles
def test_oracle_spec_unregisters_after_trading_termination(context,
                                                           o_proposer, o_traders):
    """
    0045-DSRC-019
    After trading termination has been triggered the trading terminated data source is no longer active (assuming it is
    not used anywhere else) and data from that source is no longer processed
    """
    trader = o_traders[-1]
    proposer = o_proposer
    # create external oracle
    oracle = governMod.Oracle(context=context,
                              public_key=trader,
                              termination_key_name="trading.termination",  # first filter reacts to a boolean
                              termination_value="True",
                              settlement_key_name="prices.BTC.value",
                              settlement_condition="GtThan",
                              settlement_value="120",
                              )
    _market = governMod.Market(context, proposer=proposer, oracle=oracle)
    _market.propose(proposer)
    # Take market into continuous trading
    ordersMod.reset_market(context, _market.id, keep_orders=True)
    termination_registered = utils.scan_events(evts=settings.busEventTypeDict.get("OracleSpec")["Name"],
                                               search_list=['"name":"trading.termination"'],
                                               pubkey=context['pubkeys'][trader])
    assert 'STATUS_ACTIVE' in termination_registered[0]

    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)

    # look up the termination message in the stream
    all_termination_messages = utils.scan_events(evts=settings.busEventTypeDict.get("OracleSpec")["Name"],
                                                 search_list=['"name":"trading.termination"'],
                                                 pubkey=context['pubkeys'][trader])
    assert any('STATUS_DEACTIVATED' in tx for tx in all_termination_messages)

    oracle.send_message({oracle.settlement_key_name: "125"})
    wait_for_market_settled(_market.id)
    # look up the settlement message in the stream
    all_termination_messages = utils.scan_events(evts=settings.busEventTypeDict.get("OracleSpec")["Name"],
                                                 search_list=['"name":"prices.BTC.value"'],
                                                 pubkey=context['pubkeys'][trader])
    assert any('STATUS_DEACTIVATED' in tx for tx in all_termination_messages)


@pytest.mark.full
@pytest.mark.oracles
def test_termination_and_settlement_in_one_message(context,
                                                   o_proposer, o_traders):
    """
    0045-DSRC-021
    Where the same oracle definition is used for trading terminated and settlement, and data has been received.
    Trading is terminated and the market is settled with the same data event (a single message does both). The data
    source is no longer active (assuming it is not used anywhere else) and data from that source is no longer processed.
    """
    trader = o_traders[-2]
    proposer = o_proposer
    # create external oracle
    oracle = governMod.Oracle(context=context,
                              public_key=trader,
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
    # terminate and settle in one message
    oracle.send_message({oracle.termination_key_name: "True",
                         oracle.settlement_key_name: "125"})
    wait_for_market_settled(_market.id)

    # make sure both events for spec deactivation are received
    one_deactivation_message = utils.scan_events(evts=settings.busEventTypeDict.get("OracleSpec")["Name"],
                                                 search_list=['"status":"STATUS_DEACTIVATED"'],
                                                 pubkey=context['pubkeys'][trader])
    assert len(one_deactivation_message) == 2


@pytest.mark.full
@pytest.mark.oracles
def test_two_markets_with_same_datasource_with_different_termination_but_same_settlement(context, o_proposer,
                                                                                                 o_traders):
    """
    0045-DSRC-003
    If the same complete data source (provider and filters, etc.) is referenced in multiple places (e.g. two separate
    active markets) then it will remain acrtive if any subset of those references remain active. For example 2 markets
    reference the same data source (full definition must match exactly) and one of those markets is
    closed/cancelled/settled before the other, either because some other difference in their definition or because of
    governance action.
    """
    # create external oracle
    trader = o_traders[-1]
    proposer = o_proposer
    timestamp = str(int(time.time() + 60))
    # create two oracles with the same settlement but different termination triggers
    oracle1 = governMod.OracleInternal(context=context,
                                       public_key=trader,
                                       termination_value=timestamp,
                                       settlement_key_name="prices.BTC.value",
                                       settlement_condition="GtThan",
                                       settlement_value="100",
                                       )
    oracle2 = governMod.Oracle(context=context,
                               public_key=trader,
                               termination_key_name="trading.termination",
                               termination_value="True",
                               settlement_key_name="prices.BTC.value",
                               settlement_condition="GtThan",
                               settlement_value="100",
                               )
    # create two markets
    market1 = governMod.Market(context, proposer=proposer, oracle=oracle1)
    market1.propose(proposer)
    ordersMod.reset_market(context, market1.id, keep_orders=True)

    market2 = governMod.Market(context, proposer=proposer, oracle=oracle2)
    market2.propose(proposer)
    ordersMod.reset_market(context, market2.id, keep_orders=True)

    # wait until first market is terminated automatically
    wait_for_market_terminated(market1.id, timeout=60)
    # settle first market
    oracle1.send_message({oracle2.settlement_key_name: "125"})
    wait_for_market_settled(market1.id)
    # make sure second market is not settled yet
    with pytest.raises(AssertionError):
        wait_for_market_settled(market2.id)
    # now send termination and settlement for the second market and make sure both happen
    oracle2.send_message({oracle2.termination_key_name: "True",
                         oracle2.settlement_key_name: "135"})
    wait_for_market_settled(market2.id)

    assert marketsTrading.get_market_data(market1.id)['markPrice'] == '125'
    assert marketsTrading.get_market_data(market2.id)['markPrice'] == '135'


@pytest.mark.full
@pytest.mark.oracles
def test_zero_balance_trader_can_terminate_and_settle_market(context, o_proposer):
   """0045-DSRC-018 - Data source transactions can be submitted by a party with zero balance in all assets"""
   trader = marketsTrading.traders(context, count=1, deposit=False, trader_type='traders', deposit_amount=0,
                                  new_trader_set=True)
   balance = get_balances(trader)[0]
   assert balance == 0
   proposer = o_proposer
   oracle = governMod.Oracle(context=context,
                           public_key=trader,
                           termination_key_name="trading.termination",
                           termination_value="True",
                           settlement_key_name="prices.BTC.value",
                           settlement_condition="GtThan",
                           settlement_value="100",
                           )
   market = governMod.Market(context, proposer=proposer, oracle=oracle)
   market.propose(proposer)
   ordersMod.reset_market(context, market.id, keep_orders=True)
   oracle.send_message({oracle.termination_key_name: "True", oracle.settlement_key_name: "135"})
   wait_for_market_settled(market.id)

@pytest.mark.full
@pytest.mark.oracles
def test_oracle_update_after_termination(
        context,
        proposer,
        asset,
        traders
):
    """
    0048-DSRI-013 - change the trading termination oracle to time based after the market is already terminated. 
    """    
    oracle = governMod.Oracle(context,
                              proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition="GtThanEqual",
                              settlement_value="0",  
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True",
                              )
    _market = governMod.Market(context, proposer=proposer, oracle=oracle)
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id, keep_orders=True)
    ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=5,
        price=1000,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, _ = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=5,
        price=1000,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
        confirm_order=True,
    )
    WaitOrderFilled(order2ref)

    # terminate the market
    oracle.send_message({oracle.termination_key_name: "True"})
    marketsTrading.wait_for_market_terminated(_market.id)

    # market is now terminated. let's update the market and set a time based oracle
    updated_market = governMod.UpdateMarket(context, _market.id, proposer,
                                  oracle_termination_key_name='vegaprotocol.builtin.timestamp',
                                  oracle_termination_condition="GtThanEqual",
                                  oracle_termination_value=str(int(time.time() + 60)),
                                )
    updated_market.propose(proposer)

     # now update again the oracle termination to a time based that's already expired 
    updated_market = governMod.UpdateMarket(context, _market.id, proposer,
                                  oracle_termination_key_name='vegaprotocol.builtin.timestamp',
                                  oracle_termination_condition="GtThanEqual",
                                  oracle_termination_value=str(int(time.time() + 15)),
                                )
    updated_market.propose(proposer)

    # wait for the time based termination to tick
    time.sleep(15)

    # now try to settle the market. 
    oracle.send_settlement_data(500)
    marketsTrading.wait_for_market_settled(_market.id)

    # see that all has been tidied up
    all_lp_for_market = marketsTrading.GetLiqProvOrders(context, marketId=_market.id)    
    for node in all_lp_for_market.get('liquidityProvisions').get('edges'):
        assert 'STATUS_STOPPED' == node.get('node').get('status')

    margin_balances = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_MARGIN", market=_market.id)
    for m in margin_balances:
        assert 0 == m

@pytest.mark.full
@pytest.mark.oracles
def test_terminating_multiple_time_based_markets(
        context,
        proposer,
        asset,
        traders
):
    """
    # 0048-DSRI-014
    Multiple markets with time based termination are terminated at different times and settled successfully
    """
    first_termination = str(int(time.time() + 60))
    second_termination = str(int(time.time() + 90))

    traders = marketsTrading.traders(context, count=3, new_trader_set=True,
                                     deposit=True,
                                     deposit_amount=20000000000000) 

    oracle1 = governMod.OracleInternal(context,
                              traders[0],
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),                                                                              
                              termination_value=first_termination,
                              )
    oracle2 = governMod.OracleInternal(context,
                            traders[1],
                            settlement_key_name="oracle.test.settlement" + utils.stringRand(5),                                                                              
                            termination_value=first_termination,
                            )
    
    oracle3 = governMod.OracleInternal(context,
                              traders[2],
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              termination_value=second_termination,
                              )
    
    markets = []
    for oracle in [oracle1, oracle2, oracle3]:
        m = governMod.Market(context, proposer=proposer, oracle=oracle)
        m.propose(proposer)
        ordersMod.reset_market(context, m.id, keep_orders=True, traders=traders)
        markets.append(m)        

    wait_for_market_terminated(markets[0].id, timeout=60)
    market = get_market(markets[1].id)
    assert market["state"] == "STATE_TRADING_TERMINATED"

    market = get_market(markets[2].id)
    assert market["state"] != "STATE_TRADING_TERMINATED"

    # now wait for market3 to terminate
    wait_for_market_terminated(markets[2].id, timeout=60)

    # now settle all markets
    oracle1.send_settlement_data(500)
    oracle2.send_settlement_data(500)
    oracle3.send_settlement_data(500)
    marketsTrading.wait_for_market_settled(markets[0].id)
    marketsTrading.wait_for_market_settled(markets[1].id)
    marketsTrading.wait_for_market_settled(markets[2].id)
    

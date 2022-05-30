import logging
import time

import pytest

from managers import layer
from modules.govMod import governMod
from modules.govMod.governMod import UpdateMarket
from modules.marketTrad import marketsTrading
from modules.acctsMod.accountsMod import wait_for_balances_greater, get_balances
from modules.marketTrad.marketsTrading import wait_for_market_terminated, wait_for_market_settled, get_market, \
    wait_for_market_state
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import WaitOrderFilled
from modules.utils import utils
from modules.apiMod import apiMod
prep_data = layer.Prep_data()

context = None  # Let's not pass context around everywhere.


@pytest.fixture(scope='module')
def oracle_asset(context):
    new_asset = prep_data.create_asset(context)
    return new_asset


@pytest.fixture(scope='module')
def o_available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return prep_data.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture(scope='module')
def o_proposer(context,
               o_available_stakeholders,
               oracle_asset,
               ):
    prop = o_available_stakeholders[0][0]
    # Need to pass asset, but we need the "ID", and asset fixture has pubkey.
    a = list(context.keys())[list(context.values()).index(oracle_asset)]
    prep_data.top_up_stakeholders_if_needed(stakeholders=[prop], asset=a)
    return prop


@pytest.fixture(scope='module')
def liq_prov(oracle_asset):
    return marketsTrading.default_liq_profile(oracle_asset)


@pytest.fixture(scope='function')
def o_traders(context):
    return prep_data.traders(context, count=2, deposit=True, trader_type='traders', deposit_amount=2000,
                             new_trader_set=True)


@pytest.mark.full
@pytest.mark.oracles
@pytest.mark.parametrize("oracle_set_cond, oracle_set_val, wrong_price, right_price",
                         [pytest.param("GtThan", 100, 100, 101, id="0047-DSRF-019", marks=pytest.mark.smoke),
                          pytest.param("GtThanEqual", 100, 60, 100, id="0047-DSRC-001"),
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
    marketId, end_state = _market.propose(proposer, state="Enacted")
    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, marketId, keep_orders=True)  # We have no orders to keep, but saves a few seconds.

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
    # Check *some* margin has been taken
    wait_for_balances_greater(traders, [0, 0], type="ACCOUNT_TYPE_MARGIN", asset=oracle_asset, market=marketId)

    # Send oracle message to cause the market to enter Trading Terminated
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(marketId)
    # Settle the market:
    # fail first attempt with a price ignored by the oracle filter
    oracle.send_message({oracle.settlement_key_name: str(wrong_price)})
    try:
        wait_for_market_settled(marketId)
    except:
        assert get_market(marketId)["state"] == "STATE_TRADING_TERMINATED"
    # second attempt with a valid price works
    oracle.send_message({oracle.settlement_key_name: str(right_price)})
    wait_for_market_settled(marketId)


@pytest.mark.skip("0045-DSRC-003 - we cant cancel/suspend/settle a market without using the shared oracle. this will affect the second market making the AC untestable")
def test_messages_are_received_by_active_oracle_references():
    """0045-DSRC-003"""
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
    marketId1, end_state1 = _market1.propose(proposer, state="Enacted")

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, marketId1, keep_orders=True)

    # open a position on market 1
    order1 = ordersMod.limit_order_submit(
        context,
        market=marketId1,
        size=1,
        price=1000,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=marketId1,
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
    marketId2, end_state2 = _market2.propose(proposer, state="Enacted")
    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, marketId2, keep_orders=True)
    # open a position on market 2
    order3 = ordersMod.limit_order_submit(
        context,
        market=marketId2,
        size=1,
        price=800,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order4ref, order4id = ordersMod.limit_order_submit(
        context,
        market=marketId2,
        size=1,
        price=800,
        side="Sell",
        trader=traders[1],
        tforce="GTC"
    )
    WaitOrderFilled(order4ref)

    # Send oracle message to cause both markets to enter Trading Terminated
    oracle1.send_message({oracle1.termination_key_name: "True"})
    wait_for_market_terminated(marketId1)
    wait_for_market_terminated(marketId2)
    if AC == "0045-DSRC-004":
        # Settle the markets:
        # first with a price valid for market1 but ignored by market2 oracle filter
        oracle1.send_message({oracle1.settlement_key_name: settle_price_market1})
        wait_for_market_settled(marketId1)
        # make sure the second market is still intact
        assert get_market(marketId2)["state"] == "STATE_TRADING_TERMINATED"
        # second with a valid price for market2 filter
        oracle2.send_message({oracle2.settlement_key_name: settle_price_market2})
        wait_for_market_settled(marketId2)
    if AC == "0045-DSRC-005":
        # Settle both markets with one settlement message matching both filters:
        # first market with a price caught by the oracle filter
        oracle1.send_message({oracle1.settlement_key_name: settle_price_market1})
        wait_for_market_settled(marketId1)
        wait_for_market_settled(marketId2)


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
    marketId, end_state = _market.propose(proposer, state="Enacted")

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

    # create a second stakeholder to change oracle pubkey
    stakeholder2 = prep_data.stakeholders(context)
    proposer2 = stakeholder2[0][0]
    a = list(context.keys())[list(context.values()).index(oracle_asset)]
    prep_data.top_up_stakeholders_if_needed(stakeholders=[proposer2], asset=a)

    # update market with a different key and filter
    updated_market = UpdateMarket(prep_data.context,
                                  marketId,
                                  proposer2,
                                  oracle_settlement_condition="LessThan",
                                  oracle_settlement_value="100",
                                  )
    updated_market.propose(proposer2)
    # todo: add waiting for market update
    # terminate trading
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(marketId)

    # send the message matching the old filter and attempt settle the market
    oracle.send_message({oracle.settlement_key_name: "180"})
    # make sure no settlement happens
    try:
        wait_for_market_settled(marketId)
    except:
        assert get_market(marketId)["state"] == "STATE_TRADING_TERMINATED"

    # send the message matching the new filter and settle the market
    oracle.send_message({oracle.settlement_key_name: "80"})
    wait_for_market_settled(marketId)


@pytest.mark.skip("SORT  OUT THE TWO ORACLES INTERCHANGE - current UpdateMarket implementation doesn't allow it")
def test_oracle_type_update(context, o_proposer, o_traders, oracle_asset, liq_prov):
    """
    0045-DSRC-008 -  When the TYPE of an oracle termination is changed from boolean to timestamp trigger, the market
    reacts to the new oracle configuration and disregards the old one
    """
    proposer = o_proposer
    traders = o_traders[:2]
    randomstring = utils.stringRand(5)

    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement" + randomstring,
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + randomstring,
                              termination_value="True",
                              # termination_fltr_key_type="Boolean"
                              )

    _market = governMod.Market(context, proposer=proposer, assetId=oracle_asset, liqProv=liq_prov, oracle=oracle)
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

    # update market to use timeout termination trigger oracle
    delta_seconds = 25
    timestamp = int(time.time()) + delta_seconds
    updated_market = UpdateMarket(prep_data.context,
                                  marketId,
                                  proposer,
                                  oracle_termination_key_name="vegaprotocol.builtin.timestamp",
                                  # we need an internal oracle for the timestamp to work
                                  oracle_termination_value=timestamp,
                                  oracle_termination_condition="GtThanEqual"
                                  )
    updated_market.propose(proposer)
    wait_for_market_state(marketId, "STATE_TRADING_TERMINATED", timeout=delta_seconds)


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

    # terminate trading
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(marketId)

    # attempt to settle with a price not matching filter and get rejection
    oracle.send_message({oracle.settlement_key_name: "90"})
    try:
        wait_for_market_settled(marketId)
    except:
        assert get_market(marketId)["state"] == "STATE_TRADING_TERMINATED"

    # update market with a different filter
    updated_market = UpdateMarket(prep_data.context,
                                  marketId,
                                  proposer,
                                  oracle_settlement_condition="LessThan",
                                  oracle_settlement_value="100",
                                  )
    updated_market.propose(proposer)
    # make sure no settlement happens retrospectively
    try:
        wait_for_market_settled(marketId)
    except:
        assert get_market(marketId)["state"] == "STATE_TRADING_TERMINATED"

    # send the message matching the new filter and settle the market
    oracle.send_message({oracle.settlement_key_name: "90"})
    wait_for_market_settled(marketId)


@pytest.mark.skip("order not testable currently, as per Valentin")
def test_order_of_oracle_message_reception():
    """0045-DSRC-010 - Two data sources with the same definition that are active at the same time must always select
    and receive exactly the same data, in the same order.

    Not testable by design. The blockchain sequence all transaction, and none is processed in parallel.
    So the first oracle data to arrive will be processed and selected by the markets straight away.
    Deterministic behavior happens in the node and cannot be affected by external messages we can send in testing.
 """


@pytest.mark.skip("not implemented currently, as per Valentin")
def test_dsrc_011():
    """0045-DSRC-011 - candidate for COSMIC ELEVATOR
    https://vegaprotocol.slack.com/archives/CCBC320RM/p1649154418394719?thread_ts=1649089257.305019&cid=CCBC320RM
 """


def test_oracles_available_through_api(context,
                  o_available_stakeholders,
                  o_proposer,
                  liq_prov,
                  oracle_asset):
    """0045-DSRC-012 - Data sources are retrievable via API """
    proposer = o_proposer
    randomstring = utils.stringRand(5)
    proposer_pubkey = context['valid_proposer'][0][1]
    oracle = governMod.Oracle(context=context,
                               public_key=proposer,
                               settlement_key_name="oracle.test.settlement" + randomstring,
                               settlement_condition="GtThanEqual",  # this will filter any settlement prices under 100
                               settlement_value="0",
                               termination_key_name="oracle.test.termination" + randomstring,
                               termination_value="True"
                               )

    _market1 = governMod.Market(context, proposer=proposer, assetId=oracle_asset, liqProv=liq_prov, oracle=oracle)
    marketId, end_state1 = _market1.propose(proposer, state="Enacted")

    termination_oracle, settlement_oracle = apiMod.get_oracles_by_pubkey_set(proposer_pubkey)
    assert termination_oracle["status"] == "STATUS_ACTIVE"
    assert settlement_oracle["status"] == "STATUS_ACTIVE"

    # terminate trading and recheck oracle status
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(marketId)

    termination_oracle, settlement_oracle = apiMod.get_oracles_by_pubkey_set(proposer_pubkey)
    assert termination_oracle["status"] == "STATUS_ACTIVE"
    assert settlement_oracle["status"] == "STATUS_ACTIVE"

    # settle and check status again
    oracle.send_message({oracle.settlement_key_name: "90"})
    wait_for_market_settled(marketId)

    termination_oracle, settlement_oracle = apiMod.get_oracles_by_pubkey_set(proposer_pubkey)
    assert termination_oracle["status"] == "STATUS_DEACTIVATED"
    assert settlement_oracle["status"] == "STATUS_DEACTIVATED"


@pytest.fixture(scope="module")
def balances():
    return []


@pytest.mark.oracles
@pytest.mark.parametrize("trade_price, settlement_price, oracle_precision, market_scaling_factor, settlement_precision",
                         [
                             (1000.00, 1100, 6, 19, 6),
                             (1000.00, 1100, 3, 39, 6),
                             # (1000, 1100, 3, 5, 6),
                             # (123.456, 130.43, 10, 2, 1),
                             # (98.56789, 1015678.9, 5, 1, 10),
                             # (234.5671, 240.5671, 3, 5, 10),
                             # (234.5671, 240.5671, 3, 3, 3),

                          ])
def test_oracle_decimals_conversion(context, o_proposer, o_traders, oracle_asset, liq_prov,
                                    oracle_precision, market_scaling_factor, settlement_precision, trade_price,
                                    settlement_price, balances):
    """
    0045-DSRC-017 - Conversion between market, asset and oracle implied decimals is performed correctly
    """
    proposer = o_proposer
    traders = o_traders[:2]
    randomstring = utils.stringRand(5)

    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement" + randomstring,
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + randomstring,
                              termination_value="True"
                              )
    oracle.market_precision = oracle_precision
    _market = governMod.Market(context, proposer=proposer, assetId=oracle_asset, liqProv=liq_prov, oracle=oracle, scaling_factor=market_scaling_factor)
    marketId, end_state = _market.propose(proposer)

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, marketId, keep_orders=True)

    # open a position on market 1
    order1 = ordersMod.limit_order_submit(
        context,
        market=marketId,
        size=1,
        price=trade_price,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=marketId,
        size=1,
        price=trade_price,
        side="Sell",
        trader=traders[1],
        tforce="GTC"
    )
    WaitOrderFilled(order2ref)

    # terminate trading
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(marketId)

    # attempt to settle with a price not matching filter and get rejection
    oracle.send_settlement_price(settlement_price, settlement_precision)
    wait_for_market_settled(marketId)
    time.sleep(10)
    buy_general_post_trade, sell_general_post_trade = get_balances(traders, asset=oracle_asset, type="ACCOUNT_TYPE_GENERAL")
    logging.info(f"balances: {buy_general_post_trade, sell_general_post_trade}")
    balances.append((buy_general_post_trade, sell_general_post_trade))
    logging.info(f'balances:{balances}')


@pytest.mark.skip('COSMIC ELEVATOR candidate')
def test_dsrc_013():
    """
    Future work
    """


@pytest.mark.skip('COSMIC ELEVATOR candidate')
def test_dsrc_014():
    """
    Future work
    """


@pytest.mark.skip('COSMIC ELEVATOR candidate')
def test_dsrc_015():
    """
    see: https://github.com/vegaprotocol/specs-internal/pull/1081/files for ACs on data retention
    """


@pytest.mark.skip('COSMIC ELEVATOR candidate')
def test_dsrc_016():
    """
    Future work
    """

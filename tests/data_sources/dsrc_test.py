import logging
import time
import pytest

from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.govMod.governMod import UpdateMarket
from modules.marketTrad import marketsTrading
from modules.acctsMod.accountsMod import wait_for_balances_greater, get_balances
from modules.marketTrad.marketsTrading import (
    wait_for_market_terminated,
    wait_for_market_settled,
    get_market,
)
from modules.networkMod import networkMod
from modules.oraclesMod import oracleMod
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import WaitOrderFilled
from modules.utils import utils
import settings


@pytest.fixture(scope="module")
def oracle_asset(context):
    new_asset = astsMod.create_asset(context)
    return new_asset


@pytest.fixture(scope="module")
def o_available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return networkMod.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture(scope="module")
def o_proposer(
    context,
    o_available_stakeholders,
    oracle_asset,
):
    prop = o_available_stakeholders[0][0]
    # Need to pass asset, but we need the "ID", and asset fixture has pubkey.
    a = list(context.keys())[list(context.values()).index(oracle_asset)]
    networkMod.top_up_asset_balance(stakeholders=[prop], asset=a)
    return prop


@pytest.fixture(scope="function")
def o_traders(context):
    return marketsTrading.traders(
        context, count=3, deposit=True, trader_type="traders", deposit_amount=2000, new_trader_set=True
    )


@pytest.mark.full
@pytest.mark.oracles
@pytest.mark.future
@pytest.mark.parametrize(
    "oracle_set_cond, oracle_set_val, wrong_price, right_price",
    [
        pytest.param("GtThan", 100, 100, 101, id="0047-DSRF-019", marks=pytest.mark.smoke),
        pytest.param("GtThanEqual", 100, 60, 100, id="0045-DSRC-001"),
        pytest.param("GtThanEqual", 100, 60, 101, id="0047-DSRF-021"),
        pytest.param("Equals", 100, 99, 100, id="0047-DSRF-013"),
        pytest.param("LessThan", 100, 100, 99, id="0047-DSRF-015"),
        pytest.param("LessThanEqual", 100, 101, 100, id="0047-DSRF-017"),
        pytest.param("LessThanEqual", 100, 200, 99, id="0047-DSRF-017_boundary"),
    ],
)
def test_oracle_settlement_filters(
    context, o_proposer, o_traders, oracle_asset, oracle_set_cond, oracle_set_val, wrong_price, right_price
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
    public_key = context["pubkeys"][proposer]
    traders = o_traders[:2]
    term_key_name = "oracle.test.termination" + utils.stringRand(5)
    settl_key_name = "oracle.test.settlement" + utils.stringRand(5)
    data_sources = oracleMod.DataSource()
    data_sources.external_term_spec(public_key=public_key, key_name=term_key_name)
    data_sources.external_settle_spec(
        public_key=public_key,
        key_name=settl_key_name,
        filter_value=str(oracle_set_val),
        filter_condition=oracle_set_cond,
    )

    # propose market
    _market = governMod.Market(
        context=context,
        proposer=proposer,
        assetId=oracle_asset,
        data_sources=data_sources,
    )

    _market.propose(proposer, state="Enacted")
    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id)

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
    WaitOrderFilled(order2ref)
    # Check *some* margin has been taken
    wait_for_balances_greater(traders, [0, 0], type="Margin", asset=oracle_asset, market=_market.id)

    # Send oracle message to cause the market to enter Trading Terminated
    data_sources.send_message({data_sources.term_key_name: "True"})
    wait_for_market_terminated(_market.id)
    # Settle the market:
    # fail first attempt with a price ignored by the oracle filter
    data_sources.send_message(
        message={data_sources.settle_key_name: str(wrong_price)},
        error="the network could not process the transaction: there are no subscribes to the oracle data (ABCI code 70)",
    )
    assert get_market(_market.id)["state"] == "STATE_TRADING_TERMINATED"
    # second attempt with a valid price works
    data_sources.send_message({data_sources.settle_key_name: str(right_price)})
    wait_for_market_settled(_market.id)


@pytest.mark.skip(
    "DSRC-3 - we cant cancel/suspend/settle a market without using the shared oracle. this will affect the second market making the AC untestable"
)
def test_messages_are_received_by_active_oracle_references():
    """DSRC-3"""
    # create two markets using the same Oracle pubkey
    # settle one market
    # create a trade on the second market and terminate trading using the SAME oracle
    # settle second market using the SAME oracle
    # see that the oracle cannot be used anymore


@pytest.mark.full
@pytest.mark.oracles
@pytest.mark.parametrize(
    "AC, oracle_GtThanEqual, oracle_LessThan, settle_price_market1, settle_price_market2",
    [("0045-DSRC-004", "1000", "1000", "1100", "700"), ("0045-DSRC-005", "500", "1000", "800", None)],
)
def test_common_roots_with_different_filters(
    context,
    o_proposer,
    o_traders,
    oracle_asset,
    AC,
    oracle_GtThanEqual,
    oracle_LessThan,
    settle_price_market1,
    settle_price_market2,
):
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
    public_key = context["pubkeys"][proposer]
    data_sources1 = oracleMod.DataSource()
    data_sources1.external_term_spec(public_key=public_key, key_name="oracle.test.termination" + randomstring)
    data_sources1.external_settle_spec(
        public_key=public_key,
        key_name="oracle.test.settlement" + randomstring,
        filter_value=oracle_GtThanEqual,
        filter_condition="GtThanEqual",
    )

    _market1 = governMod.Market(
        context=context,
        proposer=proposer,
        assetId=oracle_asset,
        data_sources=data_sources1,
    )
    _market1.propose(proposer, state="Enacted")

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market1.id, keep_orders=True)

    # open a position on market 1
    ordersMod.limit_order_submit(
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

    data_sources2 = oracleMod.DataSource()
    data_sources2.external_term_spec(public_key=public_key, key_name="oracle.test.termination" + randomstring)
    data_sources2.external_settle_spec(
        public_key=public_key,
        key_name="oracle.test.settlement" + randomstring,
        filter_value=oracle_LessThan,
        filter_condition="LessThan",
    )

    _market2 = governMod.Market(context=context, proposer=proposer, assetId=oracle_asset, data_sources=data_sources2)
    _market2.propose(proposer, state="Enacted")
    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market2.id, keep_orders=True)
    # open a position on market 2
    ordersMod.limit_order_submit(
        context,
        market=_market2.id,
        size=1,
        price=800,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order4ref, order4id = ordersMod.limit_order_submit(
        context, market=_market2.id, size=1, price=800, side="Sell", trader=traders[1], tforce="GTC"
    )
    WaitOrderFilled(order4ref)

    # Send oracle message to cause both markets to enter Trading Terminated
    data_sources1.send_message(pubkey=data_sources1.term_public_key, message={data_sources1.term_key_name: "True"})
    wait_for_market_terminated(_market1.id)
    wait_for_market_terminated(_market2.id)
    if AC == "0045-DSRC-004":
        # Settle the markets:
        # first with a price valid for market1 but ignored by market2 oracle filter
        data_sources1.send_message({data_sources1.settle_key_name: settle_price_market1})
        wait_for_market_settled(_market1.id)
        # make sure the second market is still intact
        assert get_market(_market2.id)["state"] == "STATE_TRADING_TERMINATED"
        # second with a valid price for market2 filter
        data_sources2.send_message({data_sources2.settle_key_name: settle_price_market2})
        wait_for_market_settled(_market2.id)
    if AC == "0045-DSRC-005":
        # Settle both markets with one settlement message matching both filters:
        # first market with a price caught by the oracle filter
        data_sources1.send_message({data_sources1.settle_key_name: settle_price_market1})
        wait_for_market_settled(_market1.id)
        wait_for_market_settled(_market2.id)


@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
def test_oracle_update(context, o_proposer, o_traders, oracle_asset):
    """
    0045-DSRC-006
    0045-DSRC-007
    When oracle is updated on a market to a different key and filter, the old oracle messages are ignored and the new are acted upon
    """
    proposer = o_proposer
    public_key = context["pubkeys"][proposer]
    traders = o_traders[:2]
    randomstring = utils.stringRand(5)

    data_sources = oracleMod.DataSource()
    data_sources.external_term_spec(public_key=public_key)
    data_sources.external_settle_spec(
        public_key=public_key,
        filter_value="100",
        filter_condition="GtThanEqual",
    )

    _market = governMod.Market(context=context, proposer=proposer, assetId=oracle_asset, data_sources=data_sources)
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
        context, market=_market.id, size=1, price=100, side="Sell", trader=traders[1], tforce="GTC"
    )
    WaitOrderFilled(order2ref)

    # create a second stakeholder to change oracle pubkey
    stakeholder2 = networkMod.stakeholders(context)
    proposer2 = stakeholder2[0][0]
    a = list(context.keys())[list(context.values()).index(oracle_asset)]
    networkMod.top_up_asset_balance(stakeholders=[proposer2], asset=a)

    new_data_sources = oracleMod.DataSource()
    new_data_sources.external_term_spec(public_key=public_key)
    new_data_sources.external_settle_spec(
        public_key=public_key,
        filter_value="100",
        filter_condition="LessThan",
    )

    updated_market = UpdateMarket(
        context,
        _market.id,
        proposer2,
        data_sources=new_data_sources,
    )
    updated_market.propose(proposer2)
    # todo: add waiting for market update
    # terminate trading
    new_data_sources.send_message(
        pubkey=new_data_sources.term_public_key, message={new_data_sources.term_key_name: "True"}
    )
    wait_for_market_terminated(_market.id)

    # send the message matching the old filter and attempt settle the market
    new_data_sources.send_message(
        pubkey=new_data_sources.settle_public_key,
        message={new_data_sources.settle_key_name: "180"},
        error="the network could not process the transaction: there are no subscribes to the oracle data",
    )
    # make sure no settlement happens
    with pytest.raises(AssertionError):
        wait_for_market_settled(_market.id)
    assert get_market(_market.id)["state"] == "STATE_TRADING_TERMINATED"

    # send the message matching the new filter and settle the market
    new_data_sources.send_message({new_data_sources.settle_key_name: "80"})
    wait_for_market_settled(_market.id)


@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
def test_oracle_updates_are_not_applied_retrospectively(context, o_proposer, o_traders, oracle_asset):
    """0045-DSRC-009 - if a previous historic data point or data transaction would have matched a newly created data
    source, it must not be identified and applied retrospectively to it
    """
    proposer = o_proposer
    public_key = context["pubkeys"][proposer]
    traders = o_traders[:2]

    data_sources = oracleMod.DataSource()
    data_sources.external_term_spec(public_key=public_key)
    data_sources.external_settle_spec(
        public_key=public_key,
        filter_value="100",
        filter_condition="GtThanEqual",
    )

    _market = governMod.Market(context=context, proposer=proposer, assetId=oracle_asset, data_sources=data_sources)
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
        context, market=_market.id, size=1, price=100, side="Sell", trader=traders[1], tforce="GTC"
    )
    WaitOrderFilled(order2ref)

    # terminate trading
    data_sources.send_message({data_sources.term_key_name: "True"})
    wait_for_market_terminated(_market.id)

    # attempt to settle with a price not matching filter and get rejection
    data_sources.send_message(
        {data_sources.settle_key_name: "90"},
        error="network could not process the transaction: there are no subscribes to the oracle data",
    )
    with pytest.raises(AssertionError):
        wait_for_market_settled(_market.id)

    assert get_market(_market.id)["state"] == "STATE_TRADING_TERMINATED"

    # update market with a different filter

    data_sources.external_settle_spec(
        public_key=public_key,
        filter_value="100",
        filter_condition="LessThan",
    )

    updated_market = UpdateMarket(context, _market.id, proposer, data_sources=data_sources)
    updated_market.propose(proposer)
    # make sure no settlement happens retrospectively
    with pytest.raises(AssertionError):
        wait_for_market_settled(_market.id)
    assert get_market(_market.id)["state"] == "STATE_TRADING_TERMINATED"

    # send the message matching the new filter and settle the market
    data_sources.send_message({data_sources.settle_key_name: "90"})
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
@pytest.mark.future
@pytest.mark.oracles
def test_external_oracles_available_through_api(context, o_available_stakeholders, o_proposer, oracle_asset, o_traders):
    """0045-DSRC-012 - It's possible to query all active and deactivated data sources for a market via REST, gRPC and GraphQL"""

    proposer = o_proposer
    public_key = context["pubkeys"][proposer]

    data_sources = oracleMod.DataSource()
    data_sources.external_term_spec(public_key=public_key)
    data_sources.external_settle_spec(
        public_key=public_key,
        filter_value="0",
        filter_condition="GtThanEqual",
    )

    _market1 = governMod.Market(context=context, proposer=proposer, assetId=oracle_asset, data_sources=data_sources)
    _market1.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, _market1.id)
    termination_ds_actv, settlement_ds_actv = networkMod.get_data_sources(_market1.id)
    assert termination_ds_actv["status"] == "STATUS_ACTIVE"
    assert settlement_ds_actv["status"] == "STATUS_ACTIVE"

    # Query via REST
    # Data Source specification for termination
    term_spec = data_sources.get_external_data_source_spec(data_source_id=termination_ds_actv["id"])
    data_sources.assert_external_data_source_term_spec_matches(spec_json=term_spec)

    # Data Source specification for settlement
    settl_spec = data_sources.get_external_data_source_spec(data_source_id=settlement_ds_actv["id"])
    data_sources.assert_external_data_source_settle_spec_matches(spec_json=settl_spec)

    # Query via gRPC
    # Get the data source specification using the market ID
    termination_ds_actv_grpc, settlement_ds_actv_grpc = networkMod.get_data_sources(_market1.id)
    assert termination_ds_actv_grpc["status"] == "STATUS_ACTIVE"
    assert settlement_ds_actv_grpc["status"] == "STATUS_ACTIVE"

    # Data Source specification for termination
    data_sources.assert_external_data_source_term_spec_matches(
        spec_json=termination_ds_actv_grpc["data"]["external"]["oracle"]
    )

    # Data Source specification for settlement
    data_sources.assert_external_data_source_settle_spec_matches(
        spec_json=settlement_ds_actv_grpc["data"]["external"]["oracle"]
    )

    # Query via GraphQL
    # Data Source specification for settlement and termination
    data_sources.assert_external_data_source_settle_spec_matches_gql_result(ds_id=settlement_ds_actv["id"])
    data_sources.assert_external_data_source_term_spec_matches_gql_result(ds_id=termination_ds_actv["id"])

    # terminate trading and recheck oracle status
    data_sources.send_message({data_sources.term_key_name: "True"})
    wait_for_market_terminated(_market1.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id)

    # settle and check status again
    data_sources.send_message({data_sources.settle_key_name: "90"})
    wait_for_market_settled(_market1.id)

    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id, including_settlement=True)

    termination_ds_inactv, settlement_ds_inactv = networkMod.get_data_sources(_market1.id)
    assert termination_ds_inactv["status"] == "STATUS_DEACTIVATED"
    assert settlement_ds_inactv["status"] == "STATUS_DEACTIVATED"

    # Query via REST
    # Data Source specification for termination
    term_spec = data_sources.get_external_data_source_spec(data_source_id=termination_ds_inactv["id"])
    data_sources.assert_external_data_source_term_spec_matches(spec_json=term_spec)

    # Data Source specification for settlement
    settl_spec = data_sources.get_external_data_source_spec(data_source_id=settlement_ds_inactv["id"])
    data_sources.assert_external_data_source_settle_spec_matches(spec_json=settl_spec)

    # Query via gRPC
    # Get the data source specification using the market ID
    termination_ds_inactv_grpc, settlement_ds_inactv_grpc = networkMod.get_data_sources(_market1.id)
    assert termination_ds_inactv_grpc["status"] == "STATUS_DEACTIVATED"
    assert settlement_ds_inactv_grpc["status"] == "STATUS_DEACTIVATED"

    # Data Source specification for termination
    data_sources.assert_external_data_source_term_spec_matches(
        spec_json=termination_ds_inactv_grpc["data"]["external"]["oracle"]
    )
    # Data Source specification for settlement
    data_sources.assert_external_data_source_settle_spec_matches(
        spec_json=settlement_ds_inactv_grpc["data"]["external"]["oracle"]
    )
    # Query via GraphQL
    # Data Source specification for settlement and termination
    data_sources.assert_external_data_source_settle_spec_matches_gql_result(ds_id=settlement_ds_inactv["id"])
    data_sources.assert_external_data_source_term_spec_matches_gql_result(ds_id=termination_ds_inactv["id"])


@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
@pytest.mark.parametrize(
    "trade_price, settlement_data, oracle_precision, decimals",
    [
        (1000.45678, 1100.4568000, 5, 4),
        (1000.45678, 1100.456800000000, 10, 2),
    ],
)
def test_oracle_decimals_conversion(
    context, o_proposer, o_traders, oracle_asset, oracle_precision, decimals, trade_price, settlement_data
):
    """
    0045-DSRC-017 - Conversion between market, asset and oracle implied decimals is performed correctly
    """
    proposer = o_proposer
    public_key = context["pubkeys"][proposer]

    traders = o_traders[:2]
    init_bal_buy, init_bal_sell = get_balances(traders, asset=oracle_asset)

    data_sources = oracleMod.DataSource()
    data_sources.external_term_spec(public_key=public_key)
    data_sources.external_settle_spec(
        public_key=public_key,
        filter_value="0",
        filter_condition="GtThanEqual",
        settlement_number_decimal_places=oracle_precision,
    )

    _market = governMod.Market(
        context=context,
        proposer=proposer,
        assetId=oracle_asset,
        data_sources=data_sources,
        dec=decimals,
    )
    _market.propose(proposer)

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # open a position on market 1
    ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=trade_price,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context, market=_market.id, size=1, price=trade_price, side="Sell", trader=traders[1], tforce="GTC"
    )
    WaitOrderFilled(order2ref)

    # terminate trading
    data_sources.send_message({data_sources.term_key_name: "True"})
    wait_for_market_terminated(_market.id)

    # attempt to settle with a price not matching filter and get rejection
    data_sources.send_settlement_data(settlement_data)
    wait_for_market_settled(_market.id)
    buy_side_final = init_bal_buy + 104  # profit + maker fee
    sell_side_final = init_bal_sell - astsMod.scale_to_asset_decimal_places(
        asset=oracle_asset, amount=406
    )  # loss+taker fee
    wait_for_balances_greater(traders, [buy_side_final, sell_side_final], asset=oracle_asset)


@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
def test_reject_data_source_without_active_references(context, o_proposer, oracle_asset, o_traders):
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

    datasource_pubkey = context["pubkeys"][datasource_trader]

    data_sources = oracleMod.DataSource()
    data_sources.external_term_spec(public_key=datasource_pubkey)
    data_sources.external_settle_spec(
        public_key=datasource_pubkey,
        filter_value="100",
        filter_condition="GtThanEqual",
    )

    _market = governMod.Market(context, proposer, assetId=oracle_asset, data_sources=data_sources)

    _market.propose(proposer, state="Enacted")

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id, keep_orders=True)
    # terminate and settle market
    data_sources.send_message({data_sources.term_key_name: "True"})
    wait_for_market_terminated(_market.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market.id)
    # make sure repeated attempts to use the oracle termination spec are rejected
    data_sources.send_message(
        {data_sources.term_key_name: "True"},
        error="there are no subscribes to the oracle data",
    )
    # marketsTrading.wait_for_oracle_spec_deactivation(proposer)
    data_sources.send_message({data_sources.settle_key_name: "130"})
    wait_for_market_settled(_market.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market.id, including_settlement=True)


@pytest.mark.full
@pytest.mark.future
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
    oracle_signer = marketsTrading.traders(
        context, count=1, deposit=True, trader_type="traders", deposit_amount=2000, new_trader_set=True
    )[0]
    # create external oracle

    datasource_pubkey = context["pubkeys"][oracle_signer]

    data_sources = oracleMod.DataSource()
    data_sources.external_term_spec(public_key=datasource_pubkey)
    data_sources.external_settle_spec(
        public_key=datasource_pubkey,
        filter_value="120",
        filter_condition="GtThan",
        key_name="price.BTC.value",
    )

    _market = governMod.Market(context, proposer, data_sources=data_sources)
    _market.propose(proposer)
    # Take market into continuous trading
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    data_sources.send_message({data_sources.term_key_name: "True"})
    wait_for_market_terminated(_market.id)

    # try duplicating termination and see that it gets rejected
    data_sources.send_message(
        {data_sources.term_key_name: "True"},
        error="there are no subscribes to the oracle data",
    )

    # try settling with the wrong filters and see that it gets rejected
    data_sources.send_message(
        {data_sources.settle_key_name: "11"},
        error="there are no subscribes to the oracle data",
    )

    # throw in some repetetitive messages to be ignored/rejected
    data_sources.send_message({data_sources.settle_key_name: "100"}, exception_expected=True)
    data_sources.send_message({data_sources.term_key_name: "True"}, exception_expected=True)
    data_sources.send_message({data_sources.term_key_name: "True"}, exception_expected=True)
    data_sources.send_message({data_sources.settle_key_name: "120"}, exception_expected=True)

    # settle with a proper value
    data_sources.send_message({data_sources.settle_key_name: "121"})
    wait_for_market_settled(_market.id)

    # make sure only valid transactions have appeared in the event bus
    both_specs = utils.scan_events(
        settings.busEventTypeDict.get("OracleSpec")["Name"], pubkey=context["pubkeys"][oracle_signer]
    )
    settlement_spec_messages = utils.scan_events(
        evts=settings.busEventTypeDict.get("OracleSpec")["Name"],
        search_list=['"name":"price.BTC.value"'],
        pubkey=context["pubkeys"][oracle_signer],
    )
    data = utils.scan_events(
        settings.busEventTypeDict.get("OracleData")["Name"], pubkey=context["pubkeys"][oracle_signer]
    )

    assert len(both_specs) == 4  # (2 activation, 2 deactivation)
    assert len(settlement_spec_messages) == 2  # settlement spec only
    assert len(data) == 2  # every message sent, except filtered out ones


@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
def test_oracle_spec_unregisters_after_trading_termination(context, o_proposer, o_traders):
    """
    0045-DSRC-019
    After trading termination has been triggered the trading terminated data source is no longer active (assuming it is
    not used anywhere else) and data from that source is no longer processed
    """
    trader = o_traders[-1]
    proposer = o_proposer

    datasource_pubkey = context["pubkeys"][trader]

    data_sources = oracleMod.DataSource()
    data_sources.external_term_spec(public_key=datasource_pubkey, key_name="trading.termination")
    data_sources.external_settle_spec(
        public_key=datasource_pubkey,
        filter_value="120",
        filter_condition="GtThan",
        key_name="price.BTC.value",
    )

    _market = governMod.Market(
        context,
        proposer,
        data_sources=data_sources,
    )

    _market.propose(proposer)
    # Take market into continuous trading
    ordersMod.reset_market(context, _market.id, keep_orders=True)
    termination_registered = utils.scan_events(
        evts=settings.busEventTypeDict.get("OracleSpec")["Name"],
        search_list=['"name":"trading.termination"'],
        pubkey=context["pubkeys"][trader],
    )
    assert "STATUS_ACTIVE" in termination_registered[0]

    data_sources.send_message({data_sources.term_key_name: "True"})
    wait_for_market_terminated(_market.id)

    # look up the termination message in the stream
    all_termination_messages = utils.scan_events(
        evts=settings.busEventTypeDict.get("OracleSpec")["Name"],
        search_list=['"name":"trading.termination"'],
        pubkey=context["pubkeys"][trader],
    )
    assert any("STATUS_DEACTIVATED" in tx for tx in all_termination_messages)

    data_sources.send_message({data_sources.settle_key_name: "125"})
    wait_for_market_settled(_market.id)
    # look up the settlement message in the stream
    all_termination_messages = utils.scan_events(
        evts=settings.busEventTypeDict.get("OracleSpec")["Name"],
        search_list=['"name":"price.BTC.value"'],
        pubkey=context["pubkeys"][trader],
    )
    assert any("STATUS_DEACTIVATED" in tx for tx in all_termination_messages)


@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
def test_termination_and_settlement_in_one_message(context, o_proposer, o_traders):
    """
    0045-DSRC-021
    Where the same oracle definition is used for trading terminated and settlement, and data has been received.
    Trading is terminated and the market is settled with the same data event (a single message does both). The data
    source is no longer active (assuming it is not used anywhere else) and data from that source is no longer processed.
    """
    trader = o_traders[-2]
    proposer = o_proposer

    datasource_pubkey = context["pubkeys"][trader]

    data_sources = oracleMod.DataSource()
    data_sources.external_term_spec(public_key=datasource_pubkey)
    data_sources.external_settle_spec(
        public_key=datasource_pubkey,
        filter_value="120",
        filter_condition="GtThan",
    )

    _market = governMod.Market(
        context,
        proposer,
        data_sources=data_sources,
    )
    _market.propose(proposer)
    # Take market into continuous trading
    ordersMod.reset_market(context, _market.id, keep_orders=True)
    # terminate and settle in one message
    data_sources.send_message({data_sources.term_key_name: "True", data_sources.settle_key_name: "125"})
    wait_for_market_settled(_market.id)

    # make sure both events for spec deactivation are received
    one_deactivation_message = utils.scan_events(
        evts=settings.busEventTypeDict.get("OracleSpec")["Name"],
        search_list=['"status":"STATUS_DEACTIVATED"'],
        pubkey=context["pubkeys"][trader],
    )
    assert len(one_deactivation_message) == 2


@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
def test_two_markets_with_same_datasource_with_different_termination_but_same_settlement(context, proposer, traders):
    """
    0045-DSRC-003
    If the same complete data source (provider and filters, etc.) is referenced in multiple places (e.g. two separate
    active markets) then it will remain active if any subset of those references remain active. For example 2 markets
    reference the same data source (full definition must match exactly) and one of those markets is
    closed/cancelled/settled before the other, either because some other difference in their definition or because of
    governance action.
    """
    # create external oracle
    timestamp = str(int(time.time() + 60))
    # create two oracles with the same settlement but different termination triggers

    datasource_pubkey = context["pubkeys"][traders[0]]

    data_sources1 = oracleMod.DataSource()
    data_sources1.external_term_spec(public_key=datasource_pubkey, filter_value=timestamp)
    data_sources1.external_settle_spec(
        public_key=datasource_pubkey,
        filter_value="100",
        filter_condition="GtThan",
    )

    data_sources2 = oracleMod.DataSource()
    data_sources2.external_term_spec(public_key=datasource_pubkey)
    data_sources2.external_settle_spec(
        public_key=datasource_pubkey,
        filter_value="100",
        filter_condition="GtThan",
    )

    # create two markets
    market1 = governMod.Market(
        context=context,
        proposer=proposer,
        data_sources=data_sources1,
    )
    market1.propose(proposer)
    ordersMod.reset_market(context, market1.id)

    market2 = governMod.Market(
        context,
        proposer,
        data_sources=data_sources2,
    )
    market2.propose(proposer)
    ordersMod.reset_market(context, market2.id)

    # wait until first market is terminated automatically
    wait_for_market_terminated(market1.id, timeout=60)

    # ensure 2nd market is not terminated or settled
    with pytest.raises(AssertionError):
        wait_for_market_terminated(market2.id)
        wait_for_market_settled(market2.id)

    # settle first market - precision defaults to 5
    data_sources1.send_message({data_sources1.settle_key_name: "125"})
    wait_for_market_settled(market1.id)
    # make sure second market is not settled yet
    with pytest.raises(AssertionError):
        wait_for_market_settled(market2.id)
    # now send termination and settlement for the second market and make sure both happen
    data_sources2.send_message({data_sources2.term_key_name: "True", data_sources2.settle_key_name: "135"})
    wait_for_market_settled(market2.id)
    assert marketsTrading.get_market_data(market1.id)["markPrice"] == "12500"
    assert marketsTrading.get_market_data(market2.id)["markPrice"] == "13500"


@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
def test_zero_balance_trader_can_terminate_and_settle_market(context, o_proposer):
    """0045-DSRC-018 - Data source transactions can be submitted by a party with zero balance in all assets"""
    trader = marketsTrading.traders(
        context, count=1, deposit=False, trader_type="traders", deposit_amount=0, new_trader_set=True
    )
    balance = get_balances(trader)[0]
    assert balance == 0
    proposer = o_proposer
    # Test the case with external data source that uses the standard "trading.termination" key name for termination

    datasource_pubkey = context["pubkeys"][trader[0]]

    data_sources = oracleMod.DataSource()
    data_sources.external_term_spec(public_key=datasource_pubkey)
    data_sources.external_settle_spec(
        public_key=datasource_pubkey,
        filter_value="100",
        filter_condition="GtThan",
    )

    market = governMod.Market(
        context,
        proposer,
        data_sources=data_sources,
    )

    market.propose(proposer)
    ordersMod.reset_market(context, market.id, keep_orders=True)
    data_sources.send_message(message={data_sources.term_key_name: "True", data_sources.settle_key_name: "135"})
    wait_for_market_settled(market.id)


@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
def test_zero_balance_trader_can_terminate_with_ext_source_using_key_for_internal_and_settle_market(
    context, o_proposer
):
    """0045-DSRC-018 - Data source transactions can be submitted by a party with zero balance in all assets"""
    trader = marketsTrading.traders(
        context, count=1, deposit=False, trader_type="zero_balance", deposit_amount=0, new_trader_set=True
    )
    balance = get_balances(trader)[0]
    assert balance == 0
    proposer = o_proposer
    time_delta = 60
    termination_timestamp = str(int(time.time()) + time_delta)

    datasource_pubkey = context["pubkeys"][trader[0]]

    data_sources = oracleMod.DataSource()
    data_sources.external_term_spec(
        public_key=datasource_pubkey, filter_value=termination_timestamp, filter_condition="GtThan"
    )
    data_sources.external_settle_spec(
        public_key=datasource_pubkey,
        filter_value="100",
        filter_condition="GtThan",
    )

    # attempt term and settle using an external timestamp based trigger

    market = governMod.Market(
        context,
        proposer,
        data_sources=data_sources,
    )

    market.propose(proposer)
    ordersMod.reset_market(context, market.id)
    wait_for_market_terminated(market.id, timeout=time_delta)
    data_sources.send_message({data_sources.settle_key_name: "135"})
    wait_for_market_settled(market.id)

    # attempt term and settle using an external boolean based trigger

    data_sources.external_term_spec(public_key=datasource_pubkey, filter_value=True)
    data_sources.external_settle_spec(
        public_key=datasource_pubkey,
        filter_value="100",
        filter_condition="GtThanEqual",
    )

    market = governMod.Market(
        context,
        proposer,
        data_sources=data_sources,
    )
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)
    data_sources.send_message({data_sources.term_key_name: "True"})
    wait_for_market_terminated(market.id, timeout=time_delta)
    data_sources.send_message({data_sources.settle_key_name: "135"})
    wait_for_market_settled(market.id)

    # attempt term and settle using an internal timestamp based trigger

    data_sources.internal_term_spec(filter_value=int(time.time() + 50))
    data_sources.external_settle_spec(
        public_key=datasource_pubkey,
        filter_value="100",
        filter_condition="GtThanEqual",
    )

    market = governMod.Market(
        context,
        proposer,
        data_sources=data_sources,
    )
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)
    wait_for_market_terminated(market.id, timeout=time_delta)
    data_sources.send_message(message={data_sources.settle_key_name: "135"})
    wait_for_market_settled(market.id)


@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
def test_terminating_multiple_time_based_markets(context, proposer, asset, traders):
    """
    Time based termination across multiple markets (0048-DSRI-014)
    setup 3 markets, all with time based termination with identical signer details, two with the same time, one with a later time
    wait to all of them to terminate successfully
    assert they all settle successfully
    """

    # to faster the reset_market process traders are created beforehand
    asset_name = next(key for key, value in settings.context.items() if value == asset)
    marketsTrading.traders(context, trader_type="auction_volume_traders", count=2, asset_to_deposit=asset_name)

    term_traders = traders[:3]
    term_keys = []
    data_sources = []
    for t in term_traders:
        term_keys.append(utils.trader_lookup(t))

    def set_data_sources(index, term_value):
        ds = oracleMod.DataSource()
        ds.external_settle_spec(key_name="oracle_test_settlement" + utils.stringRand(5), public_key=term_keys[index])
        ds.external_term_spec(public_key=term_keys[index], filter_value=str(int(time.time() + term_value)))
        data_sources.append(ds)
        return ds

    market_profile = [
        {
            "proposer": proposer,
            "state": "Enacted",
            "data_sources": set_data_sources(0, 45),
            "enactTimeOffset": settings.PROPOSAL_BASE_TIME + 1,
            "submit_only": False,
            "sla_submit": True,
            "return_market_id": True,
            "sla_provider": proposer,
        },
        {
            "proposer": proposer,
            "state": "Enacted",
            "data_sources": set_data_sources(0, 45),
            "enactTimeOffset": settings.PROPOSAL_BASE_TIME + 1,
            "submit_only": False,
            "sla_submit": True,
            "return_market_id": True,
            "sla_provider": proposer,
        },
        {
            "proposer": proposer,
            "state": "Enacted",
            "data_sources": set_data_sources(0, 55),
            "enactTimeOffset": settings.PROPOSAL_BASE_TIME + 1,
            "submit_only": False,
            "sla_submit": True,
            "return_market_id": True,
            "sla_provider": proposer,
        },
    ]

    batch = utils.BatchProposals(type="Market", func=governMod.just_propose_market)
    for m in market_profile:
        batch.add_market(
            proposer=m["proposer"],
            state=m["state"],
            data_sources=m["data_sources"],
            enactTimeOffset=m["enactTimeOffset"],
            submit_only=m["submit_only"],
            return_market_id=m["return_market_id"],
            sla_provider=m["sla_provider"],
            sla_submit=m["sla_submit"],
        )
    batch.create_proposers()
    batch.submit()

    markets = [market for market in batch.results]
    assert len(markets) == 3, f"Not all proposal responses were returned {markets}"

    reset_profile = [{"market": market} for market in markets]
    pool = utils.return_pool(workers=3)
    resets = utils.submit_to_pool(context, ordersMod.reset_market, reset_profile, pool=pool)
    assert len(resets) == 3, f"Not all reset responses were returned {resets}"

    marketsTrading.wait_for_market_state(markets[0], "STATE_ACTIVE")
    marketsTrading.wait_for_market_state(markets[1], "STATE_ACTIVE")
    marketsTrading.wait_for_market_state(markets[2], "STATE_ACTIVE")

    wait_for_market_terminated(markets[0], timeout=20)
    wait_for_market_terminated(markets[1], timeout=5)
    marketsTrading.wait_for_market_state(markets[2], "STATE_ACTIVE")

    wait_for_market_terminated(markets[2], timeout=20)

    # now settle all markets
    data_sources[0].send_settlement_data(500),
    data_sources[1].send_settlement_data(500)
    data_sources[2].send_settlement_data(500)
    marketsTrading.wait_for_market_settled(markets[0])
    marketsTrading.wait_for_market_settled(markets[1])
    marketsTrading.wait_for_market_settled(markets[2])

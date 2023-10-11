import logging
import time

import pytest

import settings
import uuid
import urllib.parse

from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import (
    wait_for_market_terminated,
    wait_for_market_settled,
    wait_for_market_closed,
)
from modules.networkMod import networkMod
from modules.oraclesMod import oracleMod
from modules.oraclesMod.oracleMod import list_oracle_data
from modules.orderMod import ordersMod
from modules.vegacapsule.network import Network
from vega import data_source_pb2 as dspb
from google.protobuf.struct_pb2 import Value
from modules.utils import utils

api = apiMod.get_api()


@pytest.mark.full
@pytest.mark.future
@pytest.mark.ethereum_oracles
def test_ethereum_oracle_settlement_shared_termination(proposer):
    """
    Create 2 markets to use the same ethereum oracle for termination say DS-T1 but two different
    ethereum oracles for settlement DS-S1 and DS-S2. Now trigger the termination ethereum oracle
    data source.
     - Both markets should be terminated and the data source DS-T1 is set to DEACTIVATED
     - DS-S1 and DS-S2 are still ACTIVE.
    Now settle market1.
     - DS-S1 is set to DEACTIVATED
     - DS-S2 is still active.

    (0082-ETHD-021)
    """

    ds1 = oracleMod.DataSource()
    ds1.ethereum_term_spec()
    ds1.ethereum_settle_spec(filter_value="5")

    ds2 = oracleMod.DataSource()
    ds2.term_spec = ds1.term_spec
    ds2.term_key_name = ds1.term_key_name
    ds2.ethereum_settle_spec(filter_value="5")

    market1 = governMod.Market(settings.context, proposer, data_sources=ds1)
    market1.propose(proposer)

    market2 = governMod.Market(settings.context, proposer, data_sources=ds2)
    market2.propose(proposer)

    ordersMod.reset_market(settings.context, market1.id)
    ordersMod.reset_market(settings.context, market2.id)

    ds1.eth_send_termination_value(True)

    # Both markets terminated and termination data sources deactivated
    for market_id in (market1.id, market2.id):
        wait_for_market_terminated(market_id)
        marketsTrading.wait_for_oracle_spec_deactivation(market_id, including_settlement=False)

    # settle market1
    settle_price = 30
    ds1.eth_send_settlement_data(price=settle_price)

    # check market1 is settled
    wait_for_market_settled(market1.id)
    marketsTrading.wait_for_oracle_spec_deactivation(market1.id, including_settlement=True)

    # but market2 should still be awaiting settlement (e.g. terminated but not settled)
    assert marketsTrading.get_market_state(market2.id) == "STATE_TRADING_TERMINATED"


@pytest.mark.full
@pytest.mark.future
@pytest.mark.ethereum_oracles
def test_ethereum_oracle_settlement(proposer):
    """
    Tests settling a market against an ethereum oracle call. Covers: 0082-ETHD-001
    """

    data_sources = oracleMod.DataSource()
    data_sources.ethereum_term_spec()
    data_sources.ethereum_settle_spec(filter_value="5")

    market = governMod.Market(settings.context, proposer, data_sources=data_sources)
    market.propose(proposer)
    ordersMod.reset_market(settings.context, market.id)
    termination_ds, settlement_ds = networkMod.get_data_sources(market.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # terminate trading and recheck oracle status
    data_sources.eth_send_termination_value(True)
    wait_for_market_terminated(market.id)
    marketsTrading.wait_for_oracle_spec_deactivation(market.id)

    # settle and check status again
    settle_price = 30
    data_sources.eth_send_settlement_data(price=settle_price)

    wait_for_market_settled(market.id)
    marketsTrading.wait_for_oracle_spec_deactivation(market.id, including_settlement=True)

    # Confirm datanode has expected oracle data events
    oracle_data = list_oracle_data(termination_ds["id"])
    assert len(oracle_data) == 1

    oracle_data = list_oracle_data(settlement_ds["id"])
    assert len(oracle_data) == 1
    data_settle_price = oracle_data[0].external_data.data.data[0].value
    assert data_settle_price == str(settle_price)


@pytest.mark.full
@pytest.mark.future
@pytest.mark.ethereum_oracles
def test_ethererum_oracle_amendment(proposer):
    """
    Tests amending a market with an ethereum oracle call as both the termination and
    settlement oracle to one with different parameters and a different contract as a source.
    Covers:
        0082-ETHD-002
        0082-ETHD-003
    """

    context = settings.context

    data_sources = oracleMod.DataSource()
    data_sources.ethereum_term_spec(eth_call_trigger_every=2, eth_block_trigger_time_increment=1)
    data_sources.ethereum_settle_spec(
        filter_value="6",
        eth_call_method="echo",
        eth_call_args=[Value(number_value=2)],
        eth_block_trigger_time_increment=1,
    )

    market = governMod.Market(
        context=context,
        proposer=proposer,
        data_sources=data_sources,
    )
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)

    termination_ds, settlement_ds = networkMod.get_data_sources(market.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # check that the data source spec we fetch from datanode matches the oracle python object we made above
    data_sources.assert_ethereum_oracle_term_spec_matches(spec_json=termination_ds["data"]["external"]["ethOracle"])
    data_sources.assert_ethereum_oracle_settle_spec_matches(spec_json=settlement_ds["data"]["external"]["ethOracle"])

    # deploy a new contract and change a bunch of other stuff too

    data_sources = oracleMod.DataSource()
    data_sources.ethereum_term_spec(eth_block_trigger_time_increment=1)
    data_sources.ethereum_settle_spec(filter_value="5", eth_block_trigger_time_increment=1)

    update_proposal = governMod.UpdateMarket(
        context=context,
        proposer=proposer,
        marketId=market.id,
        data_sources=data_sources,
    )
    update_proposal.propose(proposer, state="Enacted")

    oracleMod.wait_for_oracle_spec_state(
        spec_id=termination_ds["id"], expected_state=dspb.DataSourceSpec.STATUS_DEACTIVATED
    )
    oracleMod.wait_for_oracle_spec_state(
        spec_id=settlement_ds["id"], expected_state=dspb.DataSourceSpec.STATUS_DEACTIVATED
    )

    # re-fetch the old oracle specs, they should no longer be active
    old_termination_spec = marketsTrading.get_oracle_spec(
        termination_ds["id"]
    ).oracle_spec.external_data_source_spec.spec
    old_settlement_spec = marketsTrading.get_oracle_spec(settlement_ds["id"]).oracle_spec.external_data_source_spec.spec
    assert old_termination_spec.status == dspb.DataSourceSpec.STATUS_DEACTIVATED
    assert old_settlement_spec.status == dspb.DataSourceSpec.STATUS_DEACTIVATED

    # get the new specs for the market
    new_termination_ds, new_settlement_ds = networkMod.get_data_sources(market.id)
    assert new_termination_ds["status"] == "STATUS_ACTIVE"
    assert new_settlement_ds["status"] == "STATUS_ACTIVE"

    # id should have changed
    assert new_termination_ds["id"] != termination_ds["id"]
    assert new_settlement_ds["id"] != settlement_ds["id"]

    # we should have a new smart contract
    assert (
        new_settlement_ds["data"]["external"]["ethOracle"]["address"]
        != settlement_ds["data"]["external"]["ethOracle"]["address"]
    )

    # check that the new data source spec we fetch from datanode matches the new oracle python object
    data_sources.assert_ethereum_oracle_term_spec_matches(spec_json=new_termination_ds["data"]["external"]["ethOracle"])
    data_sources.assert_ethereum_oracle_settle_spec_matches(
        spec_json=new_settlement_ds["data"]["external"]["ethOracle"]
    )

    # terminate trading and recheck oracle status
    data_sources.eth_send_termination_value(True)
    wait_for_market_terminated(market.id)
    marketsTrading.wait_for_oracle_spec_deactivation(market.id)

    # settle and check status again
    data_sources.eth_send_settlement_data(price=30)
    wait_for_market_settled(market.id)
    marketsTrading.wait_for_oracle_spec_deactivation(market.id, including_settlement=True)


@pytest.mark.full
@pytest.mark.future
@pytest.mark.ethereum_oracles
def test_ethererum_oracle_validation(proposer):
    """
    Tests creating a market with ethereum oracles that are misconfigured in various
    ways, and checks that the market creation fails with the correct error message.
    Covers:
        0082-ETHD-011
        0082-ETHD-013
        0082-ETHD-034
        0082-ETHD-010
        0082-ETHD-030
    """
    context = settings.context

    # test that we can't create a market with an invalid ethereum address
    data_sources = oracleMod.DataSource.default_eth()
    data_sources.term_spec.external.eth_oracle.address = "badcontractaddress"
    market = governMod.Market(context=context, proposer=proposer, data_sources=data_sources)
    market.propose(proposer, wallet_exception_expected=True)
    assert "not a valid ethereum address" in market.wallet_exception

    # test that we can't create a market with an invalid abi
    data_sources = oracleMod.DataSource.default_eth()
    data_sources.term_spec.external.eth_oracle.abi = "notanabi{"
    market = governMod.Market(context=context, proposer=proposer, data_sources=data_sources)
    market.propose(proposer, wallet_exception_expected=True)
    assert "is not a valid ethereum abi definition" in market.wallet_exception

    # try specifying calling a method that doesn't exist
    data_sources = oracleMod.DataSource.default_eth()
    data_sources.term_spec.external.eth_oracle.method = "notamethod"
    market = governMod.Market(context=context, proposer=proposer, data_sources=data_sources)
    market.propose(proposer, wallet_exception_expected=True)
    assert "ethereum call arguments not valid" in market.wallet_exception

    # try calling method with wrong args
    data_sources = oracleMod.DataSource.default_eth()
    data_sources.ethereum_term_spec(eth_call_args=[Value(string_value="badarg")])
    market = governMod.Market(context=context, proposer=proposer, data_sources=data_sources)
    market.propose(proposer, wallet_exception_expected=True)
    assert "ethereum call arguments not valid" in market.wallet_exception


@pytest.mark.future
@pytest.mark.ethereum_oracles
def test_ethereum_oracle_confirmation_heights(proposer):
    """
    0082-ETHD-020 Tests that confirmation heights on the termination and settlement spec are honoured
    """

    context = settings.context
    settle_price = 30

    # Termination and settle calls are set to trigger at the same time but with differing confirmation heights
    # that should ensure that settlement event occurs after the termination event
    data_sources = oracleMod.DataSource()
    data_sources.ethereum_settle_spec(eth_call_confirmations=60, filter_value="5")
    data_sources.ethereum_term_spec(eth_call_confirmations=40)

    market = governMod.Market(context=context, proposer=proposer, data_sources=data_sources)
    market.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, market.id)
    termination_ds, settlement_ds = networkMod.get_data_sources(market.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # set terminated and a settlement price;
    data_sources.eth_send_settlement_data(settle_price, terminate=True)

    # termination should be confirmed after 40 blocks
    wait_for_market_terminated(market.id, timeout=300)
    marketsTrading.wait_for_oracle_spec_deactivation(market.id)

    # settlement should be confirmed 20 blocks later
    wait_for_market_settled(market.id, timeout=60)
    marketsTrading.wait_for_oracle_spec_deactivation(market.id, including_settlement=True)

    term_oracle_data = list_oracle_data(termination_ds["id"])
    assert len(term_oracle_data) == 1

    settle_oracle_data = list_oracle_data(settlement_ds["id"])
    assert len(settle_oracle_data) == 1

    data_settle_price = settle_oracle_data[0].external_data.data.data[0].value
    assert data_settle_price == str(settle_price)

    for md in term_oracle_data[0].external_data.data.meta_data:
        if md.name == "eth-block-height":
            term_eth_block_height = md.value
        if md.name == "eth-block-time":
            term_eth_block_time = md.value

    for md in settle_oracle_data[0].external_data.data.meta_data:
        if md.name == "eth-block-height":
            settle_eth_block_height = md.value
        if md.name == "eth-block-time":
            settle_eth_block_time = md.value

    # while we were waiting for termination to be confirmed, we will still be receiving
    # settlement chain events, as the call trigger is set to fire every second. Ganache is
    # producing 2 blocks per second and we're waiting for 20 blocks, which should take
    # about 10 seconds. Leave a little leeway for delays in core processing.
    assert int(settle_eth_block_height) - int(term_eth_block_height) < 15
    assert int(settle_eth_block_time) - int(term_eth_block_time) < 7


@pytest.mark.full
@pytest.mark.future
@pytest.mark.ethereum_oracles
def test_ethereum_oracles_enabled_setting_on_off(proposer, asset):
    """
    New network parameter - ethereum.oracles.enabled. Setting this to 0
    should NOT allow market creation and market updates with ethereum oracles. (0082-ETHD-028)
    New network parameter - ethereum.oracles.enabled. Setting this to 1
    should allow market creation amd market updates with ethereum oracles. (0082-ETHD-029)
    """
    context = settings.context
    governMod.param_change(context, "ethereum.oracles.enabled", "0")

    randomstring = utils.stringRand(5)
    data_sources = oracleMod.DataSource.default_eth()
    market = governMod.Market(
        context=context,
        proposer=proposer,
        assetId=asset,
        data_sources=data_sources,
    )

    market.propose(proposer, wallet_exception_expected=True)
    assert "ethereum oracles disabled" in market.wallet_exception

    # Now enable ethereum oracles functionality by setting the network parameter to 1
    governMod.param_change(context, "ethereum.oracles.enabled", "1")

    market = governMod.Market(
        context=context,
        proposer=proposer,
        assetId=asset,
        data_sources=data_sources,
    )
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)

    termination_ds, settlement_ds = networkMod.get_data_sources(market.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    governMod.param_change(context, "ethereum.oracles.enabled", "0")

    updated_market = governMod.UpdateMarket(
        context,
        market.id,
        proposer,
        data_sources=data_sources,
    )
    updated_market.propose(proposer, state="Declined", wallet_exception_expected=True)
    assert "ethereum oracles disabled" in updated_market.wallet_exception

    # attempt update with non-oracle specs - should be allowed

    data_sources.external_settle_spec(
        public_key=utils.trader_lookup(proposer),
        filter_value="79",
        filter_condition="GtThanEqual",
        key_name="oracle.test.settlement" + randomstring,
    )
    data_sources.external_term_spec(public_key=utils.trader_lookup(proposer))
    updated_market = governMod.UpdateMarket(context, market.id, proposer, data_sources=data_sources)
    updated_market.propose(proposer)

    governMod.param_change(context, "ethereum.oracles.enabled", "1")
    updated_market.propose(proposer)


@pytest.mark.full
@pytest.mark.future
@pytest.mark.ethereum_oracles
def test_ethereum_oracle_multiple_chain_event_for_multiple_data_sources(proposer, asset):
    """
    Create a market to use an ethereum oracle for termination configured such that - it expects a boolean value True for termination and the contract supplying
    the termination value is polled every 5 seconds. Set the contract to return False for termination. The market is not terminated. The data source is still ACTIVE
    and no BUS_EVENT_TYPE_ORACLE_DATA events for that ethereum oracle spec are emitted. Then set the contract to return True for termination. The market is terminated
    and an event for BUS_EVENT_TYPE_ORACLE_DATA for the ethereum oracle data spec is received and the ethereum oracle is set to DEACTIVATED. (0082-ETHD-022)

    One oracle data event is emitted for data that matches each data source - Create 2 markets with ethereum oracle settlement specs that use the same settlement key such that
    - the first settlement spec expects settlement data to be greater than 100 and the second expects greater than 200. Now send it a settlement data of 300.
    One single event BUS_EVENT_TYPE_ORACLE_DATA for the settlement data is emitted for each matching ethereum oracle data sources
    i.e. in this case, two oracle data events will be emitted - one for each settlement data source.
    Both markets are settled and both the data sources are DEACTIVATED. (0082-ETHD-023)

    This test might need changes when this feature is implemented - https://github.com/vegaprotocol/vega/issues/9508
    """

    data_sources = oracleMod.DataSource()
    data_sources.ethereum_term_spec(eth_call_trigger_every=5, eth_block_trigger_time_increment=1)
    data_sources.ethereum_settle_spec(filter_value="100", eth_block_trigger_time_increment=1)

    context = settings.context
    _market1 = governMod.Market(context, proposer, data_sources=data_sources)
    _market1.propose(proposer)
    ordersMod.reset_market(context, _market1.id)
    termination_ds_1, settlement_ds_1 = networkMod.get_data_sources(_market1.id)
    assert termination_ds_1["status"] == "STATUS_ACTIVE"
    assert settlement_ds_1["status"] == "STATUS_ACTIVE"

    # Create another market such that the termination and settlement keys are the same
    # But only the settlement filter value is different

    data_sources.ethereum_settle_spec(
        key_name=data_sources.settle_key_name, filter_value="200", eth_block_trigger_time_increment=1
    )

    _market2 = governMod.Market(context, proposer, data_sources=data_sources)
    _market2.propose(proposer)
    ordersMod.reset_market(context, _market2.id)
    termination_ds_2, settlement_ds_2 = networkMod.get_data_sources(_market2.id)
    assert termination_ds_2["status"] == "STATUS_ACTIVE"
    assert settlement_ds_2["status"] == "STATUS_ACTIVE"

    # The termination spec ID for both the markets should be the same
    assert (
        termination_ds_1["id"] == termination_ds_2["id"]
    ), f"Termination data source spec ID do not match {termination_ds_1['id']} vs {termination_ds_2['id']} "
    # But the settlement spec ID for both the markets will be different as we have changed the filter value
    assert (
        settlement_ds_1["id"] != settlement_ds_2["id"]
    ), f"Settlement data source spec ID for both markets are the same {settlement_ds_1['id']} and {settlement_ds_2['id']}"

    # Send False as the value for termination and ensure that the markets are NOT terminated
    # and oracle data events are NOT emitted
    data_sources.eth_send_termination_value(False)
    marketsTrading.wait_for_market_state(market_id=_market1.id, expected_state="STATE_ACTIVE", wait_timeout=True)
    marketsTrading.wait_for_market_state(market_id=_market2.id, expected_state="STATE_ACTIVE", wait_timeout=True)

    # Try and retrieve the oracle data sent by the termination data source - should be none as the filter does not match
    oracleMod.assert_oracle_data(oracle_spec_id=termination_ds_1["id"])
    oracleMod.assert_oracle_data(oracle_spec_id=termination_ds_2["id"])

    # Now terminate trading and recheck oracle status
    # Market 1
    data_sources.eth_send_termination_value(True)
    wait_for_market_terminated(_market1.id, timeout=30)
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id)
    # Market 2
    wait_for_market_terminated(_market2.id, timeout=20)
    marketsTrading.wait_for_oracle_spec_deactivation(_market2.id)

    # Retrieve and assert the oracle data for the termination data spec - there should be one event
    oracleMod.assert_oracle_data(oracle_spec_id=termination_ds_1["id"], count=1)
    oracleMod.assert_oracle_data(oracle_spec_id=termination_ds_2["id"], count=1)

    # Send a settlement price that matches the filters for both the markets
    # And only one no chain event is emitted
    settle_price = 300
    data_sources.eth_send_settlement_data(price=settle_price)

    # Check and ensure that both the markets are settled
    wait_for_market_settled(_market1.id)
    wait_for_market_settled(_market2.id)

    # Confirm datanode has expected oracle data events
    oracleMod.assert_oracle_data(oracle_spec_id=settlement_ds_1["id"], count=1)

    settle_oracle_data = list_oracle_data(settlement_ds_1["id"])
    data_settle_price = settle_oracle_data[0].external_data.data.data[0].value
    assert data_settle_price == str(
        settle_price
    ), f"Data source settlement data mismatch {data_settle_price} vs {settle_price}"
    # Assert that the settlement data source of both the markets are in the matching spec id's list
    oracleMod.assert_oracle_spec_in_matched_spec_id_list(data_source_spec_id=settlement_ds_1["id"], count=1)
    oracleMod.assert_oracle_spec_in_matched_spec_id_list(data_source_spec_id=settlement_ds_2["id"], count=1)

    # Ensure that the settlement data source is deactivated for both markets
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id, including_settlement=True)
    marketsTrading.wait_for_oracle_spec_deactivation(_market2.id, including_settlement=True)

    # Also ensure that one oracle data event is sent for each settlement data sources
    search_list = [settlement_ds_1["id"]]
    oracle_data_event_1 = oracleMod.assert_oracle_data_events(
        market_id=_market1.id,
        search_list=search_list,
        data_source_spec_id=settlement_ds_1["id"],
        count=1,
        matched_spec_id_count=1,
    )

    search_list = [settlement_ds_2["id"]]
    oracle_data_event_2 = oracleMod.assert_oracle_data_events(
        market_id=_market1.id,
        search_list=search_list,
        data_source_spec_id=settlement_ds_2["id"],
        count=1,
        matched_spec_id_count=1,
    )

    assert oracle_data_event_1 != oracle_data_event_2


@pytest.mark.full
@pytest.mark.future
@pytest.mark.ethereum_oracles
def test_ethereum_oracle_multiple_chain_event_for_multiple_matching_data_sources(proposer, asset):
    """
    Different oracle data events for multiple spec id's with non matching filter values - Create 2 markets with ethereum oracle settlement specs that use the same settlement key
    such that - the first settlement spec expects settlement data to be greater than 100 and the second expects greater than 200. Now send it a settlement data of 50.
    NO data events for BUS_EVENT_TYPE_ORACLE_DATA. Send settlement data of 150. One single event BUS_EVENT_TYPE_ORACLE_DATA emitted for the settlement data is emitted
    with matching ethereum oracle data spec for Market1, market1 is settled and the data source is set to DEACTIVATED. Send settlement data of 250. One single event
    BUS_EVENT_TYPE_ORACLE_DATA emitted for the settlement data is emitted with matching ethereum oracle data spec for Market2, Market2 is settled and the data source
    is set to DEACTIVATED. (0082-ETHD-024)
    """

    context = settings.context
    data_sources = oracleMod.DataSource()
    data_sources.ethereum_term_spec(eth_call_trigger_every=5, eth_block_trigger_time_increment=1)
    data_sources.ethereum_settle_spec(filter_value="100", eth_block_trigger_time_increment=1)

    _market1 = governMod.Market(context, proposer, data_sources=data_sources)
    _market1.propose(proposer)
    ordersMod.reset_market(context, _market1.id)
    termination_ds_1, settlement_ds_1 = networkMod.get_data_sources(_market1.id)
    assert termination_ds_1["status"] == "STATUS_ACTIVE"
    assert settlement_ds_1["status"] == "STATUS_ACTIVE"

    # Create another market such that the termination and settlement keys are the same
    # But only the settlement filter value is different

    data_sources.ethereum_settle_spec(
        key_name=data_sources.settle_key_name, filter_value="200", eth_block_trigger_time_increment=1
    )

    _market2 = governMod.Market(context, proposer, data_sources=data_sources)
    _market2.propose(proposer)
    ordersMod.reset_market(context, _market2.id)
    termination_ds_2, settlement_ds_2 = networkMod.get_data_sources(_market2.id)
    assert termination_ds_2["status"] == "STATUS_ACTIVE"
    assert settlement_ds_2["status"] == "STATUS_ACTIVE"

    # The termination spec ID for both the markets should be the same
    assert (
        termination_ds_1["id"] == termination_ds_2["id"]
    ), f"Termination data source spec ID do not match {termination_ds_1['id']} vs {termination_ds_2['id']} "
    # But the settlement spec ID for both the markets will be different as we have changed the filter value
    assert (
        settlement_ds_1["id"] != settlement_ds_2["id"]
    ), f"Settlement data source spec ID for both markets are the same {settlement_ds_1['id']} and {settlement_ds_2['id']}"

    # Now terminate trading and recheck oracle status
    # Market 1
    data_sources.eth_send_termination_value(True)
    wait_for_market_terminated(_market1.id, timeout=15)
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id)
    # Market 2
    wait_for_market_terminated(_market2.id, timeout=15)
    marketsTrading.wait_for_oracle_spec_deactivation(_market2.id)

    # Retrieve and assert the oracle data for the termination data spec - there should be one event
    oracleMod.assert_oracle_data(oracle_spec_id=termination_ds_1["id"], count=1)
    oracleMod.assert_oracle_data(oracle_spec_id=termination_ds_2["id"], count=1)

    # Send a settlement price that does not match the filters for the first or second market
    # And no chain event is emitted
    settle_price = 50
    data_sources.eth_send_settlement_data(price=settle_price)

    # Check and ensure that both the markets are still in status TERMINATED as the settlement price above
    # does not match any of the filters
    marketsTrading.wait_for_market_state(
        market_id=_market1.id, expected_state="STATE_TRADING_TERMINATED", timeout=5, wait_timeout=True
    )
    marketsTrading.wait_for_market_state(
        market_id=_market2.id, expected_state="STATE_TRADING_TERMINATED", timeout=5, wait_timeout=True
    )

    # Now send a settlement price such that it matches the filter for the first market
    settle_price = 150
    data_sources.eth_send_settlement_data(price=settle_price)

    # Now the first market is settled and the corresponding settlement data source is deactivated
    # BUT the second market is still in status TERMINATED
    wait_for_market_settled(_market1.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id, including_settlement=True)
    marketsTrading.wait_for_market_state(
        market_id=_market2.id, expected_state="STATE_TRADING_TERMINATED", timeout=5, wait_timeout=True
    )

    # Confirm datanode has expected oracle data events - 1 event
    oracleMod.assert_oracle_data(oracle_spec_id=settlement_ds_1["id"], count=1)

    oracleMod.assert_oracle_spec_in_matched_spec_id_list(data_source_spec_id=settlement_ds_1["id"], count=1)
    oracleMod.assert_oracle_spec_in_matched_spec_id_list(data_source_spec_id=settlement_ds_2["id"], match=False)

    # Now send a settlement price such that it matches the filter for the second market
    settle_price = 250
    data_sources.eth_send_settlement_data(price=settle_price)

    # Now the first market is still settled and the corresponding settlement data source is deactivated
    # BUT the second market is still in status TERMINATED
    marketsTrading.wait_for_market_state(
        market_id=_market1.id, expected_state="STATE_SETTLED", timeout=5, wait_timeout=True
    )
    wait_for_market_settled(_market2.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market2.id, including_settlement=True)

    # Confirm datanode has expected oracle data events - 1 event
    oracleMod.assert_oracle_data(oracle_spec_id=settlement_ds_2["id"], count=1)

    oracleMod.assert_oracle_spec_in_matched_spec_id_list(data_source_spec_id=settlement_ds_2["id"], count=1)

    # Ensure that two oracle data events is sent one for each settlement source
    search_list = [settlement_ds_1["id"]]
    oracle_event_1 = oracleMod.assert_oracle_data_events(
        market_id=_market1.id,
        search_list=search_list,
        data_source_spec_id=settlement_ds_1["id"],
        count=1,
        matched_spec_id_count=1,
    )

    search_list = [settlement_ds_2["id"]]
    oracle_event_2 = oracleMod.assert_oracle_data_events(
        market_id=_market1.id,
        search_list=search_list,
        data_source_spec_id=settlement_ds_2["id"],
        count=1,
        matched_spec_id_count=1,
    )

    assert oracle_event_1 != oracle_event_2


@pytest.mark.full
@pytest.mark.future
@pytest.mark.ethereum_oracles
@pytest.mark.parametrize("same_settlement_keys", [False, True])
def test_eth_oracle_different_events_for_different_contracts(proposer, asset, same_settlement_keys):
    """
    Different contracts on different markets - Create 2 markets with ethereum oracle settlement data sources containing
    different contract addresses and with different settlement keys, but with all conditions and filters the same.
    Confirm that sending settlement value that passes the market spec filter only settles one market. (0082-ETHD-050)

    Different contracts on different markets - Create 2 markets with ethereum oracle settlement data sources containing
    different contract addresses and with the same settlement keys, but with all conditions and filters the same.
    Confirm that sending settlement value that passes the market spec filter only settles one market. (0082-ETHD-051)
    """

    context = settings.context
    data_sources_1 = oracleMod.DataSource()
    data_sources_1.ethereum_term_spec(eth_call_trigger_every=5)
    data_sources_1.ethereum_settle_spec(filter_value="100")

    _market1 = governMod.Market(context, proposer, data_sources=data_sources_1)
    _market1.propose(proposer)
    ordersMod.reset_market(context, _market1.id)
    termination_ds_1, settlement_ds_1 = networkMod.get_data_sources(_market1.id)
    assert termination_ds_1["status"] == "STATUS_ACTIVE"
    assert settlement_ds_1["status"] == "STATUS_ACTIVE"

    # Create another market such that the contract, termination and settlement keys are different
    # But the filter conditions are the same

    data_sources_2 = oracleMod.DataSource()
    data_sources_2.ethereum_term_spec(eth_call_trigger_every=5)

    if same_settlement_keys:
        data_sources_2.ethereum_settle_spec(key_name=data_sources_1.settle_key_name, filter_value="100")
    else:
        data_sources_2.ethereum_settle_spec(filter_value="100")

    _market2 = governMod.Market(context, proposer, data_sources=data_sources_2)
    _market2.propose(proposer)
    ordersMod.reset_market(context, _market2.id)
    termination_ds_2, settlement_ds_2 = networkMod.get_data_sources(_market2.id)
    assert termination_ds_2["status"] == "STATUS_ACTIVE"
    assert settlement_ds_2["status"] == "STATUS_ACTIVE"

    # The termination spec ID for both the markets should be different
    oracleMod.compare_and_assert_oracle_data_elements(
        data_1=termination_ds_1["id"], data_2=termination_ds_2["id"], match=False
    )

    # And the settlement spec ID for both the markets will be different
    oracleMod.compare_and_assert_oracle_data_elements(
        data_1=settlement_ds_1["id"], data_2=settlement_ds_2["id"], match=False
    )
    # And contract address will be different
    oracleMod.compare_and_assert_oracle_data_elements(
        data_1=settlement_ds_1["data"]["external"]["ethOracle"]["address"],
        data_2=settlement_ds_2["data"]["external"]["ethOracle"]["address"],
        match=False,
    )

    if same_settlement_keys:
        # And the settlement keys will be the same
        oracleMod.compare_and_assert_oracle_data_elements(
            data_1=settlement_ds_1["data"]["external"]["ethOracle"]["filters"][0]["key"]["name"],
            data_2=settlement_ds_2["data"]["external"]["ethOracle"]["filters"][0]["key"]["name"],
            match=True,
        )
    else:
        # And the settlement keys will be different
        oracleMod.compare_and_assert_oracle_data_elements(
            data_1=settlement_ds_1["data"]["external"]["ethOracle"]["filters"][0]["key"]["name"],
            data_2=settlement_ds_2["data"]["external"]["ethOracle"]["filters"][0]["key"]["name"],
            match=False,
        )

    # But the filter values will be the same
    oracleMod.compare_and_assert_oracle_data_elements(
        data_1=settlement_ds_1["data"]["external"]["ethOracle"]["filters"][0]["conditions"][0]["operator"],
        data_2=settlement_ds_2["data"]["external"]["ethOracle"]["filters"][0]["conditions"][0]["operator"],
        match=True,
    )

    oracleMod.compare_and_assert_oracle_data_elements(
        data_1=settlement_ds_1["data"]["external"]["ethOracle"]["filters"][0]["conditions"][0]["value"],
        data_2=settlement_ds_2["data"]["external"]["ethOracle"]["filters"][0]["conditions"][0]["value"],
        match=True,
    )

    # Now terminate trading and recheck oracle status
    # Market 1
    data_sources_1.eth_send_termination_value(True)
    wait_for_market_terminated(_market1.id, timeout=15)
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id)
    # Market 2
    data_sources_2.eth_send_termination_value(True)
    wait_for_market_terminated(_market2.id, timeout=15)
    marketsTrading.wait_for_oracle_spec_deactivation(_market2.id)

    # Send a settlement price that does not match both the markets
    # And no chain event is emitted
    settle_price = 50
    data_sources_1.eth_send_settlement_data(price=settle_price)
    data_sources_2.eth_send_settlement_data(price=settle_price)

    # Check and ensure that both the markets are still in status TERMINATED as the settlement price above
    # does not match any of the filters
    marketsTrading.wait_for_market_state(
        market_id=_market1.id, expected_state="STATE_TRADING_TERMINATED", timeout=5, wait_timeout=True
    )
    marketsTrading.wait_for_market_state(
        market_id=_market2.id, expected_state="STATE_TRADING_TERMINATED", timeout=5, wait_timeout=True
    )

    # Now send a correct settlement price that matches for the first market
    settle_price = 150
    data_sources_1.eth_send_settlement_data(price=settle_price)

    # Now the first market is settled and the corresponding settlement data source is deactivated
    # BUT the second market is still in status TERMINATED as its using a different contract
    wait_for_market_settled(_market1.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id, including_settlement=True)
    marketsTrading.wait_for_market_state(
        market_id=_market2.id, expected_state="STATE_TRADING_TERMINATED", timeout=5, wait_timeout=True
    )

    # Confirm datanode has expected oracle data events - 1 event
    oracleMod.assert_oracle_data(oracle_spec_id=settlement_ds_1["id"], count=1)

    oracleMod.assert_oracle_spec_in_matched_spec_id_list(data_source_spec_id=settlement_ds_1["id"], count=1)
    oracleMod.assert_oracle_spec_in_matched_spec_id_list(data_source_spec_id=settlement_ds_2["id"], match=False)

    # Now send the same settlement price for the second market
    settle_price = 150
    data_sources_2.eth_send_settlement_data(price=settle_price)

    # Now the first market is still settled and the corresponding settlement data source is deactivated
    # And the second market will now be terminated
    marketsTrading.wait_for_market_state(
        market_id=_market1.id, expected_state="STATE_SETTLED", timeout=5, wait_timeout=True
    )
    wait_for_market_settled(_market2.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market2.id, including_settlement=True)

    # Confirm datanode has expected oracle data events - 1 event
    oracleMod.assert_oracle_data(oracle_spec_id=settlement_ds_2["id"], count=1)

    oracleMod.assert_oracle_spec_in_matched_spec_id_list(data_source_spec_id=settlement_ds_2["id"], count=1)

    # Ensure that two oracle data events is sent one for each settlement source
    search_list = [settlement_ds_1["id"]]
    oracle_event_1 = oracleMod.assert_oracle_data_events(
        market_id=_market1.id,
        search_list=search_list,
        data_source_spec_id=settlement_ds_1["id"],
        count=1,
        matched_spec_id_count=1,
    )

    search_list = [settlement_ds_2["id"]]
    oracle_event_2 = oracleMod.assert_oracle_data_events(
        market_id=_market1.id,
        search_list=search_list,
        data_source_spec_id=settlement_ds_2["id"],
        count=1,
        matched_spec_id_count=1,
    )

    assert oracle_event_1 != oracle_event_2


@pytest.mark.full
@pytest.mark.future
@pytest.mark.ethereum_oracles
def test_ethereum_oracle_chain_events(proposer, asset):
    """
    Chain events should only be sent when the filter is matched, this can be verified using an API and the core/data node events (BUS_EVENT_TYPE_ORACLE_DATA) (0082-ETHD-019)
    """

    context = settings.context
    data_sources = oracleMod.DataSource()
    data_sources.ethereum_term_spec()
    data_sources.ethereum_settle_spec(filter_value="100")

    _market1 = governMod.Market(context, proposer, data_sources=data_sources)
    _market1.propose(proposer)
    ordersMod.reset_market(context, _market1.id)
    termination_ds, settlement_ds = networkMod.get_data_sources(_market1.id)

    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # terminate trading and recheck oracle status
    data_sources.eth_send_termination_value(True)
    wait_for_market_terminated(_market1.id, timeout=20)
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id)
    # settle and check status again

    # The settlement oracle is set to settle at any settlement price > 100
    # So set different prices less than 100 and ensure the market is NOT settled and no chain events are emitted
    settle_price = 30
    data_sources.eth_send_settlement_data(price=settle_price)

    # Check and ensure that the market state is still TERMINATED
    marketsTrading.wait_for_market_state(
        market_id=_market1.id, expected_state="STATE_TRADING_TERMINATED", wait_timeout=True
    )
    settle_oracle_data = list_oracle_data(settlement_ds["id"])
    assert len(settle_oracle_data) == 0, f"Expected NO settlement data BUT retrieved {settle_oracle_data}"

    settle_price = 50
    data_sources.eth_send_settlement_data(price=settle_price)

    # Check and ensure that the market state is still ACTIVE
    marketsTrading.wait_for_market_state(
        market_id=_market1.id, expected_state="STATE_TRADING_TERMINATED", wait_timeout=True
    )
    settle_oracle_data = list_oracle_data(settlement_ds["id"])
    assert len(settle_oracle_data) == 0, f"Expected NO settlement data BUT retrieved {settle_oracle_data}"

    # Now send in the correct settlement price - any number above 100
    settle_price = 120
    data_sources.eth_send_settlement_data(price=settle_price)

    # Check and ensure that the market is settled
    wait_for_market_settled(_market1.id)

    # Confirm datanode has expected oracle data events
    settle_oracle_data = list_oracle_data(settlement_ds["id"])
    assert len(settle_oracle_data) == 1, f"Expected one settlement data event BUT retrieved {settle_oracle_data}"
    data_settle_price = settle_oracle_data[0].external_data.data.data[0].value
    assert data_settle_price == str(
        settle_price
    ), f"Data source settlement data mismatch {data_settle_price} vs {settle_price}"

    # Ensure that the settlement data source is deactivated
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id, including_settlement=True)

    # Also ensure that only one oracle data event is sent for the settlement data source
    oracle_data_events = utils.scan_events(
        settings.busEventTypeDict.get("OracleData")["Name"],
        marketId=_market1.id,
        search_list=[data_sources.settle_key_name, settlement_ds["id"]],
    )
    assert len(oracle_data_events) == 1, f"Expected one settlement data event BUT retrieved {oracle_data_events}"


@pytest.mark.full
@pytest.mark.future
@pytest.mark.ethereum_oracles
def test_ethereum_oracle_deactivation(proposer, asset):
    """
    0082-ETHD-007 - Aligned with the existing logic, when no market listens to a data source, whatever
    that source is, it is automatically disregarded by the engine and the status of the data source
    is set to DEACTIVATED. Same applies for ethereum oracles.
    """

    context = settings.context
    data_sources = oracleMod.DataSource()
    data_sources.ethereum_term_spec()
    data_sources.ethereum_settle_spec(filter_value="15")

    market = governMod.Market(context, proposer, data_sources=data_sources)
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)

    termination_ds, settlement_ds = networkMod.get_data_sources(market.id)
    data_sources.eth_send_termination_value(True)
    wait_for_market_terminated(market.id, timeout=85)
    marketsTrading.wait_for_oracle_spec_deactivation(market.id)

    # settle and check status again
    settle_price = 30
    data_sources.eth_send_settlement_data(price=settle_price)

    wait_for_market_settled(market.id, timeout=60)
    marketsTrading.wait_for_oracle_spec_deactivation(market.id, including_settlement=True)

    termination_ds, settlement_ds = networkMod.get_data_sources(market.id)
    assert termination_ds["status"] == "STATUS_DEACTIVATED"
    assert settlement_ds["status"] == "STATUS_DEACTIVATED"


@pytest.mark.full
@pytest.mark.ethereum_oracles
def test_ethereum_oracles_settle_with_internal_termination_type(proposer, asset):
    """
    0082-ETHD-015 - It should be possible to use only ethereum oracle data sources in a market proposal, or create
    any combination with any of the other types of currently existing external or internal data sources.
    0082-ETHD-016 - Create a market to use an internal data source to terminate a market and an ethereum oracle
    to settle the market.
    """

    context = settings.context
    settle_price = 71
    term_time_stamp = str(int(time.time()) + 40)

    # Create ETH oracle settlement + internal termination
    ds1 = oracleMod.DataSource()
    ds1.ethereum_settle_spec(filter_value=settle_price)
    ds1.internal_term_spec(filter_value=term_time_stamp, filter_condition="GtThan")

    market = governMod.Market(context, proposer, data_sources=ds1)
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)

    termination_ds, settlement_ds = networkMod.get_data_sources(market.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    wait_for_market_terminated(market.id, timeout=40)
    ds1.eth_send_settlement_data(price=150)

    wait_for_market_settled(market.id, timeout=45)
    marketsTrading.wait_for_oracle_spec_deactivation(market.id, including_settlement=True)

    termination_ds, settlement_ds = networkMod.get_data_sources(market.id)
    assert termination_ds["status"] == "STATUS_DEACTIVATED"
    assert settlement_ds["status"] == "STATUS_DEACTIVATED"


@pytest.mark.full
@pytest.mark.future
@pytest.mark.ethereum_oracles
def test_ethereum_oracles_settle_with_external_termination_type(proposer, asset):
    """
    0082-ETHD-017 - Create a market to use an external data source to terminate a market and an ethereum oracle
    to settle the market.
    """

    context = settings.context
    settle_price = 71
    term_time_stamp = str(int(time.time()) + 40)

    # Create ETH oracle settlement + external time termination
    ds1 = oracleMod.DataSource()
    ds1.ethereum_settle_spec(filter_value=settle_price)

    oracle_signer = marketsTrading.traders(
        context, count=1, deposit=True, trader_type="traders", deposit_amount=2000, new_trader_set=True
    )[0]
    datasource_pubkey = context["pubkeys"][oracle_signer]
    ds1.external_term_spec(
        public_key=datasource_pubkey,
        filter_key_type="Timestamp",
        filter_value=term_time_stamp,
        filter_condition="GtThan",
    )

    market1 = governMod.Market(context, proposer, data_sources=ds1)
    market1.propose(proposer)
    ordersMod.reset_market(context, market1.id)

    termination_ds, settlement_ds = networkMod.get_data_sources(market1.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    wait_for_market_terminated(market1.id, timeout=40)

    ds1.eth_send_settlement_data(price=150)
    wait_for_market_settled(market1.id, timeout=45)
    marketsTrading.wait_for_oracle_spec_deactivation(market1.id, including_settlement=True)

    termination_ds, settlement_ds = networkMod.get_data_sources(market1.id)
    assert termination_ds["status"] == "STATUS_DEACTIVATED"
    assert settlement_ds["status"] == "STATUS_DEACTIVATED"

    # Create ETH oracle settlement + external boolean termination
    ds2 = oracleMod.DataSource()
    ds2.ethereum_settle_spec(filter_value=settle_price)
    ds2.external_term_spec(public_key=datasource_pubkey, key_name="oracle.test.termination-external-boolean")

    market2 = governMod.Market(context, proposer, data_sources=ds2)
    market2.propose(proposer)
    ordersMod.reset_market(context, market2.id)

    termination_ds, settlement_ds = networkMod.get_data_sources(market2.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    ds2.send_message({ds2.term_key_name: "True"})
    wait_for_market_terminated(market2.id)

    ds2.eth_send_settlement_data(price=150)
    wait_for_market_settled(market2.id, timeout=45)
    marketsTrading.wait_for_oracle_spec_deactivation(market2.id, including_settlement=True)

    termination_ds, settlement_ds = networkMod.get_data_sources(market2.id)
    assert termination_ds["status"] == "STATUS_DEACTIVATED"
    assert settlement_ds["status"] == "STATUS_DEACTIVATED"


@pytest.mark.full
@pytest.mark.future
@pytest.mark.ethereum_oracles
def test_ethereum_oracles_terminate_with_external_settlement_type(proposer, asset):
    """
    0082-ETHD-018 - Create a market to use an open oracle data source to settle a market
    and an ethereum oracle to terminate the market
    """

    # This test tests Ethereum oracles termination with both OpenOracle and Signed (standard) oracle
    # because both of them are external
    context = settings.context
    oracle_signer = marketsTrading.traders(
        context, count=1, deposit=True, trader_type="traders", deposit_amount=2000, new_trader_set=True
    )[0]
    datasource_pubkey = context["pubkeys"][oracle_signer]
    settle_price = 27

    # Create ETH oracle termination + Signed External oracle
    ds1 = oracleMod.DataSource()
    ds1.ethereum_term_spec()
    ds1.external_settle_spec(public_key=datasource_pubkey, filter_value=settle_price, key_name="test.oracle.settlement")

    market1 = governMod.Market(
        context,
        proposer=proposer,
        data_sources=ds1,
    )

    market1.propose(proposer)
    ordersMod.reset_market(context, market1.id)

    termination_ds, settlement_ds = networkMod.get_data_sources(market1.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    ds1.eth_send_termination_value(True)
    wait_for_market_terminated(market1.id)

    ds1.send_settlement_data(price=150)
    wait_for_market_settled(market1.id, timeout=45)
    marketsTrading.wait_for_oracle_spec_deactivation(market1.id, including_settlement=True)

    termination_ds, settlement_ds = networkMod.get_data_sources(market1.id)
    assert termination_ds["status"] == "STATUS_DEACTIVATED"
    assert settlement_ds["status"] == "STATUS_DEACTIVATED"

    # Create ETH oracle termination + Open Oracle (external)
    sttl_spec_filters = [
        ("prices.BTC.value", "Integer", "GtThan", "100"),
    ]
    ds2 = oracleMod.DataSource()
    ds2.ethereum_term_spec(eth_block_trigger_time_increment=30)
    ds2.external_settle_spec(
        public_key=datasource_pubkey,
        filter_value=settle_price,
        filter_condition="GtThanEqual",
        open_oracle_keys=[settings.COINBASE_KEY],
        settlement_filters=sttl_spec_filters,
        settlement_number_decimal_places=3,
        key_name="test.openoracle.settlement",
    )

    market2 = governMod.Market(
        context,
        proposer=proposer,
        data_sources=ds2,
    )

    market2.propose(proposer)
    ordersMod.reset_market(context, market2.id)

    termination_ds, settlement_ds = networkMod.get_data_sources(market2.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    ds2.eth_send_termination_value(True)
    wait_for_market_terminated(market2.id, timeout=40)
    ds2.send_message(source="ORACLE_SOURCE_OPEN_ORACLE", message=settings.COINBASE_MESSAGE)

    wait_for_market_settled(market2.id)
    marketsTrading.wait_for_oracle_spec_deactivation(market2.id, including_settlement=True)

    termination_ds, settlement_ds = networkMod.get_data_sources(market2.id)
    assert termination_ds["status"] == "STATUS_DEACTIVATED"
    assert settlement_ds["status"] == "STATUS_DEACTIVATED"


@pytest.mark.full
@pytest.mark.ethereum_oracles
def test_ethereum_oracle_default_initial_trigger_time(proposer):
    """
    Tests that the initial time is set to the market enactment time if not specified
    """

    data_sources = oracleMod.DataSource()
    data_sources.ethereum_term_spec()
    data_sources.ethereum_settle_spec(filter_value="5", eth_block_trigger_time_increment=0)

    market = governMod.Market(settings.context, proposer, data_sources=data_sources)
    market.propose(proposer)
    ordersMod.reset_market(settings.context, market.id)
    termination_ds, settlement_ds = networkMod.get_data_sources(market.id)
    market_enactment_secs = market.enactment_time // 1e9
    assert int(settlement_ds["data"]["external"]["ethOracle"]["trigger"]["timeTrigger"]["initial"]) == int(
        market_enactment_secs
    )


@pytest.mark.full
@pytest.mark.ethereum_oracles
def test_ethereum_oracles_query_fields(proposer, asset, traders):
    """
    0082-ETHD-038 - Ability to query oracle data sources via an API endpoint (REST, gRPC and graphQL) -
    filters should be available for data source - internal OR external, status - Active / Inactive / Expired
    0082-ETHD-039 - Ability to query historic data sent by an oracle data source
    and processed by vega network
    """

    context = settings.context
    settle_price = 23
    randomstring = utils.stringRand(5)
    ds = oracleMod.DataSource()
    ds.ethereum_settle_spec(
        key_name="oracle.test.settlement" + randomstring,
        filter_value="6",
        eth_block_trigger_time_increment=1,
    )
    ds.ethereum_term_spec(
        key_name="oracle.test.termination" + randomstring,
        eth_call_trigger_every=2,
        eth_block_trigger_time_increment=1,
    )

    market = governMod.Market(
        context=context,
        proposer=proposer,
        data_sources=ds,
    )

    market.propose(proposer)
    ordersMod.reset_market(context, market.id)

    termination_ds_actv, settlement_ds_actv = networkMod.get_data_sources(market.id)
    assert termination_ds_actv["status"] == "STATUS_ACTIVE"
    assert settlement_ds_actv["status"] == "STATUS_ACTIVE"

    # AC 038 - test specifications for Ethereum oracle - active + inactive for settlement and termination

    # Query via REST
    # Data Source specification for termination
    term_eth_spec = ds.get_ethereum_oracle_spec(data_source_id=termination_ds_actv["id"])
    ds.assert_ethereum_oracle_term_spec_matches(spec_json=term_eth_spec)
    assert term_eth_spec["args"] == []
    assert term_eth_spec["method"] == "isTerminated"

    # Data Source specification for settlement
    settl_eth_spec = ds.get_ethereum_oracle_spec(data_source_id=settlement_ds_actv["id"])
    ds.assert_ethereum_oracle_settle_spec_matches(spec_json=settl_eth_spec)
    assert settl_eth_spec["args"] == []
    assert settl_eth_spec["method"] == "getPrice"

    # Query via gRPC
    # Get the data source specification using the market ID
    termination_ds_actv_grpc, settlement_ds_actv_grpc = networkMod.get_data_sources(market.id)
    assert termination_ds_actv_grpc["status"] == "STATUS_ACTIVE"
    assert settlement_ds_actv_grpc["status"] == "STATUS_ACTIVE"

    # Data Source specification for termination
    ds.assert_ethereum_oracle_term_spec_matches(spec_json=termination_ds_actv_grpc["data"]["external"]["ethOracle"])
    assert termination_ds_actv_grpc["data"]["external"]["ethOracle"]["args"] == []
    assert termination_ds_actv_grpc["data"]["external"]["ethOracle"]["method"] == "isTerminated"
    # Data Source specification for settlement
    ds.assert_ethereum_oracle_settle_spec_matches(spec_json=settlement_ds_actv_grpc["data"]["external"]["ethOracle"])
    assert settlement_ds_actv_grpc["data"]["external"]["ethOracle"]["args"] == []
    assert settlement_ds_actv_grpc["data"]["external"]["ethOracle"]["method"] == "getPrice"

    # Query via GraphQL
    # Data Source specification for settlement
    eth_settl_gql_res = ds.get_ethereum_oracle_spec_from_gql(ds_id=settlement_ds_actv["id"])
    assert eth_settl_gql_res["args"] == []
    assert eth_settl_gql_res["method"][0] == "g"  # the method called is "getPrice"
    ds.assert_ethereum_oracle_settle_spec_matches_gql_result(oracle_data=eth_settl_gql_res)

    # Data Source specification for termination
    eth_term_gql_res = ds.get_ethereum_oracle_spec_from_gql(ds_id=termination_ds_actv["id"])
    assert eth_term_gql_res["args"] == []
    assert eth_term_gql_res["method"][0] == "i"
    ds.assert_ethereum_oracle_term_spec_matches_gql_result(oracle_data=eth_term_gql_res)

    # Settle and terminate the market
    ds.eth_send_termination_value(True)
    wait_for_market_terminated(market.id)
    marketsTrading.wait_for_oracle_spec_deactivation(market.id)

    ds.eth_send_settlement_data(price=settle_price, terminate=True)
    wait_for_market_settled(market.id, timeout=15)
    marketsTrading.wait_for_oracle_spec_deactivation(market.id, including_settlement=True)

    termination_ds_inactv, settlement_ds_inactv = networkMod.get_data_sources(market.id)
    assert termination_ds_inactv["status"] == "STATUS_DEACTIVATED"
    assert settlement_ds_inactv["status"] == "STATUS_DEACTIVATED"

    # Query via REST
    # Data Source specification for termination
    term_eth_spec = ds.get_ethereum_oracle_spec(data_source_id=termination_ds_inactv["id"])
    ds.assert_ethereum_oracle_term_spec_matches(spec_json=term_eth_spec)
    assert term_eth_spec["args"] == []
    assert term_eth_spec["method"] == "isTerminated"

    # Data Source specification for settlement
    settl_eth_spec = ds.get_ethereum_oracle_spec(data_source_id=settlement_ds_inactv["id"])
    ds.assert_ethereum_oracle_settle_spec_matches(spec_json=settl_eth_spec)
    assert settl_eth_spec["args"] == []
    assert settl_eth_spec["method"] == "getPrice"

    # Query via gRPC
    # Get the data source specification using the market ID
    termination_ds_inactv_grpc, settlement_ds_inactv_grpc = networkMod.get_data_sources(market.id)
    assert termination_ds_inactv_grpc["status"] == "STATUS_DEACTIVATED"
    assert settlement_ds_inactv_grpc["status"] == "STATUS_DEACTIVATED"

    # Data Source specification for termination
    ds.assert_ethereum_oracle_term_spec_matches(spec_json=termination_ds_inactv_grpc["data"]["external"]["ethOracle"])
    assert termination_ds_inactv_grpc["data"]["external"]["ethOracle"]["args"] == []
    assert termination_ds_inactv_grpc["data"]["external"]["ethOracle"]["method"] == "isTerminated"

    # Data Source specification for settlement
    ds.assert_ethereum_oracle_settle_spec_matches(spec_json=settlement_ds_inactv_grpc["data"]["external"]["ethOracle"])
    assert settlement_ds_inactv_grpc["data"]["external"]["ethOracle"]["args"] == []
    assert settlement_ds_inactv_grpc["data"]["external"]["ethOracle"]["method"] == "getPrice"

    # Query via GraphQL
    # Data Source specification for settlement
    eth_settl_gql_res = ds.get_ethereum_oracle_spec_from_gql(ds_id=settlement_ds_actv["id"])
    assert eth_settl_gql_res["args"] == []
    assert eth_settl_gql_res["method"][0] == "g"
    ds.assert_ethereum_oracle_settle_spec_matches_gql_result(oracle_data=eth_settl_gql_res)

    # Data Source specification for termination
    eth_term_gql_res = ds.get_ethereum_oracle_spec_from_gql(ds_id=termination_ds_actv["id"])
    assert eth_term_gql_res["args"] == []
    assert eth_term_gql_res["method"][0] == "i"
    ds.assert_ethereum_oracle_term_spec_matches_gql_result(oracle_data=eth_term_gql_res)

    # AC 039 - test oracle data that was sent out to settle and terminate the market

    # Query via REST
    # Settlement Data that is sent out with the message and accepted by the given Data Source specification ID
    ds_settl_data = ds.get_oracle_data(data_source_id=settlement_ds_inactv["id"])
    assert len(ds_settl_data) == 1
    assert ds_settl_data[0].get("name") == "oracle.test.settlement" + randomstring
    assert ds_settl_data[0].get("value") == "23"

    # Termination Data that is sent out with the message and accepted by the given Data Source specification ID
    ds_term_data = ds.get_oracle_data(data_source_id=termination_ds_inactv["id"])
    assert len(ds_term_data) == 1
    assert ds_term_data[0].get("name") == "oracle.test.termination" + randomstring
    assert ds_term_data[0].get("value") == "true"

    # Query via gRPC
    # Settlement Data that is sent out with the message and accepted by the given Data Source specification ID
    settl_data_grpc = list_oracle_data(settlement_ds_inactv["id"])
    assert len(settl_data_grpc) == 1
    assert settl_data_grpc[0].external_data.data.data[0].name == "oracle.test.settlement" + randomstring
    assert settl_data_grpc[0].external_data.data.data[0].value == "23"

    # Termination Data that is sent out with the message and accepted by the given Data Source specification ID
    term_data_grpc = list_oracle_data(termination_ds_inactv["id"])
    assert len(term_data_grpc) == 1
    assert term_data_grpc[0].external_data.data.data[0].name == "oracle.test.termination" + randomstring
    assert term_data_grpc[0].external_data.data.data[0].value == "true"

    # Query via Graph QL
    oracle_data_result = ds.get_oracle_data_from_gql(ds_id=settlement_ds_inactv["id"])
    assert len(oracle_data_result["data"]) == 1
    assert oracle_data_result["data"][0]["name"] == "oracle.test.settlement" + randomstring
    assert oracle_data_result["data"][0]["value"] == "23"
    assert oracle_data_result["signers"] == None
    assert oracle_data_result["metaData"] == None


@pytest.mark.future
@pytest.mark.parametrize(
    "mismatch_type_error",
    [
        ("outputs", "failed to unpack contract call result"),
    ],
)
def test_ethereum_oracle_invalid_input_output_types(proposer, mismatch_type_error):
    """
    0082-ETHD-014
    Any mismatch between expected fields/field types and received fields/field types should emit an error event

    0082-ETHD-025
    Network wide contract error should be reported via oracle data events
    """
    mismatch_type = mismatch_type_error[0]
    mismatch_error = mismatch_type_error[1]

    # set up a perpetual market where we do not set an initial price
    data_sources = oracleMod.DataSource()
    data_sources.ethereum_term_spec()
    data_sources.ethereum_settle_spec()

    # find the echo ABI call
    found = False
    logging.info(f"settle abi: {data_sources.settle_abi}")
    for i, call in enumerate(data_sources.settle_abi):
        logging.info(f"call: {call}")
        if call.get("name") == "echo":
            # we're going to tell call in the ABI and in the normalisers that the type is a stirng
            # when it is actually a uint256! mismatch type can either be "inputs" or "outputs".
            data_sources.settle_abi[i][mismatch_type][0]["type"] = "string"
            data_sources.settle_abi[i][mismatch_type][0]["internalType"] = "string"
            found = True
    assert found, f"could not fine 'echo' call in contract ABI"

    # reset the data source with an ABI that mismatches the contract and propose the market
    call_value = Value(number_value=2) if mismatch_type == "outputs" else Value(string_value="hello")
    data_sources.ethereum_settle_spec(
        eth_call_method="echo",
        eth_call_args=[call_value],
    )
    market = governMod.Market(settings.context, proposer, data_sources=data_sources)
    market.propose(proposer)

    # scan for an error event
    _, settlement_ds = networkMod.get_data_sources(market.id)
    oracle_data_events = utils.scan_events(
        settings.busEventTypeDict.get("OracleData")["Name"],
        search_list=[data_sources.settle_key_name, settlement_ds["id"]],
        rows_reqd=1,
    )
    assert len(oracle_data_events) > 0
    assert mismatch_error in oracle_data_events[0]

    # check we can see it with the API too
    oracle_data = list_oracle_data(settlement_ds["id"])
    assert len(oracle_data) > 0
    assert (
        mismatch_error in oracle_data[0].external_data.data.error
    ), f"expected error {mismatch_error} in {oracle_data.data.external_data.error}"

    # data-source is broken, let check we can at least propose close it
    # market termination
    proposal = governMod.UpdateMarketStateProposal(market.id, update_type="Terminate", submit_price=True)
    proposal.propose(proposer, state="Enacted")
    wait_for_market_closed(market.id)


@pytest.mark.full
@pytest.mark.future
def test_ethereum_oracle_validate_frequency(proposer):
    """
    0082-ETHD-012
    Validations for min / max frequency of listening for events / read a smart contract
    """

    # market with a data-source that will send in some data every 5 seconds
    every = 5
    data_sources = oracleMod.DataSource()
    data_sources.ethereum_term_spec()
    data_sources.ethereum_settle_spec(eth_call_trigger_every=every)
    data_sources.eth_send_settlement_data(price=1000)
    market = governMod.Market(settings.context, proposer, data_sources=data_sources)
    market.propose(proposer)
    ordersMod.reset_market(settings.context, market.id)

    # lets check we've getting an oracle spec match being set up ~ every 5 seconds
    oracleMod.assert_datasource_frequency(market.id, every)

    data_sources.eth_send_termination_value(True)
    wait_for_market_settled(market.id)
    termination_ds, settlement_ds = networkMod.get_data_sources(market.id)
    assert termination_ds["status"] == "STATUS_DEACTIVATED"
    assert settlement_ds["status"] == "STATUS_DEACTIVATED"


@pytest.mark.future
@pytest.mark.network_infra
@pytest.mark.ethereum_oracles
def test_ethereum_oracles_operate_correctly_post_restart(proposer, asset, traders):
    """
    Oracle data sources should be stored in checkpoints and should be restored when restarting a network from checkpoints.
    Therefore enacted markets with termination or settlement ethereum data sources are able to terminate
    and settle correctly post restart. (0082-ETHD-040).
    """

    # Create a functioning market (normal trading) with respective data sources
    context = settings.context
    settle_price = 23
    randomstring = utils.stringRand(5)
    ds = oracleMod.DataSource()
    ds.ethereum_settle_spec(
        key_name="oracle.test.settlement" + randomstring,
        filter_value="6",
        eth_block_trigger_time_increment=1,
    )
    ds.ethereum_term_spec(
        key_name="oracle.test.termination" + randomstring,
        eth_call_trigger_every=2,
        eth_block_trigger_time_increment=1,
    )

    market = governMod.Market(
        context=context,
        proposer=proposer,
        data_sources=ds,
    )

    market.propose(proposer)
    ordersMod.reset_market(context, market.id)

    marketsTrading.wait_for_market_state(market.id, "STATE_ACTIVE")

    # Restart from checkpoint
    Network.restart_network_from_checkpoint()

    termination_ds, settlement_ds = networkMod.get_data_sources(market.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # Market is back in opening auction.
    marketsTrading.wait_for_market_state(market.id, "STATE_PENDING")

    market.liquidity_provider.submit_sla()
    ordersMod.reset_market(context, market.id)

    marketsTrading.wait_for_market_state(market.id, "STATE_ACTIVE")

    # Settle and terminate the market
    ds.eth_send_termination_value(True)
    wait_for_market_terminated(market.id)
    marketsTrading.wait_for_oracle_spec_deactivation(market.id)

    ds.eth_send_settlement_data(price=settle_price, terminate=True)
    wait_for_market_settled(market.id, timeout=15)
    marketsTrading.wait_for_oracle_spec_deactivation(market.id, including_settlement=True)

    termination_ds_inactv, settlement_ds_inactv = networkMod.get_data_sources(market.id)
    assert termination_ds_inactv["status"] == "STATUS_DEACTIVATED"
    assert settlement_ds_inactv["status"] == "STATUS_DEACTIVATED"

    marketsTrading.wait_for_market_state(market.id, "STATE_SETTLED")

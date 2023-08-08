import logging
import time

import pytest

import settings
import uuid

from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import (
    wait_for_market_terminated,
    wait_for_market_settled,
)
from modules.networkMod import networkMod
from modules.oraclesMod import oracleMod
from modules.oraclesMod.oracleMod import list_oracle_data
from modules.orderMod import ordersMod
from vega import data_source_pb2 as dspb
from google.protobuf.struct_pb2 import Value
from modules.utils import utils

api = apiMod.get_api()


@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.ethereum_oracles
def test_ethereum_oracle_settlement(proposer, asset):
    """
    Tests settling a market against an ethereum oracle call
    """

    oracle = oracleMod.EthereumOracle(
        term_wallet_id=proposer,
        settle_filter_value="5",
        term_filter_condition="Integer",
        term_block_trigger_time_increment=15,  # delay termination until contract block+term_block_trigger_increment
        settle_block_trigger_time_increment=25,
    )

    _market1 = governMod.Market(settings.context, proposer, oracle=oracle)
    _market1.propose(proposer)
    ordersMod.reset_market(settings.context, _market1.id)
    termination_ds, settlement_ds = networkMod.get_data_sources(_market1.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # terminate trading and recheck oracle status
    wait_for_market_terminated(_market1.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id)
    # settle and check status again

    settle_price = 30
    oracle.send_settlement_data(price=settle_price)

    wait_for_market_settled(_market1.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id, including_settlement=True)

    # Confirm datanode has expected oracle data events
    oracle_data = list_oracle_data(termination_ds["id"])
    assert len(oracle_data) == 1

    oracle_data = list_oracle_data(settlement_ds["id"])
    assert len(oracle_data) == 1
    data_settle_price = oracle_data[0].external_data.data.data[0].value
    assert data_settle_price == str(settle_price)


def assert_termination_spec_matches_oracle(spec_json: dict, oracle: oracleMod.EthereumOracle):
    assert spec_json["address"] == oracle.term_eth_call_address
    assert spec_json["abi"] == oracle.term_eth_call_abi
    assert spec_json["method"] == oracle.eth_call_method
    assert spec_json["trigger"]["timeTrigger"]["initial"] == str(oracle.eth_call_term_trigger_initial_timestamp)
    assert spec_json["trigger"]["timeTrigger"]["every"] == str(oracle.eth_call_trigger_every)
    assert spec_json["requiredConfirmations"] == str(oracle.term_eth_call_confirmations)
    assert spec_json["filters"][0]["conditions"][0]["value"] == str(oracle.term_filter_value)
    assert spec_json["normalisers"][0]["name"] == list(oracle.term_eth_call_normalisers.keys())[0]
    assert spec_json["normalisers"][0]["expression"] == list(oracle.term_eth_call_normalisers.values())[0]


def assert_settlement_spec_matches_oracle(spec_json: dict, oracle: oracleMod.EthereumOracle):
    assert spec_json["address"] == oracle.settle_eth_call_address
    assert spec_json["abi"] == oracle.settle_eth_call_abi
    assert spec_json["method"] == oracle.settle_eth_call_method
    assert spec_json["trigger"]["timeTrigger"]["initial"] == str(oracle.eth_call_settle_trigger_initial_timestamp)
    assert spec_json["trigger"]["timeTrigger"]["every"] == str(oracle.eth_call_trigger_every)
    assert spec_json["requiredConfirmations"] == str(oracle.settle_eth_call_confirmations)
    assert spec_json["filters"][0]["conditions"][0]["value"] == str(oracle.settle_filter_value)
    assert spec_json["normalisers"][0]["name"] == list(oracle.settle_eth_call_normalisers.keys())[0]
    assert spec_json["normalisers"][0]["expression"] == list(oracle.settle_eth_call_normalisers.values())[0]


@pytest.mark.full
@pytest.mark.ethereum_oracles
def test_ethererum_oracle_amendment(proposer, asset):
    """
    Tests amending a market with an ethereum oracle call as both the termination and
    settlement oracle to one with different parameters and a different contract as a source.
    Covers:
        0082-ETHD-005
        0082-ETHD-006
    """

    context = settings.context

    term_key_name = "oracle.test.termination_" + uuid.uuid4().hex.upper()[0:10]
    oracle = oracleMod.EthereumOracle(
        term_wallet_id=proposer,
        settle_filter_value="6",
        term_filter_condition="Integer",
        term_block_trigger_time_increment=0,
        eth_call_trigger_every=2,
        settle_block_trigger_time_increment=40,
        term_key_name=term_key_name,
        term_eth_call_normalisers={term_key_name: "false"},
    )

    market = governMod.Market(context=context, proposer=proposer, oracle=oracle)
    market.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, market.id)
    termination_ds, settlement_ds = networkMod.get_data_sources(market.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # check that the data source spec we fetch from datanode matches the oracle python object we made above
    assert_termination_spec_matches_oracle(termination_ds["data"]["external"]["ethOracle"], oracle)
    assert_settlement_spec_matches_oracle(settlement_ds["data"]["external"]["ethOracle"], oracle)

    # deploy a new contract and change a bunch of other stuff too
    new_oracle = oracleMod.EthereumOracle(
        term_wallet_id=proposer,
        settle_filter_value="5",
        term_filter_condition="Integer",
        term_block_trigger_time_increment=4,
        eth_call_trigger_every=1,
        settle_block_trigger_time_increment=5,
    )

    update_proposal = governMod.UpdateMarket(context=context, proposer=proposer, marketId=market.id, oracle=new_oracle)
    update_proposal.propose(proposer, state="Enacted")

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
    assert_termination_spec_matches_oracle(new_termination_ds["data"]["external"]["ethOracle"], new_oracle)
    assert_settlement_spec_matches_oracle(new_settlement_ds["data"]["external"]["ethOracle"], new_oracle)

    # terminate trading and recheck oracle status
    wait_for_market_terminated(market.id, timeout=20)
    marketsTrading.wait_for_oracle_spec_deactivation(market.id)

    # settle and check status again
    settle_price = 30
    new_oracle.send_settlement_data(price=settle_price)
    wait_for_market_settled(market.id)
    marketsTrading.wait_for_oracle_spec_deactivation(market.id, including_settlement=True)


@pytest.mark.full
@pytest.mark.ethereum_oracles
def test_ethererum_oracle_validation(proposer, asset):
    """
    Tests creating a market with ethereum oracles that are misconfigured in various
    ways, and checks that the market creation fails with the correct error message.
    Covers:
        0082-ETHD-011
        0082-ETHD-013
        0082-ETHD-014
        0082-ETHD-016
    """
    context = settings.context

    # test that we can't create a market with an invalid ethereum address
    oracle = oracleMod.EthereumOracle(term_wallet_id=proposer)
    oracle.settle_eth_call_address = "badcontractaddress"
    oracle.create_specs()
    market = governMod.Market(context=context, proposer=proposer, oracle=oracle)
    market.propose(proposer, state="Enacted", wallet_exception_expected=True)
    assert "not a valid ethereum address" in market.wallet_exception

    # test that we can't create a market with an invalid abi
    oracle = oracleMod.EthereumOracle(term_wallet_id=proposer)
    oracle.settle_eth_call_abi = "notanabi{"
    oracle.create_specs()
    market = governMod.Market(context=context, proposer=proposer, oracle=oracle)
    market.propose(proposer, state="Enacted", wallet_exception_expected=True)
    assert "not a valid ethereum abi definition" in market.wallet_exception

    # try specifying calling a method that doesn't exist
    oracle = oracleMod.EthereumOracle(term_wallet_id=proposer)
    oracle.settle_eth_call_method = "notamethod"
    oracle.create_specs()
    market = governMod.Market(context=context, proposer=proposer, oracle=oracle)
    market.propose(proposer, state="Enacted", wallet_exception_expected=True)
    assert "call arguments not valid" in market.wallet_exception

    # try calling method with wrong args
    oracle = oracleMod.EthereumOracle(term_wallet_id=proposer)
    oracle.settle_eth_call_args = [Value(string_value="badarg")]
    oracle.create_specs()
    market = governMod.Market(context=context, proposer=proposer, oracle=oracle)
    market.propose(proposer, state="Enacted", wallet_exception_expected=True)
    assert "call arguments not valid" in market.wallet_exception

    # try a trigger which will never fire
    oracle = oracleMod.EthereumOracle(term_wallet_id=proposer)
    oracle.eth_call_settle_trigger_initial_timestamp = None
    oracle.eth_call_trigger_every = None
    oracle.create_specs()
    market = governMod.Market(context=context, proposer=proposer, oracle=oracle)
    market.propose(proposer, state="Enacted", wallet_exception_expected=True)
    assert "(initial|every) (is required)" in market.wallet_exception


@pytest.mark.full
@pytest.mark.ethereum_oracles
def test_ethereum_oracle_confirmation_heights(proposer, asset):
    """
    0082-ETHD-046 Tests that confirmation heights on the termination and settlement spec are honoured
    """

    context = settings.context
    settle_price = 30

    # Termination and settle calls are set to trigger at the same time but with differing confirmation heights
    # that should ensure that settlement event occurs after the termination event
    oracle = oracleMod.EthereumOracle(
        term_wallet_id=proposer,
        settle_filter_value="5",
        term_filter_condition="Integer",
        term_block_trigger_time_increment=2,
        settle_block_trigger_time_increment=2,
        # Based on ethereum block time of 0.5s
        term_eth_call_confirmations=40,
        # Based on ethereum block time of 0.5s
        settle_eth_call_confirmations=50,
        initial_contract_price=settle_price,
    )

    _market1 = governMod.Market(context=context, proposer=proposer, oracle=oracle)
    _market1.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, _market1.id)
    termination_ds, settlement_ds = networkMod.get_data_sources(_market1.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # terminate trading and recheck oracle status
    wait_for_market_terminated(_market1.id, timeout=300)
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id)
    # settle and check status again

    wait_for_market_settled(_market1.id, timeout=60)
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id, including_settlement=True)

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

    # As both termination and settlement calls are set to fire at the same time we expect these to be equal
    assert term_eth_block_height == settle_eth_block_height
    assert term_eth_block_time == settle_eth_block_time


@pytest.mark.full
@pytest.mark.ethereum_oracles
def test_ethereum_oracles_enabled_setting_on_off(proposer, asset):
    """
    0082-ETHD-017 - New network parameter - ethereum.oracles.enabled.
    Setting this to 0 should NOT allow market creation and market updates with ethereum oracles.
    0082-ETHD-018 - New network parameter - ethereum.oracles.enabled. Setting this to 1 should allow market
    creation amd market updates with ethereum oracles.
    """
    context = settings.context
    governMod.param_change(context, "ethereum.oracles.enabled", "0")

    randomstring = utils.stringRand(5)
    oracle = oracleMod.EthereumOracle(
        term_wallet_id=proposer,
        term_filter_condition="Integer",
        settle_filter_value="79",
        settle_filter_condition="GtThanEqual",
        term_key_name="oracle.test.termination" + randomstring,
        settle_key_name="oracle.test.settlement" + randomstring,
        term_block_trigger_time_increment=90,
        settle_block_trigger_time_increment=120,
    )

    market = governMod.Market(
        context=context,
        proposer=proposer,
        assetId=asset,
        liqProv={"assetId": asset},
        oracle=oracle,
    )

    market.propose(proposer, state="Rejected", wallet_exception_expected=True)
    assert "ethereum oracles disabled" in market.wallet_exception

    # Now enable ethereum oracles functionality by setting the network parameter to 1
    governMod.param_change(context, "ethereum.oracles.enabled", "1")

    market.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, market.id)

    termination_ds, settlement_ds = networkMod.get_data_sources(market.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    updated_market = governMod.UpdateMarket(
        context,
        market.id,
        proposer,
        oracle=oracle,
    )

    governMod.param_change(context, "ethereum.oracles.enabled", "0")
    updated_market.propose(proposer, wallet_exception_expected=True)
    assert "ethereum oracles disabled" in updated_market.wallet_exception

    governMod.param_change(context, "ethereum.oracles.enabled", "1")
    updated_market.propose(proposer)

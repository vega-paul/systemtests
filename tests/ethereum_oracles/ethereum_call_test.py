import logging
import time

import pytest

import settings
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

api = apiMod.get_api()


@pytest.mark.full
@pytest.mark.ethereum_oracles
def test_ethereum_oracle_settlement(proposer, asset):
    """
    Tests settling a market against an ethereum oracle call
    """

    context = settings.context

    oracle = oracleMod.EthereumOracle(
        term_wallet_id=proposer,
        settle_filter_value="5",
        term_filter_condition="Integer",
        term_block_trigger_time_increment=20,  # delay termination until contract block+term_block_trigger_increment
        settle_block_trigger_time_increment=25,
    )

    _market1 = governMod.Market(context=context, proposer=proposer, oracle=oracle)
    _market1.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, _market1.id)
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

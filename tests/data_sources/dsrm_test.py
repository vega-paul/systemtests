import logging
import time

import pytest
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import (
    wait_for_market_terminated,
    wait_for_market_settled,
    wait_for_market_state,
)
from modules.networkMod import networkMod
from modules.oraclesMod import oracleMod
from modules.orderMod import ordersMod
from modules.utils import utils

"""
0046-DSRM-001: covered in any test that successfully creates a market with a signed oracle
0046-DSRM-014: covered in DSRC-001
0046-DSRM-008: covered in DSRC-006
"""

context = None


@pytest.fixture(scope="module")
def dsrm_asset(context):
    new_asset = astsMod.create_asset(context)
    return new_asset


@pytest.fixture(scope="module")
def dsrm_available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return networkMod.stakeholders(context, stakeholder_type, force_new=False)


@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
def test_invalid_oracle_fails_proposal(context, proposer, traders):
    """
    0046-DSRM-002
    0046-DSRM-003
    Propose a market with an invalid oracle and see that proposal is rejected
    """
    # set a timestamp in the past
    timestamp = str(int(time.time()) - 10)

    data_sources = oracleMod.DataSource()
    public_key = context["pubkeys"][traders[0]]
    data_sources.internal_term_spec(filter_value=timestamp)
    data_sources.external_settle_spec(public_key=public_key, filter_value="-40", filter_condition="LessThan")

    _market = governMod.Market(
        context,
        proposer=proposer,
        data_sources=data_sources,
    )
    # try to propose a market with above oracle and fail the attempt
    _market.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert "data source spec termination time before enactment" in _market.error_details


@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
def test_oracle_invalid_data(context, proposer, traders):
    """
    0046-DSRM-009
    0046-DSRM-010
    0046-DSRM-011 - duplicate of 0046-DSRM-009
    Send an invalid oracle message and see it is ignored on the market
    """

    data_sources = oracleMod.DataSource()
    public_key = context["pubkeys"][proposer]
    data_sources.external_term_spec(public_key=public_key, key_name="oracle.test.termination")
    data_sources.external_settle_spec(public_key=public_key, filter_value="130", filter_condition="GtThanEqual")

    _market = governMod.Market(context=context, proposer=proposer, data_sources=data_sources)
    _market.propose(proposer, state="Enacted")

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id)

    # check invalid termination message
    data_sources.send_message({data_sources.term_key_name: "invalid"}, error="error parsing boolean")

    wait_for_market_state(_market.id, "STATE_ACTIVE")

    # terminate the market with valid message
    data_sources.send_message({data_sources.term_key_name: "True"})
    wait_for_market_terminated(_market.id)

    # check invalid settlement message
    data_sources.send_message({data_sources.settle_key_name: "invalid"}, error="is not a valid integer")
    wait_for_market_state(_market.id, "STATE_TRADING_TERMINATED")


@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/8298")
def test_ignore_data_source_tx_not_required(
    context,
    proposer,
):
    """
    Ignore any data source tx that is not explicitly required, so this would include a tx:
    For a pubkey only used in data sources referenced by markets (or other things) that are no longer being managed by
    the core (i.e. once a marked is in Closed or Settled or Cancelled state according to the market framework) or
    before the enactment date of the market proposal (0046-DSRM-015)

    0045-DSRC-020
    After settlement data has been recieved and the market has settled, the settlement data source is no longer active
    (assuming it is not used anywhere else) and data from that source is no longer processed
    """

    data_sources = oracleMod.DataSource()
    public_key = context["pubkeys"][proposer]
    data_sources.external_term_spec(public_key=public_key, key_name="oracle.test.termination_market1")
    data_sources.external_settle_spec(public_key=public_key, filter_value="130", filter_condition="GtThanEqual")

    # propose, terminate and settle first market
    _market = governMod.Market(context=context, proposer=proposer, data_sources=data_sources, enactTimeOffset=18)

    _market.propose(proposer, state="Open")

    # attemp term/settle before passing vote - both should  be ignored
    data_sources.send_message({data_sources.term_key_name: "True"})
    data_sources.send_message({data_sources.settle_key_name: "130"})

    governMod.just_submit_vote(context, _market.id, proposer, "Yes")
    governMod.wait_for_proposal_state(prop_id=_market.id, state="STATE_PASSED", wait=10)

    # attempt term/settle before enactment - both should  be ignored
    data_sources.send_message({data_sources.term_key_name: "True"})
    data_sources.send_message({data_sources.settle_key_name: "130"})
    governMod.wait_for_proposal_state(prop_id=_market.id, state="STATE_ENACTED", wait=15)


@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
def test_oracles_can_be_signed_with_multiple_keys(context, dsrm_available_stakeholders, traders, proposer):
    """
    0046-DSRM-001: covered in any test that successfully creates a market with a signed oracle
    0046-DSRM-014: covered by 0046-DSRM-001
    0046-DSRM-016
    Reject any SubmitData tx that is a duplicate (i.e. contains exactly the same data payload and is for the same data
    source), even if it is signed by a different signer (assuming the source has multiple configured signers) or
    was submitted by a different Vega key.
    """
    trader_good_1 = traders[1]
    trader_good_2 = traders[2]
    trader_bad = traders[0]
    randomstring = utils.stringRand(5)

    oracle_signers = [trader_good_1, trader_good_2]
    settl_key_name = "oracle.test.settlement" + randomstring
    term_key_name = "oracle.test.termination" + randomstring

    data_sources = oracleMod.DataSource()
    data_sources.external_term_spec(
        public_key=[utils.trader_lookup(signer) for signer in oracle_signers], key_name=term_key_name
    )
    data_sources.external_settle_spec(
        public_key=[utils.trader_lookup(signer) for signer in oracle_signers],
        filter_value="0",
        filter_condition="GtThanEqual",
        key_name=settl_key_name,
    )

    # propose, terminate and settle first market
    _market1 = governMod.Market(
        context=context,
        proposer=proposer,
        data_sources=data_sources,
    )
    _market1.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, _market1.id)

    termination_oracle, settlement_oracle = networkMod.get_data_sources(_market1.id)
    assert termination_oracle["status"] == "STATUS_ACTIVE"
    assert settlement_oracle["status"] == "STATUS_ACTIVE"

    # attempt to terminate trading with an oracle message signed by a key never used in an oracle
    data_sources.send_message(
        pubkey=utils.trader_lookup(trader_bad), message={data_sources.term_key_name: "True"}, exception_expected=True
    )

    # terminate trading using one oracle key from the set and recheck oracle status
    data_sources.send_message(pubkey=utils.trader_lookup(trader_good_1), message={data_sources.term_key_name: "True"})
    wait_for_market_terminated(_market1.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id)

    # settle using another oracle key from the set and wait until oracle deactivates
    data_sources.send_message(pubkey=utils.trader_lookup(trader_good_2), message={data_sources.settle_key_name: "90"})
    wait_for_market_settled(_market1.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id, including_settlement=True)


@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
def test_oracle_messages_signed_with_wrong_key_are_rejected(context, proposer, traders):
    """
    0045-DSRC-013
    Party submitting an oracle transaction that gets rejected (e.g. because no data source is listening for transactions
    from such key) can receive an error message detailing reason for rejection.
    0046-DSRM-013
    Reject any data source tx that is not explicitly required, so this would include a tx:
    For a pubkey never used in a data source
    """

    data_sources = oracleMod.DataSource()
    public_key = context["pubkeys"][proposer]
    data_sources.external_term_spec(public_key=public_key)
    data_sources.external_settle_spec(public_key=public_key, filter_value="130", filter_condition="GtThanEqual")

    _market = governMod.Market(
        context,
        proposer=proposer,
        data_sources=data_sources,
    )
    _market.propose(proposer, state="Enacted")

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id)

    # submit termination for unknown key -  no data source is listening for transactions
    # try to terminate market and catch the error from wallet
    data_sources.send_message(
        pubkey=utils.trader_lookup(traders[1]),
        message={data_sources.term_key_name: "True"},
        error=[
            "no one listens to the public keys that signed this oracle data",
            "the network could not process the transaction: there are no subscribes to the oracle data",
        ],
    )
    # make sure market is still active
    wait_for_market_state(_market.id, "STATE_ACTIVE")


@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
def test_reject_duplicated_or_filtered_out_messages(context, proposer):
    """
    0046-DSRM-016
    Ignore any SubmitData tx that is a duplicate (i.e. contains exactly the same data payload and is for the same data
    source), even if it is signed by a different signer (assuming the source has multiple configured signers) or was
    submitted by a different Vega key.
    0046-DSRM-014
    Ignore any data source tx that is not explicitly required, so this would include a tx:
        - For a data source where a filter rejects the message based on its contents
    0047-DSRF-024
    Filtering should cause the transaction containing the data source definition to be rejected when using filters which
    are deemed out scope
    """
    data_sources = oracleMod.DataSource()
    public_key = context["pubkeys"][proposer]
    data_sources.external_term_spec(public_key=public_key)
    data_sources.external_settle_spec(public_key=public_key, filter_value="130", filter_condition="GtThanEqual")

    _market = governMod.Market(
        context=context,
        proposer=proposer,
        data_sources=data_sources,
    )
    _market.propose(proposer, state="Enacted")

    # Take market into continuous trading
    ordersMod.reset_market(context, _market.id)

    data_sources.send_message({data_sources.term_key_name: "True"})
    wait_for_market_terminated(_market.id)

    # Check and ensure that the termination data source is deactivated before submitting the duplicate message
    termination_oracle, settlement_oracle = networkMod.get_data_sources(_market.id)
    assert termination_oracle["status"] == "STATUS_DEACTIVATED"

    # duplicate message, same key. must be ignored, market remains terminated
    data_sources.send_message({data_sources.term_key_name: "True"}, exception_expected=True)
    marketsTrading.wait_for_market_terminated(_market.id)
    # filtered out settlement price. must be ignored, market remains terminated
    data_sources.send_message({data_sources.settle_key_name: "70"}, exception_expected=True)
    logging.info("Market remains terminated, as expected")
    wait_for_market_state(_market.id, "STATE_TRADING_TERMINATED")


@pytest.mark.coinbase
@pytest.mark.full
@pytest.mark.future
@pytest.mark.oracles
@pytest.mark.parametrize(
    "condition",
    ["GtThan", "LessThan", "LessThanEqual", "Equals"],
)
def test_open_data_source(context, proposer, condition):
    """
    Coinbase/open oracle group
    0046-DSRM-012
    0046-DSRM-007
    0046-DSRM-017
    0047-DSRF-0041
    Filtering group
    0047-DSRF-003
    0047-DSRF-014
    0047-DSRF-016
    0047-DSRF-018
    0047-DSRF-023
    """

    COINBASE_KEY = "0xfCEAdAFab14d46e20144F48824d0C09B1a03F2BC"
    offset = 40
    timestamp_termination = str(int(time.time() + offset))

    MESSAGE = {
        "timestamp": "1660832460",
        "messages": [
            "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000005788505200000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034254430000000000000000000000000000000000000000000000000000000000",
            "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000006f3c41e00000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034554480000000000000000000000000000000000000000000000000000000000",
            "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000001c697000000000000000000000000000000000000000000000000000000000000000067072696365730000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000358545a0000000000000000000000000000000000000000000000000000000000",
            "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062cedf1c00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000000f41780000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034441490000000000000000000000000000000000000000000000000000000000",
            "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c00000000000000000000000000000000000000000000000000000000000877f800000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000035245500000000000000000000000000000000000000000000000000000000000",
            "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000005572c0000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000035a52580000000000000000000000000000000000000000000000000000000000",
            "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062cf049c00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000005a7b20000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034241540000000000000000000000000000000000000000000000000000000000",
            "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000001a3ad70000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034b4e430000000000000000000000000000000000000000000000000000000000",
            "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000007c0bdc0000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000044c494e4b00000000000000000000000000000000000000000000000000000000",
            "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000388c518000000000000000000000000000000000000000000000000000000000000000670726963657300000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000004434f4d5000000000000000000000000000000000000000000000000000000000",
            "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000007bac28000000000000000000000000000000000000000000000000000000000000000670726963657300000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000003554e490000000000000000000000000000000000000000000000000000000000",
            "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000001e23a0000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034752540000000000000000000000000000000000000000000000000000000000",
            "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000035cd70000000000000000000000000000000000000000000000000000000000000000670726963657300000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000003534e580000000000000000000000000000000000000000000000000000000000",
        ],
        "signatures": [
            "0x77a4cf03c91662f718714c5baeea91aa1e1f53c767ad057a34844bc93e8d56a33d1060d743182927afdbcad83fb1179fdbf5efbfbacf901e2c06fc1decc02fb8000000000000000000000000000000000000000000000000000000000000001c",
            "0x286fdef55afae6a3bf74e380be7dc6d9e18dced4679d0ff22b38e7ca71a799cabe301a0ae7df6ccbe56a7657e84c037e2e8c3ec05a08c0a07cc8e1873fe88fc1000000000000000000000000000000000000000000000000000000000000001b",
            "0x911a7ac54e1decd7907aad4a2f030840760a34bd4634466c6b17bac7b5867d6ece0946f194b08be9f479d6aa6a2a0c17120ad5f605b88e45a2766ca8f30a7597000000000000000000000000000000000000000000000000000000000000001b",
            "0xad99f6564beb896c16f31145b5b3f176c7ac9ac1bba315d42ef252c460b7a0a9cd75d5e25e7d05d0616d4341a1f93c46168c487addf04414d7ab1d7b44ea4887000000000000000000000000000000000000000000000000000000000000001c",
            "0x4b9858bc1430ad00bbafef428854c18b66d1eeee66b331612e9516e019017dffe635774395a2ec600d02a216539a90cc63e0ace63a3f17ba0300461acd56f4aa000000000000000000000000000000000000000000000000000000000000001c",
            "0x721a7c5a1a6a2c98a43353f4914518aab1ea87037b36fb2f690c02cea93af88aa04032743b1542cf6989661139e87c82100369b32ef265cee92a0b23a493e8da000000000000000000000000000000000000000000000000000000000000001b",
            "0x882bc7b0c91e58ca72e5689789463fad2772de1cd4b58c3e3cde43c4a3519fb3dd4e15256dffa71504048afa784bd288570aa98a7a660c54ef147256b302281e000000000000000000000000000000000000000000000000000000000000001c",
            "0xf83fa6321f6535e4c37036f791d7154acdba98a6b57d911339af90e03bfef3104ea49fb5cb20050b6ee4d1c60a2c362a11c8538728b1b311d2316ceef822ea8b000000000000000000000000000000000000000000000000000000000000001b",
            "0x894fc98bf0623bd6520df18b15cfa3e1e10569138f3b4cd516a2a53fc1185f3bdbfcff1ce1b746042e575195eb7556fb155b7b03a2ea72745fd2463d9c3e1b97000000000000000000000000000000000000000000000000000000000000001b",
            "0x22208b890dc371a4d54ba9a3a4dbff0c56f86f025bfeddf6e8ca06ce8926bc3959c751a4e54f2a325960eda48cd0149038e13d104dc294b04e605a2ad48d1bd1000000000000000000000000000000000000000000000000000000000000001c",
            "0xb716ebaf5733a272c7c7a48ab4d99caac0d691631c4b2b7c7017667e881ec7fbc467a4f5c0ca9cf85efd04a2203849c79d63555f217e7dc336db109971fd4f4d000000000000000000000000000000000000000000000000000000000000001c",
            "0xed228d05e0bed656f481143a39f469d1a3f9f1673c51065f69b99201c22f8905ec4e90b5a344589d8037c7f1ae822eee741f5dbeabfdb7aa135d36c0f32bc4e8000000000000000000000000000000000000000000000000000000000000001c",
            "0x854a3b0277e9f2f1fbc2ed57caff803bc91014d28e261d97262a723e8e608ae96ff868a38f1250185f6101c97c205b0dfabc32c8882fc71e99f4b1495eaf1866000000000000000000000000000000000000000000000000000000000000001c",
        ],
        "prices": {
            "BTC": "23496.82",
            "ETH": "1866.22",
            "XTZ": "1.862",
            "DAI": "0.9998",
            "REP": "8.88",
            "ZRX": "0.349996",
            "BAT": "0.37061",
            "KNC": "1.7189999999999999",
            "LINK": "8.1295",
            "COMP": "59.295",
            "UNI": "8.105",
            "GRT": "0.12345",
            "SNX": "3.526",
        },
    }
    # decoded message in event bus: {"id":"595-5","block":"42F88AA7F66C0FD8F21A2500957B1F6ECF0452A303C62BDB5B6F8FB299165725","type":"BUS_EVENT_TYPE_ORACLE_DATA","oracleData":{"pubKeys":["0xfCEAdAFab14d46e20144F48824d0C09B1a03F2BC"],"data":[{"name":"prices.KNC.value","value":"1718999"},{"name":"prices.KNC.timestamp","value":"1660832460"},{"name":"prices.LINK.timestamp","value":"1660832460"},{"name":"prices.COMP.value","value":"59295000"},{"name":"prices.SNX.value","value":"3526000"},{"name":"prices.XTZ.value","value":"1862000"},{"name":"prices.XTZ.timestamp","value":"1660832460"},{"name":"prices.ZRX.timestamp","value":"1660832460"},{"name":"prices.BAT.value","value":"370610"},{"name":"prices.SNX.timestamp","value":"1660832460"},{"name":"prices.BAT.timestamp","value":"1657734300"},{"name":"prices.COMP.timestamp","value":"1660832460"},{"name":"prices.GRT.value","value":"123450"},{"name":"prices.BTC.value","value":"23496820000"},{"name":"prices.BTC.timestamp","value":"1660832460"},{"name":"prices.ETH.value","value":"1866220000"},{"name":"prices.ETH.timestamp","value":"1660832460"},{"name":"prices.DAI.value","value":"999800"},{"name":"prices.DAI.timestamp","value":"1657724700"},{"name":"prices.REP.value","value":"8880000"},{"name":"prices.REP.timestamp","value":"1660832460"},{"name":"prices.ZRX.value","value":"349996"},{"name":"prices.LINK.value","value":"8129500"},{"name":"prices.UNI.value","value":"8105000"},{"name":"prices.UNI.timestamp","value":"1660832460"},{"name":"prices.GRT.timestamp","value":"1660832460"}]},"version":1,"chainId":"test-chain-rI52hf","txHash":"C17FE9BC04C2427F1D806DA24FE57A69A786285FC46FFE1ED6463C5E9CD072FE"}

    sttl_spec_filters = [
        ("prices.BTC.value", "Integer", "GtThan", "100"),
        # ("prices.BTC.timestamp", "Timestamp", condition, value),
    ]

    # open data source types are determined by submitting an ethereum address filter

    data_sources = oracleMod.DataSource()
    public_key = context["pubkeys"][proposer]
    data_sources.external_term_spec(
        public_key=public_key, filter_condition=condition, filter_value=timestamp_termination
    )
    data_sources.external_settle_spec(
        public_key=public_key,
        filter_value="130",
        filter_condition="GtThanEqual",
        open_oracle_keys=[COINBASE_KEY],
        settlement_filters=sttl_spec_filters,
        settlement_number_decimal_places=3,
    )

    _market = governMod.Market(
        context,
        proposer=proposer,
        data_sources=data_sources,
    )
    if condition in ["LessThan", "LessThanEqual"]:
        _market.propose(proposer, state="Rejected", proposal_exception_expected=True)
        assert (
            _market.error_details
            == "data source spec time value is used with 'less than' or 'less than equal' condition"
        )
    else:
        _market.propose(proposer)

        # Take market into continuous trading
        ordersMod.reset_market(context, _market.id)

        # if the termination timestamp is reached before market leaves opening auction then it wont terminate
        assert int(timestamp_termination) > time.time(), f"Test pre-requisite, must not reach the termination timestamp"

        wait_for_market_terminated(_market.id, timeout=offset)

        data_sources.send_message(source="ORACLE_SOURCE_OPEN_ORACLE", message=MESSAGE)

        logging.info(f"ORACLE SPEC TERMINATION:{data_sources.term_spec}")
        logging.info(f"ORACLE SPEC SETTLEMENT:{data_sources.settle_spec}")
        wait_for_market_settled(_market.id)

import logging
import time

import pytest
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import wait_for_market_terminated, wait_for_market_settled, get_market, \
    wait_for_market_state
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.utils import utils

"""
0046-DSRM-001 - covered in any test that succesfully creates a market with a signed oracle
0046-DSRM-004 - covered in DSRC-005
0046-DSRM-005 - covered in DSRC-004
0046-DSRM-008 - covered in DSRC-006
0046-DSRM-014 - covered in DSRC-001
"""

context = None


@pytest.fixture(scope='module')
def dsrm_asset(context):
    new_asset = astsMod.create_asset(context)
    return new_asset


@pytest.fixture(scope='module')
def dsrm_available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return networkMod.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture(scope='module')
def dsrm_proposer(context,
                  dsrm_available_stakeholders,
                  dsrm_asset,
                  ):
    prop = dsrm_available_stakeholders[0][0]
    # Need to pass asset, but we need the "ID", and asset fixture has pubkey.
    a = list(context.keys())[list(context.values()).index(dsrm_asset)]
    networkMod.top_up_stakeholders_if_needed(stakeholders=[prop], asset=a)
    return prop


@pytest.fixture(scope='module')
def liq_prov(dsrm_asset):
    return marketsTrading.default_liq_profile(dsrm_asset)


@pytest.fixture(scope='function')
def dsrm_traders(context):
    return marketsTrading.traders(context, count=3, deposit=True, trader_type='traders', new_trader_set=True)


@pytest.mark.full
@pytest.mark.oracles
def test_invalid_oracle_fails_proposal(context,
                                       dsrm_proposer,
                                       liq_prov,
                                       dsrm_traders,
                                       dsrm_asset):
    """
    0046-DSRM-002
    0046-DSRM-003
    Propose a market with an invalid oracle and see that proposal is rejected
    """
    proposer = dsrm_proposer
    traders = dsrm_traders[:2]
    wrong_pubkey_for_proposal = traders[1]  # pick a trader that is NOT a proposer
    oracle = governMod.Oracle(context=context,
                              public_key=wrong_pubkey_for_proposal,
                              settlement_key_name="oracle.test.settlement",
                              settlement_condition="GtThanEqual",
                              settlement_value="130",
                              termination_key_name="oracle.test.termination",
                              termination_value="True"
                              )

    _market = governMod.Market(context, proposer=wrong_pubkey_for_proposal, assetId=dsrm_asset, liqProv=liq_prov,
                               oracle=oracle)

    try:
        _market.propose(wrong_pubkey_for_proposal, state="Enacted")
    except:
        proposals = governMod.get_proposals()
        wrong_party_id = context["pubkeys"][wrong_pubkey_for_proposal]
        # make sure the proposal has never been created
        assert wrong_party_id not in [each["proposal"]["partyId"] for each in proposals["data"]]


def test_dsrm_006():
    """how to configure different filtering options without nesting?"""
    # todo: figure out if this is testable atm


def test_dsrm_7_and_12():
    """
    DSRM-7
    DSRM-12
    Barney's COINBASE work here
    """
    # todo: figure out if this is testable atm


@pytest.mark.full
@pytest.mark.oracles
def test_oracle_invalid_data(context,
                             dsrm_proposer,
                             liq_prov,
                             dsrm_traders,
                             dsrm_asset):
    """
    0046-DSRM-009
    0046-DSRM-010
    0046-DSRM-011 - duplicate of 0046-DSRM-009
    Send an invalid oracle message and see it is ignored on the market
    """
    proposer = dsrm_proposer
    traders = dsrm_traders[:2]
    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement",
                              settlement_condition="GtThanEqual",
                              settlement_value="130",
                              termination_key_name="oracle.test.termination",
                              termination_value="True"
                              )

    _market = governMod.Market(context, proposer=proposer, assetId=dsrm_asset, liqProv=liq_prov, oracle=oracle)
    _market.propose(proposer, state="Enacted")

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # check invalid termination message
    try:
        oracle.send_message({oracle.termination_key_name: "invalid"})
        wait_for_market_terminated(_market.id)
    except:
        wait_for_market_state(_market.id, "STATE_ACTIVE")

    # terminate the market with valid message
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)

    # check invalid settlement message
    try:
        oracle.send_message({oracle.settlement_key_name: "invalid"})
        wait_for_market_settled(_market.id)
    except:
        wait_for_market_state(_market.id, "STATE_TRADING_TERMINATED")


@pytest.mark.full
@pytest.mark.oracles
def test_oracle_from_settled_market(context,
                                    dsrm_proposer,
                                    liq_prov,
                                    dsrm_traders,
                                    dsrm_asset):
    """
    0046-DSRM-015
    Fail to reuse the oracle from an already settled market to settle another market
    0016-PFUT-014
    After settlement data has been recieved and the market has settled, the settlement data source is no longer active
    (assuming it is not used anywhere else) and data from that source is no longer processed
    """
    proposer = dsrm_proposer
    oracle1 = governMod.Oracle(context=context,
                               public_key=proposer,
                               settlement_key_name="oracle.test.settlement",
                               settlement_condition="GtThanEqual",
                               settlement_value="130",
                               termination_key_name="oracle.test.termination",
                               termination_value="True"
                               )
    # propose, terminate and settle first market
    _market = governMod.Market(context, proposer=proposer, assetId=dsrm_asset, liqProv=liq_prov, oracle=oracle1)
    _market.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, _market.id, keep_orders=True)
    oracle1.send_message({oracle1.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)

    oracle1.send_message({oracle1.settlement_key_name: "130"})
    wait_for_market_settled(_market.id)

    # create a second stakeholder to change oracle pubkey
    stakeholder2 = networkMod.stakeholders(context, force_new=True)
    proposer2 = stakeholder2[0][0]
    a = list(context.keys())[list(context.values()).index(dsrm_asset)]
    networkMod.top_up_stakeholders_if_needed(stakeholders=[proposer2], asset=a)

    oracle2 = governMod.Oracle(context=context,
                               public_key=proposer2,
                               settlement_key_name="oracle.test.settlement",
                               settlement_condition="GtThanEqual",
                               settlement_value="130",
                               termination_key_name="oracle.test.termination",
                               termination_value="True"
                               )
    # propose second market
    _market = governMod.Market(context, proposer=proposer2, assetId=dsrm_asset, liqProv=liq_prov, oracle=oracle2)
    _market.propose(proposer2, state="Enacted")
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # attempt to terminate second market with the first oracle
    oracle1.send_message({oracle1.termination_key_name: "True"})

    time.sleep(10)  # Wait 10 seconds to check second market was unaffected
    assert get_market(_market.id)["state"] == "STATE_ACTIVE"

    oracle2.send_message({oracle2.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)

    # attempt to settle second market with the first oracle
    oracle1.send_message({oracle1.settlement_key_name: "130"})
    # Wait 10 seconds to check second market was unaffected
    with pytest.raises(AssertionError):
        wait_for_market_settled(_market.id)
    assert get_market(_market.id)["state"] == "STATE_TRADING_TERMINATED"

    # settle market with proper oracle
    oracle2.send_message({oracle2.settlement_key_name: "130"})
    wait_for_market_settled(_market.id)


@pytest.mark.full
@pytest.mark.oracles
def test_oracles_can_be_signed_with_multiple_keys(context,
                                                  dsrm_available_stakeholders,
                                                  dsrm_proposer,
                                                  liq_prov,
                                                  dsrm_asset,
                                                  dsrm_traders):
    """
    0046-DSRM-016
    Reject any SubmitData tx that is a duplicate (i.e. contains exactly the same data payload and is for the same data
    source), even if it is signed by a different signer (assuming the source has multiple configured signers) or
    was submitted by a different Vega key.
    """
    proposer = dsrm_proposer
    trader_good_1 = dsrm_traders[1]
    trader_good_2 = dsrm_traders[2]
    trader_bad_key = dsrm_traders[0]
    randomstring = utils.stringRand(5)
    trader_good_pubkey1 = context['pubkeys'][trader_good_1]
    trader_good_pubkey2 = context['pubkeys'][trader_good_2]

    oracle_signers = [trader_good_1, trader_good_2]
    pubkey_set = [trader_good_pubkey1, trader_good_pubkey2]

    oracle = governMod.Oracle(context=context,
                              public_key=oracle_signers,
                              settlement_key_name="oracle.test.settlement" + randomstring,
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + randomstring,
                              termination_value="True"
                              )

    _market1 = governMod.Market(context, proposer=proposer, assetId=dsrm_asset, liqProv=liq_prov, oracle=oracle)
    _market1.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, _market1.id, keep_orders=True)
    termination_oracle, settlement_oracle = networkMod.get_oracles_by_pubkey_set(pubkey_set)
    assert termination_oracle["status"] == "STATUS_ACTIVE"
    assert settlement_oracle["status"] == "STATUS_ACTIVE"

    # attempt to terminate trading with an oracle message signed by a key never used in an oracle
    oracle.send_message(({oracle.termination_key_name: "True"}), trader_bad_key)
    with pytest.raises(AssertionError):
        wait_for_market_terminated(_market1.id)

    # terminate trading using one oracle key form the set and recheck oracle status
    oracle.send_message(({oracle.termination_key_name: "True"}), trader_good_1)
    wait_for_market_terminated(_market1.id)

    termination_oracle, settlement_oracle = networkMod.get_oracles_by_pubkey_set(pubkey_set)

    assert termination_oracle["status"] == "STATUS_ACTIVE"
    assert settlement_oracle["status"] == "STATUS_ACTIVE"

    # settle using another oracle key from the set and wait until oracle deactivates
    oracle.send_message({oracle.settlement_key_name: "90"}, trader_good_2)
    wait_for_market_settled(_market1.id)

    marketsTrading.wait_for_oracle_spec_deactivation(pubkey_set)


def get_termination_and_settlement_specs(market_id):
    market_params = get_market(market_id)
    future_params = market_params['tradableInstrument']['instrument']['future']
    settlement_spec = future_params['oracleSpecForSettlementPrice']
    termination_spec = future_params['oracleSpecForTradingTermination']
    # logging.info(f'\nMARKET PARAMS active:\n{market_params}')
    # logging.info(f'\ntermination status:\n{termination_spec["status"]}')
    # logging.info(f'\ntermination id:\n{termination_spec["id"]}')
    # logging.info(f'\nsettlement status:\n{settlement_spec["status"]}')
    # logging.info(f'\nsettlement id:\n{settlement_spec["id"]}')
    return termination_spec, settlement_spec


@pytest.mark.skip("https://github.com/vegaprotocol/vega/issues/5697")
def test_oracle_status_change_via_market_details(context,
                                                 dsrm_proposer,
                                                 liq_prov,
                                                 dsrm_traders,
                                                 dsrm_asset):
    """
    Oracle spec id and status are updated in market details API response
    """
    proposer = dsrm_proposer
    oracle1 = governMod.Oracle(context=context,
                               public_key=proposer,
                               settlement_key_name="oracle.test.settlement",
                               settlement_condition="GtThanEqual",
                               settlement_value="130",
                               termination_key_name="oracle.test.termination",
                               termination_value="True"
                               )
    # propose, terminate and settle first market
    _market = governMod.Market(context, proposer=proposer, assetId=dsrm_asset, liqProv=liq_prov, oracle=oracle1)
    _market.propose(proposer, state="Enacted")
    termination_spec, settlement_spec = get_termination_and_settlement_specs(_market.id)
    assert termination_spec["status"] == 'STATUS_ACTIVE'
    assert settlement_spec["status"] == 'STATUS_ACTIVE'

    oracle1.send_message({oracle1.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)
    termination_spec, settlement_spec = get_termination_and_settlement_specs(_market.id)
    assert termination_spec["status"] == 'STATUS_ACTIVE'
    assert settlement_spec["status"] == 'STATUS_ACTIVE'

    oracle1.send_message({oracle1.settlement_key_name: "130"})
    wait_for_market_settled(_market.id)

    termination_spec, settlement_spec = get_termination_and_settlement_specs(_market.id)
    assert termination_spec["status"] == 'STATUS_DEACTIVATED'
    assert settlement_spec["status"] == 'STATUS_DEACTIVATED'


@pytest.mark.full
@pytest.mark.oracles
def test_oracle_messages_signed_with_wrong_key_are_rejected(context,
                                                            dsrm_proposer,
                                                            liq_prov,
                                                            dsrm_traders,
                                                            dsrm_asset):
    """
    0045-DSRC-013
    Party submitting an oracle transaction that gets rejected (e.g. because no data source is listening for transactions
    from such key) can receive an error message detailing reason for rejection.
    0046-DSRM-013
    Reject any data source tx that is not explicitly required, so this would include a tx:
    For a pubkey never used in a data source
    """
    proposer = dsrm_proposer
    traders = dsrm_traders[:2]
    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement",
                              settlement_condition="GtThanEqual",
                              settlement_value="130",
                              termination_key_name="oracle.test.termination",
                              termination_value="True"
                              )

    _market = governMod.Market(context, proposer=proposer, assetId=dsrm_asset, liqProv=liq_prov, oracle=oracle)
    _market.propose(proposer, state="Enacted")

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id, keep_orders=True)
    # update oracle with wrong pubkey
    oracle.public_key = context['pubkeys'][traders[1]]
    # try to terminate market and catch the error from wallet
    oracle_response = oracle.send_message({oracle.termination_key_name: "True"})
    assert '{"error":"wallet does not exist"}' in oracle_response
    # make sure market is still active
    wait_for_market_state(_market.id, 'STATE_ACTIVE')


@pytest.mark.full
@pytest.mark.oracles
def test_reject_duplicated_or_filtered_out_messages(context,
                                                    dsrm_proposer,
                                                    liq_prov,
                                                    dsrm_asset):
    """
    0046-DSRM-016
    Ignore any SubmitData tx that is a duplicate (i.e. contains exactly the same data payload and is for the same data
    source), even if it is signed by a different signer (assuming the source has multiple configured signers) or was
    submitted by a different Vega key.
    0046-DSRM-014
    Ignore any data source tx that is not explicitly required, so this would include a tx:
        - For a data source where a filter rejects the message based on its contents
    """
    proposer = dsrm_proposer
    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement",
                              settlement_condition="GtThanEqual",
                              settlement_value="130",
                              termination_key_name="oracle.test.termination",
                              termination_value="True"
                              )

    _market = governMod.Market(context, proposer=proposer, assetId=dsrm_asset, liqProv=liq_prov, oracle=oracle)
    _market.propose(proposer, state="Enacted")

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)

    # duplicate message, same key. must be ignored, market remains terminated
    oracle.send_message({oracle.termination_key_name: "True"})

    # filtered out settlement price. must be ignored, market remains terminated
    oracle.send_message({oracle.settlement_key_name: "70"})
    with pytest.raises(AssertionError):
        wait_for_market_state(_market.id, 'STATE_SETTLED')
    logging.info("Market remains terminated, as expected")
    wait_for_market_state(_market.id, 'STATE_TRADING_TERMINATED')


@pytest.mark.coinbase
@pytest.mark.full
@pytest.mark.oracles
@pytest.mark.parametrize('condition, value', [
    ("GtThan", "1660832450"),
    ("LessThan", "1660832470"),
    ("LessThanEqual", "1660832460"),
    ("Equals", "1660832460")
])
def test_open_oracle(context,
                         dsrm_proposer,
                         liq_prov,
                         dsrm_asset,
                         condition,
                         value):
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
    """
    proposer = dsrm_proposer

    COINBASE_KEY = "0xfCEAdAFab14d46e20144F48824d0C09B1a03F2BC"
    context['pubkeys']['coinbase'] = COINBASE_KEY

    timestamp_termination = str(int(time.time() + 60))

    MESSAGE = {"timestamp": "1660832460",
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
                   "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000035cd70000000000000000000000000000000000000000000000000000000000000000670726963657300000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000003534e580000000000000000000000000000000000000000000000000000000000"],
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
                   "0x854a3b0277e9f2f1fbc2ed57caff803bc91014d28e261d97262a723e8e608ae96ff868a38f1250185f6101c97c205b0dfabc32c8882fc71e99f4b1495eaf1866000000000000000000000000000000000000000000000000000000000000001c"],
               "prices": {"BTC": "23496.82", "ETH": "1866.22", "XTZ": "1.862", "DAI": "0.9998", "REP": "8.88",
                          "ZRX": "0.349996", "BAT": "0.37061", "KNC": "1.7189999999999999", "LINK": "8.1295",
                          "COMP": "59.295", "UNI": "8.105", "GRT": "0.12345", "SNX": "3.526"}}
    # decoded message in event bus: {"id":"595-5","block":"42F88AA7F66C0FD8F21A2500957B1F6ECF0452A303C62BDB5B6F8FB299165725","type":"BUS_EVENT_TYPE_ORACLE_DATA","oracleData":{"pubKeys":["0xfCEAdAFab14d46e20144F48824d0C09B1a03F2BC"],"data":[{"name":"prices.KNC.value","value":"1718999"},{"name":"prices.KNC.timestamp","value":"1660832460"},{"name":"prices.LINK.timestamp","value":"1660832460"},{"name":"prices.COMP.value","value":"59295000"},{"name":"prices.SNX.value","value":"3526000"},{"name":"prices.XTZ.value","value":"1862000"},{"name":"prices.XTZ.timestamp","value":"1660832460"},{"name":"prices.ZRX.timestamp","value":"1660832460"},{"name":"prices.BAT.value","value":"370610"},{"name":"prices.SNX.timestamp","value":"1660832460"},{"name":"prices.BAT.timestamp","value":"1657734300"},{"name":"prices.COMP.timestamp","value":"1660832460"},{"name":"prices.GRT.value","value":"123450"},{"name":"prices.BTC.value","value":"23496820000"},{"name":"prices.BTC.timestamp","value":"1660832460"},{"name":"prices.ETH.value","value":"1866220000"},{"name":"prices.ETH.timestamp","value":"1660832460"},{"name":"prices.DAI.value","value":"999800"},{"name":"prices.DAI.timestamp","value":"1657724700"},{"name":"prices.REP.value","value":"8880000"},{"name":"prices.REP.timestamp","value":"1660832460"},{"name":"prices.ZRX.value","value":"349996"},{"name":"prices.LINK.value","value":"8129500"},{"name":"prices.UNI.value","value":"8105000"},{"name":"prices.UNI.timestamp","value":"1660832460"},{"name":"prices.GRT.timestamp","value":"1660832460"}]},"version":1,"chainId":"test-chain-rI52hf","txHash":"C17FE9BC04C2427F1D806DA24FE57A69A786285FC46FFE1ED6463C5E9CD072FE"}

    sttl_spec_filters = [
        ("prices.BTC.value", "Integer", "GtThan", "100"),
        ("prices.BTC.timestamp", "Timestamp", condition, value)
                         ]
    oracle = governMod.OpenOracle(context,
                                  public_key=['coinbase', proposer],
                                  termination_value=timestamp_termination,
                                  settlement_filters=sttl_spec_filters
                                  )

    _market = governMod.Market(context, proposer=proposer, assetId=dsrm_asset, liqProv=liq_prov, oracle=oracle)
    _market.propose(proposer, state="Enacted")

    # Take market into continuous trading
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_state(_market.id, "STATE_TRADING_TERMINATED", timeout=50)

    oracle.send_message(pubkey=proposer, message=MESSAGE)
    logging.info(f'ORACLE SPEC TERMINATION:{oracle.termination_spec}')
    logging.info(f'ORACLE SPEC SETTLEMENT:{oracle.settlement_spec}')
    wait_for_market_settled(_market.id)

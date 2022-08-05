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
    return marketsTrading.traders(context, count=2, deposit=True, trader_type='traders')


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
    #todo: figure out if this is testable atm


def test_dsrm_7_and_12():
    """
    DSRM-7
    DSRM-12
    Barney's COINBASE work here
    """
    #todo: figure out if this is testable atm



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


def test_dsrm_13():
    """How do we send a tx with a pubkey never used if the pubkey is required to create the oracle object?"""
    #todo: figure out if this is testable atm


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
    wait_for_market_state(_market.id, expected_state="STATE_PENDING")


    # attempt to terminate second market with the first oracle
    oracle1.send_message({oracle1.termination_key_name: "True"})

    time.sleep(10)  # Wait 10 seconds to check second market was unaffected
    assert get_market(_market.id)["state"] == "STATE_PENDING"

    oracle2.send_message({oracle2.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)

    # attempt to settle second market with the first oracle
    oracle1.send_message({oracle1.settlement_key_name: "130"})
    time.sleep(10)  # Wait 10 seconds to check second market was unaffected
    assert get_market(_market.id)["state"] == "STATE_TRADING_TERMINATED"

    o = oracle2.send_message({oracle2.settlement_key_name: "130"})
    logging.info(f'\noracle response\n{o}')
    wait_for_market_settled(_market.id)


@pytest.mark.full
@pytest.mark.oracles
def test_oracle_status_change(context,
                                    dsrm_proposer,
                                    liq_prov,
                                    dsrm_traders,
                                    dsrm_asset):
    """
    Retrieve oracle spec id and status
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

    market_params = get_market(_market.id)
    future_params = market_params['tradableInstrument']['instrument']['future']
    settlement_spec = future_params['oracleSpecForSettlementPrice']
    termination_spec = future_params['oracleSpecForTradingTermination']
    logging.info(f'\nMARKET PARAMS active:\n{market_params}')
    logging.info(f'\ntermination status:\n{termination_spec["status"]}')
    logging.info(f'\ntermination id:\n{termination_spec["id"]}')
    logging.info(f'\nsettlement status:\n{settlement_spec["status"]}')
    logging.info(f'\nsettlement id:\n{settlement_spec["id"]}')

    oracle1.send_message({oracle1.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)

    market_params = get_market(_market.id)
    future_params = market_params['tradableInstrument']['instrument']['future']
    settlement_spec = future_params['oracleSpecForSettlementPrice']
    termination_spec = future_params['oracleSpecForTradingTermination']
    logging.info(f'\nMARKET PARAMS terminated:\n{market_params}')
    logging.info(f'\ntermination status:\n{termination_spec["status"]}')
    logging.info(f'\ntermination id:\n{termination_spec["id"]}')
    logging.info(f'\nsettlement status:\n{settlement_spec["status"]}')
    logging.info(f'\nsettlement id:\n{settlement_spec["id"]}')

    oracle1.send_message({oracle1.settlement_key_name: "130"})
    wait_for_market_settled(_market.id)

    market_params = get_market(_market.id)
    future_params = market_params['tradableInstrument']['instrument']['future']
    settlement_spec = future_params['oracleSpecForSettlementPrice']
    termination_spec = future_params['oracleSpecForTradingTermination']
    logging.info(f'\nMARKET PARAMS settled:\n{market_params}')
    logging.info(f'\ntermination status: {termination_spec["status"]}')
    logging.info(f'\ntermination id: {termination_spec["id"]}')
    logging.info(f'\nsettlement status: {settlement_spec["status"]}')
    logging.info(f'\nsettlement id: {settlement_spec["id"]}')

    logging.info(f'RESEND SETTL:\n{oracle1.send_message({oracle1.settlement_key_name: "130"})}')


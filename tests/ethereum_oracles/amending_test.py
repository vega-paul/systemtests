import pytest
import settings
import time
from collections import namedtuple

from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.marketTrad.marketsTrading import wait_for_market_terminated, wait_for_market_settled
from modules.oraclesMod import oracleMod
from modules.orderMod import ordersMod
from modules.utils import utils
from vega import data_source_pb2 as dspb


@pytest.mark.full
@pytest.mark.future
@pytest.mark.ethereum_oracles
def test_ethereum_oracle_amending_datasources_to_pre_existing(proposer):
    """
    Ensure existing oracle data sources are deactivated when market data sources
    are amended to use data sources from a different market.
    Covers:
        0082-ETHD-005
    """
    context = settings.context

    # make a pair of markets with their own data sources
    ds1, market1, spec1_ids = ds_setup(context, proposer, 1)
    ds2, market2, spec2_ids = ds_setup(context, proposer, 1)

    # both sets of specs should start out active
    assert_specs_with_ids_are(spec1_ids + spec2_ids, dspb.DataSourceSpec.STATUS_ACTIVE)

    # update market1 to use market2's data sources
    governMod.UpdateMarket(
        context=context,
        proposer=proposer,
        marketId=market1.id,
        data_sources=ds2,
    ).propose(proposer, state="Enacted")

    oracleMod.wait_for_oracle_spec_state(
        spec_id=spec1_ids.termination, expected_state=dspb.DataSourceSpec.STATUS_DEACTIVATED
    )
    oracleMod.wait_for_oracle_spec_state(
        spec_id=spec1_ids.settlement, expected_state=dspb.DataSourceSpec.STATUS_DEACTIVATED
    )

    # market 1 original data sources should now be deactivated
    assert_specs_with_ids_are(spec1_ids, dspb.DataSourceSpec.STATUS_DEACTIVATED)

    # and market1 should have the same spec ids as market2
    assert ds_ids(market1) == ds_ids(market2)


@pytest.mark.full
@pytest.mark.future
@pytest.mark.ethereum_oracles
def test_ethereum_oracle_amending_datasources_type(proposer):
    """
    Ensure existing oracle data sources are deactivated when market data sources
    are amended to use data sources of a different type.
    Covers:
        0082-ETHD-006
    """
    context = settings.context

    # make a pair of markets with their own data sources
    ds, market, initial_spec_ids = ds_setup(context, proposer, 1)
    # specs should start out active
    assert_specs_with_ids_are(initial_spec_ids, dspb.DataSourceSpec.STATUS_ACTIVE)

    # modify source to have a signed external oracle for termination
    ds.external_term_spec(public_key=utils.trader_lookup(proposer))

    # update market to use new data sources
    governMod.UpdateMarket(
        context=context,
        proposer=proposer,
        marketId=market.id,
        data_sources=ds,
    ).propose(proposer, state="Enacted")

    # After the market update , first make sure the market is still active
    marketsTrading.wait_for_market_state(market_id=market.id, expected_state="STATE_ACTIVE", wait_timeout=True)

    # market should have the same spec id for settlement, but new id for termination
    new_spec_ids = ds_ids(market)
    assert new_spec_ids.settlement == initial_spec_ids.settlement
    assert new_spec_ids.termination != initial_spec_ids.termination

    # termination spec should be deactivated, but settlment still active
    ds_status(initial_spec_ids.termination) == dspb.DataSourceSpec.STATUS_DEACTIVATED
    ds_status(initial_spec_ids.settlement) == dspb.DataSourceSpec.STATUS_ACTIVE
    ds_status(new_spec_ids.termination) == dspb.DataSourceSpec.STATUS_ACTIVE

    # terminate the market via our signed (non eth) oracle
    ds.send_termination_value("True")
    wait_for_market_terminated(market.id)

    # termination spec should be deactivated, but settlement still active..
    ds_status(initial_spec_ids.settlement) == dspb.DataSourceSpec.STATUS_ACTIVE
    ds_status(new_spec_ids.termination) == dspb.DataSourceSpec.STATUS_DEACTIVATED

    # settle with our original eth oracle
    ds.eth_send_settlement_data(price=30)
    wait_for_market_settled(market.id)

    # finally settlement spec should be deactivated
    ds_status(initial_spec_ids.settlement) == dspb.DataSourceSpec.STATUS_ACTIVE


###################################################################################################
# A few helper methods to keep the tests tidy.
###################################################################################################


def ds_setup(context, proposer, eth_block_trigger_time_increment=0):
    ds = oracleMod.DataSource.default_eth(eth_block_trigger_time_increment=eth_block_trigger_time_increment)
    market = governMod.Market(context=context, proposer=proposer, data_sources=ds)
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)
    return ds, market, ds_ids(market)


IdPair = namedtuple("IdPair", ["termination", "settlement"])


def ds_ids(market):
    tds, sds = networkMod.get_data_sources(market.id)
    assert tds["status"] == "STATUS_ACTIVE"
    assert sds["status"] == "STATUS_ACTIVE"
    return IdPair(tds["id"], sds["id"])


def ds_status(id):
    resp = marketsTrading.get_oracle_spec(id)
    return resp.oracle_spec.external_data_source_spec.spec.status


def assert_specs_with_ids_are(ids, status):
    assert all(ds_status(id) == status for id in ids)

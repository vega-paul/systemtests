import json
import pytest
import requests
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson

from modules.marketTrad import marketsTrading
from modules.smartContractsMod import contractMod
from modules.walletMod import walletsMod
from modules.govMod import governMod
from modules import *
from settings import *
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from modules.utils import utils
from managers import layer
from decorators import *
from modules.govMod.governMod import Market, NetworkParam, Genesis

prep_data = layer.Prep_data()
network_params = Genesis()


@pytest.fixture(scope="module", autouse=True)
def setup_market_proposals(context):
    """
    When calculating the participation rate of an auction,
    the participation rate of the votes takes in to account
    the total supply of the governance asset
    0028-GOVE-018
    """
    prep_data.traders(context, 1, trader_type='no_tokens')
    vote_token = governMod.token_threshold(type='asset')
    stake_holder_profiles = [
        ('threshold_proposer', 1, vote_token)]
    prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context['threshold_proposer_traders'] = [x[0] for x in context['threshold_proposer']]
    return


@pytest.mark.full
@pytest.mark.markets
def test_missing_commitment(context):
    """
    New market proposals must contain a Liquidity Commitment (0028-GOVE-011)
    """
    proposer = context['threshold_proposer_traders'][0]
    _liqProv = marketsTrading.GetLiqProfile()
    _liqProv["commitment"] = 0
    market = Market(context, liqProv=_liqProv, proposer=proposer)
    wallet_response = market.propose(proposer)
    assert 'proposal_submission.terms.change.new_market.liquidity_commitment.commitment_amount":["must be positive"]' in wallet_response


@pytest.mark.markets
@pytest.mark.full
def test_NoInstrumentName(
        context
):
    """
    Fails to create a proposal for a market where
    instrument name is not specified.
    """
    proposer = context['threshold_proposer_traders'][0]
    market = Market(context, proposer, ins_name='', rmod_tau=0.324334, rmodp_mu=2, rmodp_sgm=2)
    prop_id = market.propose(proposer)
    assert 'proposal_submission.terms.change.new_market.changes.instrument.name":["is required"' in prop_id


@pytest.mark.markets
@pytest.mark.full
def test_NoInstrumentCode(
        context
):
    """
    Fails to create a proposal for a market where
    instrument name is not specified.
    """
    proposer = context['threshold_proposer_traders'][0]
    market = Market(context, proposer = proposer, ins_code='')
    prop_id = market.propose(proposer, state="Declined")
    assert 'proposal_submission.terms.change.new_market.changes.instrument.code":["is required"' in prop_id



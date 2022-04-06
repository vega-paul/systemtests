import pytest

from modules.assetsMod import astsMod
from modules.utils import utils
from modules.marketTrad import marketsTrading
from modules.govMod import governMod
from managers import layer
from modules.govMod.governMod import Market, Asset, Genesis
from modules.orderMod import ordersMod
from settings import busEventTypeDict

prep_data = layer.Prep_data()
network_params = Genesis()
context = None


@pytest.fixture(scope="module", autouse=True)
def setup_market_proposals(context):
    """
    When calculating the participation rate of an auction,
    the participation rate of the votes takes in to account
    the total supply of the governance asset
    0028-GOVE-018
    """
    prep_data.stakeholders(context, ('valid_proposer', 1, governMod.token_threshold(type='asset')))
    asset = Asset(context, decimals=18)
    context["asset_precision_18"] = asset.propose(context['valid_proposer'][0][0])[0]
    prep_data.traders(context, 2, deposit=True, asset_to_deposit='asset_precision_18')
    prep_data.stakeholders(context, ('valid_proposer', 1, governMod.token_threshold(type='asset')), asset_to_deposit="asset_precision_18", force_new=True )
    context['valid_proposer_traders'] = [x[0] for x in context['valid_proposer']]
    return


@pytest.mark.full
@pytest.mark.markets
@pytest.mark.skip(reason='https://github.com/vegaprotocol/vega/issues/5168')
def test_missing_commitment(context):
    """
    New market proposals must contain a Liquidity Commitment (0028-GOVE-011)
    """
    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer=proposer)
    market.liqProv['commitment'] = 0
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
    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer, ins_name='', rmod_tau=0.324334, rmodp_mu=2, rmodp_sgm=2)
    prop_id = market.propose(proposer)
    assert 'proposal_submission.terms.change.new_market.changes.instrument.name' in prop_id


@pytest.mark.markets
@pytest.mark.full
def test_NoInstrumentCode(
        context
):
    """
    Ensure proposal declines if no instrument code submitted
    """
    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer = proposer, ins_code='')
    prop_id = market.propose(proposer, state="Declined")
    assert 'proposal_submission.terms.change.new_market.changes.instrument.code' in prop_id


def test_mkt_defaults(
        context
):
    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer)
    market.propose(proposer)


@pytest.mark.full
@pytest.mark.markets
def test_mkt_asset_diff_precision(
        context
):
    """
     As a user, I can propose a market with a different precision than its settlement asset
    This proposal is valid if the precision is NOT greater than the settlement asset (0070-MKTD-001)
    This proposal is NOT valid if the precision is greater than the settlement asset (0070-MKTD-002)
    """

    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer,  dec=19, assetId=context['asset_precision_18'])
    assert "market cannot have more decimal places than assets" in market.propose(proposer, state='Rejected')[2]

    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer, dec=5, assetId=context['asset_precision_18'])
    market.propose(proposer)


@pytest.mark.markets
def test_mkt_ord_events_precision(context):
    """
    As a user all orders placed (either directly or through LP)
    are shown in events with prices in market precision (0070-MKTD-003)
    """
    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer, dec=3, pos_dec=3, assetId=context['asset_precision_18'])
    marketId = market.propose(proposer)[0]
    ordersMod.reset_market(context, marketId, asset_to_use='asset_precision_18')
    tr1 = context['traders'][0]
    tr2 = context['traders'][1]
    order_profile_dict = [{"market": marketId, 'size':1, 'price':1, 'side':'Buy', 'trader':tr1, 'tforce':'GTC'},
                          {"market": marketId, 'size':1, 'price':1, 'side':'Sell', 'trader':tr2, 'tforce':'GTC'},
                          {"market": marketId, 'size':1.1, 'price':1.00001, 'side':'Buy', 'trader':tr1, 'tforce':'GTC'},
                          {"market": marketId, 'size': 1.1, 'price': 1.00001, 'side': 'Sell', 'trader': tr2, 'tforce': 'GTC'},
                          {"market": marketId, 'size':0.1, 'price':0.00001, 'side':'Buy', 'trader':tr1, 'tforce':'GTC'},
                          {"market": marketId, 'size': 0.1, 'price': 0.00001, 'side': 'Sell', 'trader': tr1,'tforce': 'GTC'},
                          {"market": marketId, 'size':1.1239, 'price':1.1239, 'side':'Buy', 'trader':tr1, 'tforce':'GTC'},
                          {"market": marketId, 'size': 1.1239, 'price': 1.1239, 'side': 'Sell', 'trader': tr2,'tforce': 'GTC'}]
    prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    orders = utils.scan_events(busEventTypeDict.get("Order")["Name"],
            marketId=marketId,
            OnlyFirstOrder=False)
    for o in orders:
        print(o)


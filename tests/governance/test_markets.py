<<<<<<< HEAD
import json

=======
>>>>>>> develop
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


<<<<<<< HEAD
=======
def test_mkt_defaults(
        context
):
    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer)
    market.propose(proposer)


>>>>>>> develop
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
<<<<<<< HEAD
    market = Market(context, proposer, dec=5, pos_dec=5, assetId=context['asset_precision_18'])
=======
    market = Market(context, proposer, dec=3, pos_dec=3, assetId=context['asset_precision_18'])
>>>>>>> develop
    marketId = market.propose(proposer)[0]
    ordersMod.reset_market(context, marketId, asset_to_use='asset_precision_18')
    tr1 = context['traders'][0]
    tr2 = context['traders'][1]
<<<<<<< HEAD
    size_array = [100000, 100000, 110000, 110000, 10000, 10000, 112390, 112390]
    prec_size_array = []
    for size in size_array:
        prec_size_array.append(marketsTrading.apply_position_precision(market=marketId, size=size))
=======
>>>>>>> develop
    order_profile_dict = [{"market": marketId, 'size':1, 'price':1, 'side':'Buy', 'trader':tr1, 'tforce':'GTC'},
                          {"market": marketId, 'size':1, 'price':1, 'side':'Sell', 'trader':tr2, 'tforce':'GTC'},
                          {"market": marketId, 'size':1.1, 'price':1.00001, 'side':'Buy', 'trader':tr1, 'tforce':'GTC'},
                          {"market": marketId, 'size': 1.1, 'price': 1.00001, 'side': 'Sell', 'trader': tr2, 'tforce': 'GTC'},
                          {"market": marketId, 'size':0.1, 'price':0.00001, 'side':'Buy', 'trader':tr1, 'tforce':'GTC'},
                          {"market": marketId, 'size': 0.1, 'price': 0.00001, 'side': 'Sell', 'trader': tr1,'tforce': 'GTC'},
                          {"market": marketId, 'size':1.1239, 'price':1.1239, 'side':'Buy', 'trader':tr1, 'tforce':'GTC'},
                          {"market": marketId, 'size': 1.1239, 'price': 1.1239, 'side': 'Sell', 'trader': tr2,'tforce': 'GTC'}]
<<<<<<< HEAD
    worker_logs = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    event_orders = utils.scan_events(busEventTypeDict.get("Order")["Name"],marketId=marketId, OnlyFirstOrder=False)
    # check precision on all orders returned at various states
    order_sizes = {}
    for idx, worker in enumerate(worker_logs):
        order_id = worker[1]
        order_sizes[order_id] = size_array[idx]

    for event in event_orders:
        event_order = json.loads(event)
        event_order_id = event_order['order']['id']
        try:
            check_size = order_sizes[event_order_id]
        except KeyError:
            continue
        else:
            event_order_size = event_order['order']['size']
            assert int(event_order_size) == check_size



@pytest.mark.full
@pytest.mark.markets
def test_user_precision_prices(context):
    """
    As a user I should see the market data prices using market precision. (0070-MKTD-005)
    """
    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer, dec=5, pos_dec=5, assetId=context['asset_precision_18'])
    marketId = market.propose(proposer)[0]
    ordersMod.reset_market(context, marketId, asset_to_use='asset_precision_18')
    tr1 = context['traders'][0]
    tr2 = context['traders'][1]

    price = 960
    size = 10
    order_profile_dict = [{"market": marketId,  'price':price, 'side':'Buy', 'size': size, 'trader':tr1, 'tforce':'GTC'},
                          {"market": marketId, 'price':price, 'side':'Sell','size': size,  'trader':tr2, 'tforce':'GTC'}]

    limit_results = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    order_data = ordersMod.Get_Order_ByRef(limit_results[1][0])
    market_trades = marketsTrading.GetTradesForMarket(marketId=marketId, expected=True)
    test_trade = next((t for t in market_trades if t['sellOrder'] == order_data['id']), None)
    assert test_trade is not None, f"Couldnt find trade using sell order id {order_data['id']}"
    assert test_trade['price'] == str(marketsTrading.apply_market_precision(market=marketId, price=price))
    assert test_trade['size'] == str(marketsTrading.apply_position_precision(market=marketId, size=size))
    md = marketsTrading.GetMarketData(marketId=marketId)
    assert md['markPrice'] == str(marketsTrading.apply_market_precision(market=marketId, price=price))
    assert md['bestBidPrice'] == str(marketsTrading.apply_market_precision(market=marketId, price=900))
    assert md['bestBidVolume'] == str(marketsTrading.apply_position_precision(market=marketId, size=5))
    assert md['bestOfferPrice'] == str(marketsTrading.apply_market_precision(market=marketId, price=1200))
    assert md['bestOfferVolume'] == str(marketsTrading.apply_position_precision(market=marketId, size=5))
    assert md['bestStaticBidPrice'] == str(marketsTrading.apply_market_precision(market=marketId, price=900))
    assert md['bestStaticBidVolume'] == str(marketsTrading.apply_position_precision(market=marketId, size=5))
    assert md['bestStaticOfferPrice'] == str(marketsTrading.apply_market_precision(market=marketId, price=1200))
    assert md['bestStaticOfferVolume'] == str(marketsTrading.apply_position_precision(market=marketId, size=5))
    assert md['midPrice'] and md['staticMidPrice'] == str(marketsTrading.apply_market_precision(market=marketId, price=1050))
    assert md['openInterest'] == str(marketsTrading.apply_position_precision(market=marketId, size=15))
    assert md['targetStake'] == str(astsMod.add_asset_precision(asset=context['asset_precision_18'], amount = 3980.88))
    assert md['suppliedStake'] == str(astsMod.add_asset_precision(asset=context['asset_precision_18'], amount = 3905))
    assert md['marketValueProxy'] == str(astsMod.add_asset_precision(asset=context['asset_precision_18'], amount = 3905))
    assert md['liquidityProviderFeeShare']['averageEntryValuation'] == str(astsMod.add_asset_precision(asset=context['asset_precision_18'], amount = 3905))


@pytest.mark.full
@pytest.mark.markets
def test_user_offsets_precision(context):
    """
    As a user, offsets specified in pegged orders and LP shapes represent the smallest value according to the market precision (0070-MKTD-007)
    """
    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer, dec=6, pos_dec=6, assetId=context['asset_precision_18'])
    marketId = market.propose(proposer)[0]
    ordersMod.reset_market(context, marketId, asset_to_use='asset_precision_18')
    tr1 = context['traders'][0]
    md = marketsTrading.GetMarketData(marketId=marketId)
    lp_orders = marketsTrading.GetLiqProvOrders(context, partyId=proposer, marketId=marketId)['liquidityProvisions']
    # assert buy and sell shape offsets using market precision
    assert lp_orders[0]['sells'][0]['liquidityOrder']['offset'] == str(marketsTrading.apply_market_precision(marketId, price=market.liqProv['shape'][0][2]))
    assert lp_orders[0]['buys'][0]['liquidityOrder']['offset'] == str(marketsTrading.apply_market_precision(marketId, price=market.liqProv['bshape'][0][2]))

    peggedOffset = 1000.123456
    order_profile_dict = [{"market": marketId,  'pegOffset':peggedOffset, 'pegRef':'bestBidPrice', 'side':'Buy', 'trader':tr1, 'tforce':'GTC','confirm_status':'Parked'}]
    pegged_results = prep_data.submit_to_pool(context, ordersMod.pegged_order_submit, order_profile_dict)
    pegged_order = ordersMod.GetOrdersByParty(context['pubkeys'][tr1], expected=True)
    # asset pegged order offsets using market precision
    assert pegged_order['orders'][0]['peggedOrder']['offset'] == str(marketsTrading.apply_market_precision(marketId, price=peggedOffset))



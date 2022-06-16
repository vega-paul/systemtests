import json
import logging
import time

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


# num = 974858347
# num2 = 977142641
# minValidPrice = marketsTrading.remove_market_precision(market=None, precision_amount=num, override_market_precision=6)
# maxValidPrice = marketsTrading.remove_market_precision(market=None, precision_amount=num2, override_market_precision=6)
# print(minValidPrice, maxValidPrice)


@pytest.fixture(scope="module", autouse=True)
def setup_market_proposals(context):
    """
    When calculating the participation rate of an auction,
    the participation rate of the votes takes in to account
    the total supply of the governance asset
    0028-GOVE-018
    """
    prep_data.stakeholders(context, ('valid_proposer', 1, governMod.token_threshold(type='asset')))
    asset = Asset(context, decimals=12)
    context["asset_precision_12"] = asset.propose(context['valid_proposer'][0][0])[0]
    prep_data.traders(context, 2, deposit=True, asset_to_deposit='asset_precision_12', trader_type='market_traders')
    prep_data.stakeholders(context, ('valid_proposer', 1, governMod.token_threshold(type='asset')), asset_to_deposit="asset_precision_12", force_new=True,  )
    context['valid_proposer_traders'] = [x[0] for x in context['valid_proposer']]
    return


@pytest.mark.full
@pytest.mark.markets
def test_missing_commitment(context):
    """
    New market proposals must contain a Liquidity Commitment (0028-GOVE-011)
    """
    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer=proposer)
    market.submission.terms.new_market.liquidity_commitment.commitment_amount = '0'
    wallet_response = market.propose(proposer)
    assert "{\'proposal_submission.terms.change.new_market.liquidity_commitment.commitment_amount\': [\'must be positive\']}" in str(wallet_response)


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
    market = Market(context, proposer,  dec=19, assetId=context['asset_precision_12'])
    assert "market cannot have more decimal places than assets" in market.propose(proposer, state='Rejected')[2]

    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer, dec=5, assetId=context['asset_precision_12'])
    market.propose(proposer)


@pytest.mark.markets
def test_mkt_ord_events_precision(context):
    """
    As a user all orders placed (either directly or through LP)
    are shown in events with prices in market precision (0070-MKTD-003)
    """
    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer, dec=5, pos_dec=5, assetId=context['asset_precision_12'])
    marketId = market.propose(proposer)[0]
    ordersMod.reset_market(context, marketId, asset_to_use='asset_precision_12',  traders = context['market_traders'])
    tr1 = context['market_traders'][0]
    tr2 = context['market_traders'][1]
    size_array = [100000, 100000, 110000, 110000, 10000, 10000, 112390, 112390]
    prec_size_array = []
    for size in size_array:
        prec_size_array.append(marketsTrading.apply_position_precision(market=marketId, size=size))
    order_profile_dict = [{"market": marketId, 'size':1, 'price':1, 'side':'Buy', 'trader':tr1, 'tforce':'GTC'},
                          {"market": marketId, 'size':1, 'price':1, 'side':'Sell', 'trader':tr2, 'tforce':'GTC'},
                          {"market": marketId, 'size':1.1, 'price':1.00001, 'side':'Buy', 'trader':tr1, 'tforce':'GTC'},
                          {"market": marketId, 'size': 1.1, 'price': 1.00001, 'side': 'Sell', 'trader': tr2, 'tforce': 'GTC'},
                          {"market": marketId, 'size':0.1, 'price':0.00001, 'side':'Buy', 'trader':tr1, 'tforce':'GTC'},
                          {"market": marketId, 'size': 0.1, 'price': 0.00001, 'side': 'Sell', 'trader': tr1,'tforce': 'GTC'},
                          {"market": marketId, 'size':1.1239, 'price':1.1239, 'side':'Buy', 'trader':tr1, 'tforce':'GTC'},
                          {"market": marketId, 'size': 1.1239, 'price': 1.1239, 'side': 'Sell', 'trader': tr2,'tforce': 'GTC'}]
    worker_logs = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    event_orders = utils.scan_events(busEventTypeDict.get("Order")["Name"],marketId=marketId, OnlyFirstOrder=False)
    # check precision on all orders returned at various states
    order_sizes = {}
    for idx, worker in enumerate(worker_logs):
        order_id = worker[1]
        order_sizes[order_id] = size_array[idx]

    found = 0
    for event in event_orders:
        event_order = json.loads(event)
        event_order_id = event_order['order']['id']
        try:
            check_size = order_sizes[event_order_id]
        except KeyError:
            continue
        else:
            found += 1
            event_order_size = event_order['order']['size']
            assert int(event_order_size) == check_size
    if found < len(order_sizes):
        raise AssertionError("Couldnt confirm all order sizes in test - that is unexpected")


@pytest.mark.full
@pytest.mark.markets
def test_user_precision_prices(context):
    """
    As a user I should see the market data prices using market precision. (0070-MKTD-005)
    """
    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer, dec=5, pos_dec=5, assetId=context['asset_precision_12'])
    marketId = market.propose(proposer)[0]
    ordersMod.reset_market(context, marketId, asset_to_use='asset_precision_12', traders = context['market_traders'])
    tr1 = context['market_traders'][0]
    tr2 = context['market_traders'][1]

    price = 976
    size = 10
    order_profile_dict = [{"market": marketId,  'price':price, 'side':'Buy', 'size': size, 'trader':tr1, 'tforce':'GTC'},
                          {"market": marketId, 'price':price, 'side':'Sell','size': size,  'trader':tr2, 'tforce':'GTC'}]

    limit_results = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    order_data = ordersMod.Get_Order_ByRef(limit_results[1][0])

    pubkey_1 = context['pubkeys'][tr1]
    pubkey_2 = context['pubkeys'][tr2]
    evtBusTypeList = [busEventTypeDict.get("Trade")["Name"]]
    events = utils.scan_events(evts=evtBusTypeList,
                               tmout=time.time() + 10,
                               marketId=marketId,
                               search_list=[pubkey_1, pubkey_2],
                               )

    assert events is not None, f"Couldnt find trade using market {marketId} pubkey {pubkey_1} or {pubkey_2}"
    trade = json.loads(events[0])['trade']
    assert trade['price'] == str(marketsTrading.apply_market_precision(market=marketId, price=price))
    assert trade['size'] == str(marketsTrading.apply_position_precision(market=marketId, size=size))

    # wait for certianty that market data has been updated before checking all prices/sizes
    assert marketsTrading.wait_for_market_data_update(marketId, 'markPrice', str(marketsTrading.apply_market_precision(market=marketId, price=price)))
    md = marketsTrading.get_market_data(marketId=marketId)
    assert md['bestBidPrice'] == str(marketsTrading.apply_market_precision(market=marketId, price=900))
    assert md['bestBidVolume'] == str(marketsTrading.apply_position_precision(market=marketId, size=5))
    assert md['bestOfferPrice'] == str(marketsTrading.apply_market_precision(market=marketId, price=1200))
    assert md['bestOfferVolume'] == str(marketsTrading.apply_position_precision(market=marketId, size=5))
    assert md['bestStaticBidPrice'] == str(marketsTrading.apply_market_precision(market=marketId, price=900))
    assert md['bestStaticBidVolume'] == str(marketsTrading.apply_position_precision(market=marketId, size=5))
    assert md['bestStaticOfferPrice'] == str(marketsTrading.apply_market_precision(market=marketId, price=1200))
    assert md['bestStaticOfferVolume'] == str(marketsTrading.apply_position_precision(market=marketId, size=5))
    assert md['midPrice'] and md['staticMidPrice'] == str(marketsTrading.apply_market_precision(market=marketId, price=1050))
    assert marketsTrading.wait_for_market_data_update(marketId,'openInterest', str(marketsTrading.apply_position_precision(market=marketId, size=15)))
    assert md['targetStake'] == str(astsMod.scale_to_asset_decimal_places(asset=context['asset_precision_12'], amount = 4047.228))
    assert md['suppliedStake'] == str(astsMod.scale_to_asset_decimal_places(asset=context['asset_precision_12'], amount = 3905000))
    assert md['marketValueProxy'] == str(astsMod.scale_to_asset_decimal_places(asset=context['asset_precision_12'], amount = 3905000))
    assert md['liquidityProviderFeeShare'][0]['averageEntryValuation'] == str(astsMod.scale_to_asset_decimal_places(asset=context['asset_precision_12'], amount = 3905000))


@pytest.mark.full
@pytest.mark.markets
def test_user_offsets_precision(context):
    """
    As a user, offsets specified in pegged orders and LP shapes represent the smallest value according to the market precision (0070-MKTD-007)
    """
    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer, dec=6, pos_dec=6, assetId=context['asset_precision_12'])
    marketId = market.propose(proposer)[0]
    ordersMod.reset_market(context, marketId, asset_to_use='asset_precision_12', traders = context['market_traders'])
    tr1 = context['market_traders'][0]
    md = marketsTrading.get_market_data(marketId=marketId)
    lp_orders = marketsTrading.GetLiqProvOrders(context, partyId=proposer, marketId=marketId)['liquidityProvisions']
    # assert buy and sell shape offsets using market precision
    assert lp_orders[0]['sells'][0]['liquidityOrder']['offset'] == str(marketsTrading.apply_market_precision(marketId, price=market.liqProv['shape'][0][2]))
    assert lp_orders[0]['buys'][0]['liquidityOrder']['offset'] == str(marketsTrading.apply_market_precision(marketId, price=market.liqProv['bshape'][0][2]))

    peggedOffset = 1000.123456
    order_profile_dict = [{"market": marketId,  'pegOffset':peggedOffset, 'pegRef':'bestBidPrice', 'side':'Buy', 'trader':tr1, 'tforce':'GTC','confirm_status':'Parked'}]
    pegged_results = prep_data.submit_to_pool(context, ordersMod.pegged_order_submit, order_profile_dict)
    pegged_orders = ordersMod.GetOrdersByParty(context['pubkeys'][tr1], expected=True)
    # asset pegged order offsets using market precision
    for pg in pegged_orders['orders']:
        if pg['id'] == pegged_results[0][1]:
            assert pg['peggedOrder']['offset'] == str(marketsTrading.apply_market_precision(marketId, price=peggedOffset))


@pytest.mark.full
@pytest.mark.markets
def test_price_bounds_precision(context):
    """
    Price bounds are calculated in asset precision, but enforced rounded to the closest value in market precision in range (0070-MKTD-006)
    """
    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer,
                    dec=6,
                    pos_dec=6,
                    assetId=context['asset_precision_12'],
                    horizon=[5],
                    auctExt=[10],
                    probability=['0.95'])

    marketId = market.propose(proposer)[0]
    ordersMod.reset_market(context, marketId, asset_to_use='asset_precision_12', traders = context['market_traders'])
    assert marketsTrading.market_check(marketId=marketId) is None
    tr1 = context['market_traders'][0]
    tr2 = context['market_traders'][1]
    md = marketsTrading.get_market_data(marketId=marketId)
    logging.info(f"0)price mon bounds {md}")
    assert 'priceMonitoringBounds' in md, f"Market has no 'priceMonitoringBounds' data?"
    bounds = md['priceMonitoringBounds'][0]
    minValidPrice = bounds['minValidPrice']
    assert marketsTrading.market_check(marketId=marketId) is None

    # lets trade exactly at minValidPrice - we should NOT fall into price mon auction
    order_profile_dict = [{"market": marketId,  'price':minValidPrice, 'side':'Buy', 'size': 1, 'trader':tr1, 'tforce':'GTC', 'already_scaled':True},
                          {"market": marketId, 'price':minValidPrice, 'side':'Sell','size': 1,  'trader':tr2, 'tforce':'GTC', 'already_scaled':True}]
    limit_results = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict, already_scaled=True)
    found_filled = 0
    now = time.time()
    while found_filled != 2 and now + 20 > time.time():
        found_filled = 0
        for idx, order in enumerate(limit_results):
            status = ordersMod.Get_Order_ByRef(limit_results[idx][0])['status']
            if status == 'STATUS_FILLED':
                found_filled += 1
    assert found_filled == 2, f"Orders priced at price monintoring boundaries are not both filled"
    assert marketsTrading.market_check(marketId=marketId) is None, f"Market is no continous after orders priced at price monintoring boundaries"
    md = marketsTrading.get_market_data(marketId=marketId)
    logging.info(f"1)price mon bounds {md}")
    assert 'priceMonitoringBounds' in md, f"Market has no 'priceMonitoringBounds' data?"
    bounds = md['priceMonitoringBounds'][0]
    maxValidPrice = bounds['maxValidPrice']
    # ensure market state still continuous
    assert marketsTrading.market_check(marketId=marketId) is None

    # lets trade exactly at maxValidPrice - we should NOT fall into price mon auction
    order_profile_dict = [{"market": marketId, 'price': maxValidPrice, 'side': 'Buy', 'size': 1, 'trader': tr1,
                       'tforce': 'GTC'},
                      {"market": marketId, 'price': maxValidPrice, 'side': 'Sell', 'size': 1, 'trader': tr2,
                       'tforce': 'GTC'}]
    limit_results = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    time.sleep(5)
    for idx, order in enumerate(limit_results):
        assert ordersMod.Get_Order_ByRef(limit_results[idx][0])['status'] == 'STATUS_FILLED'
    assert marketsTrading.market_check(marketId = marketId) is None
    # lets trade outside minValidPrice by least significant digit - we SHOULD fall into price mon auction
    # retrieve boundaries again as would have moved due to order above
    md = marketsTrading.get_market_data(marketId=marketId)
    logging.info(f"2)price mon bounds {md}")
    bounds = md['priceMonitoringBounds'][0]
    minValidPrice_outside = int(bounds['minValidPrice'])-1
    order_profile_dict = [
        {"market": marketId, 'price': minValidPrice_outside, 'side': 'Buy', 'size': 1, 'trader': tr1, 'tforce': 'GTC'},
        {"market": marketId, 'price': minValidPrice_outside, 'side': 'Sell', 'size': 1, 'trader': tr2, 'tforce': 'GTC'}]
    limit_results = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    order_dataBuy = ordersMod.Get_Order_ByRef(limit_results[0][0])
    order_dataSell = ordersMod.Get_Order_ByRef(limit_results[1][0])
    assert order_dataBuy['status'] == 'STATUS_ACTIVE'
    assert order_dataSell['status'] == 'STATUS_ACTIVE'
    assert marketsTrading.market_check(marketId=marketId, reqd_state='TRADING_MODE_MONITORING_AUCTION') is None


@pytest.fixture(scope='module')
def price_bounds_precision_market_and_traders(context):
    """
    Return the market and traders IDs
    """
    proposer = context['valid_proposer_traders'][0]
    market = Market(context, proposer,
                    dec=6,
                    pos_dec=6,
                    assetId=context['asset_precision_12'],
                    horizon=[5],
                    auctExt=[10],
                    probability=['0.95'])

    marketId = market.propose(proposer)[0]
    ordersMod.reset_market(context, marketId, asset_to_use='asset_precision_12', traders=context['market_traders'])
    assert marketsTrading.market_check(marketId=marketId) is None
    return marketId, context['market_traders']


def get_price_monitoring_value(market_id, trade_price):
    """Pass in the market ID and the desired price monitoring value"""
    md = marketsTrading.get_market_data(marketId=market_id)
    logging.info(f"0)price mon bounds {md}")
    assert 'priceMonitoringBounds' in md, f"Market has no 'priceMonitoringBounds' data?"
    bounds = md['priceMonitoringBounds'][0]
    assert marketsTrading.market_check(marketId=market_id) is None
    price = None
    if trade_price == 'minValid':
        price = bounds['minValidPrice']
    elif trade_price == 'maxValid':
        price = bounds['maxValidPrice']
    elif trade_price == 'minValid-1':
        price = int(bounds['minValidPrice'])-1
    elif trade_price == 'maxValid+1':
        price = int(bounds['maxValidPrice'])+1
    return price



@pytest.mark.parametrize('trade_price', ['minValid',
                                         'maxValid',
                                         'minValid-1',
                                         'maxValid+1'])
def test_trade_at_minprice(context, price_bounds_precision_market_and_traders, trade_price):
    marketId, [tr1, tr2] = price_bounds_precision_market_and_traders
    price = get_price_monitoring_value(marketId, trade_price)


    order_profile_dict = [
        {"market": marketId, 'price': price, 'side': 'Buy', 'size': 1, 'trader': tr1, 'tforce': 'GTC',
         'already_scaled': True},
        {"market": marketId, 'price': price, 'side': 'Sell', 'size': 1, 'trader': tr2, 'tforce': 'GTC',
         'already_scaled': True}]
    limit_results = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict,
                                             already_scaled=True)
    if trade_price == 'minValid':
        # lets trade exactly at minValidPrice - we should NOT fall into price mon auction
        found_filled = 0
        now = time.time()
        while found_filled != 2 and now + 20 > time.time():
            found_filled = 0
            for idx, order in enumerate(limit_results):
                status = ordersMod.Get_Order_ByRef(limit_results[idx][0])['status']
                if status == 'STATUS_FILLED':
                    found_filled += 1
        assert found_filled == 2, f"Orders priced at price monintoring boundaries are not both filled"
        assert marketsTrading.market_check(
            marketId=marketId) is None, f"Market is no continous after orders priced at price monintoring boundaries"
    elif trade_price == 'maxValid':
        for idx, order in enumerate(limit_results):
            assert ordersMod.Get_Order_ByRef(limit_results[idx][0])['status'] == 'STATUS_FILLED'
        assert marketsTrading.market_check(marketId=marketId) is None
    elif trade_price in ['minValid-1', 'maxValid+1']:
        order_dataBuy = ordersMod.Get_Order_ByRef(limit_results[0][0])
        order_dataSell = ordersMod.Get_Order_ByRef(limit_results[1][0])
        assert order_dataBuy['status'] == 'STATUS_ACTIVE'
        assert order_dataSell['status'] == 'STATUS_ACTIVE'
        assert marketsTrading.market_check(marketId=marketId, reqd_state='TRADING_MODE_MONITORING_AUCTION') is None

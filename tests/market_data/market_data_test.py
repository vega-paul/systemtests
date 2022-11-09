"""
Test set for market data
"""
import logging

import pytest
from modules.assetsMod import astsMod
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.marketTrad.marketsTrading import wait_for_market_settled, wait_for_market_terminated

from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import cancel_order, limit_order_submit, cancel_all_market_orders
from modules.utils import utils

api = apiMod.get_api()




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


@pytest.mark.full
@pytest.mark.market_data
@pytest.mark.market_data_empty_orderbook
def test_market_data_empty_orderbook(context, auction_market):
    """ 0021-MDAT-001 - If there are no buy orders on the order book, the best bid price is empty / nothing. """
    """ 0021-MDAT-002 - If there are no sell orders on the order book, the best offer price is empty / nothing. """

    # Get the newly created market data
    current_market_data = marketsTrading.get_market_data(auction_market)

    # Get the newly created market orders - the test requires to have no orders on the order book
    current_market_orders = marketsTrading.get_order_by_market_and_state(auction_market, 'STATUS_ACTIVE')

    assert current_market_orders == []

    # Assert that the best bid price is empty
    assert current_market_data.get('bestBidPrice') == '0'

    # Assert that the best offer price is empty
    assert current_market_data.get('bestOfferPrice') == '0'


@pytest.mark.full
@pytest.mark.market_data
@pytest.mark.market_data_mid_price_buy
def test_market_data_mid_price_buy(context, market):
    """ Run the test for the buy case """
    """ 0021-MDAT-005 - The mid price is empty / nothing if there is either no buy order or no sell orders. """
    """ 0021-MDAT-006 - The mid price is the arithmetic average of the best bid price and best offer price. """

    # Create the Market
    market_id = market

    # Get the newly created market data
    current_market_data = marketsTrading.get_market_data(market_id)

    assert float(current_market_data.get("midPrice")) == (
                float(current_market_data.get("bestBidPrice")) + float(current_market_data.get("bestOfferPrice"))) / 2

    cancel_all_market_orders(context, market_id, side='SIDE_SELL')
    marketsTrading.wait_for_market_data_update(market_id, 'midPrice', '0')
    current_market_data = marketsTrading.get_market_data(market_id)
    assert current_market_data.get("midPrice") == '0'


@pytest.mark.full
@pytest.mark.market_data
@pytest.mark.market_data_mid_price_sell
def test_market_data_mid_price_sell(context, market, traders):
    """ Run the test for the sell case """
    """ 0021-MDAT-005 - The mid price is empty / nothing if there is either no buy order or no sell orders. """
    """ 0021-MDAT-006 - The mid price is the arithmetic average of the best bid price and best offer price. """

    # Create the Market
    market_id = market

    # create buy and sell order else we produce the first outcome below
    """
     The mid price is empty / nothing if there is either no buy order or no sell orders. (0021-MDAT-005)
    The mid price is the arithmetic average of the best bid price and best offer price. (0021-MDAT-006)
    """
    _tr = traders
    order_profile_dict = [
        {"market": market_id, 'size': 5, 'price': 900, 'side': 'Buy', 'trader': _tr[0], 'tforce': 'GTC'},
        {"market": market_id, 'size': 5, 'price': 900, 'side': 'Buy', 'trader': _tr[0], 'tforce': 'GTC'}
    ]
    utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

    # Get the newly created market data
    current_market_data = marketsTrading.get_market_data(market_id)

    assert float(current_market_data.get("midPrice")) == (
                float(current_market_data.get("bestBidPrice")) + float(current_market_data.get("bestOfferPrice"))) / 2

    cancel_all_market_orders(context, market_id, side='SIDE_BUY')
    cancel_all_market_orders(context, market_id, side='SIDE_SELL')
    marketsTrading.wait_for_market_data_update(market_id, 'midPrice', '0')
    current_market_data = marketsTrading.get_market_data(market_id)
    assert current_market_data.get("midPrice") == '0'


@pytest.mark.full
@pytest.mark.market_data
@pytest.mark.market_data_multiple_orders
def test_market_data_multiple_orders(context, traders):
    """ 0021-MDAT-003 - If there are multiple buy orders on the order book with a price equal to the best bid price,
        the best bid volume equals the sum of the sizes of these orders.

        0021-MDAT-004 - If there are multiple sell orders on the order book with a price equal to the best bid price,
        the best offer volume equals the sum of the sizes of these orders. """

    # Create the Market
    market_id = governMod.market(context, create_new=True, reset=True, continuous=True)

    # Additional traders needed for the following additional orders
    _tr = traders

    # Additional orders needed on top of the default ones from submit_orders_to_add_price_liquidity
    # in order to reach multiple orders with best bid price and best offer price
    order_profile_dict = [
        {"market": market_id, 'size': 5, 'price': 900, 'side': 'Buy', 'trader': _tr[0], 'tforce': 'GTC'},
        {"market": market_id, 'size': 5, 'price': 1200, 'side': 'Sell', 'trader': _tr[1], 'tforce': 'GTC'},
        {"market": market_id, 'size': 5, 'price': 900, 'side': 'Buy', 'trader': _tr[0], 'tforce': 'GTC'},
        {"market": market_id, 'size': 5, 'price': 1200, 'side': 'Sell', 'trader': _tr[1], 'tforce': 'GTC'},
    ]
    utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

    # Wait for market orders by side and price
    marketsTrading.wait_for_orders_count(market_id, exp_count=3, order_side='SIDE_BUY', order_price='90000000')

    # Wait for market updates
    marketsTrading.wait_for_market_data_update(market_id, 'bestBidVolume', '1500000')

    # Get the newly created market data
    current_market_data = marketsTrading.get_market_data(market_id)

    assert current_market_data.get("bestBidVolume") == '1500000'
    assert current_market_data.get("bestOfferVolume") == '1500000'


@pytest.mark.full
@pytest.mark.market_data
@pytest.mark.market_data_open_interest_no_positions
def test_market_data_open_interest_no_positions(context, traders):
    """ 0021-MDAT-009 - The Open interest (total volume of open orders) returns 0 if there are no positions on the market """

    # Create the Market
    market_id = governMod.market(context, create_new=True, reset=True, continuous=False)

    # Add traders needed for the following additional orders
    _tr = traders

    # Add orders needed to reach no open positions on the market
    order_profile_dict = [
        {"market": market_id, 'size': 5, 'price': 900, 'side': 'Buy', 'trader': _tr[0], 'tforce': 'GTC'},
        {"market": market_id, 'size': 5, 'price': 1200, 'side': 'Sell', 'trader': _tr[1], 'tforce': 'GTC'},
        {"market": market_id, 'size': 5, 'price': 900, 'side': 'Buy', 'trader': _tr[0], 'tforce': 'GTC'},
        {"market": market_id, 'size': 5, 'price': 1200, 'side': 'Sell', 'trader': _tr[1], 'tforce': 'GTC'},
    ]
    utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

    # Wait for market updates
    marketsTrading.wait_for_market_data_update(market_id, 'bestBidVolume', '1000000')
    marketsTrading.wait_for_market_data_update(market_id, 'openInterest', '0')

    # Get the newly created market data
    current_market_data = marketsTrading.get_market_data(market_id)

    # Assert that the open interest is 0
    assert current_market_data.get('openInterest') == '0'


@pytest.mark.full
@pytest.mark.market_data
@pytest.mark.market_data_open_interest_open_positions
def test_market_data_open_interest_open_positions(context, traders, auction_market):
    """ 0021-MDAT-008 - The Open interest (total volume of open orders) returns the sum of the size for all open positions where positions size is greater than 0. """

    # Create the Market
    market_id = auction_market

    # Add traders needed for the following additional orders
    _tr = traders

    # Add orders needed to reach no open positions on the market
    order_profile_dict = [
        {"market": market_id, 'size': 5, 'price': 1001, 'side': 'Buy', 'trader': _tr[0], 'tforce': 'GTC'},
        {"market": market_id, 'size': 5, 'price': 951, 'side': 'Sell', 'trader': _tr[1], 'tforce': 'GTC'},
        {"market": market_id, 'size': 5, 'price': 900, 'side': 'Buy', 'trader': _tr[0], 'tforce': 'GTC'},
        {"market": market_id, 'size': 5, 'price': 1200, 'side': 'Sell', 'trader': _tr[1], 'tforce': 'GTC'},
        {"market": market_id, 'size': 1, 'price': 100, 'side': 'Buy', 'trader': _tr[0], 'tforce': 'GTC'},
        {"market": market_id, 'size': 1, 'price': 100100, 'side': 'Sell', 'trader': _tr[1], 'tforce': 'GTC'}]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

    marketsTrading.market_check(market_id)
    passive_id = order_list[0][1]
    aggressive_id = order_list[1][1]
    marketsTrading.wait_for_trade(market_id, passive_id, aggressive_id, wait_time=60)

    # Wait for market updates
    marketsTrading.wait_for_market_data_update(market_id, 'bestBidPrice', '90000000')
    marketsTrading.wait_for_market_data_update(market_id, 'openInterest', '1000000')


@pytest.mark.full
@pytest.mark.market_data
@pytest.mark.market_data_pegged_and_dynamic_orders
def test_market_data_pegged_and_dynamic_orders(context, traders):
    """ 0021-MDAT-010 - Pegged orders are excluded from the best price and volume calculations. """
    """ 0021-MDAT-011 - Dynamic orders should be ignored when calculating the static values """

    # Create the Market
    market_id = governMod.market(context, create_new=True, reset=True, continuous=True)

    initial_market_data = marketsTrading.get_market_data(market_id)
    initial_best_static_bid_price = initial_market_data["bestStaticBidPrice"]
    initial_best_static_bid_volume = initial_market_data["bestStaticBidVolume"]
    initial_best_static_offer_price = initial_market_data["bestStaticOfferPrice"]
    initial_best_static_offer_volume = initial_market_data["bestStaticOfferVolume"]

    _tr = traders

    # 0021-MDAT-010 - Pegged orders are excluded from the best price and volume calculations.
    # Add a pegged order and confirm that it is successful `confirm_order=True`
    ordersMod.pegged_order_submit(context,
                                  market=market_id,
                                  size=7,
                                  side='Buy',
                                  trader=_tr[0],
                                  tforce='GTC',
                                  pegRef="midPrice",
                                  pegOffset=2,
                                  )

    ordersMod.pegged_order_submit(context,
                                  market=market_id,
                                  size=7,
                                  side='Buy',
                                  trader=_tr[0],
                                  tforce='GTC',
                                  pegRef="bestBidPrice",
                                  pegOffset=0,
                                  )

    ordersMod.pegged_order_submit(context,
                                  market=market_id,
                                  size=7,
                                  side='Sell',
                                  trader=_tr[1],
                                  tforce='GTC',
                                  pegRef="midPrice",
                                  pegOffset=2,
                                  )
    #
    ordersMod.pegged_order_submit(context,
                                  market=market_id,
                                  size=7,
                                  side='Sell',
                                  trader=_tr[1],
                                  tforce='GTC',
                                  pegRef="bestOfferPrice",
                                  pegOffset=0,
                                  confirm_datanode=True
                                  )



    marketsTrading.wait_for_market_data_update(market_id, 'bestStaticBidPrice', initial_best_static_bid_price)
    marketsTrading.wait_for_market_data_update(market_id, 'bestStaticBidVolume', initial_best_static_bid_volume)
    marketsTrading.wait_for_market_data_update(market_id, 'bestStaticOfferPrice', initial_best_static_offer_price)
    marketsTrading.wait_for_market_data_update(market_id, 'bestStaticOfferVolume', initial_best_static_offer_volume)



    # 0021-MDAT-011 - Dynamic orders should be ignored when calculating the static values
    # Get the newly created market orders - the test requires to have no orders on the order book
    current_market_orders_list = marketsTrading.GetOrdersByMarket(market_id)

    # Get the newly created market data
    current_market_data = marketsTrading.get_market_data(market_id)

    # filter only buy orders from current_market_orders
    filter_value_side_list_buy = ["SIDE_BUY"]
    side_buy_orders = list(filter(lambda d: d['side'] in filter_value_side_list_buy, current_market_orders_list))

    # filter only sell orders from current_market_orders
    filter_value_side_list_sell = ["SIDE_SELL"]
    side_sell_orders = list(filter(lambda d: d['side'] in filter_value_side_list_sell, current_market_orders_list))

    # then filter only the active orders
    filter_status_list = ["STATUS_ACTIVE"]
    active_side_buy_orders = list(filter(lambda d: d['status'] in filter_status_list, side_buy_orders))
    active_side_sell_orders = list(filter(lambda d: d['status'] in filter_status_list, side_sell_orders))

    # filter out the pegged order added a few lines above
    active_side_buy_orders_wo_pegged = list(filter(lambda d: d.get('peggedOrder') is None, active_side_buy_orders))
    active_side_sell_orders_wo_pegged = list(filter(lambda d: d.get('peggedOrder') is None, active_side_sell_orders))

    # get the prices from the filtered lists then invert them to int and then get the max and min
    max_price_buy_orders = max(list(map(int, [x.get('price') for x in active_side_buy_orders_wo_pegged])))
    min_price_sell_orders = min(list(map(int, [x.get('price') for x in active_side_sell_orders_wo_pegged])))

    # 0021-MDAT-011 - Dynamic orders should be ignored when calculating the static values
    # Best static bid price: the highest bid price level on an order book for persistent, non pegged buy orders.
    # Best static bid volume: the aggregate volume at the best static bid price excluding pegged orders
    # Best static offer price: the lowest offer price level on an order book for persistent, non pegged sell orders.
    # Best static offer volume: the aggregate volume at the best static offer price excluding pegged orders.
    # Static mid price: the arithmetic average of the best static bid price and best static offer price.
    assert int(current_market_data['bestStaticBidPrice']) == int(max_price_buy_orders)
    assert int(current_market_data['bestStaticOfferPrice']) == int(min_price_sell_orders)
    assert int(current_market_data['staticMidPrice']) == (int(current_market_data['bestStaticBidPrice']) + int(current_market_data['bestStaticOfferPrice'])) / 2


pytest.mark.full
@pytest.mark.market_data
def test_mark_price_calculation(context, dsrm_proposer, traders):
    """
    The mark price, if it has been set in the market, is available on APIs returning market data.
    The returned object makes clear if the mark price has not yet been set
    (for example market in opening auction that's not seen any trades yet). (0021-MDAT-007)
    """

    proposer = dsrm_proposer
    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement",
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination",
                              termination_value="True"
                              )

    # Create the Market
    market_id = governMod.market(context, create_new=True, reset=True, continuous=False, oracle=oracle)

    # Get the newly created market data
    current_market_data = marketsTrading.get_market_data(market_id)
    logging.info(f'Current market data: {current_market_data}')

    # The returned object makes clear if the mark price has not yet been set
    assert current_market_data.get('markPrice') == '0'

    market_id = governMod.market(context, create_new=True, reset=True, continuous=True, oracle=oracle)

    # Get the newly created market data
    current_market_data = marketsTrading.get_market_data(market_id)
    logging.info(f'Current market data: {current_market_data}')

    # The mark price, if it has been set in the market, is available on APIs returning market data.
    assert int(current_market_data.get('markPrice')) > 0

    #termination test

    buy_price = 950
    sell_price = 949

    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 price=buy_price,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )

    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 price=sell_price,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    utils.pause_until_new_epoch()

    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(market_id)

    current_market_data = marketsTrading.get_market_data(market_id)
    logging.info(f'Current market data: {current_market_data}')
    assert current_market_data.get('markPrice') == '95000000'


    oracle.send_message({oracle.settlement_key_name: 1100})

    # send the final settlement price which will be used
    settle_price = 1100
    oracle.send_settlement_data(str(settle_price))

    wait_for_market_settled(market_id)

    current_market_data = marketsTrading.get_market_data(market_id)
    logging.info(f'Current market data: {current_market_data}')

    assert current_market_data.get('markPrice') == '110000000'


@pytest.mark.full
@pytest.mark.market_data
def test_auction_uncrossing_price_calculation(context, traders):
    """
    The auction uncrossing price, if it has been set in the market,
    is available on APIs returning market data.
    The returned object makes clear if the auction uncrossing price has not been set
    (for example in continuous trading or auction with no bids / offers). (0021-MDAT-012)
    """

    # Create the Market
    market_id = governMod.market(context, create_new=True, continuous=False)

    # Get the newly created market data
    current_market_data = marketsTrading.get_market_data(market_id)

    logging.info(f'Current market data: {current_market_data}')

    # The returned object makes clear if the mark price has not yet been set
    assert current_market_data.get('indicativePrice') == '0'

    buy_price = 950
    sell_price = 949
    indicative_price = (buy_price + sell_price)/2 * 100000

    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 price=buy_price,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )

    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 price=sell_price,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    utils.pause_until_new_epoch()


    current_market_data = marketsTrading.get_market_data(market_id)

    logging.info(f'Current market data: {current_market_data}')

    assert int(current_market_data.get('indicativePrice')) == indicative_price





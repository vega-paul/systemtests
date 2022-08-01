"""
Test set for market data
"""
import logging
import time

import pytest
import json
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import get_market_data, GetOrdersByMarket, wait_for_market_data_update, wait_for_orders_count
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import cancel_order, limit_order_submit
from modules.utils import utils

api = apiMod.API()



@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_data
@pytest.mark.market_data_empty_orderbook
async def test_market_data_empty_orderbook(context):
    """ 0021-MDAT-001 - If there are no buy orders on the order book, the best bid price is empty / nothing. """
    """ 0021-MDAT-002 - If there are no sell orders on the order book, the best offer price is empty / nothing. """

    # Create the Market
    market_id = governMod.market(context, create_new=True, reset=True, continuous=True)

    # Get the newly created market data
    current_market_data = get_market_data(market_id)

    # Get the newly created market orders - the test requires to have no orders on the order book
    current_market_orders = GetOrdersByMarket(market_id)
    logging.info(f'claudiu--{current_market_orders=}')
    assert current_market_orders.get("orders") == []

    # Assert that the best bid price is empty
    assert current_market_data.get('bestBidPrice') == '0'

    # Assert that the best offer price is empty
    assert current_market_data.get('bestOfferPrice') == '0'


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_data
@pytest.mark.market_data_mid_price_buy
async def test_market_data_mid_price_buy(context):
    """ Run the test for the buy case """
    """ 0021-MDAT-005 - The mid price is empty / nothing if there is either no buy order or no sell orders. """
    """ 0021-MDAT-006 - The mid price is the arithmetic average of the best bid price and best offer price. """

    # Create the Market
    market_id = governMod.market(context, create_new=True, reset=True, continuous=True)

    # Get the newly created market data
    current_market_data = get_market_data(market_id)

    # Get the newly created market orders - the test requires to have no orders on the order book
    current_market_orders = GetOrdersByMarket(market_id)

    assert float(current_market_data.get("midPrice")) == (
                float(current_market_data.get("bestBidPrice")) + float(current_market_data.get("bestOfferPrice"))) / 2

    for idx, order in enumerate(current_market_orders.get('orders')):
        if order.get('side') == 'SIDE_SELL':
            cancel_order(context, market=market_id, trader=context['liquidity_providers'][1], orderId=order.get("id"),
                         confirm_cancel=True)

    wait_for_market_data_update(market_id, 'midPrice', '0')

    current_market_data = get_market_data(market_id)
    assert current_market_data.get("midPrice") == '0'


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_data
@pytest.mark.market_data_mid_price_sell
async def test_market_data_mid_price_sell(context):
    """ Run the test for the sell case """
    """ 0021-MDAT-005 - The mid price is empty / nothing if there is either no buy order or no sell orders. """
    """ 0021-MDAT-006 - The mid price is the arithmetic average of the best bid price and best offer price. """

    # Create the Market
    market_id = governMod.market(context, create_new=True, reset=True, continuous=True)

    # Get the newly created market data
    current_market_data = get_market_data(market_id)

    # Get the newly created market orders - the test requires to have no orders on the order book
    current_market_orders = GetOrdersByMarket(market_id)

    assert float(current_market_data.get("midPrice")) == (
                float(current_market_data.get("bestBidPrice")) + float(current_market_data.get("bestOfferPrice"))) / 2

    for idx, order in enumerate(current_market_orders.get('orders')):
        if order.get('side') == 'SIDE_BUY':
            cancel_order(context, market=market_id, trader=context['liquidity_providers'][0], orderId=order.get("id"),
                         confirm_cancel=True)


    wait_for_market_data_update(market_id, 'midPrice', '0')

    current_market_data = get_market_data(market_id)
    assert current_market_data.get("midPrice") == '0'


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_data
@pytest.mark.market_data_multiple_orders
async def test_market_data_multiple_orders(context, traders):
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
    wait_for_orders_count(market_id, exp_count=3, order_side='SIDE_BUY', order_price='90000000')

    # Wait for market updates
    wait_for_market_data_update(market_id, 'bestBidVolume', '1500000')

    # Get the newly created market data
    current_market_data = get_market_data(market_id)

    assert current_market_data.get("bestBidVolume") == '1500000'
    assert current_market_data.get("bestOfferVolume") == '1500000'


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_data
@pytest.mark.market_data_open_interest_no_positions
async def test_market_data_open_interest_no_positions(context, traders):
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
    wait_for_market_data_update(market_id, 'bestBidVolume', '1000000')
    wait_for_market_data_update(market_id, 'openInterest', '0')

    # Get the newly created market data
    current_market_data = get_market_data(market_id)

    # Assert that the open interest is 0
    assert current_market_data.get('openInterest') == '0'


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_data
@pytest.mark.market_data_open_interest_open_positions
async def test_market_data_open_interest_open_positions(context, traders):
    """ 0021-MDAT-008 - The Open interest (total volume of open orders) returns the sum of the size for all open positions where positions size is greater than 0. """

    # Create the Market
    market_id = governMod.market(context, create_new=True, reset=True, continuous=False)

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
    print(f'claudiu--{passive_id=}')
    print(f'claudiu--{aggressive_id=}')
    marketsTrading.wait_for_trade(market_id, passive_id, aggressive_id, wait_time=60)

    # Wait for market updates
    wait_for_market_data_update(market_id, 'bestBidPrice', '90000000')
    wait_for_market_data_update(market_id, 'openInterest', '500000')

    # Get the newly created market data
    current_market_data = get_market_data(market_id)

    # Assert that the open interest is 0
    assert current_market_data.get('openInterest') == '500000'


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_data
@pytest.mark.market_data_pegged_and_dynamic_orders
async def test_market_data_pegged_and_dynamic_orders(context, traders):
    """ 0021-MDAT-010 - Pegged orders are excluded from the best price and volume calculations. """
    """ 0021-MDAT-011 - Dynamic orders should be ignored when calculating the static values """

    # Create the Market
    market_id = governMod.market(context, create_new=True, reset=True, continuous=False)

    # Add orders to the newly created market
    ordersMod.submit_orders_to_add_price_liquidity(context, market_id)

    initial_market_data = get_market_data(market_id)
    initial_best_static_bid_price = initial_market_data["bestStaticBidPrice"]
    initial_best_static_bid_volume = initial_market_data["bestStaticBidVolume"]
    initial_best_static_offer_price = initial_market_data["bestStaticOfferPrice"]
    initial_best_static_offer_volume = initial_market_data["bestStaticOfferVolume"]
    initial_static_mid_price = initial_market_data["staticMidPrice"]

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
                                  confirm_order=False,
                                  )

    ordersMod.pegged_order_submit(context,
                                  market=market_id,
                                  size=7,
                                  side='Buy',
                                  trader=_tr[0],
                                  tforce='GTC',
                                  pegRef="bestBidPrice",
                                  pegOffset=0,
                                  confirm_order=False,
                                  )

    ordersMod.pegged_order_submit(context,
                                  market=market_id,
                                  size=7,
                                  side='Sell',
                                  trader=_tr[1],
                                  tforce='GTC',
                                  pegRef="midPrice",
                                  pegOffset=2,
                                  confirm_order=False,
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
                                  confirm_order=False,
                                  )

    marketsTrading.market_check(market_id)
    passive_id = order_list[0][1]
    aggressive_id = order_list[1][1]
    marketsTrading.wait_for_trade(market_id, passive_id, aggressive_id, wait_time=60)

    # Get the newly created market data
    current_market_data = get_market_data(market_id)

    # Get the newly created market orders - the test requires to have no orders on the order book
    current_market_orders = GetOrdersByMarket(market_id)

    wait_for_market_data_update(market_id, 'bestStaticBidPrice', current_market_data["bestStaticBidPrice"])
    wait_for_market_data_update(market_id, 'bestStaticBidVolume', current_market_data["bestStaticBidVolume"])
    wait_for_market_data_update(market_id, 'bestStaticOfferPrice', current_market_data["bestStaticOfferPrice"])
    wait_for_market_data_update(market_id, 'bestStaticOfferVolume', current_market_data["bestStaticOfferVolume"])

    current_best_static_bid_price = current_market_data["bestStaticBidPrice"]
    current_best_static_bid_volume = current_market_data["bestStaticBidVolume"]
    current_best_static_offer_price = current_market_data["bestStaticOfferPrice"]
    current_best_static_offer_volume = current_market_data["bestStaticOfferVolume"]
    current_static_mid_price = current_market_data["staticMidPrice"]

    assert initial_best_static_bid_price == current_best_static_bid_price
    assert initial_best_static_bid_volume == current_best_static_bid_volume
    assert initial_best_static_offer_price == current_best_static_offer_price
    assert initial_best_static_offer_volume == current_best_static_offer_volume
    assert initial_static_mid_price == current_static_mid_price


    # 0021-MDAT-011 - Dynamic orders should be ignored when calculating the static values
    current_market_orders_list = current_market_orders.get('orders')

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

    # get the prices from the filtered lists then invert them to int and then get the max and min
    max_price_buy_orders = max(list(map(int, [x.get('price') for x in active_side_buy_orders_wo_pegged])))
    min_price_sell_orders = min(list(map(int, [x.get('price') for x in active_side_sell_orders])))

    # 0021-MDAT-011 - Dynamic orders should be ignored when calculating the static values
    # Best static bid price: the highest bid price level on an order book for persistent, non pegged buy orders.
    # Best static bid volume: the aggregate volume at the best static bid price excluding pegged orders
    # Best static offer price: the lowest offer price level on an order book for persistent, non pegged sell orders.
    # Best static offer volume: the aggregate volume at the best static offer price excluding pegged orders.
    # Static mid price: the arithmetic average of the best static bid price and best static offer price.
    assert int(current_market_data['bestStaticBidPrice']) == int(max_price_buy_orders)
    assert int(current_market_data['bestStaticOfferPrice']) == int(min_price_sell_orders)
    assert int(current_market_data['staticMidPrice']) == (int(current_market_data['bestStaticBidPrice']) + int(current_market_data['bestStaticOfferPrice'])) / 2


#TODO """ 0021-MDAT-007 - The mark price calculation uses the methodology specified in the market framework. """





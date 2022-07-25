"""
Test set for market data
"""
import logging
import asyncio
from pprint import pformat
import pytest

from concurrent.futures import ThreadPoolExecutor

from managers.layer import Prep_data
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import get_market_data, GetOrdersByMarket
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import cancel_order, limit_order_submit
from modules.utils import utils

prep_data = Prep_data()

@pytest.mark.asyncio
@pytest.mark.market_data
@pytest.mark.market_data_empty_orderbook
async def test_market_data_empty_orderbook(context):
    """ 0021-MDAT-001 - If there are no buy orders on the order book, the best bid price is empty / nothing. """
    """ 0021-MDAT-002 - If there are no sell orders on the order book, the best offer price is empty / nothing. """

    # Create the Market
    market_id = prep_data.market(context, create_new=True, reset=True, continuous=False)

    # Get the newly created market data
    current_market_data = get_market_data(market_id)

    # Get the newly created market orders - the test requires to have no orders on the order book
    current_market_orders = GetOrdersByMarket(market_id)
    assert current_market_orders.get("orders") == []

    # Assert that the best bid price is empty
    assert current_market_data.get('bestBidPrice') == '0'

    # Assert that the best offer price is empty
    assert current_market_data.get('bestOfferPrice') == '0'


@pytest.mark.asyncio
@pytest.mark.market_data
@pytest.mark.market_data_mid_price
async def test_market_data_mid_price(context):
    """ 0021-MDAT-005 - The mid price is empty / nothing if there is either no buy order or no sell orders. """
    """ 0021-MDAT-006 - The mid price is the arithmetic average of the best bid price and best offer price. """

    # Create the Market
    market_id = prep_data.market(context, create_new=True, reset=True, continuous=False)

    #Add orders to the newly created market
    ordersMod.submit_orders_to_add_price_liquidity(context, market_id)

    # Get the newly created market data
    current_market_data = get_market_data(market_id)
    logging.info(f'{current_market_data=}')

    # Get the newly created market orders - the test requires to have no orders on the order book
    current_market_orders = GetOrdersByMarket(market_id)
    logging.info(f'{current_market_orders=}')
    logging.info(f'{context["liquidity_providers"]=}')
    for idx, order in enumerate(current_market_orders.get('orders')):
        if order.get('side') == 'SIDE_SELL':
            logging.info('sell order')
            cancel_order(context, market=market_id, trader=context['liquidity_providers'][1], orderId=order.get("id"), confirm_cancel=True)


    #check that mid price is the arithmetic average of the best bid price and best offer price
    logging.info(f'before refresh: {current_market_data.get("midPrice")=}')
    logging.info(f'before refresh: {current_market_data.get("bestBidPrice")=}')
    logging.info(f'before refresh: {current_market_data.get("bestOfferPrice")=}')

    current_market_data = get_market_data(market_id)
    current_market_orders = GetOrdersByMarket(market_id)
    logging.info(f'after cancel orders: {current_market_data=}')
    logging.info(f'after cancel orders: {current_market_orders=}')

    assert current_market_data.get("midPrice") == '0'


@pytest.mark.asyncio
@pytest.mark.market_data
@pytest.mark.market_data_multiple_orders
async def test_market_data_multiple_orders(context):
    """ 0021-MDAT-001 - If there are no buy orders on the order book, the best bid price is empty / nothing. """
    """ 0021-MDAT-002 - If there are no sell orders on the order book, the best offer price is empty / nothing. """

    # Create the Market
    market_id = prep_data.market(context, create_new=True, reset=True, continuous=False)

    # Add orders to the newly created market
    ordersMod.submit_orders_to_add_price_liquidity(context, market_id)

    _tr = context['liquidity_providers']

    order_profile_dict = [
        {"market": market_id, 'size': 5, 'price': 1001, 'side': 'Buy', 'trader': _tr[0], 'tforce': 'GTC'},
        {"market": market_id, 'size': 5, 'price': 951, 'side': 'Sell', 'trader': _tr[1], 'tforce': 'GTC'},
        {"market": market_id, 'size': 5, 'price': 900, 'side': 'Buy', 'trader': _tr[0], 'tforce': 'GTC'},
        {"market": market_id, 'size': 5, 'price': 1200, 'side': 'Sell', 'trader': _tr[1], 'tforce': 'GTC'}]
    order_list = prep_data.submit_to_pool(context, limit_order_submit, order_profile_dict)

    # Get the newly created market data
    current_market_data = get_market_data(market_id)
    print(f'claudiu--{current_market_data=}')

    # Get the newly created market orders - the test requires to have no orders on the order book
    current_market_orders = GetOrdersByMarket(market_id)


    """ 0021-MDAT-003 - If there are multiple buy orders on the order book with a price equal to the best bid price, the best bid volume equals the sum of the sizes of these orders. """
    """ 0021-MDAT-004 - If there are multiple sell orders on the order book with a price equal to the best bid price, the best offer volume equals the sum of the sizes of these orders. """

    """ 0021-MDAT-007 - The mark price calculation uses the methodology specified in the market framework. """
    """ 0021-MDAT-008 - The Open interest returns the sum of the size for all open positions where positions size is greater than 0. """
    """ 0021-MDAT-009 - The Open interest returns 0 if there are no positions on the market """
    """ 0021-MDAT-010 - Pegged orders are excluded from the best price and volume calculations. """
    """ 0021-MDAT-011 - Dynamic orders should be ignored when calculating the static values """


import asyncio
import logging
import pytest
from concurrent.futures import ThreadPoolExecutor

from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.orderMod.ordersMod import Get_Order_ById
from modules.utils.enums import OrderSide

@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_depth
async def test_multiple_clients_can_listen_to_stream(context):
    """0039-MKTD-004 - All subscribed clients must receive all the data necessary to build their own view of the market depth"""
    traders = marketsTrading.traders(context, 2)
    market_id = governMod.market(context, create_new=True)  # new market each time to keep test assertions test independent

    _executor = ThreadPoolExecutor(5)
    # subscribe two users on snapshot stream
    mdstrm1 = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)
    mdstrm2 = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)
    # subscribe two users on update stream
    mdstrm_upd1 = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_update_sub, market_id)
    mdstrm_upd2 = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_update_sub, market_id)

    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=3,
        price=1069,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    buy_depth = {'price': '106900000', 'numberOfOrders': '1', 'volume': '300000'}

    assert marketsTrading.market_depth_stream_check_matches(mdstrm1, bdepth=buy_depth)
    assert marketsTrading.market_depth_stream_check_matches(mdstrm2, bdepth=buy_depth)
    assert marketsTrading.market_depth_stream_check_matches(mdstrm_upd1, bdepth=buy_depth, is_update_stream=True)
    assert marketsTrading.market_depth_stream_check_matches(mdstrm_upd2, bdepth=buy_depth, is_update_stream=True)


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_depth
@pytest.mark.parametrize('order_type, expiry, new_depth_items_count', [
    # ('GTC', None, 2),
    # ("GTT", 300, 2),
    # ("FOK", None, 0),
    # ("IOC", None, 0),
    # ("GFN", None, 2),
    ("GFA", None, 2)])
async def test_orders_created_updates_via_api_and_stream(context, order_type, expiry, new_depth_items_count):
    """0039-MKTD-001 - The market depth builder must be able to handle all available order types"""
    traders = marketsTrading.traders(context, 2)
    market_id = governMod.market(context, create_new=True)  # new market each time to keep test assertions test independent
    _executor = ThreadPoolExecutor(2)

    # send the market to auction mode to test for GFA orders
    if order_type == 'GFA':
        ordersMod.reset_market(context, market_id, keep_orders=True, state_reqd='TRADING_MODE_MONITORING_AUCTION')

    # record depth on initial required market state (active or auction)
    depth = marketsTrading.get_market_depth(market_id)
    logging.info(f'Current market- {depth=}')
    buy_depth = len(depth['buy'])
    sell_depth = len(depth['sell'])

    # start listening to stream
    mdstrm = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)

    # CREATE orders to increase depth
    order_profile_dict = [
        # add three orders on one side, two of them with the same price but different size which will aggregate in the depth API response
        {"market": market_id, 'size': 15, 'price': 1115, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type, 'expireInSecs': expiry},
        {"market": market_id, 'size': 25, 'price': 1125, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type, 'expireInSecs': expiry},
        {"market": market_id, 'size': 33, 'price': 1125, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type, 'expireInSecs': expiry},

        # add two orders with the same size but different price on one side, which will NOT aggregate in the depth API response
        {"market": market_id, 'size': 35, 'price': 1335, 'side': 'Sell', 'trader': traders[1], 'tforce': order_type, 'expireInSecs': expiry},
        {"market": market_id, 'size': 35, 'price': 1445, 'side': 'Sell', 'trader': traders[1], 'tforce': order_type, 'expireInSecs': expiry}]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    # check stream
    bdepth = {'price': '112500000',
              'numberOfOrders': '2',
              'volume': '5800000'}
    if order_type not in ['FOK', 'IOC']:
        assert marketsTrading.market_depth_stream_check_matches(mdstrm, bdepth=bdepth)

    # check API
    updated_depth = marketsTrading.get_market_depth(market_id)
    logging.info(f'Current market- {depth=}')
    updated_buy_depth = len(updated_depth['buy'])
    updated_sell_depth = len(updated_depth['sell'])
    assert updated_buy_depth == buy_depth + new_depth_items_count
    assert updated_sell_depth == sell_depth + new_depth_items_count


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_depth
@pytest.mark.parametrize('size_delta', [-3, 10])
async def test_order_amend_visible_via_api_and_stream(context, size_delta):
    """MKTD-001 - The market depth builder must be able to handle all available order types"""
    traders = marketsTrading.traders(context, 2)
    market_id = governMod.market(context, create_new=True)
    _executor = ThreadPoolExecutor(2)
    size = 5
    price = 1115
    precision_size = marketsTrading.apply_position_precision(market_id, size)
    precision_delta = marketsTrading.apply_position_precision(market_id, size_delta)
    precision_price = marketsTrading.apply_market_precision(market_id, price)

    # place one order and record details in market depth api response
    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=size,
        price=price,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    depth = marketsTrading.get_market_depth(market_id)
    buy_depth = len(depth['buy'])
    sell_depth = len(depth['sell'])

    # start listening to stream
    mdstrm = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)

    # amend order by changing size
    ordersMod.amend_order(
        context,
        market_id,
        traders[0],
        ord_id,
        sizeDelta=size_delta
    )
    bdepth = {'price': str(precision_price),
              'numberOfOrders': '1',
              'volume': str(precision_size + precision_delta)}
    # check stream
    assert marketsTrading.market_depth_stream_check_matches(mdstrm, bdepth=bdepth)
    # check API
    amended_depth = marketsTrading.get_market_depth(market_id)
    buy_amend_depth = len(amended_depth['buy'])
    sell_amend_depth = len(amended_depth['sell'])

    # make sure the amend didn't change depth size
    assert buy_depth == buy_amend_depth
    assert sell_depth == sell_amend_depth

    # make sure the price is amended and scaled correctly
    for item in amended_depth['buy']:
        if item['price'] == str(precision_price):
            assert item['volume'] == str(precision_size + precision_delta)
            break



@pytest.mark.asyncio
@pytest.mark.market_full
@pytest.mark.market_depth
async def test_order_partial_fill_and_cancellation_visible_via_api_and_stream(context):
    """
    MKTD-001 - The market depth builder must be able to handle all available order types
    Fully or partially filling an order will reduce the market depth volume at that given price level (0039-MKTD-007)
    """
    traders = marketsTrading.traders(context, 2)
    market_id = governMod.market(context, create_new=True)
    _executor = ThreadPoolExecutor(2)

    size = 6
    size_delta = -2
    price = 1117
    precision_delta = marketsTrading.apply_position_precision(market_id, size_delta)
    precision_price = marketsTrading.apply_market_precision(market_id, price)

    # place one order and record details in market depth api response
    ord_ref1, ord_id1 = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=size,
        price=price,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
        expireInSecs=None
    )

    depth = marketsTrading.get_market_depth(market_id)
    buy_depth = len(depth['buy'])
    sell_depth = len(depth['sell'])

    # start listening to stream
    mdstrm = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)

    # place a matching order and partially fill the first order
    ord_ref2, ord_id2 = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=size + size_delta,
        price=price,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
        expireInSecs=None
    )

    bdepth = {'price': '111700000', 'numberOfOrders': '1', 'volume': str(abs(precision_delta))}
    assert marketsTrading.market_depth_stream_check_matches(mdstrm, bdepth=bdepth)

    depth_traded = marketsTrading.get_market_depth(market_id)
    buy_depth_traded = len(depth_traded['buy'])
    sell_depth_traded = len(depth_traded['sell'])
    logging.info(f'DEPTH PARTIALLY FILLED\n{depth_traded}')

    assert buy_depth == buy_depth_traded
    assert sell_depth == sell_depth_traded

    # make sure the total volume is amended and scaled correctly
    for item in depth_traded['buy']:
        if item['price'] == str(precision_price):
            assert item['volume'] == str(abs(precision_delta))
            break
    # CANCEL the remaining order and check market depth API
    ordersMod.cancel_order(context, market_id, traders[0], ord_id1, True)
    depth_canceled = marketsTrading.get_market_depth(market_id)
    buy_depth_canceled = len(depth_canceled['buy'])
    logging.info(f'DEPTH AFTER CANCELLATION\n{depth_canceled}')
    assert buy_depth_canceled == buy_depth_traded - 1


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_depth
async def test_GFN_orders_cancelled_on_auction_entry_adjust_market_depth_via_api_and_stream(context):
    """
    0039-MKTD-003 - Entering and leaving auctions must be handled correctly
    Entering an auction will cause any GFN orders to be removed from the market depth volume view (0039-MKTD-012)
    """
    traders = marketsTrading.traders(context, 2)
    market_id = governMod.market(context, create_new=True)  # new market each time to keep test assertions test independent

    # start listening to stream
    _executor = ThreadPoolExecutor(5)
    mdstrm = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)

    depth = marketsTrading.get_market_depth(market_id)
    logging.info(f"DEPTH empty market\n{depth}")
    buy_depth = len(depth['buy'])
    sell_depth = len(depth['sell'])

    # CREATE a GFN order to increase depth on book
    ord_ref1, ord_id1 = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=11,
        price=1115,
        side="Buy",
        trader=traders[0],
        tforce='GFN',
        expireInSecs=None
    )

    bdepth = {'price': '111500000', 'numberOfOrders': '1', 'volume': '1100000'}
    assert marketsTrading.market_depth_stream_check_matches(mdstrm, bdepth=bdepth)

    # add some GTC orders to eat the sell side (default profile) and go to auction
    order_profile_dict = [
        {"market": market_id, 'size': 20, 'price': 3000, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
        {"market": market_id, 'size': 20, 'price': 3000, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
        {"market": market_id, 'size': 1, 'price': 100_000, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'}]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    marketsTrading.wait_for_market_state(market_id, 'STATE_SUSPENDED')

    orders_depth = marketsTrading.get_market_depth(market_id)
    updated_sell_depth = len(orders_depth['sell'])

    # sell side is empty
    assert updated_sell_depth == 0

    # GFN order has been cancelled
    ordersMod.find_and_verify_order_event(context,
                                          market=context["MarketID"],
                                          trader=context["traders"][0],
                                          size=11,
                                          price=1115,
                                          status="Cancelled",
                                          ordRef=ord_ref1,
                                          tforce='GFN',
                                          ordtype="Limit")

    # GFN order has been removed from the book on market depth response
    scaled_buy_price = str(marketsTrading.apply_market_precision(market_id, 1115))
    for item in orders_depth['buy']:
        assert item['price'] != scaled_buy_price


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_depth
async def test_GFA_orders_cancelled_on_auction_exit_adjust_market_depth_via_api_and_stream(context):
    """
    0039-MKTD-003 - Entering and leaving auctions must be handled correctly
    Leaving an auction will cause any GFA orders to be removed from the market depth view (0039-MKTD-014)
    """
    traders = marketsTrading.traders(context, 2)
    market_id = governMod.market(context, create_new=True)  # new market each time to keep test assertions test independent

    # start listening to stream
    _executor = ThreadPoolExecutor(5)
    mdstrm = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)

    # move to auction immediately for GFA
    ordersMod.reset_market(context, market_id, keep_orders=True, state_reqd='TRADING_MODE_MONITORING_AUCTION')

    depth = marketsTrading.get_market_depth(market_id)
    buy_depth = len(depth['buy'])
    sell_depth = len(depth['sell'])

    # CREATE orders to increase depth on book
    ord_ref1, ord_id1 = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=11,
        price=1115,
        side="Buy",
        trader=traders[0],
        tforce='GFA',
        expireInSecs=None
    )
    bdepth = {'price': '111500000', 'numberOfOrders': '1', 'volume': '1100000'}
    assert marketsTrading.market_depth_stream_check_matches(mdstrm, bdepth=bdepth)

    mdstrm = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)
    # place non matching order on the other side
    ord_ref2, ord_id2 = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=20,
        price=1400,
        side="Sell",
        trader=traders[1],
        tforce='GFA',
        expireInSecs=None
    )
    # place a GTC order which will stay on the order book after auction is finished
    ord_ref3, ord_id3 = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=1,
        price=1456,
        side="Sell",
        trader=traders[1],
        tforce='GTC',
        expireInSecs=None
    )

    sdepth = {'price': '140000000', 'numberOfOrders': '1', 'volume': '2000000'}
    assert marketsTrading.market_depth_stream_check_matches(mdstrm, sdepth=sdepth)

    # make sure orders are on the book
    depth = marketsTrading.get_market_depth(market_id)
    buy_gfa_depth = len(depth['buy'])
    sell_gfa_depth = len(depth['sell'])
    assert buy_depth == buy_gfa_depth - 1
    assert sell_depth == sell_gfa_depth - 2

    # make sure the orders are cancelled when moving back to regular trading
    mdstrm = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)
    ordersMod.reset_market(context, market_id, keep_orders=True)

    sdepth = {'price': '145600000', 'numberOfOrders': '1', 'volume': '100000'}
    assert marketsTrading.market_depth_stream_check_matches(mdstrm, sdepth=sdepth)

    ordersMod.find_and_verify_order_event(context,
                                          market=context["MarketID"],
                                          trader=context["traders"][0],
                                          size=11,
                                          price=1115,
                                          status="Cancelled",
                                          ordRef=ord_ref1,
                                          tforce='GFA',
                                          ordtype="Limit")
    ordersMod.find_and_verify_order_event(context,
                                          market=context["MarketID"],
                                          trader=context["traders"][0],
                                          size=20,
                                          price=1400,
                                          status="Cancelled",
                                          ordRef=ord_ref2,
                                          tforce='GFA',
                                          ordtype="Limit")


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_depth
async def test_update_market_depth_price_and_volume(context):
    """Adding a new limit order to the book updates the market depth at the corresponding price and volume (0039-MKTD-005)"""
    order_type = 'GTC'

    traders = marketsTrading.traders(context, 2)
    market_id = governMod.market(context, create_new=True)  # new market each time to keep test assertions test independent

    # record depth on initial required market state (active or auction)
    depth = marketsTrading.get_market_depth(market_id)
    logging.info(f'Current market - {depth=}')

    order_profile_dict = [
        {"market": market_id, 'size': 15, 'price': 1115, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type },
        {"market": market_id, 'size': 25, 'price': 1125, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type },
        {"market": market_id, 'size': 33, 'price': 1125, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type },

        {"market": market_id, 'size': 35, 'price': 1335, 'side': 'Sell', 'trader': traders[1], 'tforce': order_type },
        {"market": market_id, 'size': 35, 'price': 1445, 'side': 'Sell', 'trader': traders[1], 'tforce': order_type }]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    updated_depth = marketsTrading.get_market_depth(market_id)
    logging.info(f'Updated market depth - {depth=}')

    updated_depth_buy_orders = [item for item in updated_depth.get('buy') if item not in depth.get('buy')]
    logging.info(f'{updated_depth_buy_orders=}')

    for price, size in zip(['111500000', '112500000'], ['1500000', '5800000']):
        assert len([item for item in updated_depth_buy_orders if item.get("price") == price and item.get("volume") == size])

    updated_depth_sell_orders = [item for item in updated_depth.get('sell') if item not in depth.get('sell')]
    logging.info(f'{updated_depth_sell_orders=}')

    for price, size in zip(['133500000', '144500000'], ['3500000', '3500000']):
        assert len([item for item in updated_depth_sell_orders if item.get("price") == price and item.get("volume") == size])

    """
    Cancelling an existing order reduces the volume in the market depth view and removes the price level if the volume reaches zero (0039-MKTD-006)
    """
    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=21,
        price=1121,
        side="Buy",
        trader=traders[0],
        tforce='GTC',
        expireInSecs=None
    )

    ord_ref2, ord_id2 = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=14,
        price=1114,
        side="Buy",
        trader=traders[0],
        tforce='GTC',
        expireInSecs=None
    )

    ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=14,
        price=1114,
        side="Buy",
        trader=traders[0],
        tforce='GTC',
        expireInSecs=None
    )

    depth_before_cancel = marketsTrading.get_market_depth(market_id)

    assert len([item for item in depth_before_cancel.get('buy') if item.get("price") == '112100000' and item.get("volume") == '2100000']) > 0

    ordersMod.cancel_order(context, market_id, traders[0], ord_id, True)
    ordersMod.cancel_order(context, market_id, traders[0], ord_id2, True)

    depth_canceled = marketsTrading.get_market_depth(market_id)

    assert len([item for item in depth_canceled.get('buy') if
                item.get("price") == '112100000']) == 0

    assert len([item for item in depth_canceled.get('buy') if
                item.get("price") == '111400000' and item.get("volume") == '1400000']) == 1


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_depth
async def test_market_liquidity_orders(context):
    """
    Liquidity orders are part of the market depth view and should update the view when commitment sizes change (0039-MKTD-016)
    Liquidity orders are part of the market depth view and should update the view when their reference prices move (0039-MKTD-017)
    Each delta update will have the new sequence number along with the previous sequence number which will match the previous delta update (0039-MKTD-018)
    The sequence number received as part of the market depth snapshot will match the sequence number of a delta update (0039-MKTD-019)
    """
    order_type = 'GTC'

    traders = marketsTrading.traders(context, 2)
    market_id = governMod.market(context, create_new=True)

    market_creation_depth = marketsTrading.get_market_depth(market_id)
    logging.info(f'Market creation depth - {market_creation_depth=}')

    liquidity_orders = {
        'initial_buy_liquidity_order': None,
        'initial_sell_liquidity_order': None,
        'updated_buy_liquidity_order': None,
        'updated_sell_liquidity_order': None,
    }

    # record depth on initial required market state (active or auction)
    initial_depth = marketsTrading.get_market_depth(market_id)
    logging.info(f'Initial market depth- {initial_depth=}')

    initial_market_orders = marketsTrading.GetOrdersByMarket(market_id)
    logging.info(f'Initial market orders: {initial_market_orders=}')

    liquidity_order_ids = [item.get('id') for item in initial_market_orders if item.get('liquidityProvisionId') != '']

    for id in liquidity_order_ids:
        order = Get_Order_ById(id)

        if order.get('side') == OrderSide.SIDE_BUY.value:
            liquidity_orders['initial_buy_liquidity_order'] = order
        if order.get('side') == OrderSide.SIDE_SELL.value:
            liquidity_orders['initial_sell_liquidity_order'] = order

    order_profile_dict = [
        {"market": market_id, 'size': 15, 'price': 1115, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type },
        {"market": market_id, 'size': 25, 'price': 1125, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type },
        {"market": market_id, 'size': 33, 'price': 1125, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type },

        {"market": market_id, 'size': 35, 'price': 1185, 'side': 'Sell', 'trader': traders[1], 'tforce': order_type },
        {"market": market_id, 'size': 35, 'price': 1195, 'side': 'Sell', 'trader': traders[1], 'tforce': order_type }]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    # check API
    updated_depth = marketsTrading.get_market_depth(market_id)
    logging.info(f'Current market- {updated_depth=}')

    updated_market_orders = marketsTrading.GetOrdersByMarket(market_id)
    logging.info(f'Market orders: {updated_market_orders=}')

    liquidity_order_ids = [item.get('id') for item in updated_market_orders if item.get('liquidityProvisionId') != '']

    for id in liquidity_order_ids:
        order = Get_Order_ById(id)

        if order.get('side') == OrderSide.SIDE_BUY.value:
            liquidity_orders['updated_buy_liquidity_order'] = order
        if order.get('side') == OrderSide.SIDE_SELL.value:
            liquidity_orders['updated_sell_liquidity_order'] = order

    logging.info(f'{liquidity_orders=}')

    initial_depth_buy = initial_depth.get('buy')
    updated_depth_buy = updated_depth.get('buy')
    initial_depth_sell = initial_depth.get('sell')
    updated_depth_sell = updated_depth.get('sell')

    initial_buy_liquidity_order_price = liquidity_orders.get('initial_buy_liquidity_order').get('price')
    initial_sell_liquidity_order_price = liquidity_orders.get('initial_sell_liquidity_order').get('price')
    updated_buy_liquidity_order_price = liquidity_orders.get('updated_buy_liquidity_order').get('price')
    updated_sell_liquidity_order_price = liquidity_orders.get('updated_sell_liquidity_order').get('price')
    # Check that the liquidity orders actually changed
    assert int(initial_buy_liquidity_order_price) < int(updated_buy_liquidity_order_price)
    assert int(initial_sell_liquidity_order_price) > int(updated_sell_liquidity_order_price)

    initial_buy_liquidity_order_size = liquidity_orders.get('initial_buy_liquidity_order').get('size')
    initial_sell_liquidity_order_size = liquidity_orders.get('initial_sell_liquidity_order').get('size')
    updated_buy_liquidity_order_size = liquidity_orders.get('updated_buy_liquidity_order').get('size')
    updated_sell_liquidity_order_size = liquidity_orders.get('updated_sell_liquidity_order').get('size')

    #list comprehension to get from the initial_depth_buy object the item with the price corresponding to initial_buy_liquidity_order
    # and then do a length on the resulting list to get how many items were found
    initial_buy_liquidity_order_price_count = len([item for item in initial_depth_buy if item.get('price') == initial_buy_liquidity_order_price])

    #list comprehension to get from the initial_depth_sell object the item with the price corresponding to initial_sell_liquidity_order
    # and then do a length on the resulting list to get how many items were found
    initial_sell_liquidity_order_price_count = len([item for item in initial_depth_sell if item.get('price') == initial_sell_liquidity_order_price])

    # list comprehension to get from the updated_depth_buy object the item with the price corresponding to updated_buy_liquidity_order
    # and then do a length on the resulting list to get how many items were found
    updated_buy_liquidity_order_price_count = len([item for item in updated_depth_buy if item.get('price') == updated_buy_liquidity_order_price])

    # list comprehension to get from the updated_depth_sell object the item with the price corresponding to initial_sell_liquidity_order
    # and then do a length on the resulting list to get how many items were found
    updated_sell_liquidity_order_price_count = len([item for item in updated_depth_sell if item.get('price') == updated_sell_liquidity_order_price])

    # list comprehension to get from the initial_depth_buy object the item with the volume corresponding to initial_buy_liquidity_order
    # and then do a length on the resulting list to get how many items were found
    initial_buy_liquidity_order_volume_count = len([item for item in initial_depth_buy if item.get('volume') == initial_buy_liquidity_order_size])

    # list comprehension to get from the initial_depth_sell object the item with the volume corresponding to initial_sell_liquidity_order
    # and then do a length on the resulting list to get how many items were found
    initial_sell_liquidity_order_volume_count = len([item for item in initial_depth_sell if item.get('volume') == initial_sell_liquidity_order_size])

    # list comprehension to get from the updated_depth_buy object the item with the volume corresponding to updated_buy_liquidity_order
    # and then do a length on the resulting list to get how many items were found
    updated_buy_liquidity_order_volume_count = len([item for item in updated_depth_buy if item.get('volume') == updated_buy_liquidity_order_size])

    # list comprehension to get from the updated_depth_sell object the item with the volume corresponding to initial_sell_liquidity_order
    # and then do a length on the resulting list to get how many items were found
    updated_sell_liquidity_order_volume_count = len([item for item in updated_depth_sell if item.get('volume') == updated_sell_liquidity_order_size])

    assert initial_buy_liquidity_order_price_count > 0
    assert initial_sell_liquidity_order_price_count > 0
    assert updated_buy_liquidity_order_price_count > 0
    assert updated_sell_liquidity_order_price_count > 0
    assert initial_buy_liquidity_order_volume_count > 0
    assert initial_sell_liquidity_order_volume_count > 0
    assert updated_buy_liquidity_order_volume_count > 0
    assert updated_sell_liquidity_order_volume_count > 0

    assert initial_depth.get('sequenceNumber') < updated_depth.get('sequenceNumber')
    assert market_creation_depth.get('sequenceNumber') == initial_depth.get('sequenceNumber')


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_depth
async def test_crossed_book_market_depth(context, proposer):
    """
    Market depth will show a crossed book if the market is in auction and the book is crossed (0039-MKTD-013)
    """

    order_type = 'GTC'

    traders = marketsTrading.traders(context, 2)

    market = governMod.Market(context, proposer=proposer, enactTimeOffset=3 * 24 * 60 * 60)
    market.propose(proposer, state="Passed")


    market_creation_depth = marketsTrading.get_market_depth(market.id)
    logging.info(f'Market creation depth - {market_creation_depth=}')

    market_creation_depth = marketsTrading.get_market_depth(market.id)
    logging.info(f'Market creation depth - {market_creation_depth=}')

    assert market_creation_depth.get('buy') == []
    assert market_creation_depth.get('sell') == []

    assert market_creation_depth.get('sequenceNumber')

    order_profile_dict = [
        {"market": market.id, 'size': 25, 'price': 1225, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type},
        {"market": market.id, 'size': 33, 'price': 1225, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type},
        {"market": market.id, 'size': 15, 'price': 1115, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type},


        {"market": market.id, 'size': 70, 'price': 1221, 'side': 'Sell', 'trader': traders[1], 'tforce': order_type},
        {"market": market.id, 'size': 20, 'price': 1114, 'side': 'Sell', 'trader': traders[1], 'tforce': order_type},]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    crossed_depth = marketsTrading.get_market_depth(market.id)
    logging.info(f'Market creation depth - {crossed_depth=}')
    assert len([item for item in crossed_depth.get('buy') if item.get('price') == '122500000']) > 0
    assert len([item for item in crossed_depth.get('buy') if item.get('price') == '111500000']) > 0


    assert len([item for item in crossed_depth.get('sell') if item.get('price') == '122100000']) > 0
    assert len([item for item in crossed_depth.get('sell') if item.get('price') == '111400000']) > 0

@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_depth
async def test_gtt_order_that_expires(context):
    """
    A GTT order that expires will cause the volume at its price to be reduced in the market depth view (0039-MKTD-008)
    """
    traders = marketsTrading.traders(context, 2)
    market_id = governMod.market(context, create_new=True)

    market_creation_depth = marketsTrading.get_market_depth(market_id)
    logging.info(f'Market creation depth - {market_creation_depth=}')


    gtt_order_buy_price = 1115
    gtt_order_sell_price = 1335
    order_profile_dict = [
        {"market": market_id, 'size': 15, 'price': gtt_order_buy_price, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTT',
         'expireInSecs': 10},
        {"market": market_id, 'size': 35, 'price': gtt_order_sell_price, 'side': 'Sell', 'trader': traders[1], 'tforce': 'GTT',
         'expireInSecs': 10},]
    _worker_results = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    initial_depth = marketsTrading.get_market_depth(market_id)
    logging.info(f'Initial market depth - {initial_depth=}')


    ordersMod.wait_for_order_status(order_ref=_worker_results[0][0], status="STATUS_EXPIRED")
    ordersMod.wait_for_order_status(order_ref=_worker_results[1][0], status="STATUS_EXPIRED")

    updated_depth = marketsTrading.get_market_depth(market_id)
    logging.info(f'Updated market depth - {updated_depth=}')

    assert len([item for item in initial_depth.get('buy') if item.get('price') == str(gtt_order_buy_price * 100000)]) > 0
    assert len([item for item in updated_depth.get('buy') if item.get('price') == str(gtt_order_buy_price * 100000)]) == 0

    assert len([item for item in initial_depth.get('sell') if item.get('price') == str(gtt_order_sell_price * 100000)]) > 0
    assert len([item for item in updated_depth.get('sell') if item.get('price') == str(gtt_order_sell_price * 100000)]) == 0


@pytest.mark.full
@pytest.mark.market_depth
def test_amend_order_cancel_replace(context):
    """
    Amending an order such that a cancel replace is performed will cause the volume in the market depth
    to be updated correctly (0039-MKTD-010)
    """

    traders = marketsTrading.traders(context, 2)
    market_id = governMod.market(context, create_new=True, continuous=True)

    market_creation_depth = marketsTrading.get_market_depth(market_id)
    logging.info(f'Market creation depth - {market_creation_depth=}')

    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=market_id,
                                                           size=10,
                                                           price=960,
                                                           side="Buy",
                                                           trader=traders[0],
                                                           tforce="GTC",
                                                           )

    ordersMod.limit_order_submit(context,
                                                           market=market_id,
                                                           size=10,
                                                           price=960,
                                                           side="Buy",
                                                           trader=traders[0],
                                                           tforce="GTC",
                                                           )


    # wait for market shape - delay in market depth getting updated
    market_depth_before_amend_shape = {'price': '96000000', 'numberOfOrders': '2', 'volume': '2000000'}
    marketsTrading.wait_for_market_depth_shape(market_id=market_id, side="buy", shape=market_depth_before_amend_shape)

    market_depth_before_amend = marketsTrading.get_market_depth(market_id)
    logging.info(f'Market depth before amending half of the first Buy order - {market_depth_before_amend=}')

    #amend the order by increasing volume so that we would get a cancel and replace
    ordersMod.amend_order(context,
                          market=context["MarketID"],
                          trader=traders[0],
                          orderId=ord_id_buy,
                          price=960,
                          sizeDelta=5,
                          )


    # wait for market shape - delay in market depth getting updated
    market_depth_after_amend_shape = {'price': '96000000', 'numberOfOrders': '2', 'volume': '2500000'}
    marketsTrading.wait_for_market_depth_shape(market_id=market_id, side="buy", shape=market_depth_after_amend_shape)

    market_depth_after_amend = marketsTrading.get_market_depth(market_id)
    logging.info(f'Market depth after amending half of the first Buy order - {market_depth_after_amend=}')


    ordersMod.limit_order_submit(context,
                                                             market=market_id,
                                                             size=10,
                                                             price=960,
                                                             side="Sell",
                                                             trader=traders[1],
                                                             tforce="GTC",
                                                             confirm_datanode=True
                                                             )


    # wait for market shape - delay in market depth getting updated
    market_depth_after_sell_shape_buy = {'price': '96000000', 'numberOfOrders': '1', 'volume': '1500000'}
    marketsTrading.wait_for_market_depth_shape(market_id=market_id, side="buy", shape=market_depth_after_sell_shape_buy)


    market_depth_after_sell_submit = marketsTrading.get_market_depth(market_id)
    logging.info(f'Market depth after matching Sell order with first Buy order - {market_depth_after_sell_submit=}')

@pytest.mark.full
@pytest.mark.market_depth
def test_amend_order_in_place(context):
    """
    Amending an order in place (price stays the same but the volume is reduced) will cause the volume at the given
    price to be reduced in the market depth view (0039-MKTD-009)
    """

    traders = marketsTrading.traders(context, 2)
    market_id = governMod.market(context, create_new=True, continuous=True)

    market_creation_depth = marketsTrading.get_market_depth(market_id)
    logging.info(f'Market creation depth - {market_creation_depth=}')

    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=market_id,
                                                           size=10,
                                                           price=960,
                                                           side="Buy",
                                                           trader=traders[0],
                                                           tforce="GTC",
                                                           )

    ordersMod.limit_order_submit(context,
                                                           market=market_id,
                                                           size=10,
                                                           price=960,
                                                           side="Buy",
                                                           trader=traders[0],
                                                           tforce="GTC",
                                                           )


    #wait for market shape - delay in market depth getting updated
    market_depth_before_amend_shape = {'price': '96000000', 'numberOfOrders': '2', 'volume': '2000000'}
    marketsTrading.wait_for_market_depth_shape(market_id=market_id, side="buy", shape=market_depth_before_amend_shape)

    market_depth_before_amend = marketsTrading.get_market_depth(market_id)
    logging.info(f'Market depth before amending half of the first Buy order - {market_depth_before_amend=}')

    #amend the order by decreasing volume so that we would get an in place amend
    ordersMod.amend_order(context,
                          market=context["MarketID"],
                          trader=traders[0],
                          orderId=ord_id_buy,
                          price=960,
                          sizeDelta=-5,
                          )


    # wait for market shape - delay in market depth getting updated
    market_depth_after_amend_shape = {'price': '96000000', 'numberOfOrders': '2', 'volume': '1500000'}
    marketsTrading.wait_for_market_depth_shape(market_id=market_id, side="buy", shape=market_depth_after_amend_shape)

    market_depth_after_amend = marketsTrading.get_market_depth(market_id)
    logging.info(f'Market depth after amending half of the first Buy order - {market_depth_after_amend=}')

    ordersMod.limit_order_submit(context,
                                                             market=market_id,
                                                             size=10,
                                                             price=960,
                                                             side="Sell",
                                                             trader=traders[1],
                                                             tforce="GTC",
                                                             confirm_datanode=True
                                                             )


    # wait for market shape - delay in market depth getting updated
    market_depth_after_sell_shape_buy = {'price': '96000000', 'numberOfOrders': '1', 'volume': '500000'}
    marketsTrading.wait_for_market_depth_shape(market_id=market_id, side="buy", shape=market_depth_after_sell_shape_buy)

    market_depth_after_sell_submit = marketsTrading.get_market_depth(market_id)
    logging.info(f'Market depth after matching Sell order with first Buy order - {market_depth_after_sell_submit=}')


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_depth
async def test_pegged_order_market_depth(context):
    """
    Pegged orders are part of the market depth view and should update the view when their orders are repriced (0039-MKTD-015)
    """

    order_type = 'GTC'

    traders = marketsTrading.traders(context, 2)
    market_id = governMod.market(context, create_new=True, continuous=False)

    market_creation_depth = marketsTrading.get_market_depth(market_id)
    logging.info(f'Market creation depth - {market_creation_depth=}')

    market_creation_data = marketsTrading.get_market_data(market_id)
    logging.info(f'Market creation data - {market_creation_data=}')

    initial_best_static_bid_price = market_creation_data["bestStaticBidPrice"]
    initial_best_static_bid_volume = market_creation_data["bestStaticBidVolume"]
    initial_best_static_offer_price = market_creation_data["bestStaticOfferPrice"]
    initial_best_static_offer_volume = market_creation_data["bestStaticOfferVolume"]

    ordersMod.pegged_order_submit(context,
                                  market=market_id,
                                  size=7,
                                  side='Buy',
                                  trader=traders[0],
                                  tforce='GTC',
                                  pegRef="midPrice",
                                  pegOffset=2,
                                  )

    ordersMod.pegged_order_submit(context,
                                  market=market_id,
                                  size=7,
                                  side='Buy',
                                  trader=traders[0],
                                  tforce='GTC',
                                  pegRef="bestBidPrice",
                                  pegOffset=0,
                                  )

    ordersMod.pegged_order_submit(context,
                                  market=market_id,
                                  size=7,
                                  side='Sell',
                                  trader=traders[1],
                                  tforce='GTC',
                                  pegRef="midPrice",
                                  pegOffset=2,
                                  )
    #
    ordersMod.pegged_order_submit(context,
                                  market=market_id,
                                  size=7,
                                  side='Sell',
                                  trader=traders[1],
                                  tforce='GTC',
                                  pegRef="bestOfferPrice",
                                  pegOffset=0,
                                  confirm_datanode=True
                                  )

    marketsTrading.wait_for_market_data_update(market_id, 'bestStaticBidPrice', initial_best_static_bid_price)
    marketsTrading.wait_for_market_data_update(market_id, 'bestStaticBidVolume', initial_best_static_bid_volume)
    marketsTrading.wait_for_market_data_update(market_id, 'bestStaticOfferPrice', initial_best_static_offer_price)
    marketsTrading.wait_for_market_data_update(market_id, 'bestStaticOfferVolume', initial_best_static_offer_volume)

    order_profile_dict = [
        {"market": market_id, 'size': 25, 'price': 1225, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type},
        {"market": market_id, 'size': 33, 'price': 1225, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type},
        {"market": market_id, 'size': 15, 'price': 1115, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type},

        {"market": market_id, 'size': 70, 'price': 1221, 'side': 'Sell', 'trader': traders[1], 'tforce': order_type},
        {"market": market_id, 'size': 20, 'price': 1114, 'side': 'Sell', 'trader': traders[1], 'tforce': order_type}, ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    updated_market_orders_list = marketsTrading.GetOrdersByMarket(market_id)
    logging.info(f'Updated market orders - {updated_market_orders_list=}')
    updated_market_data = marketsTrading.get_market_data(market_id)
    logging.info(f'Updated market data - {updated_market_data=}')
    updated_market_depth = marketsTrading.get_market_depth(market_id)
    logging.info(f'Market creation depth - {updated_market_depth=}')



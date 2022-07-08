import asyncio
import json
import logging
import time

import grpc
from google.protobuf.json_format import MessageToJson
import pytest
from concurrent.futures import ThreadPoolExecutor
from managers import layer
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import wait_for_market_state
from modules.orderMod import ordersMod

prep_data = layer.Prep_data()


@pytest.mark.market_depth
@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.parametrize('executor_function, checking_function', [
    pytest.param(marketsTrading.mdepth_sub, marketsTrading.market_depth_stream_check_matches, marks=pytest.mark.smoke, id='snapshot'),  # we need a smoke test for any stream
    pytest.param(marketsTrading.mdepth_update_sub, marketsTrading.market_depth_update_stream_check_matches, id='update')
])
async def test_market_depth_streams(context, executor_function, checking_function):
    _executor = ThreadPoolExecutor(2)
    traders = prep_data.traders(context,1)
    market_id = prep_data.market(context,create_new=True)

    mdstrm = await asyncio.get_event_loop().run_in_executor(_executor, executor_function, market_id)

    order_profile_dict = [
        {"market": market_id, 'size': 3, 'price': 1069, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
    ]
    prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    buy_depth = {'price': '106900000', 'numberOfOrders': '1', 'volume': '300000'}

    assert checking_function(mdstrm, bdepth=buy_depth)


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_depth
@pytest.mark.parametrize('order_type, expiry, new_depth_items_count', [
    ('GTC', None, 2),
    ("GTT", 300, 2),
    ("FOK", None, 0),
    ("IOC", None, 0),
    ("GFN", None, 2),
    ("GFA", None, 2)])
async def test_orders_created_updates_via_api_and_stream(context, order_type, expiry, new_depth_items_count):
    """0039-MKTD-001 - The market depth builder must be able to handle all available order types"""
    traders = prep_data.traders(context, 2)
    market_id = prep_data.market(context, create_new=True)  # new market each time to keep test assertions test independent
    _executor = ThreadPoolExecutor(2)

    # send the market to auction mode to test for GFA orders
    if order_type == 'GFA':
        ordersMod.reset_market(context, market_id, keep_orders=True, state_reqd='TRADING_MODE_MONITORING_AUCTION')

    # record depth on initial required market state (active or auction)
    depth = marketsTrading.get_marketDepth(market_id)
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
    prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    # check stream
    bdepth = {'price': '112500000',
              'numberOfOrders': '2',
              'volume': '5800000'}
    if order_type not in ['FOK', 'IOC']:
        assert marketsTrading.market_depth_stream_check_matches(mdstrm, bdepth=bdepth)

    # check API
    updated_depth = marketsTrading.get_marketDepth(market_id)
    updated_buy_depth = len(updated_depth['buy'])
    updated_sell_depth = len(updated_depth['sell'])
    assert updated_buy_depth == buy_depth + new_depth_items_count
    assert updated_sell_depth == sell_depth + new_depth_items_count


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_depth
@pytest.mark.parametrize('size_delta', [-3, 10])
async def test_order_amend_visible_via_api_and_stream(context, size_delta):
    traders = prep_data.traders(context, 2)
    market_id = prep_data.market(context, create_new=True)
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
    depth = marketsTrading.get_marketDepth(market_id)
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
    amended_depth = marketsTrading.get_marketDepth(market_id)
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
async def test_order_partial_fill_and_cancelation_visible_via_api_and_stream(context):
    traders = prep_data.traders(context, 2)
    market_id = prep_data.market(context, create_new=True)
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

    depth = marketsTrading.get_marketDepth(market_id)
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

    depth_traded = marketsTrading.get_marketDepth(market_id)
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
    depth_canceled = marketsTrading.get_marketDepth(market_id)
    buy_depth_canceled = len(depth_canceled['buy'])
    logging.info(f'DEPTH AFTER CANCELATION\n{depth_canceled}')
    assert buy_depth_canceled == buy_depth_traded - 1


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.market_depth
async def test_GFN_orders_cancelled_on_auction_entry_adjust_market_depth_via_api_and_stream(context):
    """0039-MKTD-001 - The market depth builder must be able to handle all available order types"""
    traders = prep_data.traders(context, 2)
    market_id = prep_data.market(context, create_new=True)  # new market each time to keep test assertions test independent

    # start listening to stream
    _executor = ThreadPoolExecutor(5)
    mdstrm = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)

    depth = marketsTrading.get_marketDepth(market_id)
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
        {"market": market_id, 'size': 20, 'price': 100_000, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
        {"market": market_id, 'size': 20, 'price': 100_000, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
        {"market": market_id, 'size': 20, 'price': 100_000, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'}]
    prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    wait_for_market_state(market_id, 'STATE_SUSPENDED')

    orders_depth = marketsTrading.get_marketDepth(market_id)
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
    """0039-MKTD-001 - The market depth builder must be able to handle all available order types"""
    traders = prep_data.traders(context, 2)
    market_id = prep_data.market(context, create_new=True)  # new market each time to keep test assertions test independent

    # start listening to stream
    _executor = ThreadPoolExecutor(5)
    mdstrm = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)

    # move to auction immediately for GFA
    ordersMod.reset_market(context, market_id, keep_orders=True, state_reqd='TRADING_MODE_MONITORING_AUCTION')

    depth = marketsTrading.get_marketDepth(market_id)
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

    sdepth = {'price': '140000000', 'numberOfOrders': '1', 'volume': '2000000'}
    assert marketsTrading.market_depth_stream_check_matches(mdstrm, sdepth=sdepth)

    # make sure orders are on the book
    depth = marketsTrading.get_marketDepth(market_id)
    buy_gfa_depth = len(depth['buy'])
    sell_gfa_depth = len(depth['sell'])
    assert buy_depth == buy_gfa_depth - 1
    assert sell_depth == sell_gfa_depth - 1

    # make sure the orders are cancelled when moving back to regular trading
    mdstrm = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)
    ordersMod.reset_market(context, market_id, keep_orders=True)

    sdepth = {'price': '95100000', 'numberOfOrders': '1', 'volume': '500000'}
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
async def test_multiple_clients_can_listen_to_stream(context):
    """0039-MKTD-004 - All subscribed clients must receive all the data necessary to build their own view of the market depth"""
    traders = prep_data.traders(context, 2)
    market_id = prep_data.market(context, create_new=True)  # new market each time to keep test assertions test independent

    _executor = ThreadPoolExecutor(5)
    # subscribe two users on snapshot stream
    mdstrm1 = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)
    mdstrm2 = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)
    # subscribe two users on update stream
    mdstrm_upd1 = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_update_sub, market_id)
    mdstrm_upd2 = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_update_sub, market_id)

    order_profile_dict =[{"market": market_id, 'size': 3, 'price': 1069, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'}]
    prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    buy_depth = {'price': '106900000', 'numberOfOrders': '1', 'volume': '300000'}

    assert marketsTrading.market_depth_stream_check_matches(mdstrm1, bdepth=buy_depth)
    assert marketsTrading.market_depth_stream_check_matches(mdstrm2, bdepth=buy_depth)
    assert marketsTrading.market_depth_update_stream_check_matches(mdstrm_upd1, bdepth=buy_depth)
    assert marketsTrading.market_depth_update_stream_check_matches(mdstrm_upd2, bdepth=buy_depth)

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


@pytest.mark.full
@pytest.mark.market_depth
@pytest.mark.parametrize('order_type, expiry, new_depth_items_count', [
    ('GTC', None, 2),
    ("GTT", 300, 2),
    ("FOK", None, 0),
    ("IOC", None, 0),
    ("GFN", None, 2),
    ("GFA", None, 2)])
def test_orders_created_updates_via_api(context, order_type, expiry, new_depth_items_count):
    """0039-MKTD-001 - The market depth builder must be able to handle all available order types"""
    traders = prep_data.traders(context, 2)
    market_id = prep_data.market(context,
                                 create_new=True)  # new market each time to keep test assertions test independent

    # send the market to auction mode to test for GFA orders
    if order_type == 'GFA':
        ordersMod.reset_market(context, market_id, keep_orders=True, state_reqd='TRADING_MODE_MONITORING_AUCTION')

    # record depth on initial required market state (active or auction)
    depth = marketsTrading.get_marketDepth(market_id)
    buy_depth = len(depth['buy'])
    sell_depth = len(depth['sell'])

    # CREATE orders to increase depth
    order_profile_dict = [
        # add three orders on one side, two of them with the same price but different size which will aggregate in the depth API response
        {"market": market_id, 'size': 15, 'price': 1115, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type,
         'expireInSecs': expiry},
        {"market": market_id, 'size': 25, 'price': 1125, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type,
         'expireInSecs': expiry},
        {"market": market_id, 'size': 33, 'price': 1125, 'side': 'Buy', 'trader': traders[0], 'tforce': order_type,
         'expireInSecs': expiry},

        # add two orders with the same size but different price on one side, which will NOT aggregate in the depth API response
        {"market": market_id, 'size': 35, 'price': 1335, 'side': 'Sell', 'trader': traders[1], 'tforce': order_type,
         'expireInSecs': expiry},
        {"market": market_id, 'size': 35, 'price': 1445, 'side': 'Sell', 'trader': traders[1], 'tforce': order_type,
         'expireInSecs': expiry}]
    prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    # check out of auction market state
    updated_depth = marketsTrading.get_marketDepth(market_id)
    updated_buy_depth = len(updated_depth['buy'])
    updated_sell_depth = len(updated_depth['sell'])

    logging.info(f'\nmarket depth final\n{updated_depth}')
    logging.info(f'\nmarket depth BUY\n{updated_depth["buy"]}')
    logging.info(f'\nmarket depth SELL\n{updated_depth["sell"]}')

    assert updated_buy_depth == buy_depth + new_depth_items_count
    assert updated_sell_depth == sell_depth + new_depth_items_count


@pytest.mark.full
@pytest.mark.market_depth
@pytest.mark.parametrize('size_delta', [-3, 10])
def test_order_amend_visible_via_api(context, size_delta):
    traders = prep_data.traders(context, 2)
    market_id = prep_data.market(context, create_new=True)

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

    # amend order by changing size
    ordersMod.amend_order(
        context,
        market_id,
        traders[0],
        ord_id,
        sizeDelta=size_delta
    )
    amended_depth = marketsTrading.get_marketDepth(market_id)
    buy_amend_depth = len(amended_depth['buy'])
    sell_amend_depth = len(amended_depth['sell'])
    logging.info(f'DEPTH\n{amended_depth}')

    # make sure the amend didn't change depth size
    assert buy_depth == buy_amend_depth
    assert sell_depth == sell_amend_depth

    # make sure the price is amended and scaled correctly
    for item in amended_depth['buy']:
        if item['price'] == str(precision_price):
            assert item['volume'] == str(precision_size + precision_delta)
            break


@pytest.mark.market_full
@pytest.mark.market_depth
def test_order_partial_fill_and_cancelation_visible_via_api(context):
    traders = prep_data.traders(context, 2)
    market_id = prep_data.market(context, create_new=True)

    size = 6
    size_delta = -2
    price = 1117
    precision_size = marketsTrading.apply_position_precision(market_id, size)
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
    logging.info(f'DEPTH\n{depth}')

    # place matching order and partially fill the first order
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
    depth_traded = marketsTrading.get_marketDepth(market_id)
    buy_depth_traded = len(depth_traded['buy'])
    sell_depth_traded = len(depth_traded['sell'])
    logging.info(f'DEPTH PARTIALLY FILLED\n{depth_traded}')

    assert buy_depth == buy_depth_traded
    assert sell_depth == sell_depth_traded

    # make sure the price is amended and scaled correctly
    for item in depth_traded['buy']:
        if item['price'] == str(precision_price):
            assert item['volume'] == str(abs(precision_delta))
            break

    assert depth_traded['lastTrade']['aggressor'] == 'SIDE_SELL'

    # CANCEL the remaining order and check market depth API
    ordersMod.cancel_order(context, market_id, traders[0], ord_id1, True)
    depth_canceled = marketsTrading.get_marketDepth(market_id)
    buy_depth_canceled = len(depth_canceled['buy'])
    logging.info(f'DEPTH AFTER CANCELATION\n{depth_canceled}')
    assert buy_depth_canceled == buy_depth_traded - 1


@pytest.mark.full
@pytest.mark.market_depth
def test_GFN_orders_cancelled_on_auction_entry_adjust_market_depth_via_api(context):
    """0039-MKTD-001 - The market depth builder must be able to handle all available order types"""
    traders = prep_data.traders(context, 2)
    market_id = prep_data.market(context,
                                 create_new=True)  # new market each time to keep test assertions test independent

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


@pytest.mark.full
@pytest.mark.market_depth
def test_GFA_orders_cancelled_on_auction_exit_adjust_market_depth_via_api(context):
    """0039-MKTD-001 - The market depth builder must be able to handle all available order types"""
    traders = prep_data.traders(context, 2)
    market_id = prep_data.market(context,
                                 create_new=True)  # new market each time to keep test assertions test independent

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

    # make sure orders are on the book
    depth = marketsTrading.get_marketDepth(market_id)
    buy_gfa_depth = len(depth['buy'])
    sell_gfa_depth = len(depth['sell'])
    assert buy_depth == buy_gfa_depth - 1
    assert sell_depth == sell_gfa_depth - 1

    # make sure the orders are cancelled when moving back to regular trading
    ordersMod.reset_market(context, market_id, keep_orders=True)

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


# this is WIP
@pytest.mark.asyncio
async def test_orders_created_updates_via_stream(context):
    _executor = ThreadPoolExecutor(3)
    traders = prep_data.traders(context, 2)
    market_id = prep_data.market(context)

    # start listening to market depth and market depth update streams
    # these objects are iterable but non-countable (endless streams)
    # streams cannot be stopped, no kill switch available
    mdstrm = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_sub, market_id)
    mdstrm_upd = await asyncio.get_event_loop().run_in_executor(_executor, marketsTrading.mdepth_update_sub, market_id)

    # place some orders on the book
    order_profile_dict = [
        {"market": market_id, 'size': 3, 'price': 1069, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},  # this will end up on the book
        {"market": market_id, 'size': 3, 'price': 444, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GFN'},  # this will end up on the book
        {"market": market_id, 'size': 3, 'price': 555, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTT', 'expireInSecs': 3},
        {"market": market_id, 'size': 3, 'price': 1300, 'side': 'Sell', 'trader': traders[1], 'tforce': 'FOK'},
        {"market": market_id, 'size': 3, 'price': 1333, 'side': 'Sell', 'trader': traders[1], 'tforce': 'IOC'},
        {"market": market_id, 'size': 3, 'price': 1533, 'side': 'Sell', 'trader': traders[1], 'tforce': 'GTC'},  # this will end up on the book
    ]
    prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    # now let's collect non-repeated data from the two streams
    messages = []
    updates = []
    try:
        for snapshot, upd in zip(mdstrm, mdstrm_upd):
            if len(messages) >= 10 or len(updates) >= 10:  # these may help if we can accurately predict the number of updates test will produce, to avoid waiting for timeout
                logging.info(f'Listening stopped! Enough messages collected!\nALL STREAM MESSAGES\n{messages}\nALL UPDATE MESSAGES\n{updates}')
                break
            message = json.loads(MessageToJson(snapshot))
            if message not in messages:  # store only new values from market depth snapshot stream
                messages.append(message)
            update = json.loads(MessageToJson(upd))
            if update not in updates:  # store only new values from market depth update stream
                updates.append(update)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
            logging.info(f'Listening TIMEOUT reached! Messages collected:\nALL STREAM MESSAGES\n{messages}\nALL UPDATE MESSAGES\n{updates}')
            return None
    finally:
        logging.info('Asserting stuff:')
        assert len(messages[0]['marketDepth']['buy']) == 3  # make sure the initial order book is as expected after default profile is applied
        assert len(messages[-1]['marketDepth']['buy']) == 5  # make sure last image of the order book contains the delta orders on buy side
        # look out the extra order on the final image of order book
        present = False
        precision_price = marketsTrading.apply_market_precision(market_id, 1533)
        for i in messages[-1]['marketDepth']['sell']:
            if i['price'] == str(precision_price):
                present = True
        assert present

        # todo: marketDepth update stream data is a mess for multiple actions and will need step by step orchestration
        #  actions to be monitored here must be performed at more than 100ms each, so messages are different and predictable
        #  sample output from this test here:
        # [
        #     {
        #         "update": {
        #             "marketId": "555c7a95fa380ac4d010124a065f227b06f37fc7e92ea6a9bf28c4e3d8ebff68",
        #             "sequenceNumber": "1657206810623706080",
        #             "previousSequenceNumber": "1657206810623706080"
        #         }
        #     },
        #     {
        #         "update": {
        #             "marketId": "555c7a95fa380ac4d010124a065f227b06f37fc7e92ea6a9bf28c4e3d8ebff68",
        #             "buy": [
        #                 {
        #                     "price": "106900000",
        #                     "numberOfOrders": "1",
        #                     "volume": "300000"
        #                 },
        #                 {
        #                     "price": "89900000"
        #                 },
        #                 {
        #                     "price": "106800000"
        #                 },
        #                 {
        #                     "price": "44400000",
        #                     "numberOfOrders": "1",
        #                     "volume": "300000"
        #                 },
        #                 {
        #                     "price": "106800000"
        #                 },
        #                 {
        #                     "price": "106800000"
        #                 },
        #                 {
        #                     "price": "55500000",
        #                     "numberOfOrders": "1",
        #                     "volume": "300000"
        #                 },
        #                 {
        #                     "price": "106800000"
        #                 },
        #                 {
        #                     "price": "106800000"
        #                 },
        #                 {
        #                     "price": "106800000"
        #                 },
        #                 {
        #                     "price": "106800000"
        #                 },
        #                 {
        #                     "price": "106800000"
        #                 },
        #                 {
        #                     "price": "106800000"
        #                 },
        #                 {
        #                     "price": "106800000"
        #                 }
        #             ],
        #             "sell": [
        #                 {
        #                     "price": "120100000"
        #                 },
        #                 {
        #                     "price": "120100000"
        #                 },
        #                 {
        #                     "price": "120100000"
        #                 },
        #                 {
        #                     "price": "120100000"
        #                 },
        #                 {
        #                     "price": "120100000"
        #                 },
        #                 {
        #                     "price": "120100000"
        #                 },
        #                 {
        #                     "price": "120100000"
        #                 },
        #                 {
        #                     "price": "120100000"
        #                 },
        #                 {
        #                     "price": "153300000",
        #                     "numberOfOrders": "1",
        #                     "volume": "300000"
        #                 },
        #                 {
        #                     "price": "120100000"
        #                 },
        #                 {
        #                     "price": "120100000"
        #                 },
        #                 {
        #                     "price": "120100000"
        #                 }
        #             ],
        #             "sequenceNumber": "1657206814850327201",
        #             "previousSequenceNumber": "1657206810623706080"
        #         }
        #     },
        #     {
        #         "update": {
        #             "marketId": "555c7a95fa380ac4d010124a065f227b06f37fc7e92ea6a9bf28c4e3d8ebff68",
        #             "buy": [
        #                 {
        #                     "price": "106800000",
        #                     "numberOfOrders": "1",
        #                     "volume": "154764311"
        #                 }
        #             ],
        #             "sell": [
        #                 {
        #                     "price": "120100000",
        #                     "numberOfOrders": "1",
        #                     "volume": "135720924"
        #                 }
        #             ],
        #             "sequenceNumber": "1657206814850327217",
        #             "previousSequenceNumber": "1657206814850327201"
        #         }
        #     },
        #     {
        #         "update": {
        #             "marketId": "555c7a95fa380ac4d010124a065f227b06f37fc7e92ea6a9bf28c4e3d8ebff68",
        #             "sequenceNumber": "1657206814850327217",
        #             "previousSequenceNumber": "1657206814850327217"
        #         }
        #     },
        #     {
        #         "update": {
        #             "marketId": "555c7a95fa380ac4d010124a065f227b06f37fc7e92ea6a9bf28c4e3d8ebff68",
        #             "buy": [
        #                 {
        #                     "price": "55500000"
        #                 },
        #                 {
        #                     "price": "106800000"
        #                 },
        #                 {
        #                     "price": "106800000",
        #                     "numberOfOrders": "1",
        #                     "volume": "154764311"
        #                 }
        #             ],
        #             "sell": [
        #                 {
        #                     "price": "120100000"
        #                 },
        #                 {
        #                     "price": "120100000",
        #                     "numberOfOrders": "1",
        #                     "volume": "135720924"
        #                 }
        #             ],
        #             "sequenceNumber": "1657206817908671051",
        #             "previousSequenceNumber": "1657206814850327217"
        #         }
        #     },
        #     {
        #         "update": {
        #             "marketId": "555c7a95fa380ac4d010124a065f227b06f37fc7e92ea6a9bf28c4e3d8ebff68",
        #             "sequenceNumber": "1657206817908671051",
        #             "previousSequenceNumber": "1657206817908671051"
        #         }
        #     }
        # ]


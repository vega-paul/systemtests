import uuid
from typing import Tuple

import pytest

from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.govMod.governMod import NetworkParam
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.utils import utils
from settings import *
from tests.trading.position_resolution_test import get_party_balance


@pytest.fixture()
def marketId(context):
    return context["MarketID"]


@pytest.fixture(autouse=True, scope='module')
def continuous_setup(context):
    marketsTrading.traders(context, count=4, deposit=True, new_trader_set=True)
    marketsTrading.traders(context, count=1, deposit=True, new_trader_set=True, trader_type='whales')
    governMod.market(context, create_new=True)


@pytest.mark.full
@pytest.mark.batch_instructions
def test_batch_basic_order_cancel_amend(
        context, marketId
):
    """
    0074-BTCH-001
    Given a market with a party having two orders, A and B, a batch transaction to cancel A,
    amend B to B' and place a limit order which does not immediately execute C should result in
    a market with orders B' and C.
    """
    ordersMod.reset_market(context, market=marketId)
    _, id_a = ordersMod.limit_order_submit(context,
                                           market=marketId,
                                           price=950,
                                           side="Buy",
                                           trader=context["traders"][3],
                                           tforce="GTC",
                                           confirm_order=True
                                           )

    _, id_b = ordersMod.limit_order_submit(context,
                                           market=marketId,
                                           price=940,
                                           side="Buy",
                                           trader=context["traders"][3],
                                           tforce="GTC",
                                           confirm_order=True
                                           )

    ord_ref = f"{uuid.uuid4()}"
    order_sub = ordersMod.create_order_request(
        marketId=marketId,
        price="930",
        side="Buy",
        tif="GTC",
        size=1,
        ordType="Limit",
        ordRef=ord_ref,
    )

    cancel_order = ordersMod.cancel_order_request(market=marketId, orderId=id_a)

    amend_order = ordersMod.amend_order_request(market=marketId, orderId=id_b, price="900")

    ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        create_orders=[order_sub],
        cancel_orders=[cancel_order],
        amend_orders=[amend_order]
    )

    latest_order_a = ordersMod.get_latest_order_by_id(id_a)
    latest_order_b = ordersMod.get_latest_order_by_id(id_b)
    latest_order_c = ordersMod.Get_Order_ByRef(ord_ref)
    assert latest_order_a["order"]["status"] == "STATUS_CANCELLED"
    assert int(latest_order_b["order"]["price"]) == 900
    assert latest_order_c["status"] == "STATUS_ACTIVE"


@pytest.mark.full
@pytest.mark.batch_instructions
def test_batch_basic_order_multiple_amends(
        context, marketId
):
    """
    0074-BTCH-002
    Any batch transaction containing more than one amend to the same order ID
    should attempt to execute the first as normal but all further amends
    should error without being executed.
    """

    ordersMod.reset_market(context, market=marketId)
    _, id_a = ordersMod.limit_order_submit(context,
                                           market=marketId,
                                           price=950,
                                           side="Buy",
                                           trader=context["traders"][3],
                                           tforce="GTC",
                                           confirm_order=True
                                           )

    _, id_b = ordersMod.limit_order_submit(context,
                                           market=marketId,
                                           price=940,
                                           side="Buy",
                                           trader=context["traders"][3],
                                           tforce="GTC",
                                           confirm_order=True
                                           )

    amend_order = ordersMod.amend_order_request(market=marketId, orderId=id_b, price="900")
    amend_order_2 = ordersMod.amend_order_request(market=marketId, orderId=id_b, price="800")

    ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        amend_orders=[amend_order, amend_order_2]
    )

    latest_order_b = ordersMod.get_latest_order_by_id(id_b)

    assert int(latest_order_b["order"]["price"]) == 900


@pytest.mark.debug
@pytest.mark.full
@pytest.mark.batch_instructions
def test_batch_error_doesnt_stop_later_calls(
        context, marketId
):
    """
    0074-BTCH-003
    An error in any instruction should be logged and returned to
     the caller but later instructions should still be attempted.
    """
    ordersMod.reset_market(context, market=marketId)

    ord_ref = f"{uuid.uuid4()}"
    order_sub = ordersMod.create_order_request(
        marketId=marketId,
        price="930",
        side="Buy",
        tif="GTC",
        size=1000000000000,
        ordType="Limit",
        ordRef=ord_ref,
    )
    ord_ref2 = f"{uuid.uuid4()}"
    order_sub2 = ordersMod.create_order_request(
        marketId=marketId,
        price="930",
        side="Buy",
        tif="GTC",
        ordType="Limit",
        ordRef=ord_ref2,
    )
    ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        create_orders=[order_sub, order_sub2]
    )

    latest_order_1 = ordersMod.Get_Order_ByRef(ord_ref)
    latest_order_2 = ordersMod.Get_Order_ByRef(ord_ref2)

    assert latest_order_1["status"] == "STATUS_REJECTED"
    assert latest_order_1["reason"] == "ORDER_ERROR_MARGIN_CHECK_FAILED"

    assert latest_order_2["status"] == "STATUS_ACTIVE"
    failed_instruction = utils.scan_events(busEventTypeDict.get("TxErrEvent")["Name"],
                                           marketId=marketId,
                                           OnlyFirstOrder=False,
                                           search_list=['"size":"1000000000000"', 'margin check failed'])
    assert len(failed_instruction) == 1

    amend_order = ordersMod.amend_order_request(market=marketId, orderId=latest_order_1["id"], price="1000000000000")
    amend_order_2 = ordersMod.amend_order_request(market=marketId, orderId=latest_order_2["id"], price="800")
    ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        amend_orders=[amend_order, amend_order_2]
    )

    ordersMod.wait_for_order_price_to_equal(ord_ref2, 800)

    failed_instruction = utils.scan_events(busEventTypeDict.get("TxErrEvent")["Name"],
                                           marketId=marketId,
                                           OnlyFirstOrder=False,
                                           search_list=['"price":"1000000000000"', '"amendments"'])
    assert len(failed_instruction) == 1

    cancel_order = ordersMod.cancel_order_request(market=marketId, orderId=latest_order_1["id"])
    cancel_order_2 = ordersMod.cancel_order_request(market=marketId, orderId=latest_order_2["id"])
    ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        cancel_orders=[cancel_order, cancel_order_2]
    )

    latest_order_2 = ordersMod.Get_Order_ByRef(ord_ref2)
    ordersMod.wait_for_order_status(ord_ref2, "STATUS_CANCELLED")

    failed_instruction = utils.scan_events(busEventTypeDict.get("TxErrEvent")["Name"],
                                           marketId=marketId,
                                           OnlyFirstOrder=False,
                                           search_list=[latest_order_1["id"], '"cancellations"'])
    assert len(failed_instruction) == 1

@pytest.mark.full
@pytest.mark.batch_instructions
def test_batch_price_auction_enters_mid_batch(
        context, marketId
):
    """
    0074-BTCH-005, 0074-BTCH-006
    If an instruction causes the market to enter a Price Monitoring Auction the
    market should enter the auction immediately before continuing with later
    instructions.
    """
    _market = governMod.Market(
        context,
        context["valid_proposer"][0][0],
        price_mon_triggers={"horizon": 1, "probability": '0.99', "auctionExtension": 10}
    )
    _market.propose(context["valid_proposer"][0][0],
                    state='Enacted')

    expected_auction_start = _market.event['proposal']['timestamp']
    market_id = _market.id
    # Check if data node has been refreshed and the auction start time has been updated

    marketsTrading.wait_for_market_data_update(market_id=market_id,
                                               param="auctionStart",
                                               exp_value=str(expected_auction_start))

    logging.info(f"Market Created is {market_id}")

    _, order_id = ordersMod.limit_order_submit(context,
                                               market=market_id,
                                               side="Buy",
                                               price=30,
                                               size=2,
                                               trader=context['traders'][0],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ordersMod.limit_order_submit(context,
                                 market=market_id,
                                 side="Buy",
                                 price=100,
                                 trader=context['traders'][0],
                                 tforce="GTC",
                                 )

    ordersMod.limit_order_submit(context,
                                 market=market_id,
                                 side="Sell",
                                 price=100,
                                 trader=context['traders'][1],
                                 tforce="GTC",
                                 )
    ordersMod.limit_order_submit(context,
                                 market=market_id,
                                 side="Sell",
                                 price=102,
                                 trader=context['traders'][1],
                                 tforce="GTC",
                                 confirm_order=True,
                                 confirm_datanode=True,
                                 )

    ord_ref = f"{uuid.uuid4()}"
    order_sub = ordersMod.create_order_request(
        marketId=market_id,
        price=str(marketsTrading.apply_market_precision(market_id, 30)),
        side="Sell",
        tif="GTC",
        ordType="Limit",
        ordRef=ord_ref,
    )
    ord_ref2 = f"{uuid.uuid4()}"
    order_sub2 = ordersMod.create_order_request(
        marketId=market_id,
        price=str(marketsTrading.apply_market_precision(market_id, 93)),
        side="Buy",
        tif="GFN",
        ordType="Limit",
        ordRef=ord_ref2,
    )
    marketsTrading.wait_for_market_state(market_id, "STATE_ACTIVE")

    ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        create_orders=[order_sub, order_sub2]
    )
    marketsTrading.wait_for_market_state(market_id, "STATE_SUSPENDED")

    order_state = ordersMod.Get_Order_ByRef(ord_ref2)
    assert order_state["status"] == "STATUS_REJECTED"
    assert order_state["reason"] == "ORDER_ERROR_CANNOT_SEND_GFN_ORDER_DURING_AN_AUCTION"


@pytest.mark.full
@pytest.mark.batch_instructions
def test_batch_price_cant_use_double_margin(
        context, marketId
):
    """
    0074-BTCH-006
    a batch consisting of two limit order placements C1 and C2
    where the party has enough balance to place either of them
    individually but not both should place C1 but reject C2
    """
    ordersMod.reset_market(context, market=marketId)

    ord_ref = f"{uuid.uuid4()}"
    order_sub = ordersMod.create_order_request(
        marketId=marketId,
        price="100",
        side="Buy",
        tif="GTC",
        size=100000000000,
        ordType="Limit",
        ordRef=ord_ref,
    )
    ord_ref2 = f"{uuid.uuid4()}"
    order_sub2 = ordersMod.create_order_request(
        marketId=marketId,
        price="100",
        side="Buy",
        tif="GTC",
        size=100000000000,
        ordType="Limit",
        ordRef=ord_ref2,
    )
    ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        create_orders=[order_sub, order_sub2]
    )

    latest_order_1 = ordersMod.Get_Order_ByRef(ord_ref)
    latest_order_2 = ordersMod.Get_Order_ByRef(ord_ref2)

    assert latest_order_2["status"] == "STATUS_REJECTED"
    assert latest_order_2["reason"] == "ORDER_ERROR_MARGIN_CHECK_FAILED"

    assert latest_order_1["status"] == "STATUS_ACTIVE"


@pytest.mark.full
@pytest.mark.batch_instructions
def test_max_batch_size_limits_instructions_count(context, proposer, marketId):
    """
    0074-BTCH-007
    A batch transaction with more instructions than network.spam_protection.max_batch_size should fail.
    """
    # force a small value for batch size
    downsize_batch_max_instructions = NetworkParam(context, keyChange='spam.protection.max.batchSize', valChange='3')
    downsize_batch_max_instructions.propose(proposer)
    ordersMod.reset_market(context, market=marketId)

    # prepare more instructions that the batch can handle
    ord_ref = f"{uuid.uuid4()}"
    order_sub = ordersMod.create_order_request(
        marketId=marketId,
        price="101",
        side="Buy",
        tif="GTC",
        ordType="Limit",
        ordRef=ord_ref,
    )
    ord_ref2 = f"{uuid.uuid4()}"
    order_sub2 = ordersMod.create_order_request(
        marketId=marketId,
        price="102",
        side="Buy",
        tif="GTC",
        ordType="Limit",
        ordRef=ord_ref2,
    )
    ord_ref3 = f"{uuid.uuid4()}"
    order_sub3 = ordersMod.create_order_request(
        marketId=marketId,
        price="103",
        side="Buy",
        tif="GTC",
        ordType="Limit",
        ordRef=ord_ref3,
    )
    ord_ref4 = f"{uuid.uuid4()}"
    order_sub4 = ordersMod.create_order_request(
        marketId=marketId,
        price="104",
        side="Buy",
        tif="GTC",
        ordType="Limit",
        ordRef=ord_ref4,
    )
    # attempt sending batch and get the error back
    response = ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        create_orders=[order_sub, order_sub2, order_sub3, order_sub4]
    )
    assert "market batch instructions too big" in response


@pytest.mark.full
@pytest.mark.batch_instructions
def test_order_of_executing_batch_instructions_is_respected(context, marketId):
    """
    0074-BTCH-008
    Instructions in the batch should be executed in the order Cancellations -> Amendments -> Creations.
    """
    ordersMod.reset_market(context, market=marketId)

    # place an order to be cancelled later as batch instruction
    ref1, id_1 = ordersMod.limit_order_submit(context,
                                              market=marketId,
                                              side="Buy",
                                              price=940,
                                              trader=context['traders'][3],
                                              tforce="GTC",
                                              confirm_order=True
                                              )
    # prepare cancelation of order id_1
    cancel_order = ordersMod.cancel_order_request(market=marketId, orderId=id_1)

    # prepare amendment for cancelled order id_1. this should fail, but not stop the batch
    amend_order = ordersMod.amend_order_request(market=marketId, orderId=id_1, price="960")

    # prepare submission of an order matching the one above, to trigger wash trade.
    # if cancellation happens first, this goes on the book and stays active
    ord_ref2 = f"{uuid.uuid4()}"
    order2 = ordersMod.create_order_request(
        marketId=marketId,
        price="94000000",
        side="Sell",
        tif="GTC",
        ordType="Limit",
        ordRef=ord_ref2,
    )

    ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        create_orders=[order2],
        cancel_orders=[cancel_order],
        amend_orders=[amend_order]
    )

    # make sure the second order got on the book
    sell_side_order = ordersMod.Get_Order_ByRef(ord_ref2)
    buy_side_order = ordersMod.Get_Order_ByRef(ref1)
    assert sell_side_order["status"] == 'STATUS_ACTIVE'
    assert buy_side_order["status"] == 'STATUS_CANCELLED'


@pytest.mark.full
@pytest.mark.batch_instructions
def test_margin_released_in_batch_instructions_is_available_immediately(context, marketId):
    """
    0074-BTCH-009
    Margin released by cancellations or amendments within the batch should be immediately available for later instructions
    """
    ordersMod.reset_market(context, market=marketId)
    # setup a trader with low balance
    trader = marketsTrading.traders(context, deposit=True, deposit_amount=100, new_trader_set=True)[0]
    # setup an order that would eat up most trader balance
    ref1, id_1 = ordersMod.limit_order_submit(context,
                                              market=marketId,
                                              side="Sell",
                                              price=20000,
                                              trader=trader,
                                              tforce="GTC",
                                              confirm_order=True
                                              )
    ordersMod.wait_for_order_status(ref1, 'STATUS_ACTIVE')

    # attempt an order that will be rejected because of low balance
    ref2, id_2 = ordersMod.limit_order_submit(context,
                                              market=marketId,
                                              side="Sell",
                                              price=20000000000,
                                              trader=trader,
                                              tforce="GTC",
                                              confirm_order=True
                                              )
    ordersMod.wait_for_order_status(ref2, 'STATUS_REJECTED')

    # setup an order that can be placed only if the first is cancelled, due to low balance
    ord_ref = f"{uuid.uuid4()}"
    order_sub = ordersMod.create_order_request(
        marketId=marketId,
        price="20000000000",
        side="Sell",
        tif="GTC",
        ordType="Limit",
        ordRef=ord_ref,
    )
    # setup cancellation of the initial order, to free some margin for the next one
    cancel_order = ordersMod.cancel_order_request(market=marketId, orderId=id_1)

    ordersMod.batch_transaction_submit(
        context,
        trader=trader,
        create_orders=[order_sub],
        cancel_orders=[cancel_order]
    )
    ordersMod.wait_for_order_status(ref1, "STATUS_CANCELLED")
    latest_order = ordersMod.Get_Order_ByRef(ord_ref)
    assert latest_order["status"] == "STATUS_ACTIVE"


@pytest.mark.full
@pytest.mark.batch_instructions
def test_position_resolution_happens_immediately_if_trader_distressed_during_batch_instructions(context, marketId):
    """
    0074-BTCH-010
    If an instruction within a batch causes another party to become distressed, position resolution should be attempted
    before further instructions within the batch are executed
    """
    # place order1 with trader 1
    # batch:
    #     cancel/amend something that will distress trader 1 (order1 should be canceled immediately)
    #     try to amend order1
    # check that order1 is canceled and no amendment happened
    trader_to_distress = \
    marketsTrading.traders(context, count=1, deposit=True, deposit_amount=1300, new_trader_set=True)[0]
    trader1, trader2 = marketsTrading.traders(context, 2, deposit=True, new_trader_set=True)

    # Get the party balances before starting the test and assert
    party_gen_acc_bal, party_margin_acc_bal = get_party_balance(context, trader=trader_to_distress)
    # Assert that the acc balance of party is equal to the initial deposit
    assert party_gen_acc_bal == astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1300)
    # Assert that the party's margin account balance is 0
    assert party_margin_acc_bal == 0

    # Place an order for the trader to be distressed - this one will be filled
    ord_ref1, ord_id = ordersMod.limit_order_submit(context,
                                                    market=marketId,
                                                    size=2,
                                                    price=105,
                                                    side="Sell",
                                                    trader=trader_to_distress,
                                                    tforce="GTC"
                                                    )
    # Place another order for the trader to be distressed - this order will NOT be filled, but will be stopped when
    # the trader is distressed
    ord_ref2, ord_id2 = ordersMod.limit_order_submit(context,
                                                     market=marketId,
                                                     size=1,
                                                     price=5000,
                                                     side="Sell",
                                                     trader=trader_to_distress,
                                                     tforce="GTC")
    ordersMod.wait_for_order_status(ord_ref1, 'STATUS_FILLED')
    ordersMod.wait_for_order_status(ord_ref2, 'STATUS_ACTIVE')

    # place several more orders which, after batch amends will trade and move the mark price, distressing first trader
    ord_ref3, ord_id3 = ordersMod.limit_order_submit(context,
                                                     market=marketId,
                                                     size=200,
                                                     price=4000,
                                                     side="Sell",
                                                     trader=trader1,
                                                     tforce="GTC"
                                                     )

    ord_ref4, ord_id4 = ordersMod.limit_order_submit(context,
                                                     market=marketId,
                                                     size=200,
                                                     price=40,
                                                     # this will be amended to 4000 in batch to trigger distress
                                                     side="Buy",
                                                     trader=trader2,
                                                     tforce="GTC"
                                                     )

    ord_ref5, ord_id5 = ordersMod.limit_order_submit(context,
                                                     market=marketId,
                                                     size=200,
                                                     price=41,  # this will be amended to 4001 in batch
                                                     side="Buy",
                                                     trader=trader2,
                                                     tforce="GTC"
                                                     )
    # make sure all orders are successfully placed and active
    ordersMod.wait_for_order_status(ord_ref3, 'STATUS_ACTIVE')
    ordersMod.wait_for_order_status(ord_ref4, 'STATUS_ACTIVE')
    ordersMod.wait_for_order_status(ord_ref5, 'STATUS_ACTIVE')

    # batch prep
    # setup amendments for orders 4 and 5, that will trade and distress initial trader, cancelling order 2
    amend_order4 = ordersMod.amend_order_request(market=marketId, orderId=ord_id4, price="400000000")
    amend_order5 = ordersMod.amend_order_request(market=marketId, orderId=ord_id5, price="400100000")

    new_ord_ref = f"{uuid.uuid4()}"
    new_order = ordersMod.create_order_request(
        marketId=marketId,
        price="5000_00000",  # this will trade with order2 if batch instruction fail to stop it
        side="Buy",
        tif="GTC",
        ordType="Limit",
        ordRef=new_ord_ref,
    )
    ordersMod.batch_transaction_submit(
        context,
        trader=trader2,
        amend_orders=[amend_order4, amend_order5],
        create_orders=[new_order])
    # after the batch, order4 matches order 3 and fills
    ordersMod.wait_for_order_status(ord_ref4, 'STATUS_FILLED')
    # the remaining order of the distressed trader will be stopped, despite having a matching order placed in batch
    ordersMod.wait_for_order_status(ord_ref2, 'STATUS_STOPPED')


@pytest.mark.full
@pytest.mark.batch_instructions
def test_order_for_same_type_batch_instructions_is_respected(context, marketId):
    """
    0074-BTCH-011
    Instructions within the same category within a batch should be executed in the order they are received. For example,
    if two Cancellations instructions are submitted in a batch: [C1, C2], then C1 should be executed before C2.
    """
    ordersMod.reset_market(context, market=marketId)
    trader = marketsTrading.traders(context, count=1, deposit_amount=2000, new_trader_set=True)[0]
    # place an order conventionally labeled with ID 2 first
    ref2, id_2 = ordersMod.limit_order_submit(context,
                                              market=marketId,
                                              side="Buy",
                                              price=942,
                                              trader=trader,
                                              tforce="GTC",
                                              confirm_order=True
                                              )
    # place an order conventionally labeled with ID 1 second
    ref1, id_1 = ordersMod.limit_order_submit(context,
                                              market=marketId,
                                              side="Buy",
                                              price=941,
                                              trader=trader,
                                              tforce="GTC",
                                              confirm_order=True
                                              )
    # prepare and send cancellation instructions in reverse order
    cancel_order1 = ordersMod.cancel_order_request(market=marketId, orderId=id_1)
    cancel_order2 = ordersMod.cancel_order_request(market=marketId, orderId=id_2)

    ordersMod.batch_transaction_submit(
        context,
        trader=trader,
        cancel_orders=[cancel_order1, cancel_order2])

    event_orders = utils.scan_events(busEventTypeDict.get("Order")["Name"], marketId=marketId, OnlyFirstOrder=False,
                                     search_list=[id_1, id_2])
    logging.info(f'EVENT ORDERS\n{event_orders}')
    activation_id1, activation_id2 = get_sequence_ids(event_orders, id_1, id_2)
    cancelation_id1, cancelation_id2 = get_sequence_ids(event_orders, id_1, id_2, 'STATUS_CANCELLED')
    assert activation_id2 < activation_id1  # because order2 was created first
    assert cancelation_id2 > cancelation_id1  # because order1 was cancelled first


def get_seq_number(scan_events_item: str) -> int:
    """Trims a normal row from scan_events() and converts the sequence number to int"""
    string_to_parse = scan_events_item[:16]
    seq_numbers = [i for i in string_to_parse if i.isdigit()]
    return int("".join(seq_numbers))


def get_sequence_ids(stream_scan_result: list, order_id1: str, order_id2: str, status: str = 'STATUS_ACTIVE') -> Tuple:
    """
    Takes an output form the scan_events() function and returns sequence numbers for matching conditions
    """
    seq_for_ord_id_1 = seq_for_ord_id_2 = 0
    for event in stream_scan_result:
        if status in event and order_id1 in event:
            seq_for_ord_id_1 = get_seq_number(event)
        elif status in event and order_id2 in event:
            seq_for_ord_id_2 = get_seq_number(event)
    assert seq_for_ord_id_1 > 0, f'No event with {status} found for order{order_id1}. Stream output:{stream_scan_result}'
    assert seq_for_ord_id_2 > 0, f'No event with {status} found for order{order_id2}. Stream output:{stream_scan_result}'
    return seq_for_ord_id_1, seq_for_ord_id_2
